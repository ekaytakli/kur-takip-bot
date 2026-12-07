"""Short SQLite transactions executed outside the asyncio event loop."""

import asyncio
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from kur_bot.migrations import migrate
from kur_bot.models import Alert, summary_time


class Database:
    def __init__(self, path: Path):
        self.path = path

    def _run(self, operation: Callable[[sqlite3.Connection], Any]) -> Any:
        # sqlite3's transaction context commits/rolls back but does not close the handle.
        with closing(sqlite3.connect(self.path, timeout=10)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout=10000")
            return operation(conn)

    async def run(self, operation: Callable[[sqlite3.Connection], Any]) -> Any:
        return await asyncio.to_thread(self._run, operation)

    async def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)

        def setup(conn: sqlite3.Connection) -> None:
            conn.execute("PRAGMA journal_mode=WAL")
            migrate(conn, self.path)
            # An interrupted send might have reached Telegram. Never resend it automatically.
            conn.execute("UPDATE alerts SET status='uncertain' WHERE status='claimed'")
            conn.execute("UPDATE summary_deliveries SET status='uncertain' WHERE status='claimed'")

        await self.run(setup)

    async def create(
        self, user_id: int, chat_id: int, currency: str, condition: str, target: Decimal, limit: int
    ) -> int:
        def insert(conn: sqlite3.Connection) -> int:
            conn.execute("BEGIN IMMEDIATE")
            count = conn.execute(
                "SELECT count(*) FROM alerts WHERE user_id=? AND status IN ('active','claimed')",
                (user_id,),
            ).fetchone()[0]
            if count >= limit:
                raise ValueError(f"En fazla {limit} aktif alarm oluşturabilirsiniz.")
            try:
                cursor = conn.execute(
                    """INSERT INTO alerts(user_id,chat_id,currency,condition,target,created_at)
                       VALUES(?,?,?,?,?,?)""",
                    (
                        user_id,
                        chat_id,
                        currency,
                        condition,
                        str(target.normalize()),
                        datetime.now(UTC).isoformat(),
                    ),
                )
            except sqlite3.IntegrityError:
                raise ValueError("Aynı koşullu aktif alarm zaten var.") from None
            return cursor.lastrowid

        return await self.run(insert)

    @staticmethod
    def _alert(row: sqlite3.Row) -> Alert:
        return Alert(
            row["id"],
            row["user_id"],
            row["chat_id"],
            row["currency"],
            row["condition"],
            Decimal(row["target"]),
            row["status"],
        )

    async def list_user(
        self, user_id: int, category: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[Alert]:
        groups = {
            None: ("active", "claimed", "failed", "uncertain"),
            "active": ("active", "claimed"),
            "completed": ("sent",),
            "cancelled": ("cancelled",),
            "issues": ("failed", "uncertain"),
        }
        if category not in groups or not 1 <= limit <= 50 or not 0 <= offset <= 1000000:
            raise ValueError("Geçersiz alarm kategorisi veya sayfa.")
        statuses = groups[category]
        placeholders = ",".join("?" for _ in statuses)
        return await self.run(
            lambda conn: [
                self._alert(row)
                for row in conn.execute(
                    f"SELECT * FROM alerts WHERE user_id=? AND status IN ({placeholders}) "
                    "ORDER BY id DESC LIMIT ? OFFSET ?",
                    (user_id, *statuses, limit, offset),
                )
            ]
        )

    async def active(self) -> list[Alert]:
        return await self.run(
            lambda conn: [
                self._alert(row)
                for row in conn.execute("SELECT * FROM alerts WHERE status='active' ORDER BY id")
            ]
        )

    async def delete(self, user_id: int, alert_id: int) -> bool:
        return await self.run(
            lambda conn: conn.execute(
                "UPDATE alerts SET status='cancelled',completed_at=? WHERE id=? AND user_id=? "
                "AND status IN ('active','failed','uncertain')",
                (datetime.now(UTC).isoformat(), alert_id, user_id),
            ).rowcount
            == 1
        )

    async def claim(self, alert_id: int) -> bool:
        return await self.run(
            lambda conn: conn.execute(
                "UPDATE alerts SET status='claimed' WHERE id=? AND status='active'", (alert_id,)
            ).rowcount
            == 1
        )

    async def finish(self, alert_id: int, status: str) -> None:
        if status not in {"active", "sent", "uncertain", "failed"}:
            raise ValueError("Geçersiz alarm durumu.")
        await self.run(
            lambda conn: conn.execute(
                "UPDATE alerts SET status=?, completed_at=? WHERE id=? AND status='claimed'",
                (status, datetime.now(UTC).isoformat(), alert_id),
            )
        )

    async def subscription(self, user_id: int) -> dict | None:
        def read(conn):
            row = conn.execute("SELECT * FROM subscriptions WHERE user_id=?", (user_id,)).fetchone()
            if not row:
                return None
            result = dict(row)
            delivery = conn.execute(
                "SELECT local_date,status FROM summary_deliveries WHERE user_id=? "
                "ORDER BY local_date DESC LIMIT 1",
                (user_id,),
            ).fetchone()
            result["last_delivery"] = dict(delivery) if delivery else None
            return result

        return await self.run(read)

    async def subscribe(self, user_id: int, chat_id: int, local_time: str) -> None:
        summary_time(local_time)
        await self.run(
            lambda conn: conn.execute(
                """INSERT INTO subscriptions VALUES(?,?,?,1,?) ON CONFLICT(user_id) DO UPDATE SET
            chat_id=excluded.chat_id,local_time=excluded.local_time,enabled=1,
            updated_at=excluded.updated_at""",
                (user_id, chat_id, local_time, datetime.now(UTC).isoformat()),
            )
        )

    async def disable_subscription(self, user_id: int) -> None:
        await self.run(
            lambda conn: conn.execute(
                "UPDATE subscriptions SET enabled=0,updated_at=? WHERE user_id=?",
                (datetime.now(UTC).isoformat(), user_id),
            )
        )

    async def enabled_subscriptions(self) -> list[dict]:
        return await self.run(
            lambda conn: [
                dict(row)
                for row in conn.execute(
                    "SELECT * FROM subscriptions WHERE enabled=1 ORDER BY user_id"
                )
            ]
        )

    async def claim_summary(self, user_id: int, day: str, local_time: str, now: datetime) -> bool:
        def claim(conn):
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT 1 FROM subscriptions WHERE user_id=? AND enabled=1 AND local_time=?",
                (user_id, local_time),
            ).fetchone()
            if not row:
                return False
            inserted = conn.execute(
                "INSERT OR IGNORE INTO summary_deliveries VALUES(?,?,'claimed',NULL)",
                (user_id, day),
            ).rowcount
            if inserted:
                return True
            return (
                conn.execute(
                    "UPDATE summary_deliveries SET status='claimed' "
                    "WHERE user_id=? AND local_date=? "
                    "AND status='retry' AND retry_at<=?",
                    (user_id, day, now.isoformat()),
                ).rowcount
                == 1
            )

        return await self.run(claim)

    async def finish_summary(
        self, user_id: int, day: str, status: str, retry_at: datetime | None = None
    ) -> None:
        if status not in {"sent", "uncertain", "failed", "retry"}:
            raise ValueError("Geçersiz özet teslim durumu.")
        await self.run(
            lambda conn: conn.execute(
                "UPDATE summary_deliveries SET status=?,retry_at=? WHERE user_id=? "
                "AND local_date=? AND status='claimed'",
                (status, retry_at.isoformat() if retry_at else None, user_id, day),
            )
        )

    async def get_state(self, key: str) -> str | None:
        def read(conn: sqlite3.Connection) -> str | None:
            row = conn.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
            return row[0] if row else None

        return await self.run(read)

    async def set_state(self, key: str, value: str) -> None:
        await self.run(
            lambda conn: conn.execute(
                "INSERT INTO state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=?",
                (key, value, value),
            )
        )
