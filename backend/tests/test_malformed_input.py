"""
Malformed input that is not an id filter: a clear answer, never a server
error. (Id filters in query parameters: test_id_query_params.py.)

- A number in a JSON body that Python reads as infinity (1e400) is refused
  where the body is parsed: 400 "parse_error", like any other unreadable body.
  So are NaN, Infinity and more than 100 levels of nesting.
- A NUL character in the salon part of the URL is an unknown salon (404), and
  in ?search= it matches nothing: PostgreSQL text cannot hold it.
- An id the assistant's model sends as text too long for int() is an unknown
  id, and the conversation continues.
"""

import datetime as dt
import json

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account, AccountRole, Customer
from ai_assistant.orchestrator import run_turn
from ai_assistant.providers.base import Finish, TextDelta, ToolCall
from ai_assistant.providers.mock import MockAssistantProvider
from ai_assistant.tools import check_availability, get_specialist_info
from booking.models import Appointment
from catalog.models import Service
from core.tenancy import tenant_context
from tests.conftest import make_working_hours

pytestmark = pytest.mark.django_db

# A Monday; 09:00-18:00 in Kyiv (the salon's time zone) starts at 06:00 UTC.
MONDAY = dt.date(2026, 8, 17)
FIRST_SLOT = "2026-08-17T06:00:00+00:00"
NOW = dt.datetime(2026, 8, 16, 0, 0, tzinfo=dt.UTC)

# Text int() refuses: it converts at most 4300 digits.
TOO_LONG_ID = "9" * 5000
UNKNOWN_ID = 999_999_999

INFINITIES = ["1e400", "-1e400"]


@pytest.fixture
def client() -> APIClient:
    # A server error arrives as a 500 response, as for a real caller.
    return APIClient(raise_request_exception=False)


@pytest.fixture
def bookable(monkeypatch, salon, specialist, service):
    """The first Monday slot can be booked."""
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    make_working_hours(
        salon=salon,
        specialist=specialist,
        day_of_week=MONDAY.weekday(),
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )


def _url(salon, path: str) -> str:
    return f"/api/v1/salons/{salon.slug}/{path}"


def _post_raw(client: APIClient, url: str, body: str):
    """The body exactly as written: json.dumps cannot produce 1e400."""
    return client.post(url, data=body, content_type="application/json")


def _assert_unreadable_body(response) -> None:
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "parse_error"


# --- infinity in a JSON body ------------------------------------------------------


@pytest.mark.parametrize("number", INFINITIES)
def test_infinity_in_a_guest_booking_is_refused(client, salon, specialist, bookable, number):
    body = f"""{{"service": {number}, "specialist": {specialist.id},
        "start_datetime": "{FIRST_SLOT}", "customer_name": "Alice",
        "customer_email": "alice@example.com", "customer_phone": "+380441234567"}}"""

    response = _post_raw(client, _url(salon, "bookings/"), body)

    _assert_unreadable_body(response)
    assert not Appointment.unscoped_objects.exists()
    assert not Customer.unscoped_objects.exists()


@pytest.mark.parametrize("number", INFINITIES)
def test_infinity_in_a_customers_booking_is_refused(client, salon, service, bookable, number):
    with tenant_context(salon.id):
        account = Account.objects.create_account(
            salon=salon,
            email="client@example.com",
            password="a-strong-passw0rd!",
            role=AccountRole.CLIENT,
        )
        account.email_verified_at = NOW
        account.save(update_fields=["email_verified_at"])
    client.force_authenticate(account)
    body = f"""{{"service": {service.id}, "specialist": {number},
        "start_datetime": "{FIRST_SLOT}", "customer_name": "Alice",
        "customer_phone": "+380441234567"}}"""

    response = _post_raw(client, _url(salon, "appointments/"), body)

    _assert_unreadable_body(response)
    assert not Appointment.unscoped_objects.exists()
    assert not Customer.unscoped_objects.exists()


@pytest.mark.parametrize("number", INFINITIES)
def test_infinity_in_a_staff_service_is_refused(client, salon, admin_account, number):
    client.force_authenticate(admin_account)
    body = f"""{{"name": {{"en": "Peeling"}}, "duration_minutes": 30,
        "price": "450.50", "category_id": {number}}}"""

    response = _post_raw(client, _url(salon, "services/"), body)

    _assert_unreadable_body(response)
    assert not Service.unscoped_objects.exists()


@pytest.mark.parametrize("price", ["450.5", "4.505e2"])
def test_an_ordinary_decimal_number_is_still_accepted(
    client, salon, service_category, admin_account, price
):
    client.force_authenticate(admin_account)
    body = f"""{{"name": {{"en": "Peeling"}}, "duration_minutes": 30,
        "price": {price}, "category_id": {service_category.id}}}"""

    response = _post_raw(client, _url(salon, "services/"), body)

    assert response.status_code == 201
    assert str(Service.unscoped_objects.get().price) == "450.50"


@pytest.mark.parametrize("word", ["NaN", "Infinity"])
def test_nan_and_infinity_words_are_refused(client, salon, word):
    # Python's decoder accepts both words, though they are not JSON.
    response = _post_raw(client, _url(salon, "bookings/"), f'{{"service": {word}}}')

    _assert_unreadable_body(response)


# --- nesting limit: 100 levels, the body itself being the first ---------------------


