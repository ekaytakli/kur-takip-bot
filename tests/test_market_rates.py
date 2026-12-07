import asyncio
import json
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from kur_bot.alerts import AlertService
from kur_bot.config import Settings
from kur_bot.handlers import Handlers
from kur_bot.rates import MARKET_API_URL, RateService, RatesUnavailable, parse_market_response


@pytest.fixture
def ticks():
    stamp = (datetime.now(UTC) - timedelta(seconds=2)).isoformat()
    return {
        code: {
            "symbol": code,
            "bid": bid,
            "ask": ask,
            "timestamp": stamp,
            "source": source,
            "marketState": "open",
            "stale": False,
        }
        for code, bid, ask, source in (
            ("USDTRY", "39.9", "40.1", "Broker A"),
            ("EURTRY", "49.8", "50.2", "Broker B"),
        )
    }


def test_mid_and_independent_times_and_sources(ticks):
    ticks["EURTRY"]["timestamp"] = (datetime.now(UTC) - timedelta(seconds=30)).isoformat()
    snapshot = parse_market_response(ticks, datetime.now(UTC))
    assert snapshot.usd == Decimal("40")
    assert snapshot.eur == Decimal("50")
    assert snapshot.usd_info.source == "Broker A"
    assert snapshot.eur_info.source == "Broker B"
    assert snapshot.usd_info.observed_at > snapshot.eur_info.observed_at


@pytest.mark.parametrize("data", [None, [], {}, {"USDTRY": {}}])
def test_missing_pair_rejected(data):
    with pytest.raises(RatesUnavailable):
        parse_market_response(data, datetime.now(UTC))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("bid", 0),
        ("bid", -1),
        ("ask", "NaN"),
        ("bid", "Infinity"),
        ("bid", True),
        ("ask", "broken"),
        ("ask", "1"),
        ("timestamp", "2026-01-01T12:00:00"),
        ("timestamp", "2999-01-01T00:00:00Z"),
        ("timestamp", None),
        ("symbol", "EURUSD"),
        ("source", ""),
        ("source", "Broker\nspoof"),
        ("marketState", "unknown"),
        ("stale", "false"),
    ],
)
def test_malformed_tick_rejected(ticks, field, value):
    ticks["USDTRY"][field] = value
    with pytest.raises(RatesUnavailable):
        parse_market_response(ticks, datetime.now(UTC))


def test_decimal_overflow_rejected(ticks):
    ticks["USDTRY"].update(bid="1e999999999", ask="1e999999999")
    with pytest.raises(RatesUnavailable):
        parse_market_response(ticks, datetime.now(UTC))


def test_market_age_is_quote_time_not_fetch_time(ticks):
    now = datetime.now(UTC)
    ticks["USDTRY"]["timestamp"] = (now - timedelta(minutes=5)).isoformat()
    snapshot = parse_market_response(ticks, now)
    rates = RateService(None, None, 60, 36, provider="biquote")
    assert rates.stale(snapshot, now)
    assert not rates.stale(snapshot, now - timedelta(seconds=1))
    # A successful refetch of the same price must not make it fresh again.
    again = parse_market_response(ticks, now + timedelta(minutes=1))
    assert rates.stale(again, now + timedelta(minutes=1))


@pytest.mark.parametrize(("field", "value"), [("marketState", "closed"), ("stale", True)])
async def test_provider_closed_or_stale_never_triggers(db, ticks, field, value):
    ticks["EURTRY"][field] = value
    await db.create(1, 1, "USD", "above", Decimal("39"), 20)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=ticks))
    ) as client:
        rates = RateService(client, db, 60, 36, provider="biquote")
        bot = Mock(send_message=AsyncMock())
        await AlertService(db, rates).check(bot)
        bot.send_message.assert_not_awaited()
        assert len(await db.active()) == 1


async def test_batched_concurrent_requests_and_durable_cache(db, ticks):
    calls = []

    def handle(request):
        assert str(request.url).startswith(MARKET_API_URL)
        assert request.url.params.get_list("symbols") == ["USDTRY", "EURTRY"]
        calls.append(request)
        return httpx.Response(200, json=ticks)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        rates = RateService(client, db, 60, 36, provider="biquote")
        results = await asyncio.gather(*(rates.get() for _ in range(10)))
        restored = RateService(client, db, 60, 36, provider="biquote")
        await restored.restore()
        assert await restored.get() == results[0]
        assert len(calls) == 1
        assert not await db.get_state("rates")


