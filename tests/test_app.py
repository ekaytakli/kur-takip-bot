from unittest.mock import AsyncMock

from telegram.ext import ExtBot

from kur_bot.app import COMMANDS, build_application
from kur_bot.config import Settings


async def test_application_wiring_and_lifecycle(tmp_path, monkeypatch):
    register = AsyncMock()
    monkeypatch.setattr(ExtBot, "set_my_commands", register)
    # Syntactically valid dummy token; no Telegram HTTP requests are made.
    settings = Settings(token="123456:" + "x" * 30, database_path=tmp_path / "bot.db")
    app = build_application(settings)
    try:
        await app.post_init(app)
        registered = [item.command for item in register.await_args.args[0]]
        assert registered == [name for name, _ in COMMANDS]
        assert len(app.job_queue.get_jobs_by_name("check_rates")) == 1
        assert len(app.job_queue.get_jobs_by_name("daily_summaries")) == 1
        assert len(app.handlers[0]) == 4
        assert settings.database_path.exists()
    finally:
        await app.post_shutdown(app)
