"""
Block F, sub-step F10: `scheduling.services.period_fits_hours`, the rule that
says whether a period lies inside a specialist's working hours minus time off.
Booking uses its window computation; the salon import (F11) will ask it about
hours that are not saved yet.

The first part pins what booking does today and must keep doing. The second
part tests the rule itself without a database: the hours are unsaved
WorkingHours rows. The third compares the rule with booking.

Every date is a fixed literal and `now` is always passed in.
"""

import datetime as dt
from zoneinfo import ZoneInfo

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from booking.services import create_appointment
from core.exceptions import SlotNotOfferedError
from core.tenancy import tenant_context
from scheduling import services
from specialists.models import TimeOff, WorkingHours
from tenants.models import OpeningHours
from tests.conftest import make_appointment, make_time_off, make_working_hours

UTC = dt.UTC
KYIV = "Europe/Kyiv"

MONDAY = dt.date(2026, 8, 17)
TUESDAY = dt.date(2026, 8, 18)
# Kyiv clocks: 03:00 -> 04:00 on the first, 04:00 -> 03:00 on the second.
SPRING_SUNDAY = dt.date(2026, 3, 29)
AUTUMN_SUNDAY = dt.date(2026, 10, 25)
ORDINARY_SUNDAY = dt.date(2026, 8, 23)

# The `service` fixture: 60 minutes and a 15-minute buffer.
OCCUPIED = dt.timedelta(minutes=75)


def _time(text: str) -> dt.time:
    return dt.time.fromisoformat(text)


def _at(day: dt.date, text: str, zone: str = KYIV) -> dt.datetime:
    """A local time as a UTC instant, so that adding minutes adds real ones."""
    return dt.datetime.combine(day, _time(text), tzinfo=ZoneInfo(zone)).astimezone(UTC)


def _planned(day: dt.date, *intervals: tuple[str, str]) -> list[WorkingHours]:
    return [
        WorkingHours(day_of_week=day.weekday(), start_time=_time(start), end_time=_time(end))
        for start, end in intervals
    ]


def _save(salon, specialist, day: dt.date, *intervals: tuple[str, str]) -> None:
    for start, end in intervals:
        make_working_hours(
            salon=salon,
            specialist=specialist,
            day_of_week=day.weekday(),
            start_time=_time(start),
            end_time=_time(end),
        )


def _starts(salon, specialist, service, day: dt.date) -> list[dt.datetime]:
    """What booking offers on `day`, asked the day before."""
    with tenant_context(salon.id):
        return services.compute_candidate_start_times(
            specialist=specialist,
            service=service,
            salon=salon,
            date_from=day,
            date_to=day,
            now=_at(day - dt.timedelta(days=1), "00:00"),
        )


def _fits(start, end, hours, time_off=(), zone: str = KYIV) -> bool:
    return services.period_fits_hours(
        start=start, end=end, hours=hours, time_off=time_off, salon_timezone=zone
    )


# === Booking today, unchanged by F10 =========================================


@pytest.mark.django_db
def test_booking_ignores_the_salons_opening_hours(salon, specialist, service, customer):
    """Opening hours are content only (docs/DECISIONS.md § Scheduling)."""
    _save(salon, specialist, MONDAY, ("09:00", "18:00"))
    _save(salon, specialist, TUESDAY, ("09:00", "18:00"))
    before = [_starts(salon, specialist, service, day) for day in (MONDAY, TUESDAY)]
    with tenant_context(salon.id):
        # Monday is shorter than her hours; Tuesday has no row, so it is closed.
        OpeningHours.objects.create(
            salon=salon, weekday=MONDAY.weekday(), opens=_time("12:00"), closes=_time("14:00")
        )

    assert all(before)
    assert [_starts(salon, specialist, service, day) for day in (MONDAY, TUESDAY)] == before
    for day in (MONDAY, TUESDAY):
        with tenant_context(salon.id):
            appointment = create_appointment(
                salon=salon,
                specialist=specialist,
                service=service,
                customer=customer,
                start_datetime=_at(day, "09:00"),
                now=_at(MONDAY - dt.timedelta(days=1), "00:00"),
            )
        assert appointment.start_datetime == _at(day, "09:00")


