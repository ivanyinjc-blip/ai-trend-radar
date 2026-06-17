"""LLM 摘要缓存"""
from __future__ import annotations
import hashlib, json, sqlite3, time
from typing import Optional
import os as _os
DEFAULT_DB = _os.getenv("TR_DB_PATH", "/tmp/trend-radar-real/trendradar.db")

class LLMCache:
    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_DB
        self._init_table()
    def _conn(self):
        c = sqlite3.connect(self.db_path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        return c
    def _init_table(self):
        c = self._conn()
        c.execute("""CREATE TABLE IF NOT EXISTS llm_cache (
            key TEXT PRIMARY KEY, summary TEXT, tags TEXT, category TEXT,
            note_type TEXT, created_at REAL, hit_count INTEGER DEFAULT 0)""")
        c.commit(); c.close()
    @staticmethod
    def make_key(url, title):
        return hashlib.sha256(f"{url}::{title}".encode()).hexdigest()[:32]
    def get(self, url, title):
        k = self.make_key(url, title)
        c = self._conn()
        r = c.execute("SELECT * FROM llm_cache WHERE key=?", (k,)).fetchone()
        if r:
            c.execute("UPDATE llm_cache SET hit_count=hit_count+1 WHERE key=?", (k,))
            c.commit(); c.close()
            return {"summary": r["summary"], "tags": json.loads(r["tags"]) if r["tags"] else [],
                    "category": r["category"], "note_type": r["note_type"]}
        c.close(); return None
    def put(self, url, title, summary, tags, category, note_type):
        k = self.make_key(url, title)
        c = self._conn()
        c.execute("""INSERT OR REPLACE INTO llm_cache
            (key, summary, tags, category, note_type, created_at) VALUES (?,?,?,?,?,?)""",
            (k, summary, json.dumps(tags, ensure_ascii=False), category, note_type, time.time()))
        c.commit(); c.close()
    def stats(self):
        c = self._conn()
        n = c.execute("SELECT COUNT(*) FROM llm_cache").fetchone()[0]
        h = c.execute("SELECT COALESCE(SUM(hit_count),0) FROM llm_cache").fetchone()[0]
        c.close()
        return {"entries": n, "total_hits": int(h)}
