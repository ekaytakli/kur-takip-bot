import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, Mock

import pytest
from telegram import Update, User
from telegram.ext import ExtBot

from kur_bot.app import build_application
from kur_bot.commands import CATALOGUE, COMMANDS, HELP
from kur_bot.config import Settings
from kur_bot.handlers import Handlers


@pytest.fixture
async def dispatched_app(tmp_path, monkeypatch, snapshot):
    # Real PTB routing is retained; TLS/socket construction is irrelevant here.
    monkeypatch.setattr(
        "httpx.AsyncClient", lambda *a, **kw: Mock(aclose=AsyncMock(), is_closed=False)
    )

    async def initialize(bot):
        bot._bot_user = User(123, "Test", True, username="KurTakipTestBot")

    monkeypatch.setattr(ExtBot, "initialize", initialize)
    monkeypatch.setattr(ExtBot, "shutdown", AsyncMock())
    monkeypatch.setattr(ExtBot, "set_my_commands", AsyncMock())
    send = AsyncMock()
    monkeypatch.setattr(ExtBot, "send_message", send)
    rates = Mock(get=AsyncMock(return_value=snapshot), restore=AsyncMock(), degraded=False)
    rates.stale.return_value = False
    monkeypatch.setattr("kur_bot.app.RateService", lambda *a, **kw: rates)
    monkeypatch.setattr("kur_bot.app.HistoryService", lambda client: None)
    app = build_application(
        Settings(token="123456:" + "x" * 30, database_path=tmp_path / "dispatch.db")
    )
    await app.initialize()
    await app.post_init(app)
    yield app, send, rates
    await app.post_shutdown(app)
    await app.shutdown()


def message(app, text, *, entities=True):
    data = {
        "message_id": 1,
        "date": int(datetime.now(UTC).timestamp()),
        "chat": {"id": 1, "type": "private"},
        "from": {"id": 1, "is_bot": False, "first_name": "Test"},
        "text": text,
    }
    if entities:
        data["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    return Update.de_json({"update_id": 1, "message": data}, app.bot)


@pytest.mark.parametrize(
    ("text", "entities"),
    [
        ("/hesapla 100 USD TRY", True),
        ("/hesapla@KurTakipTestBot 100 USD TRY", True),
        ("/HESAPLA 100 USD TRY", True),
        ("/hesapla 100 USD TRY", False),
        ("/HESAPLA@kurtakiptestbot 100\tUSD\nTRY", False),
    ],
)
async def test_direct_conversion_through_real_dispatch(dispatched_app, text, entities):
    app, send, _ = dispatched_app
    await app.process_update(message(app, text, entities=entities))
    assert send.await_count == 1
    assert "100 USD ≈ 4000,00 TRY" in send.await_args.kwargs["text"]


@pytest.mark.parametrize("spec", CATALOGUE, ids=lambda spec: spec.name)
@pytest.mark.parametrize("entities", [True, False])
async def test_every_command_routes_once(dispatched_app, monkeypatch, spec, entities):
    app, _, _ = dispatched_app
    visited = []

    async def route(self, name, update, context, args):
        visited.append((name, args))

    monkeypatch.setattr(Handlers, "route", route)
    await app.process_update(message(app, spec.usage, entities=entities))
    assert visited == [(spec.name, spec.usage.split()[1:])]


@pytest.mark.parametrize("entities", [True, False])
async def test_other_bot_command_ignored_without_clearing_draft(dispatched_app, entities):
    app, send, rates = dispatched_app
    app.user_data[1]["draft"] = ("USD", "above", 0)
    await app.process_update(message(app, "/hesapla@AnotherBot 100 USD TRY", entities=entities))
    send.assert_not_awaited()
    rates.get.assert_not_awaited()
    assert "draft" in app.user_data[1]


@pytest.mark.parametrize("entities", [True, False])
async def test_unknown_command_uses_command_fallback(dispatched_app, entities):
    app, send, rates = dispatched_app
    await app.process_update(message(app, "/unknown 100", entities=entities))
    assert "Komut anlaşılamadı" in send.await_args.kwargs["text"]
    rates.get.assert_not_awaited()


async def test_command_interrupts_draft_and_ignores_stale_context_args(dispatched_app):
    app, send, _ = dispatched_app
    app.user_data[1]["draft"] = ("EUR", "below", 0)
    app.user_data[1]["utility"] = ("summary", 0)
    await app.process_update(message(app, "/hesapla 100 USD TRY", entities=False))
    assert "4000,00 TRY" in send.await_args.kwargs["text"]
    assert "draft" not in app.user_data[1] and "utility" not in app.user_data[1]


@pytest.mark.parametrize("failure", [sqlite3.OperationalError, ArithmeticError])
async def test_conversion_failure_does_not_log_sensitive_exception(dispatched_app, caplog, failure):
    app, send, rates = dispatched_app
    secret = "not-for-output-" + "z" * 40
    rates.get.side_effect = failure(secret)
    await app.process_update(message(app, "/hesapla 100 USD TRY"))
    assert send.await_count == 1
    assert secret not in caplog.text
    assert secret not in send.await_args.kwargs["text"]
    if failure is sqlite3.OperationalError:
        assert "Hesaplama yapılmadı" in send.await_args.kwargs["text"]
        assert "calculation_unavailable:OperationalError" in caplog.text
    else:
        # An unexpected programming error remains visible by safe type + project line.
        assert "handler_location:hesapla:" in caplog.text


@pytest.mark.parametrize("rate", [Decimal(0), Decimal("NaN"), Decimal("Infinity")])
async def test_invalid_conversion_rate_is_a_validation_error(dispatched_app, snapshot, rate):
    app, send, rates = dispatched_app
    rates.get.return_value = replace(snapshot, usd=rate)
    await app.process_update(message(app, "/hesapla 100 USD TRY"))
    assert "Kur verisi geçersiz" in send.await_args.kwargs["text"]


def test_help_and_menu_share_unique_catalogue():
    assert len(COMMANDS) == len({spec.name for spec in CATALOGUE}) == 12
    assert all(f"/{name}" in HELP for name, _ in COMMANDS)
