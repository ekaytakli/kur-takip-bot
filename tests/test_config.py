import logging
import os
import subprocess
import sys

import pytest

from kur_bot.config import Settings
from kur_bot.logging_setup import JsonFormatter


def test_token_missing_never_exposed(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "invalid-secret")
    with pytest.raises(ValueError) as exc:
        Settings.load()
    assert "invalid-secret" not in str(exc.value)
    assert "secret" not in repr(Settings(token="secret"))


def test_settings_ranges(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:" + "x" * 30)
    monkeypatch.setenv("CHECK_INTERVAL_SECONDS", "1")
    with pytest.raises(ValueError, match="CHECK_INTERVAL_SECONDS"):
        Settings.load()
    monkeypatch.setenv("CHECK_INTERVAL_SECONDS", "300")
    assert Settings.load().check_interval == 300
    monkeypatch.setenv("API_CACHE_SECONDS", "invalid")
    with pytest.raises(ValueError, match="tam sayı"):
        Settings.load()


def test_json_logs():
    record = logging.LogRecord("test", logging.INFO, "", 0, "hello", (), None)
    assert '"event": "hello"' in JsonFormatter().format(record)


def test_market_defaults_ignore_legacy_hourly_cache(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:" + "x" * 30)
    monkeypatch.setenv("API_CACHE_SECONDS", "3600")
    settings = Settings.load()
    assert settings.rate_provider == "biquote"
    assert settings.effective_cache_seconds == 60
    assert settings.effective_check_interval == 60
    assert settings.market_stale_seconds == 300
    monkeypatch.setenv("RATE_PROVIDER", "ecb")
    settings = Settings.load()
    assert settings.effective_cache_seconds == 3600
    assert settings.effective_check_interval == 300


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("RATE_PROVIDER", "unknown"),
        ("MARKET_POLL_SECONDS", "30"),
        ("MARKET_POLL_SECONDS", "301"),
        ("MARKET_STALE_SECONDS", "301"),
    ],
)
def test_market_config_validation(monkeypatch, key, value):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:" + "x" * 30)
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match=key):
        Settings.load()


def test_cli_without_token_exits_before_network():
    env = dict(os.environ, TELEGRAM_BOT_TOKEN="", PYTHONIOENCODING="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "kur_bot"],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert result.returncode == 2
    assert "TELEGRAM_BOT_TOKEN" in result.stderr
    assert "Traceback" not in result.stderr
