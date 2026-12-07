from datetime import UTC, datetime
from decimal import Decimal

import pytest

from kur_bot.database import Database
from kur_bot.models import Snapshot


@pytest.fixture(autouse=True)
def no_local_credentials(monkeypatch):
    # Including subprocesses: the automated suite must never read the local .env.
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "alerts.db")
    await database.initialize()
    return database


@pytest.fixture
def snapshot():
    now = datetime.now(UTC)
    return Snapshot(Decimal("40"), Decimal("50"), now.date(), now)


@pytest.fixture
def payload():
    today = datetime.now(UTC).date().isoformat()
    return [
        {"date": today, "base": "EUR", "quote": "USD", "rate": 1.25},
        {"date": today, "base": "EUR", "quote": "TRY", "rate": 50},
    ]
