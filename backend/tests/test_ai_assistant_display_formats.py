"""
Prices and times in the assistant's replies follow the site language
(docs/DECISIONS.md § AI assistant: backend, "Behaviour rules"; § Localization
(content), "Price format" and "Date and time format", 03.12.2026): the tools
write prices already formatted, and the instructions give the clock format of
the site language (12-hour with AM/PM in English, 24-hour otherwise).
"""

import datetime as dt

import pytest

from ai_assistant.instructions import build_system_instructions

pytestmark = pytest.mark.django_db

NOW = dt.datetime(2026, 11, 10, 9, 0, tzinfo=dt.UTC)

TWELVE_HOUR = 'Write times in the 12-hour format with AM or PM, like "9:05 AM" or "2:30 PM".'
TWENTY_FOUR_HOUR = 'Write times in the 24-hour format, like "09:05" or "14:30".'


def test_english_site_gets_the_12_hour_clock(salon):
    system = build_system_instructions(salon=salon, now=NOW, lang="en")

    assert TWELVE_HOUR in system
    assert TWENTY_FOUR_HOUR not in system


@pytest.mark.parametrize("lang", ["uk", "ka", "ru"])
def test_other_site_languages_get_the_24_hour_clock(salon, lang):
    system = build_system_instructions(salon=salon, now=NOW, lang=lang)

    assert TWENTY_FOUR_HOUR in system
    assert TWELVE_HOUR not in system


def test_prices_are_quoted_as_the_tools_write_them(salon):
    system = build_system_instructions(salon=salon, now=NOW, lang="en")

    assert (
        "Quote amounts exactly as the tools write them, with the currency symbol and "
        "separators; never reformat, round or convert them." in system
    )
    assert "currency code after the amount" not in system
