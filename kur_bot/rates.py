"""Timestamped market quotes or explicit ECB reference mode; isolated durable caches."""

import asyncio
import json
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, DecimalException
from email.utils import parsedate_to_datetime

import httpx

from kur_bot.database import Database
from kur_bot.ecb_calendar import next_publication_deadline
from kur_bot.models import QuoteInfo, Snapshot

LOGGER = logging.getLogger(__name__)
API_URL = "https://api.frankfurter.dev/v2/rates"
MARKET_API_URL = "https://biquote.io/api/latest"


class RatesUnavailable(Exception):
    pass


def positive_decimal(value: object) -> Decimal:
    result = Decimal(str(value))
    if not result.is_finite() or result <= 0:
        raise ValueError
    return result


def aware_timestamp(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError
    return result.astimezone(UTC)


def parse_market_response(data: object, now: datetime) -> Snapshot:
    """Validate both independent ticks; never substitute retrieval time for quote time."""
    try:
        if not isinstance(data, dict) or set(data) != {"USDTRY", "EURTRY"}:
            raise ValueError
        prices, info = {}, {}
        for symbol in ("USDTRY", "EURTRY"):
            row = data[symbol]
            if row["symbol"] != symbol:
                raise ValueError
            bid, ask = positive_decimal(row["bid"]), positive_decimal(row["ask"])
            if bid > ask:
                raise ValueError
            stamp = aware_timestamp(row["timestamp"])
            source = row["source"]
            if stamp > now or not isinstance(source, str) or not 1 <= len(source) <= 80:
                raise ValueError
            if not source.isprintable() or row["marketState"] not in {"open", "closed"}:
                raise ValueError
            if type(row["stale"]) is not bool:
                raise ValueError
            prices[symbol] = (bid + ask) / 2
            info[symbol] = QuoteInfo(stamp, source, row["marketState"], row["stale"])
        return Snapshot(
            prices["USDTRY"],
            prices["EURTRY"],
            min(item.observed_at for item in info.values()).date(),
            now,
            "biquote",
            info["USDTRY"],
            info["EURTRY"],
        )
    except (KeyError, TypeError, ValueError, DecimalException, OverflowError, AttributeError):
        raise RatesUnavailable("Piyasa verisi sağlayıcısından geçersiz yanıt alındı.") from None


def parse_response(data: object, now: datetime) -> Snapshot:
    try:
        if not isinstance(data, list) or len(data) != 2:
            raise ValueError
        rows = {row["quote"]: row for row in data}
        if set(rows) != {"USD", "TRY"} or any(r["base"] != "EUR" for r in rows.values()):
            raise ValueError
        dates = {date.fromisoformat(r["date"]) for r in rows.values()}
        if len(dates) != 1 or next(iter(dates)) > now.date():
            raise ValueError
        rates = {key: Decimal(str(row["rate"])) for key, row in rows.items()}
        if any(not r.is_finite() or r <= 0 for r in rates.values()):
            raise ValueError
        # ECB EUR base: TRY per USD = TRY per EUR / USD per EUR.
        return Snapshot(rates["TRY"] / rates["USD"], rates["TRY"], next(iter(dates)), now)
    except (KeyError, TypeError, ValueError, DecimalException, OverflowError):
        raise RatesUnavailable("Kur sağlayıcısından geçersiz yanıt alındı.") from None


def retry_seconds(raw: str | None, now: datetime) -> int:
    try:
        seconds = int(raw) if raw else 300
    except ValueError:
        try:
            seconds = int((parsedate_to_datetime(raw) - now).total_seconds())
        except (ValueError, TypeError, OverflowError):
            seconds = 300
    return max(60, seconds)


class RateService:
    def __init__(
        self,
        client: httpx.AsyncClient,
        db: Database,
        cache_seconds: int,
        stale_hours: int,
        *,
        provider: str = "ecb",
        market_stale_seconds: int = 300,
    ):
        if provider not in {"biquote", "ecb"}:
            raise ValueError("Geçersiz kur sağlayıcısı.")
        self.client = client
        self.db = db
        self.provider = provider
        self.market_stale_seconds = market_stale_seconds
        self.cache_seconds = max(60, cache_seconds)
        self.stale_hours = stale_hours
        self.snapshot: Snapshot | None = None
        self.next_attempt = datetime.min.replace(tzinfo=UTC)
        self.lock = asyncio.Lock()
        self.failures = 0
        self.degraded = False

    def state_key(self, name: str) -> str:
        # Preserve legacy ECB keys. Never restore daily data into market mode.
        return name if self.provider == "ecb" else f"biquote:v1:{name}"

    def serialize(self, snapshot: Snapshot) -> dict:
        data = {
            "usd": str(snapshot.usd),
            "eur": str(snapshot.eur),
            "observed": snapshot.observed.isoformat(),
            "fetched_at": snapshot.fetched_at.isoformat(),
        }
        if self.provider == "biquote":
            data["quotes"] = {}
            for currency in ("USD", "EUR"):
                item = snapshot.info(currency)
                symbol = currency + "TRY"
                data["quotes"][symbol] = {
                    "symbol": symbol,
                    "bid": str(snapshot.rate(currency)),
                    "ask": str(snapshot.rate(currency)),
                    "timestamp": item.observed_at.isoformat(),
                    "source": item.source,
                    "marketState": item.market_state,
                    "stale": item.stale,
                }
        return data

    async def restore(self) -> None:
        raw = await self.db.get_state(self.state_key("rates"))
        try:
            if raw:
                data = json.loads(raw)
                fetched = aware_timestamp(data["fetched_at"])
                if fetched > datetime.now(UTC):
                    raise ValueError
                if self.provider == "biquote":
                    self.snapshot = parse_market_response(data["quotes"], fetched)
                else:
                    observed = date.fromisoformat(data["observed"])
                    if observed > fetched.date():
                        raise ValueError
                    self.snapshot = Snapshot(
                        positive_decimal(data["usd"]),
                        positive_decimal(data["eur"]),
                        observed,
                        fetched,
                    )
            self.degraded = await self.db.get_state(self.state_key("degraded")) == "1"
            raw = await self.db.get_state(self.state_key("next_attempt"))
            if raw:
                self.next_attempt = aware_timestamp(raw)
                # A newly reduced polling interval must not inherit hours of old cache TTL.
                if self.snapshot and not self.degraded:
                    self.next_attempt = min(
                        self.next_attempt,
                        self.snapshot.fetched_at + timedelta(seconds=self.cache_seconds),
                    )
        except (
            ValueError,
            KeyError,
            TypeError,
            DecimalException,
            RatesUnavailable,
            AttributeError,
        ):
            self.snapshot = None
            self.next_attempt = datetime.min.replace(tzinfo=UTC)
            LOGGER.warning("rate_cache_invalid")

    def stale(self, snapshot: Snapshot, now: datetime | None = None) -> bool:
        now = now or datetime.now(UTC)
        if snapshot.provider != self.provider:
            return True
        if self.provider == "biquote":
            return any(
                item is None
                or item.stale
                or item.market_state != "open"
                or not timedelta(0)
                <= now - item.observed_at
                < timedelta(seconds=self.market_stale_seconds)
                for item in (snapshot.usd_info, snapshot.eur_info)
            )
        # Provider gives a DATE, never invent an intraday observation timestamp.
        start = datetime.combine(snapshot.observed, datetime.min.time(), tzinfo=UTC)
        if snapshot.observed > now.date():
            return True
        deadline = max(
            start + timedelta(hours=self.stale_hours),
            next_publication_deadline(snapshot.observed),
        )
        return now >= deadline

    async def get(self) -> Snapshot:
        async with self.lock:
            now = datetime.now(UTC)
            if now >= self.next_attempt:
                delay = None
                try:
                    if self.provider == "biquote":
                        response = await self.client.get(
                            MARKET_API_URL, params=[("symbols", "USDTRY"), ("symbols", "EURTRY")]
                        )
                    else:
                        response = await self.client.get(
                            API_URL, params={"base": "EUR", "quotes": "USD,TRY", "providers": "ecb"}
                        )
                    if response.status_code in {429, 503}:
                        delay = max(
                            self.cache_seconds,
                            retry_seconds(response.headers.get("Retry-After"), now),
                        )
                        raise RatesUnavailable("Kur sağlayıcısı istek sınırına ulaştı.")
                    response.raise_for_status()
                    parser = parse_market_response if self.provider == "biquote" else parse_response
                    fresh = parser(response.json(), datetime.now(UTC))
                    regressed = self.snapshot and (
                        any(
                            fresh.info(c).observed_at < self.snapshot.info(c).observed_at
                            for c in ("USD", "EUR")
                        )
                        if self.provider == "biquote"
                        else fresh.observed < self.snapshot.observed
                    )
                    if regressed:
                        raise RatesUnavailable("Kur sağlayıcısının veri tarihi geriye gitti.")
                    self.snapshot = fresh
                    self.degraded = False
                    self.failures = 0
                    delay = self.cache_seconds
                    await self.db.set_state(
                        self.state_key("rates"),
                        json.dumps(self.serialize(fresh)),
                    )
                except (httpx.HTTPError, RatesUnavailable, ValueError):
                    self.failures += 1
                    self.degraded = True
                    if delay is None:
                        delay = min(60 * 2 ** min(self.failures - 1, 6), 3600)
                    LOGGER.warning("rate_refresh_failed")
                try:
                    self.next_attempt = now + timedelta(seconds=delay)
                except OverflowError:
                    # Even malformed huge Retry-After values must not cause an early retry.
                    self.next_attempt = datetime.max.replace(tzinfo=UTC)
                await self.db.set_state(
                    self.state_key("next_attempt"), self.next_attempt.isoformat()
                )
                await self.db.set_state(self.state_key("degraded"), "1" if self.degraded else "0")
            if self.snapshot is None:
                raise RatesUnavailable(
                    "Kur verisine şu anda ulaşılamıyor. Lütfen daha sonra deneyin."
                )
            return self.snapshot
