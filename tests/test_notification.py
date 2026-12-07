from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from telegram.error import TimedOut

from scripts.test_notification import execute, run_scenario


@pytest.mark.parametrize(
    ("scenario", "status", "count"),
    [
        ("above", "sent", 1),
        ("below", "sent", 1),
        ("not-reached", "active", 0),
        ("stale", "active", 0),
    ],
)
async def test_isolated_engine(scenario, status, count, monkeypatch, tmp_path):
    unused_db = tmp_path / "must-not-open-production.db"
    unused_db.write_bytes(b"production sentinel")
    monkeypatch.setenv("DATABASE_PATH", str(unused_db))
    bot = Mock(send_message=AsyncMock())
    assert await run_scenario(bot, 123, scenario) == status
    assert bot.send_message.await_count == count
    assert unused_db.read_bytes() == b"production sentinel"
    if count:
        sent = bot.send_message.await_args.kwargs
        assert sent["chat_id"] == 123
        assert sent["disable_web_page_preview"] is True
        assert "TEST BİLDİRİMİ — SENTETİK VERİ" in sent["text"]
        assert "https://frankfurter.dev" not in sent["text"]
        assert "https://biquote.io" not in sent["text"]


async def test_uncertain_delivery_not_retried():
    bot = Mock(send_message=AsyncMock(side_effect=TimedOut()))
    assert await run_scenario(bot, 123, "above") == "uncertain"
    bot.send_message.assert_awaited_once()


async def test_preview_never_loads_settings(monkeypatch, capsys):
    def forbidden():
        raise AssertionError("Credentials must not be loaded")

    monkeypatch.setattr("scripts.test_notification.Settings.load", forbidden)
    assert await execute(SimpleNamespace(send=False, scenario="above")) == 0
    assert "SENTETİK VERİ" in capsys.readouterr().out


async def test_send_rejects_nonprivate_chat(monkeypatch):
    bot = AsyncMock()
    bot.__aenter__.return_value = bot
    bot.get_chat.return_value = SimpleNamespace(type="group", id=123)
    monkeypatch.setattr("scripts.test_notification.Bot", lambda token: bot)
    monkeypatch.setattr(
        "scripts.test_notification.Settings.load", lambda: SimpleNamespace(token="dummy")
    )
    with pytest.raises(ValueError, match="özel sohbet"):
        await execute(SimpleNamespace(send=True, scenario="above", chat_id=123))
    bot.send_message.assert_not_awaited()


async def test_send_uses_selected_private_chat(monkeypatch):
    bot = AsyncMock()
    bot.__aenter__.return_value = bot
    bot.get_chat.return_value = SimpleNamespace(type="private", id=123)
    monkeypatch.setattr("scripts.test_notification.Bot", lambda token: bot)
    monkeypatch.setattr(
        "scripts.test_notification.Settings.load", lambda: SimpleNamespace(token="dummy")
    )
    assert await execute(SimpleNamespace(send=True, scenario="above", chat_id=123)) == 0
    bot.get_chat.assert_awaited_once_with(123)
    bot.send_message.assert_awaited_once()
    assert bot.send_message.await_args.kwargs["chat_id"] == 123