@pytest.mark.parametrize("kind", ["timeout", "429", "503", "500", "json", "partial", "regress"])
async def test_failure_cache_and_restart_backoff(db, ticks, kind):
    calls = 0

    def handle(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(200, json=ticks)
        if kind == "timeout":
            raise httpx.ReadTimeout("test", request=request)
        if kind.isdigit():
            return httpx.Response(int(kind), headers={"Retry-After": "900"})
        if kind == "json":
            return httpx.Response(200, text="not json")
        payload = deepcopy(ticks)
        if kind == "partial":
            del payload["EURTRY"]
        else:
            payload["EURTRY"]["timestamp"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        rates = RateService(client, db, 60, 36, provider="biquote")
        first = await rates.get()
        rates.next_attempt = datetime.min.replace(tzinfo=UTC)
        assert await rates.get() == first
        assert rates.degraded
        if kind in {"429", "503"}:
            assert (rates.next_attempt - datetime.now(UTC)).total_seconds() > 890
        restored = RateService(client, db, 60, 36, provider="biquote")
        await restored.restore()
        assert await restored.get() == first
        assert restored.degraded
        assert calls == 2
        assert restored.stale(first, first.fetched_at + timedelta(minutes=5))


async def test_provider_switch_never_loads_legacy_ecb_cache(db):
    await db.set_state("rates", '{"usd":"40","eur":"50"}')
    await db.set_state("next_attempt", "2999-01-01T00:00:00+00:00")
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(503))
    ) as client:
        rates = RateService(client, db, 60, 36, provider="biquote")
        await rates.restore()
        assert rates.snapshot is None
        with pytest.raises(RatesUnavailable):
            await rates.get()


async def test_market_alert_contains_actual_quote_metadata(db, ticks):
    await db.create(1, 1, "USD", "above", Decimal("39"), 20)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=ticks))
    ) as client:
        rates = RateService(client, db, 60, 36, provider="biquote")
        bot = Mock(send_message=AsyncMock())
        alerts = AlertService(db, rates)
        await alerts.check(bot)
        await alerts.check(bot)
        bot.send_message.assert_awaited_once()
        text = bot.send_message.await_args.kwargs["text"]
        assert "Gösterge kur (mid)" in text
        assert "biquote / Broker A" in text
        assert "USD/TRY veri zamanı:" in text
        assert "ECB" not in text


async def test_freshness_rechecked_during_delivery_batch(db, ticks):
    snapshot = parse_market_response(ticks, datetime.now(UTC))
    await db.create(1, 1, "USD", "above", Decimal("39"), 20)
    await db.create(2, 2, "USD", "above", Decimal("39"), 20)
    rates = Mock(get=AsyncMock(return_value=snapshot))
    rates.stale.side_effect = [False, False, True]
    bot = Mock(send_message=AsyncMock())
    await AlertService(db, rates).check(bot)
    bot.send_message.assert_awaited_once()
    assert len(await db.active()) == 1


def test_foreign_provider_snapshot_cannot_trigger(ticks):
    snapshot = parse_market_response(ticks, datetime.now(UTC))
    assert RateService(None, None, 60, 36).stale(snapshot)
    assert RateService(None, None, 60, 36, provider="biquote").stale(
        replace(snapshot, provider="ecb")
    )


@pytest.mark.parametrize(("closed", "stale"), [(False, False), (True, False), (False, True)])
async def test_market_screen_labels(db, ticks, closed, stale):
    ticks["EURTRY"]["marketState"] = "closed" if closed else "open"
    ticks["USDTRY"]["stale"] = stale
    snapshot = parse_market_response(ticks, datetime.now(UTC))
    rates = RateService(None, db, 60, 36, provider="biquote")
    rates.get = AsyncMock(return_value=snapshot)
    message = SimpleNamespace(reply_text=AsyncMock())
    await Handlers(db, rates, Settings(token="dummy")).show_rates(
        SimpleNamespace(effective_message=message)
    )
    text = message.reply_text.await_args.args[0]
    assert "USD/TRY veri zamanı:" in text and "EUR/TRY veri zamanı:" in text
    assert "biquote / Broker A" in text and "biquote / Broker B" in text
    assert "Son başarılı sorgu:" in text
    assert "ECB" not in text
    assert ("Piyasa kapalı" in text) == closed
    assert ("ESKİ VERİ" in text) == (stale and not closed)


async def test_corrupt_market_cache_rejected(db, ticks):
    rates = RateService(None, db, 60, 36, provider="biquote")
    snapshot = parse_market_response(ticks, datetime.now(UTC))
    data = rates.serialize(snapshot)
    data["quotes"]["USDTRY"]["timestamp"] = "2026-01-01T00:00:00"
    await db.set_state(rates.state_key("rates"), json.dumps(data))
    await rates.restore()
    assert rates.snapshot is None
