from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from kur_bot.ecb_calendar import FRANKFURT, next_publication_deadline, publication_day
from kur_bot.models import Snapshot
from kur_bot.rates import RateService


@pytest.mark.parametrize(
    ("observed", "deadline"),
    [
        ("2026-12-04", "2026-12-07T17:00:00+01:00"),  # weekend
        ("2026-04-02", "2026-04-07T17:00:00+02:00"),  # Good Friday + Easter Monday
        ("2026-04-30", "2026-05-04T17:00:00+02:00"),  # May Day
        ("2026-12-24", "2026-12-28T17:00:00+01:00"),  # Christmas + Boxing Day
        ("2026-12-31", "2027-01-04T17:00:00+01:00"),  # year rollover
        ("2026-03-27", "2026-03-30T17:00:00+02:00"),  # DST starts
        ("2026-10-23", "2026-10-26T17:00:00+01:00"),  # DST ends
    ],
)
def test_publication_deadline_and_stale_boundary(observed, deadline):
    day = date.fromisoformat(observed)
    expected = datetime.fromisoformat(deadline)
    assert next_publication_deadline(day) == expected
    rates = RateService(None, None, 3600, 36)
    snapshot = Snapshot(Decimal("40"), Decimal("50"), day, expected)
    assert not rates.stale(snapshot, expected - timedelta(seconds=1))
    assert rates.stale(snapshot, expected)
    assert rates.stale(snapshot, expected + timedelta(days=7))


def test_daily_publication_and_configured_minimum_age():
    observed = date(2026, 12, 7)
    snapshot = Snapshot(Decimal("40"), Decimal("50"), observed, datetime.now(UTC))
    rates = RateService(None, None, 3600, 36)
    # Tuesday before publication, and within the one hour transfer allowance.
    assert not rates.stale(snapshot, datetime(2026, 12, 8, 16, 59, tzinfo=FRANKFURT))
    assert rates.stale(snapshot, datetime(2026, 12, 8, 17, tzinfo=FRANKFURT))
    rates.stale_hours = 60
    assert not rates.stale(snapshot, datetime(2026, 12, 9, 11, tzinfo=UTC))
    assert rates.stale(snapshot, datetime(2026, 12, 9, 12, tzinfo=UTC))
    assert rates.stale(snapshot, datetime(2026, 12, 6, tzinfo=UTC))


def test_only_target_holidays_are_skipped():
    assert publication_day(date(2026, 12, 24))
    assert publication_day(date(2026, 5, 25))  # Whit Monday is not a TARGET closing day.
