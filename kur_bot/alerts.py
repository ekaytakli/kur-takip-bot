"""One-shot alert delivery with durable, at-most-once send attempts."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from telegram import Bot
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TelegramError

from kur_bot.database import Database
from kur_bot.presentation import mode_description, quote_details
from kur_bot.rates import RateService, RatesUnavailable

LOGGER = logging.getLogger(__name__)


class AlertService:
    def __init__(self, db: Database, rates: RateService, *, test_mode: bool = False):
        self.db = db
        self.rates = rates
        self.test_mode = test_mode
        self.lock = asyncio.Lock()
        self.pause_until = datetime.min.replace(tzinfo=UTC)

    async def check(self, bot: Bot) -> None:
        async with self.lock:
            if datetime.now(UTC) < self.pause_until:
                return
            try:
                snapshot = await self.rates.get()
            except RatesUnavailable:
                return
            if self.rates.stale(snapshot):
                LOGGER.warning("stale_data_alerts_paused")
                return
            for alert in await self.db.active():
                # A long delivery batch can outlive a quote's freshness window.
                if self.rates.stale(snapshot):
                    return
                if not alert.reached(snapshot) or not await self.db.claim(alert.id):
                    continue
                direction = "ve üzerine" if alert.condition == "above" else "ve altına"
                price_label = (
                    "Gösterge kur (mid)" if snapshot.provider == "biquote" else "Referans kur"
                )
                text = (
                    f"🔔 Kur alarmı #{alert.id}\n"
                    f"{alert.currency}/TRY hedefiniz: "
                    + f"{alert.target:f}".replace(".", ",")
                    + f" TL {direction}\n"
                    f"{price_label}: "
                    + f"{snapshot.rate(alert.currency):.4f}".replace(".", ",")
                    + " TL\n"
                    f"{quote_details(snapshot, alert.currency)}\n"
                    "Bu tek seferlik alarm tamamlandı. Yeni alarm: /alarm\n"
                    f"{mode_description(snapshot.provider)}"
                )
                if self.test_mode:
                    text = (
                        "🧪 TEST BİLDİRİMİ — SENTETİK VERİ\n"
                        "Bu kur ve alarm yalnızca test içindir. Gerçek piyasa verisi değildir.\n\n"
                        + text.replace(
                            quote_details(snapshot, alert.currency),
                            "Kaynak: Kontrollü test senaryosu (gerçek API kullanılmadı)",
                        ).replace(mode_description(snapshot.provider), "Kontrollü bildirim testi.")
                    )
                try:
                    await bot.send_message(
                        chat_id=alert.chat_id, text=text, disable_web_page_preview=True
                    )
                except RetryAfter as exc:
                    # Telegram explicitly rejected this request; it is safe to retry later.
                    retry_after = exc.retry_after
                    seconds = (
                        retry_after.total_seconds()
                        if isinstance(retry_after, timedelta)
                        else retry_after
                    )
                    await self.db.finish(alert.id, "active")
                    self.pause_until = datetime.now(UTC) + timedelta(seconds=seconds + 1)
                    LOGGER.warning("telegram_rate_limited")
                    break
                except (Forbidden, BadRequest):
                    await self.db.finish(alert.id, "failed")
                    LOGGER.warning("notification_rejected")
                except NetworkError:
                    # A timeout may happen AFTER delivery. Never resend an ambiguous attempt.
                    await self.db.finish(alert.id, "uncertain")
                    LOGGER.warning("notification_delivery_uncertain")
                except TelegramError:
                    await self.db.finish(alert.id, "failed")
                    LOGGER.warning("notification_rejected")
                else:
                    await self.db.finish(alert.id, "sent")
                    LOGGER.info("notification_sent")
