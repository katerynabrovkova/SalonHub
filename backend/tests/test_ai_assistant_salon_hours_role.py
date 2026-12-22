"""
Stage 19 block D, sub-step D7: the assistant tools gain the salon's opening
hours, the "how to find us" hint and the specialist role (docs/DECISIONS.md
§ AI assistant: backend, "Salon data for the assistant" and "Tools"; the
opening hours shape decided 21.12.2026).

- get_salon_info `opening_hours`: null when the salon has no OpeningHours
  rows; otherwise exactly seven entries, Monday to Sunday, so the model never
  has to infer that a missing day is closed. An open day is exactly {"day",
  "opens", "closes"}, a closed day exactly {"day", "closed": true}. Day names
  are tools.WEEKDAY_NAMES ("monday" ... "sunday"). The times follow
  `reply_lang` exactly as get_specialist_info's working hours do (agreed
  21.12.2026, the Tools rule of 03.12.2026): a platform language formats
  them, otherwise the site language `lang`.
- get_salon_info `how_to_find_us`: resolved for the tool's `lang` with the
  usual fallback, "" when empty.
- get_specialist_info `role`: the same, per specialist.
- The tool descriptions: get_salon_info names the opening hours and the hint,
  says null opening hours mean the salon has not published them (no guessing,
  suggest contacting the salon), and that opening hours are not free times,
  which come only from check_availability; get_specialist_info mentions the
  role. Checked by keywords, not exact wording.
- Two salons: each salon's tools return only its own hours, hint and roles.

Every day and field gets a value no other one has, so a swapped mapping
fails. Not here: the profile, the frontend, the seed.
"""

import datetime as dt
import logging
from typing import Any

import pytest

from ai_assistant.tools import TOOLS, get_salon_info, get_specialist_info
from core.tenancy import tenant_context
from specialists.models import Specialist
from tenants.models import OpeningHours, Salon
from tests.conftest import enable_uk, make_working_hours

pytestmark = pytest.mark.django_db

# core.formatting.format_clock joins an English time and AM/PM with U+00A0.
NBSP = "\u00a0"


def _hours(salon: Salon, weekday: int, opens: dt.time, closes: dt.time) -> None:
    OpeningHours.unscoped_objects.create(salon=salon, weekday=weekday, opens=opens, closes=closes)


def _specialist(salon: Salon, *, name: str, role: dict[str, str], **extra: Any) -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(salon=salon, name={"en": name}, role=role, **extra)


def _salon_info(salon: Salon, lang: str = "en") -> dict[str, Any]:
    with tenant_context(salon.id):
        return get_salon_info(lang=lang)


def _roles(salon: Salon, lang: str = "en") -> dict[int, str]:
    with tenant_context(salon.id):
        result = get_specialist_info(lang=lang)
    return {item["id"]: item["role"] for item in result["specialists"]}


def _i18n_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "core.i18n"]


# --- get_salon_info: opening hours and the hint ----------------------------------


def test_get_salon_info_without_hours_or_hint_is_null_and_empty(salon):
    result = _salon_info(salon)

    assert result["opening_hours"] is None
    assert result["how_to_find_us"] == ""


@pytest.mark.parametrize(
    ("site_lang", "reply_lang", "monday", "wednesday", "sunday"),
    [
        # The reply language wins over the site language, both ways.
        (
            "uk",
            "en",
            (f"9:00{NBSP}AM", f"6:00{NBSP}PM"),
            (f"10:30{NBSP}AM", f"7:15{NBSP}PM"),
            (f"11:00{NBSP}AM", f"4:45{NBSP}PM"),
        ),
        ("en", "uk", ("09:00", "18:00"), ("10:30", "19:15"), ("11:00", "16:45")),
        # Without reply_lang: the site language, as get_specialist_info does.
        ("uk", None, ("09:00", "18:00"), ("10:30", "19:15"), ("11:00", "16:45")),
    ],
    ids=["reply_en_site_uk", "reply_uk_site_en", "no_reply_lang_site_uk"],
)
def test_get_salon_info_opening_hours_list_all_seven_days_in_order(
    salon, site_lang, reply_lang, monday, wednesday, sunday
):
    # Created out of weekday order: each row must land on its own weekday,
    # whatever order the rows are read in. The times are in the reply
    # language's clock format (core.formatting.format_clock).
    enable_uk(salon)
    _hours(salon, 6, dt.time(11, 0), dt.time(16, 45))
    _hours(salon, 0, dt.time(9, 0), dt.time(18, 0))
    _hours(salon, 2, dt.time(10, 30), dt.time(19, 15))
    arguments: dict[str, Any] = {} if reply_lang is None else {"reply_lang": reply_lang}

    with tenant_context(salon.id):
        result = get_salon_info(lang=site_lang, **arguments)

    assert result["opening_hours"] == [
        {"day": "monday", "opens": monday[0], "closes": monday[1]},
        {"day": "tuesday", "closed": True},
        {"day": "wednesday", "opens": wednesday[0], "closes": wednesday[1]},
        {"day": "thursday", "closed": True},
        {"day": "friday", "closed": True},
        {"day": "saturday", "closed": True},
        {"day": "sunday", "opens": sunday[0], "closes": sunday[1]},
    ]


def test_get_salon_info_hours_use_the_same_reply_language_as_working_hours(salon):
    # One call setup for both tools (site uk, reply en): the salon's day and
    # the specialist's day must read the same, or one reply mixes "09:00"
    # and "9:00 AM".
    enable_uk(salon)
    _hours(salon, 0, dt.time(9, 0), dt.time(18, 0))
    jane = _specialist(salon, name="Jane", role={"en": "Colorist"})
    make_working_hours(
        salon=salon,
        specialist=jane,
        day_of_week=0,
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )

    with tenant_context(salon.id):
        salon_info = get_salon_info(lang="uk", reply_lang="en")
        specialist_info = get_specialist_info(lang="uk", reply_lang="en", specialist_id=jane.id)

    salon_monday = salon_info["opening_hours"][0]
    [specialist_monday] = specialist_info["specialists"][0]["working_hours"]["monday"]
    assert (salon_monday["opens"], salon_monday["closes"]) == (
        specialist_monday["start"],
        specialist_monday["end"],
    )


