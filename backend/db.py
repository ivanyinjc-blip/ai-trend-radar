"""
SQLite 数据库 + 会话管理
DB 路径: $TR_DB_PATH (默认 /tmp/trend-radar-real/trendradar.db)
"""
from __future__ import annotations
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = os.getenv("TR_DB_PATH", "/tmp/trend-radar-real/trendradar.db")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def session_scope():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_conn():
    return _connect()


def init_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.executescript(SCHEMA)
    print(f"[db] init: {DB_PATH}")


SCHEMA = """
CREATE TABLE IF NOT EXISTS platforms (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    slug            TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    icon            TEXT,
    color           TEXT,
    base_url        TEXT,
    is_active       INTEGER DEFAULT 1,
    crawl_interval_min INTEGER DEFAULT 30,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS posts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    platform_id     INTEGER NOT NULL REFERENCES platforms(id),
    external_id     TEXT,
    title           TEXT NOT NULL,
    url             TEXT,
    author_name     TEXT,
    author_url      TEXT,
    cover_url       TEXT,
    content_preview TEXT,
    like_count      INTEGER DEFAULT 0,
    comment_count   INTEGER DEFAULT 0,
    share_count     INTEGER DEFAULT 0,
    view_count      INTEGER DEFAULT 0,
    heat_score      REAL DEFAULT 0,
    heat_rank       INTEGER,
    published_at    TEXT,
    crawled_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now')),
    is_new          INTEGER DEFAULT 0,
    is_hidden       INTEGER DEFAULT 0,
    is_new_product  INTEGER DEFAULT 0,
    category        TEXT,
    note_type       TEXT,
    UNIQUE (platform_id, external_id)
);
CREATE INDEX IF NOT EXISTS idx_posts_heat      ON posts (heat_score DESC);
CREATE INDEX IF NOT EXISTS idx_posts_platform  ON posts (platform_id, heat_score DESC);
CREATE INDEX IF NOT EXISTS idx_posts_published ON posts (published_at DESC);

CREATE TABLE IF NOT EXISTS post_metrics_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id     INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    snapshot_at TEXT NOT NULL DEFAULT (datetime('now')),
    like_count  INTEGER,
    comment_count INTEGER,
    share_count INTEGER,
    view_count  INTEGER,
    heat_score  REAL
);
CREATE INDEX IF NOT EXISTS idx_metrics_post_time ON post_metrics_history (post_id, snapshot_at);

CREATE TABLE IF NOT EXISTS topics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    slug        TEXT NOT NULL UNIQUE,
    category    TEXT,
    heat_score  REAL DEFAULT 0,
    trend       TEXT DEFAULT 'stable',
    post_count  INTEGER DEFAULT 0,
    is_pinned   INTEGER DEFAULT 0,
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_topics_heat ON topics (heat_score DESC);

CREATE TABLE IF NOT EXISTS post_topics (
    post_id     INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    topic_id    INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    relevance   REAL DEFAULT 1.0,
    PRIMARY KEY (post_id, topic_id)
);

CREATE TABLE IF NOT EXISTS releases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    slug        TEXT UNIQUE,
    description TEXT,
    icon        TEXT,
    url         TEXT,
    source      TEXT,
    released_at TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_releases_time ON releases (released_at DESC);

CREATE TABLE IF NOT EXISTS site_stats_hourly (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    hour        TEXT NOT NULL UNIQUE,
    total_posts INTEGER,
    total_topics INTEGER,
    total_releases INTEGER,
    sample_data TEXT
);

CREATE TABLE IF NOT EXISTS llm_cache (
    key         TEXT PRIMARY KEY,
    summary     TEXT,
    tags        TEXT,
    category    TEXT,
    note_type   TEXT,
    created_at  REAL,
    hit_count   INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS scheduler_stats (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              REAL,
    total_posts     INTEGER,
    posts_with_summary INTEGER,
    latest_crawl_ts TEXT
);
"""
