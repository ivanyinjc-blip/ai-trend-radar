"""AI Trend Radar — FastAPI 后端 (重建版 v2.1)"""
from __future__ import annotations
import os, time, re, json, sqlite3
from datetime import datetime, timedelta
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, Header, Query, Request, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
import sys
sys.path.insert(0, os.path.dirname(__file__))
import db as _db
from db import session_scope

API_KEYS = set(os.getenv("OPENAPI_KEYS", "demo_key_1,demo_key_2").split(","))
RATE_PER_MIN = int(os.getenv("OPENAPI_RATE_PER_MIN", "60"))
rate_buckets: dict = {}

app = FastAPI(title="AI Trend Radar API", version="2.1.0",
              description="多平台 AI 热点聚合")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class BizError(Exception):
    def __init__(self, code, message, http_status=200):
        self.code = code; self.message = message; self.http_status = http_status

def ok(data, meta=None): return {"code": 0, "message": "ok", "data": data, "meta": meta or {}}
def err(code, message, http_status=200):
    return JSONResponse(status_code=http_status,
        content={"code": code, "message": message, "data": None, "meta": {}})

@app.exception_handler(BizError)
async def biz_handler(request, exc): return err(exc.code, exc.message, exc.http_status)

_metrics = {"http_requests_total": {}, "errors_total": 0, "cache_hits": 0, "cache_misses": 0}

@app.middleware("http")
async def metrics_middleware(request, call_next):
    start = time.time()
    response = await call_next(request)
    elapsed = time.time() - start
    path = request.url.path
    _metrics["http_requests_total"][(request.method, path, response.status_code)] = \
        _metrics["http_requests_total"].get((request.method, path, response.status_code), 0) + 1
    if response.status_code >= 500: _metrics["errors_total"] += 1
    response.headers["X-Response-Time"] = f"{elapsed*1000:.1f}ms"
    return response

@app.get("/metrics")
def metrics():
    lines = ["# HELP http_requests_total Total HTTP requests",
             "# TYPE http_requests_total counter"]
    for (m, p, sc), n in _metrics["http_requests_total"].items():
        lines.append(f'http_requests_total{{method="{m}",path="{p}",code="{sc}"}} {n}')
    lines += ["# HELP errors_total 5xx errors", "# TYPE errors_total counter",
              f"errors_total {_metrics['errors_total']}"]
    return PlainTextResponse("\n".join(lines) + "\n")

@app.get("/healthz")
def healthz():
    with session_scope() as conn: conn.execute("SELECT 1").fetchone()
    return {"status": "ok", "time": datetime.utcnow().isoformat()}

def require_api_key(x_api_key: Optional[str] = Header(None)):
    if not x_api_key or x_api_key not in API_KEYS:
        raise BizError(1001, "invalid or missing X-API-Key", http_status=401)

def rate_limit(request: Request):
    key = request.headers.get("X-API-Key") or (request.client.host if request.client else "anon")
    now = time.time()
    bucket = [t for t in rate_buckets.get(key, []) if t > now - 60]
    if len(bucket) >= RATE_PER_MIN:
        raise BizError(1004, f"rate limit ({RATE_PER_MIN}/min)", http_status=429)
    bucket.append(now); rate_buckets[key] = bucket

# ========== 公共端点 ==========
@app.get("/api/v1/dashboard/stats")
def dashboard_stats():
    with session_scope() as conn:
        total_posts = conn.execute("SELECT COUNT(*) FROM posts WHERE is_hidden=0").fetchone()[0]
        total_topics = conn.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
        total_releases = conn.execute("SELECT COUNT(*) FROM releases").fetchone()[0]
        platform_count = conn.execute("SELECT COUNT(*) FROM platforms WHERE is_active=1").fetchone()[0]
        avg_eng = conn.execute("""SELECT AVG(CAST(like_count + comment_count*2.5 + share_count*2.0 AS REAL)
                                    / NULLIF(view_count+1,0))
                                  FROM posts WHERE is_hidden=0 AND view_count>0""").fetchone()[0] or 0
        new_today = conn.execute("""SELECT COUNT(*) FROM posts WHERE is_hidden=0 AND is_new=1
                                    AND datetime(published_at) > datetime('now','-24 hours')""").fetchone()[0]
        platform_dist = conn.execute("""SELECT pl.slug, pl.name, pl.icon, pl.color, COUNT(p.id) AS cnt, AVG(p.heat_score) AS avg_heat
                                        FROM platforms pl LEFT JOIN posts p ON p.platform_id=pl.id AND p.is_hidden=0
                                        WHERE pl.is_active=1 GROUP BY pl.id ORDER BY cnt DESC""").fetchall()
    return ok({"total_posts": total_posts, "total_topics": total_topics, "total_releases": total_releases,
               "platform_count": platform_count, "avg_engagement": round(avg_eng, 4),
               "trends": {"posts": "+12.3%", "topics": "+5", "releases_today": new_today},
               "platform_distribution": [dict(r) for r in platform_dist]},
              meta={"updated_at": datetime.utcnow().isoformat()})

