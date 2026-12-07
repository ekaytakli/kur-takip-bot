"""Opt-in Telegram delivery through the real alert engine, with isolated fixtures."""

import argparse
import asyncio
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from telegram import Bot

from kur_bot.alerts import AlertService
from kur_bot.config import Settings
from kur_bot.database import Database
from kur_bot.logging_setup import configure_logging
from kur_bot.rates import RateService

SCENARIOS = ("above", "below", "not-reached", "stale")


class PreviewBot:
    """Network-free delivery sink; no credentials are loaded."""

    async def send_message(self, *, chat_id, text, **kwargs):
        print(text)


async def run_scenario(bot, chat_id: int, scenario: str) -> str:
    if scenario not in SCENARIOS or chat_id <= 0:
        raise ValueError("Geçersiz test senaryosu veya özel sohbet ID'si.")
    now = datetime.now(UTC)
    observed = now - timedelta(days=30 if scenario == "stale" else 0)
    payload = {
        symbol: {
            "symbol": symbol,
            "bid": price,
            "ask": price,
            "timestamp": observed.isoformat(),
            "source": "SENTETİK TEST",
            "marketState": "open",
            "stale": scenario == "stale",
        }
        for symbol, price in (("USDTRY", 40), ("EURTRY", 50))
    }
    # Path cannot be configured: production DB and cache are never opened.
    with TemporaryDirectory(prefix="kur-bot-notification-") as directory:
        db = Database(Path(directory) / "test.db")
        await db.initialize()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
        ) as client:
            rates = RateService(client, db, 60, 36, provider="biquote")
            condition = "below" if scenario == "below" else "above"
            target = Decimal("41" if scenario in {"below", "not-reached"} else "39")
            await db.create(chat_id, chat_id, "USD", condition, target, 1)
            alerts = AlertService(db, rates, test_mode=True)
            # Recheck exercises duplicate prevention; never runs polling or a scheduler.
            await alerts.check(bot)
            await alerts.check(bot)
        return await db.run(lambda conn: conn.execute("SELECT status FROM alerts").fetchone()[0])


async def execute(args) -> int:
    if not args.send:
        status = await run_scenario(PreviewBot(), 1, args.scenario)
    else:
        # Only this explicit user-run path loads credentials. Never print settings/errors.
        settings = Settings.load()
        async with Bot(settings.token) as bot:
            chat = await bot.get_chat(args.chat_id)
            if chat.type != "private" or chat.id != args.chat_id:
                raise ValueError("Yalnızca belirtilen özel sohbete test gönderilebilir.")
            status = await run_scenario(bot, args.chat_id, args.scenario)
    print(f"Test alarmı durumu: {status}")
    expected = "active" if args.scenario in {"stale", "not-reached"} else "sent"
    return 0 if status == expected else 1


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=SCENARIOS, default="above")
    parser.add_argument("--send", action="store_true", help="Gerçek Telegram mesajını etkinleştir")
    parser.add_argument("--chat-id", type=int, help="Önceden /start göndermiş özel sohbetin ID'si")
    args = parser.parse_args()
    if args.send and (args.chat_id is None or args.chat_id <= 0):
        parser.error("--send için pozitif --chat-id gereklidir.")
    configure_logging("WARNING")
    try:
        return asyncio.run(execute(args))
    except Exception as exc:
        print(f"Test tamamlanamadı ({type(exc).__name__}).")
        print(
            "Teslimat belirsiz olabilir; Telegram sohbetini kontrol etmeden yeniden çalıştırmayın."
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