@pytest.mark.django_db
def test_booking_does_not_treat_2359_as_midnight(salon, specialist, service, customer):
    """75 minutes from 22:45 end at 24:00, one minute too late, even when she
    works from 00:00 on the next day."""
    _save(salon, specialist, MONDAY, ("20:00", "23:59"))
    _save(salon, specialist, TUESDAY, ("00:00", "06:00"))

    assert _starts(salon, specialist, service, MONDAY)[-1] == _at(MONDAY, "22:30")
    with tenant_context(salon.id), pytest.raises(SlotNotOfferedError):
        create_appointment(
            salon=salon,
            specialist=specialist,
            service=service,
            customer=customer,
            start_datetime=_at(MONDAY, "22:45"),
            now=_at(MONDAY - dt.timedelta(days=1), "00:00"),
        )


@pytest.mark.django_db
def test_booking_joins_saved_rows_that_touch(salon, specialist, service):
    """The import refuses touching intervals, but saved rows may have them."""
    _save(salon, specialist, MONDAY, ("13:00", "18:00"), ("09:00", "13:00"))

    assert _at(MONDAY, "12:30") in _starts(salon, specialist, service, MONDAY)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("day", "real_hours"),
    [
        pytest.param(ORDINARY_SUNDAY, 5, id="ordinary"),
        pytest.param(SPRING_SUNDAY, 4, id="spring"),
        pytest.param(AUTUMN_SUNDAY, 6, id="autumn"),
    ],
)
def test_booking_counts_real_time_when_the_clocks_change_during_the_shift(
    salon, specialist, service, day, real_hours
):
    _save(salon, specialist, day, ("01:00", "06:00"))

    starts = _starts(salon, specialist, service, day)

    assert starts[0] == _at(day, "01:00")
    assert starts[-1] == starts[0] + dt.timedelta(hours=real_hours) - OCCUPIED


@pytest.mark.django_db
def test_open_windows_read_hours_then_time_off_then_appointments(
    salon, specialist, service, customer
):
    _save(salon, specialist, MONDAY, ("09:00", "18:00"))

    with tenant_context(salon.id), CaptureQueriesContext(connection) as captured:
        services.compute_open_windows(specialist, MONDAY, MONDAY, salon.timezone)

    tables = [query["sql"].split(' FROM "')[1].split('"')[0] for query in captured.captured_queries]
    assert tables == ["specialists_workinghours", "specialists_timeoff", "booking_appointment"]


@pytest.mark.django_db
def test_open_windows_of_an_inactive_specialist_read_nothing(
    salon, specialist, django_assert_num_queries
):
    specialist.is_active = False

    with tenant_context(salon.id), django_assert_num_queries(0):
        assert services.compute_open_windows(specialist, MONDAY, MONDAY, salon.timezone) == []


# === The rule, on hours that are not saved ===================================
# No django_db mark: a query would fail the test.


@pytest.mark.parametrize(
    ("day", "start", "end", "expected"),
    [
        pytest.param(MONDAY, "09:00", "10:00", True, id="from_the_start"),
        pytest.param(MONDAY, "08:59", "10:00", False, id="a_minute_early"),
        pytest.param(MONDAY, "17:00", "18:00", True, id="to_the_end"),
        pytest.param(MONDAY, "17:00", "18:01", False, id="a_minute_late"),
        pytest.param(MONDAY, "09:00", "13:00", True, id="a_whole_interval"),
        pytest.param(MONDAY, "12:30", "14:30", False, id="across_the_break"),
        pytest.param(MONDAY, "13:00", "14:00", False, id="in_the_break"),
        pytest.param(TUESDAY, "10:00", "11:00", False, id="another_weekday"),
    ],
)
def test_period_must_lie_inside_one_interval(day, start, end, expected):
    hours = _planned(MONDAY, ("09:00", "13:00"), ("14:00", "18:00"))

    assert _fits(_at(day, start), _at(day, end), hours) is expected


def test_no_hours_fit_nothing():
    assert _fits(_at(MONDAY, "10:00"), _at(MONDAY, "11:00"), []) is False


def test_slot_grid_does_not_matter():
    """A booking made before the hours or the slot step changed may be off the
    new grid; it is still inside working time."""
    hours = _planned(MONDAY, ("09:10", "18:00"))

    assert _fits(_at(MONDAY, "10:00"), _at(MONDAY, "11:15"), hours) is True


@pytest.mark.parametrize(
    "intervals",
    [
        pytest.param([("13:00", "18:00"), ("09:00", "13:00")], id="touching"),
        pytest.param([("12:00", "18:00"), ("09:00", "14:00")], id="overlapping"),
    ],
)
def test_joined_intervals_count_as_one(intervals):
    hours = _planned(MONDAY, *intervals)

    assert _fits(_at(MONDAY, "11:00"), _at(MONDAY, "15:00"), hours) is True


