"""
Prices and times the assistant writes follow the language it replies in
(docs/DECISIONS.md § Localization (content), "Price format" and "Date and time
format"; § AI assistant: backend, "Tools"; agreed 03.12.2026). The model passes
its reply language as `lang`; the orchestrator hands it to the tools as
`reply_lang`. Any of the four platform languages formats prices and times even
when the salon has not enabled it (formatting needs no salon content); any
other value falls back to the site language. Names still need an enabled
language. The proposal card stays in the site language.

The salon here: a `uk` site, only `uk` enabled unless a test says otherwise,
USD, a 30% deposit, a 15.50 service (deposit 4.65 rounded to a whole 5,
10.50 at the visit).
"""

import datetime as dt
from typing import Any

import pytest

from ai_assistant.orchestrator import run_turn
from ai_assistant.providers.base import Finish, TextDelta, ToolCall
from ai_assistant.providers.mock import MockAssistantProvider
from ai_assistant.tools import TOOLS, check_availability, get_specialist_info, list_services
from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from specialists.models import Specialist, SpecialistService
from tests.conftest import make_working_hours

pytestmark = pytest.mark.django_db

NOW = dt.datetime(2026, 8, 16, 0, 0, tzinfo=dt.UTC)
MONDAY = dt.date(2026, 8, 17)
SESSION_ID = "reply-language-formats-session-0123456789abcdefghij"
NBSP = " "


@pytest.fixture
def uk_site(salon):
    salon.name = {"uk": "Белла", "en": "Bella"}
    salon.main_language = "uk"
    salon.enabled_languages = ["uk"]
    salon.currency = "USD"
    salon.deposit_percentage = 30
    salon.timezone = "Asia/Tbilisi"
    salon.slot_granularity_minutes = 60
    salon.save()
    return salon


@pytest.fixture
def manicure(uk_site) -> Service:
    with tenant_context(uk_site.id):
        nails = ServiceCategory.objects.create(salon=uk_site, name={"uk": "Нігті", "en": "Nails"})
        return Service.objects.create(
            salon=uk_site,
            category=nails,
            name={"uk": "Манікюр", "en": "Manicure"},
            description={},
            duration_minutes=60,
            price="15.50",
        )


@pytest.fixture
def olena(uk_site, manicure) -> Specialist:
    with tenant_context(uk_site.id):
        olena = Specialist.objects.create(salon=uk_site, name={"uk": "Олена", "en": "Olena"})
        SpecialistService.objects.create(salon=uk_site, specialist=olena, service=manicure)
    make_working_hours(
        salon=uk_site,
        specialist=olena,
        day_of_week=MONDAY.weekday(),
        start_time=dt.time(9),
        end_time=dt.time(18),
    )
    return olena


def _enable_english(salon) -> None:
    salon.enabled_languages = ["uk", "en"]
    salon.save(update_fields=["enabled_languages"])


def _money(result: dict[str, Any]) -> tuple[str, str, str]:
    [item] = result["services"]
    return item["price"], item["deposit"], item["due_at_visit"]


def _local(hour: int) -> str:
    return dt.datetime(2026, 8, 17, hour, tzinfo=dt.timezone(dt.timedelta(hours=4))).isoformat()


# --- list_services ------------------------------------------------------------


def test_list_services_money_follows_a_reply_language_the_salon_has_not_enabled(uk_site, manicure):
    with tenant_context(uk_site.id):
        result = list_services(lang="uk", reply_lang="en")

    assert _money(result) == ("$15.50", "$5", "$10.50")


def test_list_services_money_follows_an_enabled_reply_language(uk_site, manicure):
    _enable_english(uk_site)

    with tenant_context(uk_site.id):
        result = list_services(lang="uk", reply_lang="en")

    assert _money(result) == ("$15.50", "$5", "$10.50")


def test_list_services_without_a_reply_language_uses_the_site_language(uk_site, manicure):
    with tenant_context(uk_site.id):
        result = list_services(lang="uk")

    assert _money(result) == (f"15,50{NBSP}$", f"5{NBSP}$", f"10,50{NBSP}$")


@pytest.mark.parametrize("other", ["de", 5])
def test_list_services_any_other_reply_language_falls_back_to_the_site_language(
    uk_site, manicure, other
):
    with tenant_context(uk_site.id):
        result = list_services(lang="uk", reply_lang=other)

    assert _money(result) == (f"15,50{NBSP}$", f"5{NBSP}$", f"10,50{NBSP}$")


def test_names_still_need_an_enabled_language_while_money_does_not(uk_site, manicure):
    with tenant_context(uk_site.id):
        result = list_services(lang="uk", reply_lang="en")

    [item] = result["services"]
    assert item["name"] == "Манікюр"
    assert item["category"] == "Нігті"
    assert item["price"] == "$15.50"


