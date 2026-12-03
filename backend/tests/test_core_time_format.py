"""
The time format (docs/DECISIONS.md § Localization (content), "Date and time
format", changed 03.12.2026): English shows 12-hour times with AM/PM
("9:05 AM", "2:30 PM"); Ukrainian, Russian and Georgian stay 24-hour
("09:05", "14:30"). A non-breaking space keeps "PM" with its digits. The
same rule as the frontend's `formatClock`.
"""

import datetime as dt

import pytest

from core import formatting

NBSP = " "


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [
        (0, 30, f"12:30{NBSP}AM"),
        (9, 5, f"9:05{NBSP}AM"),
        (11, 59, f"11:59{NBSP}AM"),
        (12, 0, f"12:00{NBSP}PM"),
        (14, 30, f"2:30{NBSP}PM"),
        (23, 45, f"11:45{NBSP}PM"),
    ],
)
def test_english_uses_the_12_hour_clock(hour, minute, expected):
    assert formatting.format_clock(dt.time(hour, minute), "en") == expected


@pytest.mark.parametrize("lang", ["uk", "ka", "ru"])
@pytest.mark.parametrize(
    ("hour", "minute", "expected"), [(0, 30, "00:30"), (9, 5, "09:05"), (14, 30, "14:30")]
)
def test_other_languages_use_the_24_hour_clock(lang, hour, minute, expected):
    assert formatting.format_clock(dt.time(hour, minute), lang) == expected


# 11:00 UTC is 14:00 in Kyiv on 2026-09-26 (EEST, +03:00), a Saturday.
WHEN = dt.datetime(2026, 9, 26, 11, 0, tzinfo=dt.UTC)


def test_email_times_in_english_are_12_hour():
    assert formatting.format_time_for_salon(WHEN, "Europe/Kyiv", lang="en") == f"2:00{NBSP}PM"
    assert formatting.format_datetime_for_salon(WHEN, "Europe/Kyiv", lang="en") == (
        f"Sat, 26 Sep 2026, 2:00{NBSP}PM"
    )
    assert formatting.format_full_datetime_for_salon(WHEN, "Europe/Kyiv", lang="en") == (
        f"Saturday, 26 September 2026, 2:00{NBSP}PM"
    )
    assert formatting.format_deadline_for_salon(WHEN, "Europe/Kyiv", lang="en") == (
        f"2:00{NBSP}PM on Saturday, 26 September"
    )


def test_email_times_in_ukrainian_stay_24_hour():
    assert formatting.format_time_for_salon(WHEN, "Europe/Kyiv", lang="uk") == "14:00"
    assert formatting.format_datetime_for_salon(WHEN, "Europe/Kyiv", lang="uk") == (
        "Сб, 26 вер. 2026, 14:00"
    )
    assert formatting.format_full_datetime_for_salon(WHEN, "Europe/Kyiv", lang="uk") == (
        "субота, 26 вересня 2026, 14:00"
    )
    assert formatting.format_deadline_for_salon(WHEN, "Europe/Kyiv", lang="uk") == (
        "14:00 суботи, 26 вересня"
    )