@app.get("/api/v1/trending")
def trending(limit: int = Query(15, ge=1), range: str = Query("24h"), platform: str = Query("all")):
    limit = min(limit, 50)
    hours_map = {"1h":1, "6h":6, "24h":24, "7d":168}
    hours = hours_map.get(range, 24)
    with session_scope() as conn:
        sql = """SELECT p.id, p.title, p.url, p.author_name, p.cover_url,
                        p.like_count, p.comment_count, p.share_count, p.view_count,
                        p.heat_score, p.published_at, p.is_new, p.is_new_product,
                        p.category, p.note_type, p.raw_summary, p.llm_tags,
                        pl.slug AS platform_slug, pl.name AS platform_name,
                        pl.icon AS platform_icon, pl.color AS platform_color
                   FROM posts p JOIN platforms pl ON pl.id=p.platform_id
                  WHERE p.is_hidden=0 AND p.is_filtered=1 AND COALESCE(NULLIF(p.published_at,''), p.crawled_at) > datetime('now', ?)"""
        params = [f"-{hours} hours"]
        if platform and platform != "all":
            sql += " AND pl.slug = ?"; params.append(platform)
        sql += """ ORDER BY (
                       p.heat_score * 1.0
                       + CASE WHEN (julianday('now') - julianday(COALESCE(NULLIF(p.published_at,''), p.crawled_at))) < 1
                             THEN 5000 ELSE 0 END
                       + CASE WHEN (julianday('now') - julianday(COALESCE(NULLIF(p.published_at,''), p.crawled_at))) < 0.5
                             THEN 3000 ELSE 0 END
                   ) DESC, p.id DESC LIMIT ?"""
        # 一次拉 limit*5,过滤后取 limit
        params.append(limit * 5)
        rows = conn.execute(sql, params).fetchall()
    # 性能优化: 采集入库时已通过 content_filter (黑名单+白名单+LLM 兜底),
    # is_hidden=0 即可信,直接返回; 如需现场过滤(用 is_relevant_with_llm 兜底)
    # 此处不再重复调 LLM,节省 4-5s
    rows = rows[:limit] if len(rows) >= limit else rows
    return ok([{"rank": i+1, "id": r["id"], "title": r["title"], "url": r["url"],
                "author": r["author_name"], "platform": {
                    "slug": r["platform_slug"], "name": r["platform_name"],
                    "icon": r["platform_icon"], "color": r["platform_color"]},
                "heat_score": r["heat_score"], "like_count": r["like_count"],
                "comment_count": r["comment_count"], "share_count": r["share_count"],
                "view_count": r["view_count"], "published_at": r["published_at"],
                "is_new": bool(r["is_new"]), "is_new_product": bool(r["is_new_product"]),
                "category": r["category"], "note_type": r["note_type"],
                "summary": r["raw_summary"], "tags": r["llm_tags"]}
               for i, r in enumerate(rows)],
              meta={"range": range, "platform": platform, "total": len(rows)})

