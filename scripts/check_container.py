"""Offline Docker smoke: disposable SQLite, migration and headless chart; no .env."""

import asyncio
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from kur_bot.database import Database
from kur_bot.history import DailyClose, History, chart_png
from kur_bot.migrations import ALERT_SCHEMA


async def main() -> None:
    assert not Path("/app/.env").exists()
    assert os.getuid() == 10001
    with TemporaryDirectory(prefix="kur-container-") as directory:
        path = Path(directory) / "test.db"
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("CREATE TABLE alerts " + ALERT_SCHEMA.replace(",'cancelled'", ""))
            conn.execute("INSERT INTO alerts VALUES(1,1,1,'USD','above','40','active','old',NULL)")
            conn.execute("PRAGMA user_version=1")
        db = Database(path)
        await db.initialize()
        assert (await db.active())[0].id == 1
        assert await db.delete(1, 1)
        assert len(await db.list_user(1, "cancelled")) == 1
        await db.subscribe(1, 1, "09:00")
        assert (await db.subscription(1))["enabled"]
        assert list(path.parent.glob("*.bak"))
        now = datetime.now(UTC)
        history = History(
            "USD",
            tuple(
                DailyClose(now.date() - timedelta(days=n), Decimal(40)) for n in range(30, 0, -1)
            ),
            now,
        )
        for days in (7, 30):
            assert chart_png(history, days).startswith(b"\x89PNG")
    print(
        "Docker offline smoke OK: UID 10001, v1 migration, preserved alarm, subscription, Agg PNG."
    )


if __name__ == "__main__":
    asyncio.run(main())
