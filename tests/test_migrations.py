import sqlite3
from contextlib import closing
from decimal import Decimal

import pytest

from kur_bot.database import Database
from kur_bot.migrations import ALERT_SCHEMA, migrate


def legacy(path):
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE alerts " + ALERT_SCHEMA.replace(",'cancelled'", ""))
        conn.execute("CREATE TABLE state(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        conn.execute("INSERT INTO state VALUES('rates','preserved-cache')")
        for i, status in enumerate(("active", "claimed", "sent", "failed", "uncertain"), 1):
            conn.execute(
                "INSERT INTO alerts VALUES(?,7,7,'USD','above',?,?,'old','old')",
                (i, str(40 + i), status),
            )
        conn.execute("UPDATE sqlite_sequence SET seq=200 WHERE name='alerts'")
        conn.execute("PRAGMA user_version=1")


async def test_v1_migration_backup_ids_cache_and_recovery(tmp_path):
    path = tmp_path / "legacy.db"
    legacy(path)
    db = Database(path)
    await db.initialize()
    assert await db.get_state("rates") == "preserved-cache"
    rows = await db.run(
        lambda c: [tuple(row) for row in c.execute("SELECT * FROM alerts ORDER BY id")]
    )
    assert [r[0] for r in rows] == [1, 2, 3, 4, 5]
    assert [r[6] for r in rows] == ["active", "uncertain", "sent", "failed", "uncertain"]
    assert all(r[7:] == ("old", "old") for r in rows)
    assert await db.create(8, 8, "EUR", "below", Decimal(50), 20) == 201
    assert await db.delete(7, 1)
    assert len(await db.list_user(7, "cancelled")) == 1
    backups = list(tmp_path.glob("*.bak"))
    assert len(backups) == 1
    with closing(sqlite3.connect(backups[0])) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        assert conn.execute("SELECT status FROM alerts WHERE id=2").fetchone()[0] == "claimed"
    await db.initialize()
    assert len(list(tmp_path.glob("*.bak"))) == 1
    assert await db.run(lambda c: c.execute("PRAGMA user_version").fetchone()[0]) == 2


def test_migration_failure_rolls_back_without_record_loss(tmp_path):
    path = tmp_path / "legacy.db"
    legacy(path)
    with closing(sqlite3.connect(path)) as conn:
        conn.set_authorizer(
            lambda action, *args: sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_ALTER_TABLE
            else sqlite3.SQLITE_OK
        )
        with pytest.raises(sqlite3.DatabaseError), conn:
            migrate(conn, path)
        conn.set_authorizer(None)
        assert conn.execute("SELECT count(*) FROM alerts").fetchone()[0] == 5
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1


async def test_future_schema_refused(tmp_path):
    path = tmp_path / "future.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("PRAGMA user_version=99")
    with pytest.raises(ValueError, match="daha yeni"):
        await Database(path).initialize()