def _post_service(client, salon, category, *, extra: str = "0", description: str = ""):
    """A valid service; the API ignores the unknown field `extra`."""
    body = f"""{{"name": {{"en": "Peeling"}}, "duration_minutes": 30, "price": "450.50",
        "category_id": {category.id}, "description": {{"en": "{description}"}},
        "extra": {extra}}}"""
    return _post_raw(client, _url(salon, "services/"), body)


def test_json_nested_101_levels_is_refused(client, salon, service_category, admin_account):
    client.force_authenticate(admin_account)

    response = _post_service(client, salon, service_category, extra="[" * 100 + "]" * 100)

    _assert_unreadable_body(response)
    assert not Service.unscoped_objects.exists()


def test_json_nested_100_levels_is_accepted(client, salon, service_category, admin_account):
    client.force_authenticate(admin_account)

    response = _post_service(client, salon, service_category, extra="[" * 99 + "]" * 99)

    assert response.status_code == 201


def test_brackets_inside_a_text_value_are_not_nesting(
    client, salon, service_category, admin_account
):
    client.force_authenticate(admin_account)
    text = "[{" * 101

    response = _post_service(client, salon, service_category, description=text)

    assert response.status_code == 201
    assert Service.unscoped_objects.get().description == {"en": text}


# --- deeply nested JSON -----------------------------------------------------------


def test_deeply_nested_json_is_refused(client, salon):
    # Deeper than Python's JSON decoder can go: it raises RecursionError.
    nested = "[" * 100_000 + "]" * 100_000

    response = _post_raw(client, _url(salon, "bookings/"), f'{{"service": {nested}}}')

    _assert_unreadable_body(response)


# --- NUL in the salon part of the URL ---------------------------------------------


@pytest.mark.parametrize("template", ["%00", "{start}%00{end}"], ids=["alone", "inside_the_slug"])
def test_a_nul_character_in_the_salon_url_is_an_unknown_salon(client, salon, template):
    # Without the NUL the second value is a real salon's slug.
    slug = template.format(start=salon.slug[:2], end=salon.slug[2:])

    unknown = client.get("/api/v1/salons/no-such-salon/services/")
    response = client.get(f"/api/v1/salons/{slug}/services/")

    assert unknown.status_code == 404
    assert response.status_code == 404
    assert response.content == unknown.content


# --- NUL in ?search= --------------------------------------------------------------


@pytest.mark.parametrize("path", ["services/", "categories/"])
@pytest.mark.parametrize("template", ["\0", "{start}\0{end}"], ids=["alone", "inside_a_word"])
def test_a_nul_character_in_search_matches_nothing(
    client, salon, service, service_category, path, template
):
    # Without the NUL the second value is the row's whole name.
    word = (service if path == "services/" else service_category).name["en"]
    search = template.format(start=word[:2], end=word[2:])

    response = client.get(_url(salon, path), {"search": search})

    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert response.json()["results"] == []


# --- assistant tools --------------------------------------------------------------


def _availability(salon, *, service_id, specialist_id):
    with tenant_context(salon.id):
        return check_availability(
            lang="en",
            now=NOW,
            service_id=service_id,
            specialist_id=specialist_id,
            date_from=MONDAY.isoformat(),
            date_to=MONDAY.isoformat(),
        )


def _tool_result(tool: str, salon, service, specialist, bad_id):
    if tool == "specialist_info":
        with tenant_context(salon.id):
            return get_specialist_info(lang="en", specialist_id=bad_id)
    if tool == "availability_service":
        return _availability(salon, service_id=bad_id, specialist_id=specialist.id)
    return _availability(salon, service_id=service.id, specialist_id=bad_id)


@pytest.mark.parametrize(
    "tool", ["specialist_info", "availability_service", "availability_specialist"]
)
def test_a_too_long_text_id_is_an_unknown_id_to_the_assistant(
    salon, service, specialist, bookable, tool
):
    unknown = _tool_result(tool, salon, service, specialist, UNKNOWN_ID)
    too_long = _tool_result(tool, salon, service, specialist, TOO_LONG_ID)

    assert unknown == {"error": "not_found"}
    assert too_long == unknown


@pytest.mark.parametrize("prefix", ["", "00"], ids=["plain", "leading_zeros"])
def test_an_id_sent_as_text_still_works_in_the_assistant(salon, specialist, prefix):
    with tenant_context(salon.id):
        result = get_specialist_info(lang="en", specialist_id=f"{prefix}{specialist.id}")

    assert [item["id"] for item in result["specialists"]] == [specialist.id]


def test_the_conversation_continues_after_a_too_long_text_id(salon):
    provider = MockAssistantProvider(
        [
            [
                ToolCall(
                    id="call-1",
                    name="get_specialist_info",
                    arguments={"specialist_id": TOO_LONG_ID},
                ),
                Finish(input_tokens=1, output_tokens=1),
            ],
            [TextDelta(text="I could not find them."), Finish(input_tokens=1, output_tokens=1)],
        ]
    )

    with tenant_context(salon.id):
        events = list(
            run_turn(
                session_id="malformed-input-test-session-0123456789abcdefghijkl",
                user_text="Hello",
                lang="en",
                now=NOW,
                provider=provider,
                safety_identifier="5a" * 32,
            )
        )

    assert events[-2:] == [{"type": "text", "text": "I could not find them."}, {"type": "done"}]
    tool_message = provider.calls[1]["messages"][-1]
    assert json.loads(tool_message.content) == {"error": "not_found"}
