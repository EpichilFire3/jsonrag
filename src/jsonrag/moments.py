"""ISO 8601 dates and times read as instants and periods, with the standard library and a reader for partial dates.

A value written to less than full precision (`2020`, `2020-05`, `2020-05-03`) is a period, from its first to its last
microsecond; a value with a time is an instant. A value with no offset is read as UTC, and its date is the one written.
"""

import re
from datetime import UTC, date, datetime, timedelta
from typing import Literal, NamedTuple

Unit = Literal["day", "month", "year"]
UNITS: tuple[Unit, ...] = ("day", "month", "year")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_PARTIAL = re.compile(r"(\d{4})(?:-(\d{2}))?")


class Moment(NamedTuple):
    """A date or time read from text: the first and last microsecond it covers since the epoch in UTC (one microsecond
    for an instant), and the year, month and day as written, each None when the text is coarser than it. A value that
    is no date has none of them."""

    start: int | None
    end: int | None
    year: int | None = None
    month: int | None = None
    day: int | None = None

    def write_group(self, unit: Unit) -> str | None:
        """The day, month or year the moment is in as `2020-05-03`, `2020-05` or `2020`, None when it is coarser."""
        parts = {"year": (self.year,), "month": (self.year, self.month), "day": (self.year, self.month, self.day)}
        found = parts[unit]
        if any(part is None for part in found):
            return None
        return "-".join(f"{part:04d}" if position == 0 else f"{part:02d}" for position, part in enumerate(found))


NOT_A_DATE = Moment(None, None)


def _micros(moment: datetime) -> int:
    return (moment - _EPOCH) // timedelta(microseconds=1)


def _next_month(first: datetime) -> datetime:
    return datetime(first.year + (first.month == 12), first.month % 12 + 1, 1, tzinfo=UTC)


def read_moment(text: str) -> Moment | None:
    """The moment the text writes, None when it is not an ISO 8601 date or date-time."""
    try:
        if partial := _PARTIAL.fullmatch(text):
            year, month = int(partial[1]), int(partial[2]) if partial[2] else None
            first = datetime(year, month or 1, 1, tzinfo=UTC)
            after = datetime(year + 1, 1, 1, tzinfo=UTC) if month is None else _next_month(first)
            return Moment(_micros(first), _micros(after) - 1, year, month)
        if "T" not in text and " " not in text:
            day = date.fromisoformat(text)
            first = datetime(day.year, day.month, day.day, tzinfo=UTC)
            return Moment(_micros(first), _micros(first + timedelta(days=1)) - 1, day.year, day.month, day.day)
        written = datetime.fromisoformat(text)
        instant = _micros(written if written.tzinfo else written.replace(tzinfo=UTC))
        return Moment(instant, instant, written.year, written.month, written.day)
    except (ValueError, OverflowError):
        return None