def test_get_salon_info_how_to_find_us_resolves_for_lang(salon):
    # An address too, so returning it as the hint fails.
    enable_uk(salon)
    salon.how_to_find_us = {"en": "Yard entrance", "uk": "Вхід з двору"}
    salon.address = {"en": "1 Rustaveli Ave", "uk": "просп. Руставелі, 1"}
    salon.save(update_fields=["how_to_find_us", "address"])

    assert _salon_info(salon, "uk")["how_to_find_us"] == "Вхід з двору"


def test_get_salon_info_how_to_find_us_falls_back_to_main_language(salon, caplog):
    enable_uk(salon)
    salon.how_to_find_us = {"en": "Yard entrance"}
    salon.save(update_fields=["how_to_find_us"])

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        result = _salon_info(salon, "uk")

    assert result["how_to_find_us"] == "Yard entrance"
    assert (
        "translation fell back to the main language: "
        f"salon_id={salon.id} model=tenants.Salon field=how_to_find_us requested=uk main=en"
    ) in _i18n_warnings(caplog)


# --- get_specialist_info: role ----------------------------------------------------


def test_get_specialist_info_role_resolves_for_lang_per_specialist(salon):
    enable_uk(salon)
    jane = _specialist(
        salon,
        name="Jane",
        role={"en": "Colorist", "uk": "Колористка"},
        bio={"en": "Jane's bio", "uk": "Біографія Джейн"},
    )
    mary = _specialist(salon, name="Mary", role={"en": "Stylist", "uk": "Стилістка"})

    assert _roles(salon, "uk") == {jane.id: "Колористка", mary.id: "Стилістка"}


def test_get_specialist_info_role_falls_back_and_empty_is_empty_string(salon, caplog):
    enable_uk(salon)
    english_only = _specialist(salon, name="Jane", role={"en": "Colorist"})
    no_role = _specialist(salon, name="Mary", role={})

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        roles = _roles(salon, "uk")

    assert roles == {english_only.id: "Colorist", no_role.id: ""}
    assert (
        "translation fell back to the main language: "
        f"salon_id={salon.id} model=specialists.Specialist field=role requested=uk main=en"
    ) in _i18n_warnings(caplog)


# --- tool descriptions ------------------------------------------------------------


def test_get_salon_info_description_covers_hours_hint_and_free_times():
    spec, _function = TOOLS["get_salon_info"]
    description = spec.description.lower()

    # Names the new data.
    assert "opening hours" in description
    assert "how to find us" in description
    # Null opening hours: not published, never guessed, suggest contacting
    # the salon.
    assert "null" in description
    assert "publish" in description
    assert "guess" in description
    assert "contact" in description
    # Opening hours are not free times: those come only from check_availability.
    assert "free times" in description
    assert "check_availability" in description
    # Times follow the reply language, said where get_specialist_info says it
    # for working_hours: the description of its optional `lang` parameter.
    lang_description = spec.parameters["properties"]["lang"]["description"].lower()
    assert "language of your reply" in lang_description
    assert "times" in lang_description
    assert "omit to use the site language" in lang_description


def test_get_specialist_info_description_mentions_the_role():
    spec, _function = TOOLS["get_specialist_info"]

    assert "role" in spec.description.lower()


# --- two salons -------------------------------------------------------------------


def test_tools_return_each_salons_own_hours_hint_and_roles(salon, other_salon):
    _hours(salon, 1, dt.time(8, 0), dt.time(14, 0))
    salon.how_to_find_us = {"en": "Blue door"}
    salon.save(update_fields=["how_to_find_us"])
    jane = _specialist(salon, name="Jane", role={"en": "Colorist"})

    _hours(other_salon, 4, dt.time(12, 0), dt.time(20, 30))
    _hours(other_salon, 5, dt.time(10, 0), dt.time(15, 0))
    other_salon.how_to_find_us = {"en": "Second floor"}
    other_salon.save(update_fields=["how_to_find_us"])
    mary = _specialist(other_salon, name="Mary", role={"en": "Stylist"})

    a = _salon_info(salon)
    b = _salon_info(other_salon)

    assert a["opening_hours"] == [
        {"day": "monday", "closed": True},
        {"day": "tuesday", "opens": f"8:00{NBSP}AM", "closes": f"2:00{NBSP}PM"},
        {"day": "wednesday", "closed": True},
        {"day": "thursday", "closed": True},
        {"day": "friday", "closed": True},
        {"day": "saturday", "closed": True},
        {"day": "sunday", "closed": True},
    ]
    assert a["how_to_find_us"] == "Blue door"
    assert _roles(salon) == {jane.id: "Colorist"}

    assert b["opening_hours"] == [
        {"day": "monday", "closed": True},
        {"day": "tuesday", "closed": True},
        {"day": "wednesday", "closed": True},
        {"day": "thursday", "closed": True},
        {"day": "friday", "opens": f"12:00{NBSP}PM", "closes": f"8:30{NBSP}PM"},
        {"day": "saturday", "opens": f"10:00{NBSP}AM", "closes": f"3:00{NBSP}PM"},
        {"day": "sunday", "closed": True},
    ]
    assert b["how_to_find_us"] == "Second floor"
    assert _roles(other_salon) == {mary.id: "Stylist"}
