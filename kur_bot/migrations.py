"""Transactional SQLite v1 → v2 upgrade with a consistent pre-upgrade backup."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

ALERT_SCHEMA = """(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL, chat_id INTEGER NOT NULL,
    currency TEXT NOT NULL CHECK(currency IN ('USD','EUR')),
    condition TEXT NOT NULL CHECK(condition IN ('above','below')),
    target TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
      CHECK(status IN ('active','claimed','sent','uncertain','failed','cancelled')),
    created_at TEXT NOT NULL, completed_at TEXT
)"""


def migrate(conn: sqlite3.Connection, path: Path) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > 2:
        raise ValueError("Veritabanı daha yeni bir uygulama sürümü gerektiriyor.")
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alerts'"
    ).fetchone()
    if version < 2 and exists:
        suffix = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        backup = path.with_name(path.name + f".pre-v2-{suffix}.bak")
        with closing(sqlite3.connect(backup)) as target:
            conn.backup(target)
    conn.execute("BEGIN IMMEDIATE")
    if not exists:
        conn.execute("CREATE TABLE alerts " + ALERT_SCHEMA)
    elif version < 2:
        # Preserve IDs, all statuses/timestamps and the AUTOINCREMENT high-water mark.
        sequence = conn.execute("SELECT seq FROM sqlite_sequence WHERE name='alerts'").fetchone()
        conn.execute("CREATE TABLE alerts_v2 " + ALERT_SCHEMA)
        conn.execute("INSERT INTO alerts_v2 SELECT * FROM alerts")
        conn.execute("DROP TABLE alerts")
        conn.execute("ALTER TABLE alerts_v2 RENAME TO alerts")
        if sequence:
            conn.execute(
                "UPDATE sqlite_sequence SET seq=max(seq,?) WHERE name='alerts'", (sequence[0],)
            )
    conn.execute("CREATE INDEX IF NOT EXISTS alerts_user ON alerts(user_id,status)")
    conn.execute("CREATE INDEX IF NOT EXISTS alerts_status ON alerts(status)")
    conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS unique_active_alert
        ON alerts(user_id,currency,condition,target) WHERE status IN ('active','claimed')""")
    conn.execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    conn.execute("""CREATE TABLE IF NOT EXISTS subscriptions (
        user_id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL,
        local_time TEXT NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
        updated_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS summary_deliveries (
        user_id INTEGER NOT NULL, local_date TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('claimed','sent','uncertain','failed','retry')),
        retry_at TEXT, PRIMARY KEY(user_id,local_date))""")
    conn.execute("PRAGMA user_version=2")
