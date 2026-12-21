"""
Prices and times in the assistant's replies follow the reply language
(docs/DECISIONS.md § AI assistant: backend, "Behaviour rules"; § Localization
(content), "Price format" and "Date and time format", 03.12.2026): the tools
write them already formatted for the language the model passes as `lang`, and
the instructions only tell the model to quote them. There is no clock rule per
site language in the instructions.
"""

import datetime as dt

import pytest

from ai_assistant.instructions import build_system_instructions

pytestmark = pytest.mark.django_db

NOW = dt.datetime(2026, 11, 10, 9, 0, tzinfo=dt.UTC)


@pytest.mark.parametrize("lang", ["en", "uk"])
def test_instructions_carry_no_clock_rule_for_the_site_language(salon, lang):
    system = build_system_instructions(salon=salon, now=NOW, lang=lang)

    assert "12-hour" not in system
    assert "24-hour format" not in system


def test_free_times_are_quoted_from_times(salon):
    system = build_system_instructions(salon=salon, now=NOW, lang="uk")

    assert (
        "Write each free time exactly as check_availability writes it in times, never "
        "from the ISO value; write working hours and opening hours exactly as the tools "
        "write them." in system
    )


def test_the_reply_language_goes_to_the_tools_for_names_prices_and_times(salon):
    system = build_system_instructions(salon=salon, now=NOW, lang="uk")

    assert (
        "Pass that language as lang to list_services, get_specialist_info, get_salon_info "
        "and check_availability when they accept it: names, prices and times come back "
        "written for your reply." in system
    )


def test_prices_are_quoted_as_the_tools_write_them(salon):
    system = build_system_instructions(salon=salon, now=NOW, lang="en")

    assert (
        "Quote amounts exactly as the tools write them, with the currency symbol and "
        "separators; never reformat, round or convert them." in system
    )
    assert "currency code after the amount" not in system
