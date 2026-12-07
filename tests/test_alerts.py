import asyncio
from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, Mock

import pytest
from telegram.error import BadRequest, Forbidden, RetryAfter, TimedOut

from kur_bot.alerts import AlertService
from kur_bot.rates import RatesUnavailable


def service(db, snapshot, stale=False):
    rates = Mock()
    rates.get = AsyncMock(return_value=snapshot)
    rates.stale.return_value = stale
    return AlertService(db, rates)


@pytest.mark.parametrize(
    ("condition", "target", "trigger"),
    [
        ("above", "39", True),
        ("above", "40", True),
        ("above", "41", False),
        ("below", "41", True),
        ("below", "40", True),
        ("below", "39", False),
    ],
)
async def test_thresholds_and_duplicate_prevention(db, snapshot, condition, target, trigger):
    await db.create(1, 1, "USD", condition, Decimal(target), 20)
    alerts = service(db, snapshot)
    bot = Mock(send_message=AsyncMock())
    await asyncio.gather(alerts.check(bot), alerts.check(bot))
    await alerts.check(bot)
    assert bot.send_message.await_count == int(trigger)
    assert len(await db.active()) == int(not trigger)
    if trigger:
        assert bot.send_message.await_args.kwargs["disable_web_page_preview"] is True
        assert "SENTETİK" not in bot.send_message.await_args.kwargs["text"]
        await db.initialize()
        await service(db, snapshot).check(bot)
        assert bot.send_message.await_count == 1


async def test_multiple_users_and_currency(db, snapshot):
    await db.create(1, 11, "USD", "above", Decimal("40"), 20)
    await db.create(2, 22, "EUR", "below", Decimal("50"), 20)
    bot = Mock(send_message=AsyncMock())
    await service(db, snapshot).check(bot)
    assert [call.kwargs["chat_id"] for call in bot.send_message.await_args_list] == [11, 22]


async def test_stale_and_unavailable_do_not_trigger(db, snapshot):
    await db.create(1, 1, "USD", "above", Decimal("1"), 20)
    bot = Mock(send_message=AsyncMock())
    alerts = service(db, snapshot, stale=True)
    await alerts.check(bot)
    alerts.rates.get.side_effect = RatesUnavailable()
    await alerts.check(bot)
    bot.send_message.assert_not_awaited()
    assert len(await db.active()) == 1


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (TimedOut(), "uncertain"),
        (Forbidden("blocked"), "failed"),
        (BadRequest("invalid"), "failed"),
    ],
)
async def test_delivery_failures_never_duplicate(db, snapshot, error, status):
    await db.create(1, 1, "USD", "above", Decimal("1"), 20)
    bot = Mock(send_message=AsyncMock(side_effect=error))
    alerts = service(db, snapshot)
    await alerts.check(bot)
    await alerts.check(bot)
    assert bot.send_message.await_count == 1
    assert (await db.list_user(1))[0].status == status


async def test_rate_limit_is_safe_to_retry(db, snapshot, monkeypatch):
    monkeypatch.setenv("PTB_TIMEDELTA", "true")
    await db.create(1, 1, "USD", "above", Decimal("1"), 20)
    bot = Mock(send_message=AsyncMock(side_effect=RetryAfter(60)))
    alerts = service(db, snapshot)
    await alerts.check(bot)
    assert (await db.active())[0].status == "active"
    await alerts.check(bot)
    assert bot.send_message.await_count == 1
    alerts.pause_until -= timedelta(seconds=100)
    bot.send_message.side_effect = None
    await alerts.check(bot)
    assert bot.send_message.await_count == 2
    assert not await db.active()
