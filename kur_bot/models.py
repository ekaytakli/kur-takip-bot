"""Domain models and strict decimal validation."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


def parse_target(raw: str) -> Decimal:
    raw = raw.strip()
    if not re.fullmatch(r"[0-9]{1,7}([.,][0-9]{1,6})?", raw):
        raise ValueError("Hedef kur için 45,50 gibi pozitif bir sayı yazın (en fazla 6 ondalık).")
    value = Decimal(raw.replace(",", "."))
    if not Decimal("0") < value <= Decimal("1000000"):
        raise ValueError("Hedef kur 0'dan büyük ve 1.000.000 veya altında olmalıdır.")
    return value.normalize()


def validate_alert(currency: str, condition: str, raw: str) -> tuple[str, str, Decimal]:
    currency = currency.upper()
    conditions = {
        "ust": "above",
        "üst": "above",
        "alt": "below",
        "above": "above",
        "below": "below",
    }
    if currency not in {"USD", "EUR"} or condition.lower() not in conditions:
        raise ValueError("Kullanım: /alarm USD ust 45,50 veya /alarm EUR alt 48")
    return currency, conditions[condition.lower()], parse_target(raw)


def parse_amount(raw: str) -> Decimal:
    if not re.fullmatch(r"[0-9]{1,13}([.,][0-9]{1,6})?", raw.strip()):
        raise ValueError("Tutarı 100 veya 100,50 biçiminde yazın; binlik ayıracı kullanmayın.")
    value = Decimal(raw.strip().replace(",", "."))
    if not 0 < value <= Decimal("1000000000000"):
        raise ValueError("Tutar 0'dan büyük ve 1 trilyon veya altında olmalıdır.")
    return value


def summary_time(raw: str) -> str:
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", raw):
        raise ValueError("Saati 09:00 gibi SS:DD biçiminde yazın (İstanbul saati).")
    return raw


def convert(snapshot: "Snapshot", amount: Decimal, source: str, target: str) -> Decimal:
    rates = {"USD": snapshot.usd, "EUR": snapshot.eur, "TRY": Decimal(1)}
    if source not in rates or target not in rates:
        raise ValueError("Desteklenen para birimleri: USD, EUR, TRY.")
    if any(
        not isinstance(rate, Decimal) or not rate.is_finite() or rate <= 0
        for rate in (rates[source], rates[target])
    ):
        raise ValueError("Kur verisi geçersiz. Hesaplama yapılmadı; daha sonra tekrar deneyin.")
    return amount * rates[source] / rates[target]


@dataclass(frozen=True)
class QuoteInfo:
    observed_at: datetime
    source: str
    market_state: str
    stale: bool


@dataclass(frozen=True)
class Snapshot:
    usd: Decimal
    eur: Decimal
    observed: date
    fetched_at: datetime
    provider: str = "ecb"
    usd_info: QuoteInfo | None = None
    eur_info: QuoteInfo | None = None

    def rate(self, currency: str) -> Decimal:
        return {"USD": self.usd, "EUR": self.eur}[currency]

    def info(self, currency: str) -> QuoteInfo | None:
        return {"USD": self.usd_info, "EUR": self.eur_info}[currency]


@dataclass(frozen=True)
class Alert:
    id: int
    user_id: int
    chat_id: int
    currency: str
    condition: str
    target: Decimal
    status: str

    def reached(self, snapshot: Snapshot) -> bool:
        rate = snapshot.rate(self.currency)
        return rate >= self.target if self.condition == "above" else rate <= self.target
