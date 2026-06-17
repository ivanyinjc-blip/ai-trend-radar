"""拉深健康检查"""
from __future__ import annotations
import os, time, sqlite3
from datetime import datetime
import os as _os
DEFAULT_DB = _os.getenv("TR_DB_PATH", "/tmp/trend-radar-real/trendradar.db")

def deep_health(db_path=None):
    db_path = db_path or DEFAULT_DB
    t0 = time.time()
    info = {"checks": {}, "ok": True}
    try:
        conn = sqlite3.connect(db_path, timeout=5)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=3000")
        db_t0 = time.time()
        n_posts = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        db_ms = (time.time() - db_t0) * 1000
        info["checks"]["db"] = {"ok": True, "latency_ms": round(db_ms, 2), "post_count": n_posts}
        conn.close()
    except Exception as e:
        info["checks"]["db"] = {"ok": False, "error": str(e)}; info["ok"] = False
    try:
        conn = sqlite3.connect(db_path, timeout=5)
        conn.row_factory = sqlite3.Row
        latest = conn.execute("SELECT MAX(crawled_at) AS ts, COUNT(DISTINCT platform_id) AS platforms FROM posts").fetchone()
        n_sum = conn.execute("SELECT COUNT(*) FROM posts WHERE raw_summary IS NOT NULL").fetchone()[0]
        chk = {"ok": latest["ts"] is not None, "latest_crawl": latest["ts"],
               "active_platforms": latest["platforms"], "posts_with_summary": n_sum,
               "summary_coverage": round(n_sum / max(n_posts, 1) * 100, 1)}
        if latest["ts"]:
            try:
                ts = datetime.fromisoformat(latest["ts"].replace("Z","").replace(" ","T"))
                age_min = (datetime.utcnow() - ts).total_seconds() / 60
                chk["age_minutes"] = round(age_min, 1); chk["fresh"] = age_min < 60
            except: pass
        info["checks"]["data"] = chk
        conn.close()
    except Exception as e:
        info["checks"]["data"] = {"ok": False, "error": str(e)}; info["ok"] = False
    try:
        import sys
        sys.path.insert(0, os.path.dirname(__file__))
        from collectors.registry import all_collectors
        info["checks"]["collectors"] = [{"slug": c.slug, "name": c.display_name,
            "enabled": c.enabled, "last_run_at": c.last_run_at, "last_post_count": c.last_post_count,
            "last_error": c.last_error} for c in all_collectors()]
    except Exception as e:
        info["checks"]["collectors"] = {"error": str(e)}
    try:
        from opencli.circuit_breaker import all_breakers
        info["checks"]["breakers"] = all_breakers()
    except Exception as e:
        info["checks"]["breakers"] = {"error": str(e)}
    info["elapsed_ms"] = round((time.time() - t0) * 1000, 2)
    info["time"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return info