def test_2359_is_not_midnight():
    hours = _planned(MONDAY, ("20:00", "23:59")) + _planned(TUESDAY, ("00:00", "06:00"))

    assert _fits(_at(MONDAY, "23:00"), _at(MONDAY, "23:59"), hours) is True
    assert _fits(_at(MONDAY, "23:00"), _at(TUESDAY, "00:00"), hours) is False
    assert _fits(_at(MONDAY, "23:30"), _at(TUESDAY, "00:30"), hours) is False


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        pytest.param("10:00", "12:00", True, id="ends_when_it_begins"),
        pytest.param("10:00", "12:01", False, id="runs_into_it"),
        pytest.param("12:15", "12:45", False, id="inside_it"),
        pytest.param("11:00", "14:00", False, id="around_it"),
        pytest.param("12:59", "14:00", False, id="starts_in_it"),
        pytest.param("13:00", "14:00", True, id="starts_when_it_ends"),
    ],
)
def test_time_off_is_not_working_time(start, end, expected):
    hours = _planned(MONDAY, ("09:00", "18:00"))
    time_off = [
        TimeOff(start_datetime=_at(TUESDAY, "00:00"), end_datetime=_at(TUESDAY, "23:00")),
        TimeOff(start_datetime=_at(MONDAY, "12:00"), end_datetime=_at(MONDAY, "13:00")),
    ]

    assert _fits(_at(MONDAY, start), _at(MONDAY, end), hours, time_off) is expected


def test_hours_are_in_the_given_salon_time_zone():
    """09:00-10:00 in Tbilisi is 08:00-09:00 in Kyiv in summer."""
    hours = _planned(MONDAY, ("09:00", "18:00"))
    start, end = _at(MONDAY, "09:00", "Asia/Tbilisi"), _at(MONDAY, "10:00", "Asia/Tbilisi")

    assert _fits(start, end, hours, zone="Asia/Tbilisi") is True
    assert _fits(start, end, hours, zone=KYIV) is False


def test_weekday_is_the_salons_not_the_utc_one():
    """01:00 on Tuesday in Tbilisi is still Monday in UTC."""
    start, end = _at(TUESDAY, "01:00", "Asia/Tbilisi"), _at(TUESDAY, "02:00", "Asia/Tbilisi")
    assert start.date() == MONDAY

    assert _fits(start, end, _planned(TUESDAY, ("00:00", "06:00")), zone="Asia/Tbilisi") is True
    assert _fits(start, end, _planned(MONDAY, ("00:00", "23:59")), zone="Asia/Tbilisi") is False


@pytest.mark.parametrize(
    ("day", "real_hours"),
    [
        pytest.param(ORDINARY_SUNDAY, 5, id="ordinary"),
        pytest.param(SPRING_SUNDAY, 4, id="spring"),
        pytest.param(AUTUMN_SUNDAY, 6, id="autumn"),
    ],
)
def test_clock_changes_count_real_time(day, real_hours):
    hours = _planned(day, ("01:00", "06:00"))
    start = _at(day, "01:00")
    end = start + dt.timedelta(hours=real_hours)

    assert _fits(start, end, hours) is True
    assert _fits(start, end + dt.timedelta(minutes=1), hours) is False


def test_period_whose_end_looks_earlier_when_the_clocks_go_back_fits():
    """From 03:45 to the second 03:15 is half an hour. Python compares two times
    of one zone by the wall clock, so both stay local here, unlike in _at."""
    kyiv = ZoneInfo(KYIV)
    start = dt.datetime.combine(AUTUMN_SUNDAY, _time("03:45"), tzinfo=kyiv)
    end = dt.datetime.combine(AUTUMN_SUNDAY, _time("03:15"), tzinfo=kyiv).replace(fold=1)
    assert end < start
    assert end.astimezone(UTC) - start.astimezone(UTC) == dt.timedelta(minutes=30)

    assert _fits(start, end, _planned(AUTUMN_SUNDAY, ("01:00", "06:00"))) is True


