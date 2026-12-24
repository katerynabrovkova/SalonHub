"""
Whether specialists' working hours lie inside the salon's opening hours
(docs/DECISIONS.md § Scheduling, "Salon opening hours are content only"): the
one rule behind the salon import and Django admin. Booking and the slots never
use it.
"""

import datetime as dt
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

from core.models import DayOfWeek
from specialists.models import Specialist, WorkingHours
from tenants.models import OpeningHours


def _clock(time: dt.time) -> str:
    """Seconds only where there are some: Django admin accepts them."""
    whole_minutes = not (time.second or time.microsecond)
    return time.isoformat("minutes" if whole_minutes else "auto")


@dataclass(frozen=True)
class Interval:
    start: dt.time
    end: dt.time

    def __str__(self) -> str:
        return f"{_clock(self.start)}-{_clock(self.end)}"


def fits_opening_hours(working: Collection[Interval], opening: Interval | None) -> bool:
    """One weekday; ``opening`` is None when the salon is closed. Equal edges fit."""
    if opening is None:
        return not working
    return all(opening.start <= part.start and part.end <= opening.end for part in working)


def outside_opening_hours_message(
    who: str, weekday: int, working: Collection[Interval], opening: Interval | None
) -> str:
    salon = "closed" if opening is None else f"open {opening}"
    hours = ", ".join(map(str, working))
    return f"{who} works {hours} on {DayOfWeek(weekday).label}, but the salon is {salon}."


# --- Django admin ------------------------------------------------------------------------


def saved_opening_hours(salon_id: int) -> dict[int, Interval]:
    """Weekday -> its interval; a closed day is missing. Needs no tenant context."""
    rows = OpeningHours.unscoped_objects.filter(salon_id=salon_id)
    return {row.weekday: Interval(row.opens, row.closes) for row in rows}


def outside_opening_hours_messages(
    rows: Iterable[WorkingHours], opening_hours: Mapping[int, Interval]
) -> list[str]:
    """
    One message per specialist and weekday, in the order of ``rows``. Without
    any opening hours the salon has not entered them, so nothing is outside.
    """
    if not opening_hours:
        return []
    days: dict[tuple[Specialist, int], list[Interval]] = {}
    for row in rows:
        day = days.setdefault((row.specialist, row.day_of_week), [])
        day.append(Interval(row.start_time, row.end_time))
    return [
        outside_opening_hours_message(str(specialist), weekday, working, opening_hours.get(weekday))
        for (specialist, weekday), working in days.items()
        if not fits_opening_hours(working, opening_hours.get(weekday))
    ]