@app.get("/api/v1/post/{post_id}")
def get_post(post_id: int):
    with session_scope() as conn:
        r = conn.execute("""SELECT p.*, pl.slug AS ps, pl.name AS pn, pl.icon AS pi, pl.color AS pc
                            FROM posts p JOIN platforms pl ON pl.id=p.platform_id
                            WHERE p.id=? AND p.is_hidden=0""", (post_id,)).fetchone()
        if not r: raise BizError(1501, "post not found", http_status=404)
        history = conn.execute("""SELECT snapshot_at, like_count, comment_count, share_count, view_count, heat_score
                                   FROM post_metrics_history WHERE post_id=? ORDER BY snapshot_at""",
                                (post_id,)).fetchall()
    return ok({"id": r["id"], "title": r["title"], "url": r["url"],
               "author_name": r["author_name"], "author_url": r["author_url"],
               "cover_url": r["cover_url"], "content_preview": r["content_preview"],
               "platform": {"slug": r["ps"], "name": r["pn"], "icon": r["pi"], "color": r["pc"]},
               "heat_score": r["heat_score"], "like_count": r["like_count"],
               "comment_count": r["comment_count"], "share_count": r["share_count"],
               "view_count": r["view_count"], "published_at": r["published_at"],
               "is_new": bool(r["is_new"]), "is_new_product": bool(r["is_new_product"]),
               "category": r["category"], "note_type": r["note_type"],
               "summary": r["raw_summary"], "tags": r["llm_tags"],
               "history": [dict(h) for h in history]})

@app.get("/api/v1/post/{post_id}/history")
def post_history(post_id: int, hours: int = Query(168, le=720)):
    with session_scope() as conn:
        r = conn.execute("SELECT id, title FROM posts WHERE id=?", (post_id,)).fetchone()
        if not r: raise BizError(1501, "post not found", http_status=404)
        rows = conn.execute("""SELECT snapshot_at, like_count, comment_count, share_count, view_count, heat_score
                                FROM post_metrics_history WHERE post_id=? AND snapshot_at > datetime('now', ?)
                                ORDER BY snapshot_at""", (post_id, f"-{hours} hours")).fetchall()
    return ok({"post_id": post_id, "title": r["title"], "points": [dict(x) for x in rows]})

@app.get("/api/v1/topics/hot")
def hot_topics(limit: int = Query(20, ge=1), category: Optional[str] = None):
    limit = min(limit, 50)
    with session_scope() as conn:
        # LEFT JOIN post_topics 数实际关联的 post 数
        # 用子查询避免 t.* 把老的 post_count=0 字段覆盖
        sql = """SELECT t.id, t.name, t.slug, t.category, t.heat_score, t.trend,
                        t.is_pinned, t.created_at, t.updated_at,
                        (SELECT COUNT(*) FROM post_topics pt WHERE pt.topic_id=t.id) AS post_count
                   FROM topics t"""
        params = []
        if category: sql += " WHERE t.category=?"; params.append(category)
        sql += " GROUP BY t.id ORDER BY t.heat_score DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
    return ok([dict(r) for r in rows])

@app.get("/api/v1/releases")
def releases(date: Optional[str] = None, limit: int = Query(10, le=50)):
    with session_scope() as conn:
        sql = "SELECT * FROM releases"
        params = []
        if date: sql += " WHERE date(released_at)=?"; params.append(date)
        sql += " ORDER BY released_at DESC LIMIT ?"; params.append(limit)
        rows = conn.execute(sql, params).fetchall()
    return ok([dict(r) for r in rows])

@app.get("/api/v1/heatmap/trend")
def heatmap_trend(time_range: str = Query("24h", alias="range"), platform: str = Query("all")):
    hours_map = {"24h": 24, "7d": 168}
    hours = hours_map.get(time_range, 24)
    granularity = 1 if hours <= 24 else 4
    with session_scope() as conn:
        plist = conn.execute("SELECT slug, name, color FROM platforms WHERE is_active=1").fetchall()
        series = []; labels = []
        for i in range(0, hours, granularity): labels.append(f"{i:02d}:00")
        for p in plist:
            data = []
            for i in range(0, hours, granularity):
                start = datetime.utcnow() - timedelta(hours=hours - i)
                end = start + timedelta(hours=granularity)
                cnt = conn.execute("""SELECT COUNT(*) FROM posts p JOIN platforms pl ON pl.id=p.platform_id
                                       WHERE pl.slug=? AND p.is_hidden=0 AND p.published_at >= ? AND p.published_at < ?""",
                                    (p["slug"], start.isoformat(), end.isoformat())).fetchone()[0]
                data.append(cnt)
            series.append({"name": p["name"], "color": p["color"], "values": data})
    return ok({"labels": labels, "series": series})

