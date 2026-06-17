"""LLM 批处理"""
from __future__ import annotations
import os, json, time, sqlite3, logging
from .summarizer import get_summarizer
log = logging.getLogger("llm.batch")
DEFAULT_DB = os.getenv("TR_DB_PATH", "/tmp/trend-radar-real/trendradar.db")

def enrich_posts(db_path=None, limit=50, force=False):
    db_path = db_path or DEFAULT_DB
    s = get_summarizer()
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(posts)").fetchall()}
        for c in ("raw_summary", "llm_tags", "llm_category", "llm_provider", "llm_at"):
            if c not in cols:
                conn.execute(f"ALTER TABLE posts ADD COLUMN {c} TEXT")
        conn.commit()
        if force:
            sql = "SELECT * FROM posts WHERE is_hidden=0 ORDER BY id DESC LIMIT ?"
        else:
            sql = """SELECT * FROM posts WHERE is_hidden=0
                     AND (raw_summary IS NULL OR raw_summary='')
                     ORDER BY id DESC LIMIT ?"""
        rows = conn.execute(sql, (limit,)).fetchall()
        log.info(f"待处理 {len(rows)} 条, provider={s.name}")
        ok, hit, fail = 0, 0, 0
        for r in rows:
            retried = 0
            while retried < 3:
                try:
                    res = s.summarize(url=r["url"] or "", title=r["title"] or "",
                                       content_preview=r["content_preview"] or "",
                                       platform=str(r["platform_id"]))
                    if res.cached: hit += 1
                    else: ok += 1
                    conn.execute("""UPDATE posts SET raw_summary=?, llm_tags=?,
                        llm_category=?, llm_provider=?, llm_at=datetime('now') WHERE id=?""",
                        (res.summary, json.dumps(res.tags, ensure_ascii=False),
                         res.category, res.provider, r["id"]))
                    conn.commit()
                    break
                except sqlite3.OperationalError as e:
                    if "locked" in str(e).lower() and retried < 2:
                        retried += 1; time.sleep(0.3); continue
                    log.warning(f"post {r['id']} 失败: {e}"); fail += 1; break
                except Exception as e:
                    log.warning(f"post {r['id']} 失败: {e}"); fail += 1; break
        return {"processed": len(rows), "ok": ok, "cached": hit, "fail": fail,
                "provider": s.name, "stats": s.cache.stats()}
    finally:
        conn.close()
