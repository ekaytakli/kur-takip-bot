"""Opt-in local daily summaries with durable claims and conservative delivery semantics."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from telegram.error import Forbidden, NetworkError, RetryAfter, TelegramError

from kur_bot.database import Database
from kur_bot.history import HistoryUnavailable, change_text
from kur_bot.presentation import ISTANBUL, rate_text
from kur_bot.rates import RatesUnavailable

LOGGER = logging.getLogger(__name__)


class SummaryService:
    def __init__(self, db: Database, rates, history=None):
        self.db, self.rates, self.history = db, rates, history
        self.lock = asyncio.Lock()
        self.pause_until = datetime.min.replace(tzinfo=UTC)

    async def check(self, bot, now: datetime | None = None) -> None:
        async with self.lock:
            now = now or datetime.now(UTC)
            if now < self.pause_until:
                return
            local = now.astimezone(ISTANBUL)
            day = local.date().isoformat()
            for sub in await self.db.enabled_subscriptions():
                hour, minute = map(int, sub["local_time"].split(":"))
                due = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
                # Never send days of old digests after an extended outage.
                if not timedelta(0) <= local - due < timedelta(minutes=15):
                    continue
                if not await self.db.claim_summary(sub["user_id"], day, sub["local_time"], now):
                    continue
                try:
                    snapshot = await self.rates.get()
                    text = rate_text(snapshot, self.rates.stale(snapshot), self.rates.degraded)
                except RatesUnavailable:
                    text = "Güncel kur verisine ulaşılamadı. Daha sonra /kur ile tekrar deneyin."
                if self.history:
                    for currency in ("USD", "EUR"):
                        try:
                            text += "\n\n" + change_text(await self.history.get(currency))
                            if currency in self.history.degraded:
                                text += "\nGeçmiş veri yenilenemedi; önbellek kullanılıyor."
                        except HistoryUnavailable:
                            text += f"\n\n{currency}/TRY: Geçmiş değişim verisi kullanılamıyor."
                    text += "\nDeğişimler: biquote tamamlanmış günlük kapanışları (UTC)."
                # An opt-out or time change while fetching data must stop the pending send.
                current = await self.db.subscription(sub["user_id"])
                if (
                    not current
                    or not current["enabled"]
                    or current["local_time"] != sub["local_time"]
                ):
                    await self.db.finish_summary(sub["user_id"], day, "failed")
                    continue
                try:
                    await bot.send_message(
                        chat_id=sub["chat_id"],
                        text=f"Günlük Döviz Özeti • {local:%d.%m.%Y}\n\n{text}\n\n"
                        "Saat ve abonelik ayarları: /ozet",
                        disable_web_page_preview=True,
                    )
                except RetryAfter as exc:
                    delay = exc.retry_after
                    if not isinstance(delay, timedelta):
                        delay = timedelta(seconds=delay)
                    self.pause_until = now + delay + timedelta(seconds=1)
                    await self.db.finish_summary(sub["user_id"], day, "retry", self.pause_until)
                    break
                except Forbidden:
                    await self.db.finish_summary(sub["user_id"], day, "failed")
                    await self.db.disable_subscription(sub["user_id"])
                except NetworkError:
                    await self.db.finish_summary(sub["user_id"], day, "uncertain")
                except TelegramError:
                    await self.db.finish_summary(sub["user_id"], day, "failed")
                else:
                    await self.db.finish_summary(sub["user_id"], day, "sent")
                    LOGGER.info("daily_summary_sent")
