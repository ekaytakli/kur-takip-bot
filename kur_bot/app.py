"""Application lifecycle and dependency composition."""

import logging

import httpx
from telegram import BotCommand
from telegram.ext import (
    AIORateLimiter,
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from kur_bot.alerts import AlertService
from kur_bot.config import Settings
from kur_bot.database import Database
from kur_bot.handlers import Handlers, on_error
from kur_bot.history import HistoryService
from kur_bot.rates import RateService
from kur_bot.summaries import SummaryService

LOGGER = logging.getLogger(__name__)
COMMANDS = [
    ("start", "Hoş geldiniz ve ana menü"),
    ("kur", "Döviz kurları ve veri zamanı"),
    ("alarm", "Yeni kur alarmı"),
    ("alarmlar", "Alarmlarınızı listeleyin"),
    ("sil", "Alarmı iptal edin"),
    ("hesapla", "USD, EUR ve TRY arasında hesaplama"),
    ("degisim", "Günlük ve haftalık kapanış değişimleri"),
    ("grafik", "Son 7 ve 30 günlük grafikler"),
    ("ozet", "Günlük özet saati ve abonelik"),
    ("yardim", "Kullanım kılavuzu"),
    ("iptal", "Alarm oluşturmayı iptal edin"),
    ("kimlik", "Bildirim testi için özel sohbet ID'niz"),
]


def build_application(settings: Settings) -> Application:
    db = Database(settings.database_path)
    client = httpx.AsyncClient(
        timeout=settings.http_timeout, headers={"User-Agent": "KurTakipAsistani/1.0"}
    )
    rates = RateService(
        client,
        db,
        settings.effective_cache_seconds,
        settings.stale_hours,
        provider=settings.rate_provider,
        market_stale_seconds=settings.market_stale_seconds,
    )
    alerts = AlertService(db, rates)
    history = HistoryService(client) if settings.rate_provider == "biquote" else None
    summaries = SummaryService(db, rates, history)
    handlers = Handlers(db, rates, settings, history)

    async def check(context):
        await alerts.check(context.bot)

    async def daily(context):
        await summaries.check(context.bot)

    async def startup(app: Application) -> None:
        await db.initialize()
        await rates.restore()
        await app.bot.set_my_commands([BotCommand(*cmd) for cmd in COMMANDS])
        app.job_queue.run_repeating(
            check,
            interval=settings.effective_check_interval,
            first=1,
            name="check_rates",
            job_kwargs={"max_instances": 1},
        )
        app.job_queue.run_repeating(
            daily,
            interval=30,
            first=5,
            name="daily_summaries",
            job_kwargs={"max_instances": 1},
        )
        LOGGER.info("application_started")

    async def shutdown(app: Application) -> None:
        await client.aclose()
        LOGGER.info("application_stopped")

    app = (
        Application.builder()
        .token(settings.token)
        .concurrent_updates(False)
        .rate_limiter(AIORateLimiter(max_retries=0))
        .post_init(startup)
        .post_shutdown(shutdown)
        .build()
    )
    app.add_handler(CommandHandler([name for name, _ in COMMANDS], handlers.command))
    app.add_handler(CallbackQueryHandler(handlers.callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.text))
    app.add_handler(MessageHandler(filters.COMMAND, handlers.command))
    app.add_error_handler(on_error)
    return app
