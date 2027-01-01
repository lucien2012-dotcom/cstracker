"""Base SQLite : réglages, parties et compteurs par côté."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,              -- 'steam' ou 'upload'
    share_code TEXT UNIQUE,
    file_name TEXT,                    -- fichier en attente (upload)
    demo_sha256 TEXT UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending, done, error, expired
    attempts INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    map TEXT,
    played_at TEXT,
    rounds_won INTEGER,
    rounds_lost INTEGER,
    result TEXT,                       -- win, loss, draw
    detail TEXT,                       -- JSON : tableau des scores et manches
    added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS side_stats (
    match_id INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    side TEXT NOT NULL CHECK (side IN ('CT', 'T')),
    counters TEXT NOT NULL,            -- JSON de compteurs additionnables
    PRIMARY KEY (match_id, side)
);
"""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect(path):
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init(path):
    with connect(path) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)


def get_setting(conn, key, default=""):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn, key, value):
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )


def add_share_code(conn, code):
    """Met un code en attente. Renvoie False s'il est déjà connu."""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO matches (source, share_code, added_at) VALUES ('steam', ?, ?)",
        (code, now_iso()),
    )
    return cursor.rowcount > 0


def add_upload(conn, file_name, played_at=None):
    conn.execute(
        "INSERT INTO matches (source, file_name, played_at, added_at) VALUES ('upload', ?, ?, ?)",
        (file_name, played_at, now_iso()),
    )


def save_analysis(conn, match_id, analysis, sha256, played_at):
    conn.execute(
        "UPDATE matches SET status = 'done', error = NULL, file_name = NULL, demo_sha256 = ?, "
        "map = ?, played_at = ?, rounds_won = ?, rounds_lost = ?, result = ?, detail = ? "
        "WHERE id = ?",
        (
            sha256,
            analysis["map"],
            played_at,
            analysis["rounds_won"],
            analysis["rounds_lost"],
            analysis["result"],
            json.dumps({"scoreboard": analysis["scoreboard"], "rounds": analysis["rounds"]}),
            match_id,
        ),
    )
    conn.execute("DELETE FROM side_stats WHERE match_id = ?", (match_id,))
    for side, counters in analysis["sides"].items():
        conn.execute(
            "INSERT INTO side_stats (match_id, side, counters) VALUES (?, ?, ?)",
            (match_id, side, json.dumps(counters)),
        )