# --- Times ----------------------------------------------------------------------


def test_working_hours_follow_the_reply_language(uk_site, olena):
    with tenant_context(uk_site.id):
        result = get_specialist_info(lang="uk", reply_lang="en", specialist_id=olena.id)

    [specialist] = result["specialists"]
    assert specialist["working_hours"]["monday"] == [
        {"start": f"9:00{NBSP}AM", "end": f"6:00{NBSP}PM"}
    ]


def test_outside_hours_and_alternative_times_follow_the_reply_language(uk_site, manicure, olena):
    with tenant_context(uk_site.id):
        result = check_availability(
            lang="uk",
            reply_lang="en",
            now=NOW,
            service_id=manicure.id,
            specialist_id=olena.id,
            date_from=MONDAY.isoformat(),
            date_to=MONDAY.isoformat(),
            time_from="18:00",
            time_to="20:00",
        )

    assert result["reason"] == "outside_hours"
    assert result["hours"]["ranges"] == [{"start": f"9:00{NBSP}AM", "end": f"6:00{NBSP}PM"}]
    assert result["hours"]["last_start"] == f"5:00{NBSP}PM"
    alternatives = result["alternatives"]["slots"]
    assert alternatives
    assert set(result["times"]) == set(alternatives)
    assert result["times"][_local(9)] == f"9:00{NBSP}AM"


def test_slot_times_follow_the_reply_language(uk_site, manicure, olena):
    with tenant_context(uk_site.id):
        result = check_availability(
            lang="uk",
            reply_lang="en",
            now=NOW,
            service_id=manicure.id,
            specialist_id=olena.id,
            date_from=MONDAY.isoformat(),
            date_to=MONDAY.isoformat(),
            time_from="09:00",
            time_to="11:00",
        )

    assert result["slots"] == [_local(9), _local(10)]
    assert result["times"] == {_local(9): f"9:00{NBSP}AM", _local(10): f"10:00{NBSP}AM"}


def test_slot_times_without_a_reply_language_use_the_site_language(uk_site, manicure, olena):
    with tenant_context(uk_site.id):
        result = check_availability(
            lang="uk",
            now=NOW,
            service_id=manicure.id,
            specialist_id=olena.id,
            date_from=MONDAY.isoformat(),
            date_to=MONDAY.isoformat(),
            time_from="09:00",
            time_to="11:00",
        )

    assert result["times"] == {_local(9): "09:00", _local(10): "10:00"}


# --- Specs ----------------------------------------------------------------------


def test_the_lang_parameter_says_it_formats_prices_and_times():
    for name in ("list_services", "get_specialist_info", "check_availability"):
        spec, _function = TOOLS[name]
        description = spec.parameters["properties"]["lang"]["description"]
        assert "names, prices and times" in description, name


# --- Orchestrator ---------------------------------------------------------------


def _run(salon, script) -> tuple[MockAssistantProvider, list[dict[str, Any]]]:
    provider = MockAssistantProvider(script)
    with tenant_context(salon.id):
        events = list(
            run_turn(
                session_id=SESSION_ID,
                user_text="How much is a manicure?",
                lang="uk",
                now=NOW,
                provider=provider,
                safety_identifier="5a" * 32,
            )
        )
    return provider, events


def _finish() -> Finish:
    return Finish(input_tokens=1, output_tokens=1)


def test_the_models_lang_reaches_the_price_format(uk_site, manicure):
    provider, _events = _run(
        uk_site,
        [
            [ToolCall(id="call-1", name="list_services", arguments={"lang": "en"}), _finish()],
            [TextDelta(text="A manicure is $15.50."), _finish()],
        ],
    )

    [message] = [m for m in provider.calls[1]["messages"] if m.role == "tool"]
    assert '"price": "$15.50"' in message.content
    assert NBSP not in message.content


def test_the_card_stays_in_the_site_language_after_a_reply_in_english(uk_site, manicure, olena):
    _enable_english(uk_site)

    _provider, events = _run(
        uk_site,
        [
            [ToolCall(id="call-1", name="list_services", arguments={"lang": "en"}), _finish()],
            [
                ToolCall(
                    id="call-2",
                    name="propose_booking",
                    arguments={"service_id": manicure.id, "specialist_id": olena.id},
                ),
                _finish(),
            ],
            [TextDelta(text="Here is a card for a manicure with Olena."), _finish()],
        ],
    )

    [card] = [event["card"] for event in events if event["type"] == "proposal"]
    assert card["service"]["name"] == "Манікюр"
    assert card["specialist"]["name"] == "Олена"
    assert card["price"] == "15.50"
