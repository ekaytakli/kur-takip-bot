import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest
from telegram.error import Forbidden, RetryAfter, TimedOut

from kur_bot.rates import RatesUnavailable
from kur_bot.summaries import SummaryService

NOW = datetime(2026, 12, 7, 6, 0, tzinfo=UTC)  # 09:00 Istanbul


def objects(db, snapshot):
    rates = Mock(get=AsyncMock(return_value=snapshot), degraded=False)
    rates.stale.return_value = False
    return SummaryService(db, rates), Mock(send_message=AsyncMock())


async def test_default_off_and_time_window(db, snapshot):
    service, bot = objects(db, snapshot)
    await service.check(bot, NOW)
    service.rates.get.assert_not_awaited()
    await db.subscribe(1, 11, "09:00")
    await service.check(bot, NOW - timedelta(seconds=1))
    await service.check(bot, NOW + timedelta(minutes=15))
    bot.send_message.assert_not_awaited()
    await service.check(bot, NOW + timedelta(minutes=14))
    bot.send_message.assert_awaited_once()
    assert bot.send_message.await_args.kwargs["chat_id"] == 11


async def test_one_summary_per_day_concurrent_instances_restart(db, snapshot):
    await db.subscribe(1, 11, "09:00")
    service, bot = objects(db, snapshot)
    other, _ = objects(db, snapshot)
    await asyncio.gather(service.check(bot, NOW), other.check(bot, NOW))
    bot.send_message.assert_awaited_once()
    await db.initialize()
    await other.check(bot, NOW)
    bot.send_message.assert_awaited_once()
    await other.check(bot, NOW + timedelta(days=1))
    assert bot.send_message.await_count == 2
    assert (await db.subscription(1))["last_delivery"]["status"] == "sent"


async def test_disabled_users_and_separate_chat_ids(db, snapshot):
    for uid in (1, 2, 3):
        await db.subscribe(uid, uid * 10, "09:00")
    await db.disable_subscription(2)
    service, bot = objects(db, snapshot)
    await service.check(bot, NOW)
    assert [c.kwargs["chat_id"] for c in bot.send_message.await_args_list] == [10, 30]
    assert (await db.subscription(2))["last_delivery"] is None


@pytest.mark.parametrize(
    ("error", "status", "enabled"),
    [
        (TimedOut(), "uncertain", True),
        (Forbidden("blocked"), "failed", False),
    ],
)
async def test_delivery_errors_do_not_duplicate(db, snapshot, error, status, enabled):
    await db.subscribe(1, 11, "09:00")
    service, bot = objects(db, snapshot)
    bot.send_message.side_effect = error
    await service.check(bot, NOW)
    await service.check(bot, NOW)
    bot.send_message.assert_awaited_once()
    sub = await db.subscription(1)
    assert sub["last_delivery"]["status"] == status
    assert bool(sub["enabled"]) == enabled


async def test_rate_limit_retry_only_after_deadline(db, snapshot, monkeypatch):
    monkeypatch.setenv("PTB_TIMEDELTA", "true")
    await db.subscribe(1, 11, "09:00")
    service, bot = objects(db, snapshot)
    bot.send_message.side_effect = RetryAfter(60)
    await service.check(bot, NOW)
    await service.check(bot, NOW + timedelta(seconds=30))
    bot.send_message.assert_awaited_once()
    bot.send_message.side_effect = None
    await service.check(bot, NOW + timedelta(seconds=62))
    assert bot.send_message.await_count == 2
    assert (await db.subscription(1))["last_delivery"]["status"] == "sent"


async def test_restart_claimed_is_uncertain(db, snapshot):
    await db.subscribe(1, 11, "09:00")
    assert await db.claim_summary(1, "2026-12-07", "09:00", NOW)
    await db.initialize()
    service, bot = objects(db, snapshot)
    await service.check(bot, NOW)
    bot.send_message.assert_not_awaited()
    assert (await db.subscription(1))["last_delivery"]["status"] == "uncertain"


async def test_unavailable_or_stale_data_is_explicit(db, snapshot):
    await db.subscribe(1, 11, "09:00")
    service, bot = objects(db, snapshot)
    service.rates.get.side_effect = RatesUnavailable()
    await service.check(bot, NOW)
    text = bot.send_message.await_args.kwargs["text"]
    assert "ulaşılamadı" in text
    assert "40.0000" not in text
    service.rates.get.side_effect = None
    service.rates.stale.return_value = True
    await service.check(bot, NOW + timedelta(days=1))
    assert "ESKİ VERİ" in bot.send_message.await_args.kwargs["text"]


async def test_opt_out_while_fetching_stops_send(db, snapshot):
    await db.subscribe(1, 11, "09:00")
    service, bot = objects(db, snapshot)

    async def fetch():
        await db.disable_subscription(1)
        return snapshot

    service.rates.get.side_effect = fetch
    await service.check(bot, NOW)
    bot.send_message.assert_not_awaited()
