"""采集调度入口 — 写入 E 盘 DB"""
from __future__ import annotations
import os, sys, time, json, sqlite3, logging
from datetime import datetime
from .base import RawPost
from .registry import get, all_collectors, load_enabled_from_env
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
log = logging.getLogger("runner")

import os as _os
DEFAULT_DB = _os.getenv("TR_DB_PATH", "/tmp/trend-radar-real/trendradar.db")

def heat_score(p: RawPost) -> float:
    return (p.like_count * 1.0
            + (p.raw_metadata.get("favorites") or 0) * 1.5
            + p.comment_count * 2.5
            + p.share_count * 2.0
            + (p.view_count or 0) * 0.05)

def upsert_post(conn, p):
    pid = conn.execute("SELECT id FROM platforms WHERE slug=?", (p.platform_slug,)).fetchone()
    if not pid: return False, 0
    pid = pid[0]
    now_iso = datetime.utcnow().isoformat()
    heat = heat_score(p)
    is_new_post = 1
    is_new_product = 1 if p.note_type == "product" else 0
    filtered = getattr(p, "_filtered", False)
    conn.execute("""
        INSERT INTO posts (platform_id, external_id, title, url, author_name, author_url,
            cover_url, content_preview, like_count, comment_count, share_count,
            view_count, heat_score, published_at, is_new, is_new_product,
            category, note_type, raw_summary, is_filtered, crawled_at, updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(platform_id, external_id) DO UPDATE SET
          title=excluded.title, url=excluded.url, author_name=excluded.author_name,
          cover_url=excluded.cover_url, content_preview=excluded.content_preview,
          like_count=excluded.like_count, comment_count=excluded.comment_count,
          share_count=excluded.share_count, view_count=excluded.view_count,
          heat_score=excluded.heat_score, is_new=excluded.is_new,
          is_new_product=excluded.is_new_product, category=excluded.category,
          note_type=excluded.note_type, updated_at=excluded.updated_at
    """, (pid, p.external_id, p.title, p.url, p.author_name, p.author_url,
          p.cover_url, p.content_preview, p.like_count, p.comment_count,
          p.share_count, p.view_count, heat, p.published_at,
          is_new_post, is_new_product,
          p.category, p.note_type, (p.title or "")[:200], int(filtered),
          now_iso, now_iso))
    post_id = conn.execute(
        "SELECT id FROM posts WHERE platform_id=? AND external_id=?",
        (pid, p.external_id)).fetchone()[0]
    conn.execute("""INSERT INTO post_metrics_history
        (post_id, like_count, comment_count, share_count, view_count, heat_score, snapshot_at)
        VALUES (?,?,?,?,?,?,?)""",
        (post_id, p.like_count, p.comment_count, p.share_count, p.view_count, heat, now_iso))
    return True, post_id

def run(slug, db_path=None):
    db_path = db_path or DEFAULT_DB
    c = get(slug)
    if not c: return {"ok": False, "error": f"unknown: {slug}"}
    if not c.enabled: return {"ok": False, "error": f"{slug} disabled"}
    posts = c.collect()
    inserted = 0
    rejected = 0
    if posts:
        from content_filter import is_relevant_batch
        conn = sqlite3.connect(db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            # 批量判断 (一次调 LLM,只问灰色)
            titles = [p.title for p in posts]
            decisions = is_relevant_batch(titles, slug)
            for p, ok_rel in zip(posts, decisions):
                if not ok_rel:
                    rejected += 1
                    continue
                # 标记为已过滤 (后续 trending 直接用 is_filtered=1)
                p._filtered = True
                ok, _ = upsert_post(conn, p)
                if ok: inserted += 1
            conn.commit()
        finally:
            conn.close()
    return {"ok": True, "platform": slug, "fetched": c.last_post_count,
            "upserted": inserted, "rejected": rejected, "error": c.last_error}

def run_all(db_path=None):
    db_path = db_path or DEFAULT_DB
    load_enabled_from_env()
    out = []
    for c in all_collectors():
        r = run(c.slug, db_path=db_path)
        r["health"] = c.health()
        out.append(r)
    return out

if __name__ == "__main__":
    import argparse, json
    p = argparse.ArgumentParser()
    p.add_argument("--platform", "-p", default="all")
    p.add_argument("--db", default=DEFAULT_DB)
    args = p.parse_args()
    out = run_all(args.db) if args.platform == "all" else [run(args.platform, args.db)]
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