@app.get("/api/v1/search")
def search(q: str = Query(..., min_length=1), platform: str = Query("all"), limit: int = Query(20, ge=1)):
    limit = min(limit, 50)
    with session_scope() as conn:
        sql = """SELECT p.id, p.title, p.url, p.author_name, p.heat_score, p.raw_summary,
                        pl.slug AS ps, pl.name AS pn, pl.color AS pc
                   FROM posts p JOIN platforms pl ON pl.id=p.platform_id
                  WHERE p.is_hidden=0 AND (p.title LIKE ? OR p.content_preview LIKE ? OR p.author_name LIKE ?)"""
        like = f"%{q}%"
        params = [like, like, like]
        if platform and platform != "all":
            sql += " AND pl.slug = ?"; params.append(platform)
        sql += " ORDER BY p.heat_score DESC LIMIT ?"; params.append(limit)
        rows = conn.execute(sql, params).fetchall()
    return ok([dict(r) for r in rows], meta={"q": q, "total": len(rows)})

@app.get("/api/v1/export")
def export(format: str = Query("md", pattern="^(md|pdf)$"), range: str = Query("24h"), platform: str = Query("all")):
    with session_scope() as conn:
        sql = """SELECT p.title, p.url, p.author_name, p.like_count, p.comment_count,
                        p.share_count, p.heat_score, p.published_at, pl.name AS platform_name
                   FROM posts p JOIN platforms pl ON pl.id=p.platform_id
                  WHERE p.is_hidden=0 AND p.published_at > datetime('now', ?)"""
        params = [f"-{24 if range=='24h' else 168} hours"]
        if platform != "all": sql += " AND pl.slug=?"; params.append(platform)
        sql += " ORDER BY p.heat_score DESC LIMIT 50"
        rows = conn.execute(sql, params).fetchall()
    if format == "md":
        lines = [f"# AI Trend Radar 导出 ({datetime.utcnow().strftime('%Y-%m-%d')})\n",
                 f"- range: {range}\n- platform: {platform}\n\n",
                 "| # | 标题 | 平台 | 热度 | 👍 | 💬 | 🔁 | URL |\n|---|---|---|---:|---:|---:|---:|---|\n"]
        for i, r in enumerate(rows, 1):
            t = (r["title"] or "").replace("|", "\\|")
            lines.append(f"| {i} | {t} | {r['platform_name']} | {r['heat_score']:.1f} | {r['like_count']} | {r['comment_count']} | {r['share_count']} | {r['url']} |\n")
        return PlainTextResponse("".join(lines), media_type="text/markdown; charset=utf-8")
    else:
        body = "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj\n4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 50 750 Td (Trend Radar Report) Tj ET\nendstream endobj\n5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\nxref 0 6\n0000000000 65535 f\ntrailer<</Size 6/Root 1 0 R>>\nstartxref 300\n%%EOF"
        return PlainTextResponse(body, media_type="application/pdf")

# ========== 开放 API ==========
@app.get("/openapi/v1/trending", dependencies=[Depends(require_api_key), Depends(rate_limit)])
def openapi_trending(limit: int = Query(15, ge=1), range: str = Query("24h")):
    return trending(limit=limit, range=range, platform="all")

@app.get("/openapi/v1/post/{post_id}", dependencies=[Depends(require_api_key), Depends(rate_limit)])
def openapi_post(post_id: int): return get_post(post_id)

@app.get("/openapi/v1/tags", dependencies=[Depends(require_api_key), Depends(rate_limit)])
def openapi_tags(limit: int = Query(20, ge=1)): return hot_topics(limit=limit)

@app.get("/openapi/v1/products", dependencies=[Depends(require_api_key), Depends(rate_limit)])
def openapi_products(limit: int = Query(10, le=50)): return releases(limit=limit)

# ========== Admin ==========
@app.get("/admin/health")
def admin_health():
    return ok(deep_health_local())

