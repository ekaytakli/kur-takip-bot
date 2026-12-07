import asyncio
import logging
import sys

from kur_bot.app import build_application
from kur_bot.config import Settings
from kur_bot.logging_setup import configure_logging


def main() -> int:
    configure_logging("INFO")
    try:
        settings = Settings.load()
    except ValueError as exc:
        print(f"Yapılandırma hatası: {exc}", file=sys.stderr)
        return 2
    configure_logging(settings.log_level)
    # Explicit loop also works with Python versions without implicit loop creation.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        build_application(settings).run_polling(
            allowed_updates=["message", "callback_query"],
            drop_pending_updates=False,
            bootstrap_retries=3,
        )
    except Exception as exc:
        logging.getLogger(__name__).critical("startup_failed:%s", type(exc).__name__)
        print(
            "Bot başlatılamadı. Tokeni, ağı ve aynı tokenle çalışan diğer süreçleri kontrol edin.",
            file=sys.stderr,
        )
        return 1
    finally:
        if not loop.is_closed():
            loop.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
