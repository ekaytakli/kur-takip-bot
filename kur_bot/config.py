"""Validated environment configuration. Never include secrets in errors."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


def integer(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} tam sayı olmalıdır.") from None
    if not minimum <= value <= maximum:
        raise ValueError(f"{name}: {minimum}–{maximum} aralığında olmalıdır.")
    return value


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)
    database_path: Path = Path("data/alerts.db")
    check_interval: int = 60
    cache_seconds: int = 3600
    stale_hours: int = 36
    http_timeout: int = 15
    max_alerts: int = 20
    log_level: str = "INFO"
    rate_provider: str = "biquote"
    market_poll_seconds: int = 60
    market_stale_seconds: int = 300

    @property
    def effective_cache_seconds(self) -> int:
        return self.market_poll_seconds if self.rate_provider == "biquote" else self.cache_seconds

    @property
    def effective_check_interval(self) -> int:
        if self.rate_provider == "biquote":
            return min(self.check_interval, self.market_poll_seconds)
        return self.check_interval

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv()
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        if not re.fullmatch(r"\d{5,}:[A-Za-z0-9_-]{20,}", token):
            raise ValueError(
                ".env dosyasındaki TELEGRAM_BOT_TOKEN alanına BotFather tokenini yazın."
            )
        level = os.getenv("LOG_LEVEL", "INFO").upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL geçersiz.")
        provider = os.getenv("RATE_PROVIDER", "biquote").lower()
        if provider not in {"biquote", "ecb"}:
            raise ValueError("RATE_PROVIDER: biquote veya ecb olmalıdır.")
        return cls(
            token=token,
            database_path=Path(os.getenv("DATABASE_PATH", "data/alerts.db")),
            check_interval=integer(
                "CHECK_INTERVAL_SECONDS", 60 if provider == "biquote" else 300, 30, 86400
            ),
            cache_seconds=integer("API_CACHE_SECONDS", 3600, 60, 86400),
            stale_hours=integer("STALE_AFTER_HOURS", 36, 1, 168),
            http_timeout=integer("HTTP_TIMEOUT_SECONDS", 15, 1, 120),
            max_alerts=integer("MAX_ALERTS_PER_USER", 20, 1, 100),
            log_level=level,
            rate_provider=provider,
            market_poll_seconds=integer("MARKET_POLL_SECONDS", 60, 60, 300),
            market_stale_seconds=integer("MARKET_STALE_SECONDS", 300, 60, 300),
        )
