"""Free biquote daily history. Never join broker ticks to a different reference series."""

import asyncio
import threading
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, DecimalException
from io import BytesIO

import httpx

from kur_bot.rates import aware_timestamp, positive_decimal, retry_seconds


class HistoryUnavailable(Exception):
    pass


@dataclass(frozen=True)
class DailyClose:
    day: date
    close: Decimal


@dataclass(frozen=True)
class History:
    currency: str
    closes: tuple[DailyClose, ...]
    fetched_at: datetime


def parse_history(data: object, currency: str, now: datetime) -> History:
    try:
        if currency not in {"USD", "EUR"} or not isinstance(data, dict):
            raise ValueError
        if data.get("sample") or data["symbol"] != currency + "TRY" or data["interval"] != "1d":
            raise ValueError
        rows = data["bars"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 1000:
            raise ValueError
        points, seen = [], set()
        for row in rows:
            stamp = aware_timestamp(row["openTime"])
            if stamp > now or stamp.time().isoformat() != "00:00:00" or stamp.date() in seen:
                raise ValueError
            seen.add(stamp.date())
            prices = [positive_decimal(row[key]) for key in ("open", "high", "low", "close")]
            opening, high, low, close = prices
            if not low <= min(opening, close) <= max(opening, close) <= high:
                raise ValueError
            if type(row["isOpen"]) is not bool:
                raise ValueError
            if not row["isOpen"]:
                if stamp + timedelta(days=1) > now:
                    raise ValueError
                points.append(DailyClose(stamp.date(), close))
        if not points:
            raise ValueError
        return History(currency, tuple(sorted(points, key=lambda p: p.day)), now)
    except (KeyError, TypeError, ValueError, AttributeError, DecimalException, OverflowError):
        raise HistoryUnavailable(
            "Geçmiş veri doğrulanamadı; grafik veya değişim üretilmedi."
        ) from None


class HistoryService:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.cache: dict[str, History] = {}
        self.next_attempt: dict[str, datetime] = {}
        self.degraded: set[str] = set()
        self.lock = asyncio.Lock()

    async def get(self, currency: str) -> History:
        if currency not in {"USD", "EUR"}:
            raise HistoryUnavailable("Geçmiş veri yalnızca USD/TRY ve EUR/TRY için sunulur.")
        async with self.lock:
            now = datetime.now(UTC)
            if now >= self.next_attempt.get(currency, datetime.min.replace(tzinfo=UTC)):
                delay = 3600
                try:
                    response = await self.client.get(
                        f"https://biquote.io/api/{currency}TRY/ohlc",
                        params={"interval": "1d", "limit": 60},
                    )
                    if response.status_code in {429, 503}:
                        delay = max(60, retry_seconds(response.headers.get("Retry-After"), now))
                        raise HistoryUnavailable()
                    response.raise_for_status()
                    fresh = parse_history(response.json(), currency, datetime.now(UTC))
                    old = self.cache.get(currency)
                    if old and fresh.closes[-1].day < old.closes[-1].day:
                        raise HistoryUnavailable()
                    self.cache[currency] = fresh
                    self.degraded.discard(currency)
                except (httpx.HTTPError, HistoryUnavailable, ValueError):
                    self.degraded.add(currency)
                    if delay == 3600:
                        delay = 300
                try:
                    self.next_attempt[currency] = now + timedelta(seconds=delay)
                except OverflowError:
                    self.next_attempt[currency] = datetime.max.replace(tzinfo=UTC)
            cached = self.cache.get(currency)
            if not cached or now - cached.fetched_at > timedelta(hours=24):
                raise HistoryUnavailable(
                    "Geçmiş verilere şu anda ulaşılamıyor. Daha sonra deneyin."
                )
            if not 0 <= (now.date() - cached.closes[-1].day).days <= 4:
                raise HistoryUnavailable(
                    "Yakın tarihli geçmiş veri yetersiz; değişim gösterilemiyor."
                )
            return cached


def percent(new: Decimal, old: Decimal) -> str:
    return f"{(new / old - 1) * 100:+.2f}%".replace(".", ",")


def change_text(history: History) -> str:
    points = history.closes
    latest = points[-1]
    daily = "Günlük: Yeterli veri yok."
    weekly = "Haftalık: Yeterli veri yok."
    if len(points) >= 2 and 1 <= (latest.day - points[-2].day).days <= 4:
        baseline = points[-2]
        daily = (
            f"Günlük: {percent(latest.close, baseline.close)} "
            f"({baseline.day:%d.%m} → {latest.day:%d.%m})"
        )
    target = latest.day - timedelta(days=7)
    candidates = [p for p in points if target - timedelta(days=3) <= p.day <= target]
    if candidates:
        baseline = candidates[-1]
        weekly = (
            f"Haftalık: {percent(latest.close, baseline.close)} "
            f"({baseline.day:%d.%m} → {latest.day:%d.%m})"
        )
    return f"{history.currency}/TRY\n{daily}\n{weekly}"


PLOT_LOCK = threading.Lock()


def chart_png(history: History, days: int, today: date | None = None) -> bytes:
    """Render locally with Agg; no remote image service or synthetic price padding."""
    if days not in {7, 30}:
        raise HistoryUnavailable("Grafik aralığı 7 veya 30 gün olmalıdır.")
    today = today or datetime.now(UTC).date()
    start = today - timedelta(days=days - 1)
    points = [p for p in history.closes if start <= p.day < today]
    if len(points) < 2 or (today - points[-1].day).days > 4:
        raise HistoryUnavailable("Seçilen dönem için yeterli tamamlanmış günlük veri yok.")
    with PLOT_LOCK:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.dates import DateFormatter
        from matplotlib.figure import Figure
        from matplotlib.ticker import FuncFormatter, MaxNLocator

        navy, green, white, muted = "#0B1426", "#32D39A", "#F5F7FA", "#A9B9CC"
        # Square layout, short labels and fewer ticks stay readable in a mobile chat.
        fig = Figure(figsize=(8, 8), dpi=150, facecolor=navy)
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes((0.16, 0.29, 0.78, 0.39), facecolor=navy)
        dates = [p.day for p in points]
        values = [float(p.close) for p in points]
        pad = max((max(values) - min(values)) * 0.17, max(values) * 0.0001)
        ax.set_ylim(min(values) - pad, max(values) + pad)
        ax.plot(
            dates,
            values,
            color=green,
            marker="o",
            markersize=5,
            linewidth=2.8,
        )
        ax.fill_between(dates, values, min(values) - pad, color=green, alpha=0.07)
        ax.scatter(dates[-1], values[-1], s=65, color=green, edgecolors=white, zorder=4)
        tick_count = min(4, len(points))
        ax.set_xticks(
            [points[round(i * (len(points) - 1) / (tick_count - 1))].day for i in range(tick_count)]
        )
        ax.xaxis.set_major_formatter(DateFormatter("%d.%m"))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{x:.4f}".replace(".", ",")))
        ax.tick_params(axis="both", labelsize=15, colors=muted, length=0, pad=10)
        ax.grid(axis="y", color="#233451", linewidth=0.8)
        ax.spines[:].set_visible(False)
        fig.text(0.08, 0.92, "KurTakip", fontsize=26, fontweight="bold", color=white)
        fig.text(0.92, 0.925, "DÖVİZ", fontsize=13, fontweight="bold", color=green, ha="right")
        fig.text(0.08, 0.83, f"{history.currency}/TRY", fontsize=24, fontweight="bold", color=white)
        fig.text(0.92, 0.835, f"Son {days} gün", fontsize=17, color=muted, ha="right")
        fig.text(
            0.08,
            0.755,
            f"{points[-1].close:.4f} TL".replace(".", ","),
            fontsize=34,
            fontweight="bold",
            color=green,
        )
        fig.text(0.08, 0.71, f"Son kapanış · {points[-1].day:%d.%m.%Y}", fontsize=16, color=muted)
        change = percent(points[-1].close, points[0].close)
        fig.text(
            0.08, 0.20, f"Dönem değişimi  {change}", fontsize=17, fontweight="bold", color=white
        )
        fig.text(
            0.08,
            0.075,
            "Tamamlanmış günlük kapanışlar · UTC\n"
            f"Veri: {points[0].day:%d.%m.%Y} – {points[-1].day:%d.%m.%Y} · {len(points)} gözlem\n"
            "Kaynak: biquote OHLC · Eksik günler doldurulmaz.",
            fontsize=14,
            color=muted,
            linespacing=1.8,
        )
        output = BytesIO()
        canvas.print_png(output)
        return output.getvalue()
