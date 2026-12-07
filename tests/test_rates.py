import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from kur_bot.rates import RateService, RatesUnavailable, parse_response, retry_seconds


async def test_mocked_integration_and_cache(db, payload):
    requests = []

    def handle(request):
        requests.append(request)
        assert request.url.params["base"] == "EUR"
        assert request.url.params["quotes"] == "USD,TRY"
        assert request.url.params["providers"] == "ecb"
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        rates = RateService(client, db, 3600, 36)
        results = await asyncio.gather(*[rates.get() for _ in range(5)])
        assert results[0].usd == Decimal("40")
        assert results[0].eur == Decimal("50")
        assert len(requests) == 1
        restored = RateService(client, db, 3600, 36)
        await restored.restore()
        assert (await restored.get()).usd == Decimal("40")
        assert len(requests) == 1


@pytest.mark.parametrize(
    "data",
    [None, {}, [], [1, 2], [{"date": "2020-01-01", "base": "TRY", "quote": "USD", "rate": 1}]],
)
def test_invalid_shapes(data):
    with pytest.raises(RatesUnavailable):
        parse_response(data, datetime.now(UTC))


@pytest.mark.parametrize("bad", [0, -1, "NaN", "Infinity", "broken", True])
def test_invalid_rates(payload, bad):
    payload[0]["rate"] = bad
    with pytest.raises(RatesUnavailable):
        parse_response(payload, datetime.now(UTC))


def test_wrong_currency_date_base(payload):
    for field, value in [("quote", "GBP"), ("date", "2999-01-01"), ("base", "USD")]:
        copy = [dict(row) for row in payload]
        copy[0][field] = value
        with pytest.raises(RatesUnavailable):
            parse_response(copy, datetime.now(UTC))


@pytest.mark.parametrize("kind", ["timeout", "500", "429", "json", "bad_shape"])
async def test_failure_without_cache(db, kind):
    def handle(request):
        if kind == "timeout":
            raise httpx.ReadTimeout("test", request=request)
        if kind in {"500", "429"}:
            return httpx.Response(int(kind), headers={"Retry-After": "900"})
        return httpx.Response(200, text="not json" if kind == "json" else "{}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        rates = RateService(client, db, 3600, 36)
        with pytest.raises(RatesUnavailable):
            await rates.get()
        assert rates.degraded
        remaining = (rates.next_attempt - datetime.now(UTC)).total_seconds()
        assert remaining > (890 if kind == "429" else 50)


async def test_failure_serves_cached_data(db, payload):
    calls = 0

    def handle(request):
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=payload) if calls == 1 else httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        rates = RateService(client, db, 3600, 36)
        first = await rates.get()
        rates.next_attempt = datetime.min.replace(tzinfo=UTC)
        assert await rates.get() == first
        assert rates.degraded
        assert await rates.get() == first
        assert calls == 2
        restored = RateService(client, db, 3600, 36)
        await restored.restore()
        assert restored.degraded
        assert not rates.stale(first)
        assert rates.stale(first, datetime.now(UTC) + timedelta(days=3))


def test_retry_after():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    assert retry_seconds("120", now) == 120
    assert retry_seconds("Thu, 01 Jan 2026 00:10:00 GMT", now) == 600
    assert retry_seconds("invalid", now) == 300
    assert retry_seconds("-100", now) == 60
    assert retry_seconds("172800", now) == 172800


async def test_regressing_and_mixed_dates_rejected(db, payload):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload))
    ) as client:
        rates = RateService(client, db, 3600, 36)
        first = await rates.get()
        yesterday = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
        payload[0]["date"] = yesterday
        with pytest.raises(RatesUnavailable):
            parse_response(payload, datetime.now(UTC))
        payload[1]["date"] = yesterday
        rates.next_attempt = datetime.min.replace(tzinfo=UTC)
        assert await rates.get() == first
        assert rates.degraded


async def test_corrupt_cache_recovers(db):
    await db.set_state("rates", "bad json")
    async with httpx.AsyncClient() as client:
        rates = RateService(client, db, 3600, 36)
        await rates.restore()
        assert rates.snapshot is None
