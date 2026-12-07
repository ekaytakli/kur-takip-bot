from unittest.mock import AsyncMock

from telegram.ext import CallbackQueryHandler, CommandHandler, ExtBot, MessageHandler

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
        assert register.await_count == 4
        assert [call.kwargs["language_code"] for call in register.await_args_list] == [
            None,
            "tr",
            None,
            "tr",
        ]
        assert register.await_args_list[2].kwargs["scope"].type == "all_private_chats"
        assert len(app.job_queue.get_jobs_by_name("check_rates")) == 1
        assert len(app.job_queue.get_jobs_by_name("daily_summaries")) == 1
        assert len(app.handlers[0]) == 4
        known, fallback, callback, text = app.handlers[0]
        assert isinstance(known, CommandHandler)
        assert known.commands == frozenset(name for name, _ in COMMANDS)
        assert isinstance(fallback, MessageHandler) and fallback.callback.__name__ == "command"
        assert isinstance(callback, CallbackQueryHandler)
        assert isinstance(text, MessageHandler) and text.callback.__name__ == "text"
        assert settings.database_path.exists()
    finally:
        await app.post_shutdown(app)