@pytest.mark.parametrize("naive", ["start", "end"])
def test_naive_period_raises_value_error(naive):
    period = {"start": _at(MONDAY, "10:00"), "end": _at(MONDAY, "11:00")}
    period[naive] = period[naive].replace(tzinfo=None)

    with pytest.raises(ValueError, match=naive):
        _fits(period["start"], period["end"], _planned(MONDAY, ("09:00", "18:00")))


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param("20:00", "10:00", id="end_before_start"),
        pytest.param("10:00", "10:00", id="end_equal_to_start"),
    ],
)
def test_period_that_does_not_end_after_its_start_raises_value_error(start, end):
    """Without the check both would count as fitting."""
    with pytest.raises(ValueError, match="end must be after start"):
        _fits(_at(MONDAY, start), _at(MONDAY, end), _planned(MONDAY, ("09:00", "18:00")))


# === The rule and booking are one ============================================


@pytest.mark.django_db
def test_planned_hours_are_judged_instead_of_the_saved_ones(
    salon, specialist, service, customer, django_assert_num_queries
):
    """What F11 asks: does this booking still fit after the change?"""
    _save(salon, specialist, MONDAY, ("09:00", "18:00"))
    booking = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=_at(MONDAY, "14:00"),
    )
    with tenant_context(salon.id):
        saved = list(WorkingHours.objects.filter(specialist=specialist))

        with django_assert_num_queries(0):
            period = (booking.start_datetime, booking.blocked_until)
            assert _fits(*period, saved) is True
            # The service ends at 15:00, its buffer at 15:15.
            assert _fits(*period, _planned(MONDAY, ("09:00", "15:15"))) is True
            assert _fits(*period, _planned(MONDAY, ("09:00", "15:00"))) is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("day", "intervals", "time_off"),
    [
        pytest.param(MONDAY, [("09:00", "18:00")], None, id="one_interval"),
        pytest.param(MONDAY, [("09:00", "13:00"), ("14:00", "18:00")], None, id="break"),
        pytest.param(MONDAY, [("09:00", "13:00"), ("13:00", "18:00")], None, id="touching"),
        pytest.param(MONDAY, [("09:00", "14:00"), ("12:00", "18:00")], None, id="overlapping"),
        pytest.param(MONDAY, [("20:00", "23:59")], None, id="until_2359"),
        pytest.param(MONDAY, [("09:00", "18:00")], ("12:00", "13:00"), id="time_off"),
        pytest.param(SPRING_SUNDAY, [("01:00", "06:00")], None, id="spring"),
        pytest.param(SPRING_SUNDAY, [("03:30", "08:00")], None, id="starts_in_the_skipped_hour"),
        pytest.param(AUTUMN_SUNDAY, [("01:00", "06:00")], None, id="autumn"),
        pytest.param(AUTUMN_SUNDAY, [("01:00", "03:30")], None, id="ends_in_the_repeated_hour"),
    ],
)
def test_booking_offers_exactly_the_grid_starts_that_fit(
    salon, specialist, service, day, intervals, time_off
):
    """Everything here lies on the 15-minute grid, so a start is offered if
    and only if its 75 minutes fit."""
    _save(salon, specialist, day, *intervals)
    if time_off:
        make_time_off(
            salon=salon,
            specialist=specialist,
            start_datetime=_at(day, time_off[0]),
            end_datetime=_at(day, time_off[1]),
        )
    with tenant_context(salon.id):
        hours = list(WorkingHours.objects.filter(specialist=specialist))
        absences = list(TimeOff.objects.filter(specialist=specialist))
    offered = _starts(salon, specialist, service, day)

    fitting = []
    start = _at(day, "00:00")
    while start < _at(day + dt.timedelta(days=1), "00:00"):
        if _fits(start, start + OCCUPIED, hours, absences):
            fitting.append(start)
        start += dt.timedelta(minutes=15)

    assert offered
    assert fitting == offered


@pytest.mark.django_db
def test_booking_and_the_rule_use_one_window_computation(
    monkeypatch, salon, specialist, service, customer
):
    """The test above would also pass on two equal copies; this one would not."""
    _save(salon, specialist, MONDAY, ("09:00", "18:00"))
    calls = []
    original = services._working_windows

    def spy(*args, **kwargs):
        calls.append(kwargs or args)
        return original(*args, **kwargs)

    monkeypatch.setattr(services, "_working_windows", spy)

    with tenant_context(salon.id):
        create_appointment(
            salon=salon,
            specialist=specialist,
            service=service,
            customer=customer,
            start_datetime=_at(MONDAY, "10:00"),
            now=_at(MONDAY - dt.timedelta(days=1), "00:00"),
        )
    assert len(calls) == 1

    assert _fits(_at(MONDAY, "10:00"), _at(MONDAY, "11:00"), _planned(MONDAY, ("09:00", "18:00")))
    assert len(calls) == 2