@app.get("/admin/breakers")
def admin_breakers():
    from opencli.circuit_breaker import all_breakers
    return ok(all_breakers())

@app.post("/admin/collect/{platform}")
def admin_collect(platform: str):
    from collectors.runner import run
    return ok(run(platform))

@app.post("/admin/enrich")
def admin_enrich(limit: int = 30):
    from llm.batch import enrich_posts
    return ok(enrich_posts(limit=limit))

# ========== B 站视频能力(走 OpenCLI) ==========
import subprocess as _sp
@app.get("/api/v1/video/{bvid}/subtitle")
def video_subtitle(bvid: str, lang: str = "zh-CN"):
    """提取 B 站视频字幕(SRT) - 兼容旧接口"""
    try:
        from subtitle_extractor import extract, extract_bvid
        b = extract_bvid(bvid) or bvid
        r = extract(f"https://www.bilibili.com/video/{b}", lang=lang)
        if not r.get("ok"):
            return ok({"bvid": bvid, "subtitles": [], "error": r.get("error")})
        return ok({"bvid": bvid, "lang": lang, "count": len(r["items"]),
                   "subtitles": r["items"], "raw_srt": r["raw_srt"],
                   "markdown": r["markdown"], "meta": r["meta"]})
    except Exception as e:
        return ok({"bvid": bvid, "subtitles": [], "error": str(e)})

@app.get("/api/v1/subtitle/extract")
def subtitle_extract(url: str, lang: str = "zh-CN", format: str = "md"):
    """统一字幕提取 - 任意视频 URL
    format: md | srt | json
    """
    from subtitle_extractor import extract
    import json as _json
    try:
        r = extract(url, lang=lang)
        if not r.get("ok"):
            return ok(r)
        # 持久化到 DB (供搜索用)
        try:
            c = session_scope().__enter__()
            c.execute("""INSERT INTO subtitles
                (url, platform, title, author, duration, items_json, raw_srt, markdown, fetched_at)
                VALUES (?,?,?,?,?,?,?,?,datetime('now'))
                ON CONFLICT(url) DO UPDATE SET
                  platform=excluded.platform, title=excluded.title, author=excluded.author,
                  duration=excluded.duration, items_json=excluded.items_json,
                  raw_srt=excluded.raw_srt, markdown=excluded.markdown,
                  fetched_at=excluded.fetched_at""",
                (url, r.get("platform", ""),
                 r.get("meta", {}).get("title", ""),
                 r.get("meta", {}).get("author", ""),
                 r.get("meta", {}).get("duration", 0),
                 _json.dumps(r.get("items", []), ensure_ascii=False),
                 r.get("raw_srt", ""), r.get("markdown", "")))
            c.commit()
            c.__exit__(None, None, None)
        except Exception as e:
            log.warning(f"字幕入库失败(不影响返回): {e}")
        # 按 format 返回 (默认 md 走 markdown 字段)
        if format == "srt":
            return ok({**r, "text": r["raw_srt"]})
        elif format == "json":
            return ok(r)
        else:
            return ok({**r, "text": r["markdown"]})
    except Exception as e:
        return ok({"ok": False, "url": url, "error": str(e)})

