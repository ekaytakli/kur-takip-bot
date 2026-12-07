from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from kur_bot.config import Settings
from kur_bot.handlers import MENU, Handlers
from kur_bot.history import HistoryUnavailable
from kur_bot.models import convert, parse_amount, summary_time


def objects(db, snapshot, user=1):
    message = SimpleNamespace(text="", reply_text=AsyncMock(), reply_photo=AsyncMock())
    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=user),
        effective_chat=SimpleNamespace(id=user, type="private"),
        effective_message=message,
    )
    rates = Mock(get=AsyncMock(return_value=snapshot), degraded=False)
    rates.stale.return_value = False
    return (
        Handlers(db, rates, Settings(token="dummy")),
        update,
        SimpleNamespace(user_data={}, args=[]),
    )


@pytest.mark.parametrize(
    ("source", "target", "expected"),
    [
        ("USD", "TRY", "4000"),
        ("EUR", "TRY", "5000"),
        ("TRY", "USD", "2.5"),
        ("TRY", "EUR", "2"),
        ("USD", "EUR", "80"),
        ("EUR", "USD", "125"),
        ("USD", "USD", "100"),
        ("TRY", "TRY", "100"),
    ],
)
def test_conversion_pairs(snapshot, source, target, expected):
    assert convert(snapshot, Decimal(100), source, target) == Decimal(expected)


@pytest.mark.parametrize(
    "raw", ["0", "-1", "NaN", "1e2", "1.000,50", "1000000000001", "４５", "1.1234567"]
)
def test_invalid_conversion_amount(raw):
    with pytest.raises(ValueError):
        parse_amount(raw)


@pytest.mark.parametrize("raw", ["9:00", "24:00", "23:60", "09.00", "09:00 UTC", "０９:００"])
def test_invalid_summary_time(raw):
    with pytest.raises(ValueError):
        summary_time(raw)


async def test_conversion_safety_and_localized_result(db, snapshot):
    handler, update, _ = objects(db, snapshot)
    await handler.calculate(update, ["100,50", "usd", "eur"])
    assert "100,50 USD ≈ 80,40 EUR" in update.effective_message.reply_text.await_args.args[0]
    handler.rates.stale.return_value = True
    await handler.calculate(update, ["100", "USD", "TRY"])
    assert "Hesaplama yapılmadı" in update.effective_message.reply_text.await_args.args[0]
    await handler.calculate(update, ["100", "GBP", "TRY"])
    assert "Desteklenen" in update.effective_message.reply_text.await_args.args[0]


async def test_subscription_commands_isolated_and_persistent(db, snapshot):
    one, first, context = objects(db, snapshot)
    two, second, ctx = objects(db, snapshot, user=2)
    await one.route("ozet", first, context, ["09:30"])
    await two.route("ozet", second, ctx, ["18:00"])
    await one.route("ozet", first, context, ["kapat"])
    assert not (await db.subscription(1))["enabled"]
    assert (await db.subscription(2))["local_time"] == "18:00"
    await db.initialize()
    await one.route("ozet", first, context, ["ac"])
    assert (await db.subscription(1))["enabled"]
    assert (await db.subscription(1))["local_time"] == "09:30"
    await one.route("ozet", first, context, ["25:00"])
    assert (await db.subscription(1))["local_time"] == "09:30"


async def test_all_alarm_categories_and_cancel_isolation(db, snapshot):
    active = await db.create(1, 1, "USD", "above", Decimal(40), 20)
    sent = await db.create(1, 1, "EUR", "above", Decimal(50), 20)
    await db.claim(sent)
    await db.finish(sent, "sent")
    assert not await db.delete(2, active)
    assert await db.delete(1, active)
    assert not await db.delete(1, sent)
    assert (await db.list_user(1, "cancelled"))[0].id == active
    assert (await db.list_user(1, "completed"))[0].id == sent
    assert not await db.list_user(2, "cancelled")
    assert await db.run(lambda c: c.execute("SELECT count(*) FROM alerts").fetchone()[0]) == 2
    await db.create(1, 1, "USD", "above", Decimal(40), 20)


async def test_alarm_ui_pagination_and_ownership(db, snapshot):
    for n in range(12):
        await db.create(1, 1, "USD", "above", Decimal(n + 1), 20)
    handler, update, _ = objects(db, snapshot)
    await handler.list_alerts(update)
    reply = update.effective_message.reply_text.await_args
    assert "Sonraki" in str(reply.kwargs["reply_markup"])
    assert reply.args[0].count("USD/TRY") == 10
    await handler.list_alerts(update, "active", 10)
    assert update.effective_message.reply_text.await_args.args[0].count("USD/TRY") == 2
    update.effective_user.id = 2
    await handler.list_alerts(update, "active", 0)
    assert "USD/TRY" not in update.effective_message.reply_text.await_args.args[0]


async def test_new_menu_and_interactive_flows(db, snapshot):
    handler, update, context = objects(db, snapshot)
    await handler.route("hesapla", update, context, [])
    update.effective_message.text = "100 USD EUR"
    await handler.text(update, context)
    assert "80,00 EUR" in update.effective_message.reply_text.await_args.args[0]
    update.callback_query = SimpleNamespace(data="summary:time", answer=AsyncMock())
    await handler.callback(update, context)
    update.effective_message.text = "09:00"
    await handler.text(update, context)
    assert "utility" not in context.user_data
    assert (await db.subscription(1))["local_time"] == "09:00"
    context.user_data["draft"] = ("USD", "above", datetime.now().timestamp())
    update.callback_query.data = "alist:active:0"
    await handler.callback(update, context)
    assert "draft" not in context.user_data
    assert {b.callback_data for row in MENU.inline_keyboard for b in row} >= {
        "menu:kur",
        "menu:hesapla",
        "menu:grafik",
        "menu:degisim",
        "menu:ozet",
    }


async def test_history_unavailable_is_not_fabricated(db, snapshot):
    handler, update, _ = objects(db, snapshot)
    handler.history = Mock(get=AsyncMock(side_effect=HistoryUnavailable("Veri yok")))
    await handler.show_chart(update, ["USD", "7"])
    update.effective_message.reply_photo.assert_not_awaited()
    assert "Veri yok" in update.effective_message.reply_text.await_args.args[0]
    await handler.show_changes(update)
    assert "Veri yok" in update.effective_message.reply_text.await_args.args[0]


async def test_private_only_new_commands(db, snapshot):
    handler, update, context = objects(db, snapshot)
    update.effective_chat.type = "group"
    for name in ("ozet", "hesapla", "grafik", "degisim"):
        update.effective_message.text = "/" + name
        context.args = ["09:00"] if name == "ozet" else []
        await handler.command(update, context)
    assert not await db.subscription(1)
    handler.rates.get.assert_not_awaited()
