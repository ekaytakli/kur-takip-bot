"""ECB publication calendar (TARGET closing days), in Frankfurt local time."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

FRANKFURT = ZoneInfo("Europe/Berlin")


def easter_sunday(year: int) -> date:
    """Gregorian Easter, Meeus/Jones/Butcher algorithm."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    shift = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * shift) // 451
    month, day = divmod(h + shift - 7 * m + 114, 31)
    return date(year, month, day + 1)


def publication_day(day: date) -> bool:
    easter = easter_sunday(day.year)
    return (
        day.weekday() < 5
        and (day.month, day.day) not in {(1, 1), (5, 1), (12, 25), (12, 26)}
        and day not in {easter - timedelta(days=2), easter + timedelta(days=1)}
    )


def next_publication_deadline(observed: date) -> datetime:
    """Next ~16:00 local publication plus one hour transfer grace; not an SLA."""
    day = observed + timedelta(days=1)
    while not publication_day(day):
        day += timedelta(days=1)
    return datetime.combine(day, time(17), tzinfo=FRANKFURT)
