from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from kur_bot.config import Settings
from kur_bot.handlers import Handlers
from kur_bot.models import parse_target, validate_alert


def objects(db, snapshot, user_id=1, chat_type="private"):
    message = SimpleNamespace(text="", reply_text=AsyncMock())
    update = SimpleNamespace(
        effective_message=message,
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(id=user_id, type=chat_type),
    )
    rates = Mock(get=AsyncMock(return_value=snapshot), degraded=False)
    rates.stale.return_value = False
    handlers = Handlers(db, rates, Settings(token="test"))
    context = SimpleNamespace(user_data={}, args=[])
    return handlers, update, context


@pytest.mark.parametrize(
    "raw",
    [
        "0",
        "-1",
        "NaN",
        "inf",
        "1e2",
        "1.2.3",
        "",
        "1000001",
        "0.0000001",
        "1; DROP TABLE alerts",
        "４５",
    ],
)
def test_invalid_targets(raw):
    with pytest.raises(ValueError):
        parse_target(raw)


def test_valid_inputs():
    assert parse_target("45,50") == parse_target("45.50")
    assert validate_alert("usd", "üst", "45")[0:2] == ("USD", "above")
    with pytest.raises(ValueError):
        validate_alert("GBP", "above", "45")
    with pytest.raises(ValueError):
        validate_alert("USD", "invalid", "45")


async def test_command_create_list_delete_and_isolation(db, snapshot):
    handlers, update, ctx = objects(db, snapshot)
    update.effective_message.text = "/alarm USD ust 40"
    ctx.args = ["USD", "ust", "40"]
    await handlers.command(update, ctx)
    aid = (await db.list_user(1))[0].id
    await handlers.list_alerts(update)
    assert "USD/TRY" in update.effective_message.reply_text.await_args.args[0]
    _, other, _ = objects(db, snapshot, user_id=2)
    await handlers.delete(other, str(aid))
    assert len(await db.list_user(1)) == 1
    await handlers.delete(update, str(aid))
    assert not await db.list_user(1)


async def test_interactive_flow_and_bad_input(db, snapshot):
    handlers, update, ctx = objects(db, snapshot)
    update.callback_query = SimpleNamespace(data="cond:EUR:below", answer=AsyncMock())
    await handlers.callback(update, ctx)
    update.effective_message.text = "invalid"
    await handlers.text(update, ctx)
    assert "draft" in ctx.user_data
    assert not await db.active()
    update.effective_message.text = "50,5"
    await handlers.text(update, ctx)
    assert "draft" not in ctx.user_data
    assert (await db.active())[0].currency == "EUR"


async def test_private_only_and_expiry(db, snapshot):
    handlers, update, ctx = objects(db, snapshot, chat_type="group")
    update.effective_message.text = "/alarm USD ust 40"
    ctx.args = ["USD", "ust", "40"]
    await handlers.command(update, ctx)
    assert not await db.active()
    update.effective_chat.type = "private"
    ctx.user_data["draft"] = ("USD", "above", datetime.now().timestamp() - 601)
    update.effective_message.text = "40"
    await handlers.text(update, ctx)
    assert "draft" not in ctx.user_data
    assert not await db.active()


async def test_stale_and_degraded_display(db, snapshot):
    handlers, update, _ = objects(db, snapshot)
    handlers.rates.stale.return_value = True
    handlers.rates.degraded = True
    await handlers.show_rates(update)
    text = update.effective_message.reply_text.await_args.args[0]
    assert "ESKİ VERİ" in text and "önbellek" in text
    assert "Veri tarihi" in text and "Son başarılı sorgu" in text


async def test_invalid_delete_id(db, snapshot):
    handlers, update, _ = objects(db, snapshot)
    await handlers.delete(update, "9" * 100)
    assert "Geçersiz" in update.effective_message.reply_text.await_args.args[0]


@pytest.mark.parametrize("route", ["start", "kur", "yardim", "alarmlar", "kimlik"])
async def test_message_previews_disabled(db, snapshot, route):
    handlers, update, ctx = objects(db, snapshot)
    await handlers.route(route, update, ctx, [])
    call = update.effective_message.reply_text.await_args
    assert call.kwargs["disable_web_page_preview"] is True
    if route == "kur":
        assert "40,0000 TL" in call.args[0]
        assert "50,0000 TL" in call.args[0]
