import asyncio
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from PIL import Image

from kur_bot.config import Settings
from kur_bot.handlers import Handlers
from kur_bot.history import (
    DailyClose,
    History,
    HistoryService,
    HistoryUnavailable,
    change_text,
    chart_png,
    parse_history,
)


@pytest.fixture
def history_payload():
    today = datetime.now(UTC).date()
    return {
        "symbol": "USDTRY",
        "interval": "1d",
        "bars": [
            {
                "openTime": f"{today - timedelta(days=i)}T00:00:00Z",
                "open": 40,
                "high": 45,
                "low": 39,
                "close": 40 + i / 100,
                "isOpen": i == 0,
            }
            for i in range(40)
        ],
    }


def test_daily_history_open_bar_excluded_sorted(history_payload):
    now = datetime.now(UTC)
    history = parse_history(history_payload, "USD", now)
    assert len(history.closes) == 39
    assert history.closes[-1].day == now.date() - timedelta(days=1)
    assert history.closes[0].day < history.closes[-1].day


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("close", "NaN"),
        ("close", -1),
        ("high", 1),
        ("isOpen", "false"),
        ("openTime", "2999-01-01T00:00:00Z"),
        ("openTime", "2020-01-01T00:00:00"),
    ],
)
def test_bad_history_rejected(history_payload, field, value):
    history_payload["bars"][1][field] = value
    with pytest.raises(HistoryUnavailable):
        parse_history(history_payload, "USD", datetime.now(UTC))


def test_samples_wrong_pair_and_duplicate_days_rejected(history_payload):
    now = datetime.now(UTC)
    for data in (
        dict(history_payload, sample=True),
        dict(history_payload, symbol="EURTRY"),
        dict(history_payload, bars=[history_payload["bars"][1]] * 2),
    ):
        with pytest.raises(HistoryUnavailable):
            parse_history(data, "USD", now)


def test_percent_changes_use_dated_completed_closes():
    now = datetime.now(UTC)
    latest = now.date() - timedelta(days=1)
    history = History(
        "USD",
        (
            DailyClose(latest - timedelta(days=7), Decimal(100)),
            DailyClose(latest - timedelta(days=1), Decimal(105)),
            DailyClose(latest, Decimal(110)),
        ),
        now,
    )
    text = change_text(history)
    assert "+4,76%" in text and "+10,00%" in text
    assert latest.strftime("%d.%m") in text
    insufficient = History("USD", (history.closes[-1],), now)
    assert change_text(insufficient).count("Yeterli veri yok") == 2


@pytest.mark.parametrize("days", [7, 30])
def test_real_png_rendering(history_payload, days):
    history = parse_history(history_payload, "USD", datetime.now(UTC))
    png = chart_png(history, days)
    with Image.open(BytesIO(png)) as im:
        assert im.format == "PNG"
        assert im.size == (1200, 1200)
        assert im.convert("RGB").getpixel((0, 0)) == (11, 20, 38)
        colors = {color for _, color in im.convert("RGB").getcolors(1500000)}
        assert (50, 211, 154) in colors  # KurTakip green must survive PNG rendering.
    with pytest.raises(HistoryUnavailable):
        chart_png(history, 90)


async def test_history_cache_failure_backoff_and_no_fabrication(history_payload):
    calls = []

    def handle(request):
        assert request.url.params["interval"] == "1d"
        calls.append(request)
        return (
            httpx.Response(200, json=history_payload)
            if len(calls) == 1
            else httpx.Response(429, headers={"Retry-After": "900"})
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        service = HistoryService(client)
        results = await asyncio.gather(*(service.get("USD") for _ in range(5)))
        assert len(calls) == 1
        service.next_attempt.clear()
        assert await service.get("USD") == results[0]
        assert "USD" in service.degraded
        assert (service.next_attempt["USD"] - datetime.now(UTC)).total_seconds() > 890
        assert await service.get("USD") == results[0]
        assert len(calls) == 2
        service.cache.clear()
        with pytest.raises(HistoryUnavailable):
            await service.get("USD")


@pytest.mark.parametrize("kind", ["timeout", "500", "partial", "old"])
async def test_unusable_history_never_generates_prices(history_payload, kind):
    data = deepcopy(history_payload)
    if kind == "partial":
        data = {"symbol": "USDTRY"}
    if kind == "old":
        data["bars"] = data["bars"][10:]

    def handle(request):
        if kind == "timeout":
            raise httpx.ReadTimeout("test")
        return httpx.Response(500) if kind == "500" else httpx.Response(200, json=data)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(HistoryUnavailable):
            await HistoryService(client).get("USD")


async def test_telegram_photo_uses_generated_image(db, history_payload):
    history = parse_history(history_payload, "USD", datetime.now(UTC))
    service = Mock(get=AsyncMock(return_value=history), degraded=set())
    handler = Handlers(db, None, Settings(token="dummy"), service)
    message = SimpleNamespace(reply_photo=AsyncMock(), reply_text=AsyncMock())
    await handler.show_chart(SimpleNamespace(effective_message=message), ["USD", "30"])
    photo = message.reply_photo.await_args.kwargs["photo"]
    assert photo.getvalue().startswith(b"\x89PNG")
    assert "biquote" in message.reply_photo.await_args.kwargs["caption"]