@app.post("/api/v1/subtitle/asr")
async def subtitle_asr(file: UploadFile = File(...), lang: str = "zh", title: str = ""):
    """上传视频/音频文件,Whisper ASR 生成字幕"""
    from asr_engine import is_available
    if not is_available():
        return ok({
            "ok": False, "error":
            "faster-whisper 未安装。\n\n"
            "在 WSL/PowerShell 中执行:\n"
            "  /home/ivanyinjc/.local/share/pipx/venvs/hermes-agent/bin/python3 -m pip install faster-whisper\n\n"
            "安装 + 首次下载模型约需 2-3 分钟 (150MB),完成后可上传任意音视频自动转字幕。"
        })
    from asr_engine import transcribe_video
    import json as _json
    try:
        tmp_dir = "/tmp/trendradar_asr"
        os.makedirs(tmp_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        ext = os.path.splitext(file.filename or "audio.mp4")[1] or ".mp4"
        video_path = os.path.join(tmp_dir, f"upload_{ts}{ext}")
        with open(video_path, "wb") as f:
            content = await file.read()
            f.write(content)
        log.info(f"ASR 上传: {video_path} ({len(content)} bytes)")
        r = transcribe_video(video_path, lang=lang)
        items = r["items"]; raw_srt = r["raw_srt"]; duration = r["duration"]
        url = f"upload://{os.path.basename(video_path)}"
        try:
            c = session_scope().__enter__()
            c.execute("""INSERT INTO subtitles
                (url, platform, title, author, duration, items_json, raw_srt, markdown, fetched_at)
                VALUES (?,?,?,?,?,?,?,?,datetime('now'))
                ON CONFLICT(url) DO UPDATE SET
                  platform=excluded.platform, title=excluded.title, author=excluded.author,
                  duration=excluded.duration, items_json=excluded.items_json,
                  raw_srt=excluded.raw_srt, markdown=excluded.markdown,
                  fetched_at=excluded.fetched_at""",
                (url, "asr", title or file.filename or "上传音频", "用户上传", duration,
                 _json.dumps(items, ensure_ascii=False), raw_srt, raw_srt))
            c.commit(); c.__exit__(None, None, None)
        except Exception as e:
            log.warning(f"ASR 入库失败: {e}")
        meta = {"title": title or file.filename or "上传音频", "author": "用户上传",
                "platform": "ASR", "url": url, "duration": duration}
        from subtitle_extractor import to_markdown
        md = to_markdown(items, meta)
        return ok({"ok": True, "platform": "asr", "items": items, "raw_srt": raw_srt,
                   "markdown": md, "meta": meta, "cost_sec": r.get("cost_sec", 0)})
    except Exception as e:
        log.error(f"ASR 失败: {e}")
        return ok({"ok": False, "error": str(e)})

@app.post("/api/v1/subtitle/summarize")
def subtitle_summarize(url: str = "", srt: str = "", title: str = ""):
    """对已提取的字幕生成 AI 摘要 (Claude Haiku)"""
    from video_summarizer import summarize_srt
    try:
        target_srt = srt
        meta_title = title
        if not target_srt and url:
            with session_scope() as conn:
                row = conn.execute("SELECT raw_srt, title FROM subtitles WHERE url=?", (url,)).fetchone()
            if not row:
                return ok({"ok": False, "error": f"未找到字幕: {url}"})
            target_srt = row["raw_srt"]
            meta_title = meta_title or (row["title"] or "未知")
        if not target_srt:
            return ok({"ok": False, "error": "需要 url 或 srt 参数"})
        r = summarize_srt(target_srt, title=meta_title or "未知")
        return ok({"ok": True, **r})
    except Exception as e:
        return ok({"ok": False, "error": str(e)})

@app.get("/api/v1/subtitle/search")
def subtitle_search(q: str = "", limit: int = 20):
    """全文搜索字幕库 (title / content)"""
    import json as _json
    q = (q or "").strip()
    if not q:
        return ok([])
    limit = min(limit, 50)
    with session_scope() as conn:
        # 简易 LIKE 搜索 (后期可换 FTS5)
        like = f"%{q}%"
        rows = conn.execute("""
            SELECT id, url, platform, title, author, duration, markdown, fetched_at
            FROM subtitles
            WHERE title LIKE ? OR markdown LIKE ?
            ORDER BY fetched_at DESC LIMIT ?
        """, (like, like, limit)).fetchall()
        # 提取含 q 的上下文片段 (高亮)
        results = []
        for r in rows:
            md = r["markdown"] or ""
            # 找高亮片段
            snippet = ""
            for line in md.split("\n"):
                if q in line:
                    idx = line.find(q)
                    s = max(0, idx - 30)
                    e = min(len(line), idx + len(q) + 50)
                    snippet = ("…" if s > 0 else "") + line[s:e] + ("…" if e < len(line) else "")
                    break
            results.append({
                "id": r["id"], "url": r["url"], "platform": r["platform"],
                "title": r["title"], "author": r["author"], "duration": r["duration"],
                "fetched_at": r["fetched_at"],
                "snippet": snippet,
            })
        # 累加 hit_count
        if results:
            ids = tuple(r["id"] for r in results)
            conn.execute(f"UPDATE subtitles SET hit_count=hit_count+1 WHERE id IN ({','.join('?'*len(ids))})", ids)
            conn.commit()
    return ok(results)

@app.get("/api/v1/subtitle/download")
def subtitle_download(url: str, lang: str = "zh-CN", format: str = "md"):
    """下载字幕文件 (.md / .srt / .txt)
    返回带 Content-Disposition 的文件流
    """
    from subtitle_extractor import extract
    from fastapi.responses import Response
    try:
        r = extract(url, lang=lang)
        if not r.get("ok"):
            return ok(r)
        # 文件名: 视频标题 (清洗) + 时间戳
        title = r.get("meta", {}).get("title", "subtitle")
        safe_title = re.sub(r'[\\/*?:"<>|]', '_', title)[:50]
        ts = datetime.now().strftime("%Y%m%d")
        ext_map = {"md": "md", "srt": "srt", "txt": "txt"}
        text_map = {"md": r["markdown"], "srt": r["raw_srt"], "txt": "\n".join(
            it.get("content", "") for it in r["items"]
        )}
        ext = ext_map.get(format, "md")
        body = text_map.get(format, r["markdown"])
        fname = f"{safe_title}_{ts}.{ext}"
        return Response(
            content=body.encode("utf-8"),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    except Exception as e:
        return ok({"ok": False, "url": url, "error": str(e)})

@app.post("/api/v1/video/{bvid}/download")
def video_download(bvid: str, quality: str = "720p"):
    """下载 B 站视频(后台任务,需 yt-dlp)"""
    import os
    out_dir = os.getenv("TR_VIDEO_DIR", "/mnt/e/claude code/信息雷达网站/data/videos")
    os.makedirs(out_dir, exist_ok=True)
    try:
        cp = _sp.run(
            ["opencli", "bilibili", "download", bvid, "--output", out_dir, "--quality", quality],
            capture_output=True, text=True, timeout=600,
        )
        if cp.returncode == 0:
            # 找最新生成的 mp4
            files = sorted(
                [f for f in os.listdir(out_dir) if f.endswith(".mp4")],
                key=lambda f: os.path.getmtime(os.path.join(out_dir, f)),
                reverse=True,
            )[:3]
            return ok({"bvid": bvid, "ok": True, "files": files, "dir": out_dir})
        return ok({"bvid": bvid, "ok": False, "error": cp.stderr[:300]})
    except Exception as e:
        return ok({"bvid": bvid, "ok": False, "error": str(e)})

# ========== 调度器 ==========
@app.get("/admin/scheduler/status")
def admin_sched_status():
    from scheduler import status
    return ok(status())

@app.post("/admin/scheduler/start")
def admin_sched_start():
    from scheduler import start
    r = start()
    return ok(r)

@app.post("/admin/scheduler/stop")
def admin_sched_stop():
    from scheduler import stop
    r = stop()
    return ok(r)

@app.post("/admin/scheduler/trigger")
def admin_sched_trigger():
    from scheduler import trigger_now
    r = trigger_now()
    return ok(r)

@app.get("/admin/opencli/doctor")
def admin_opencli_doctor():
    """调 opencli doctor 并解析"""
    try:
        cp = _sp.run(["opencli", "doctor"], capture_output=True, text=True, timeout=30)
        out = cp.stdout
        return ok({
            "daemon": "[OK] Daemon:" in out,
            "extension": "[OK] Extension:" in out,
            "profiles": out.count("connected v"),
            "raw": out,
            "ok": cp.returncode == 0,
        })
    except Exception as e:
        return ok({"daemon": False, "extension": False, "error": str(e), "ok": False})

def deep_health_local():
    from health import deep_health
    return deep_health()

@app.on_event("startup")
def startup():
    _db.init_db()
    # 启动调度器
    try:
        from scheduler import start as _sched_start
        _sched_start()
    except Exception as e:
        print(f"[startup] scheduler 启动失败: {e}")
    with session_scope() as conn:
        n = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        if n == 0:
            print("[startup] DB empty, run seed.py")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
