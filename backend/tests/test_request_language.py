"""
Stage 18 sub-step 3a: the request-language rule and the main-language
fallback on every API read that resolves `?lang=` (docs/DECISIONS.md §
Localization (content): "Request language", "Fallback per field", "Read
API").

- A requested language the salon has not enabled is answered as the main
  language; the backend enforces it, not only the frontend.
- A field empty in the resolved language falls back to the salon's main
  language, logging a warning (salon id, model, field, languages; never the
  text); empty in both gives "" and logs nothing.
- The salon's languages come from `request.salon` (set by
  TenantResolutionMiddleware); a read serializer built without a request is
  a programming mistake and raises RuntimeError.

The endpoint test is parametrized over every endpoint that resolves
`?lang=`: the salon's main language is `uk`, `en` is enabled, `ka` is
supported but not enabled, and every name has `uk` and `ka` text. `?lang=ka`
must answer in `uk` everywhere.
"""

import datetime as dt
import logging
from dataclasses import dataclass

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account, AccountRole, Customer
from booking.guest_tokens import issue_guest_token
from booking.models import AppointmentStatus
from catalog.models import Service, ServiceCategory
from catalog.serializers import ServiceCategoryMiniSerializer
from core.tenancy import tenant_context
from reviews.models import Review
from specialists.models import Specialist, SpecialistService
from tenants.models import Salon
from tests.conftest import make_appointment, make_working_hours

pytestmark = pytest.mark.django_db

NOW = dt.datetime(2026, 8, 16, 0, 0, tzinfo=dt.UTC)
MONDAY = dt.date(2026, 8, 17)
AT_TIME = "2026-08-17T09:00:00+03:00"
FUTURE_START = dt.datetime(2026, 9, 1, 10, 0, tzinfo=dt.UTC)
PAST_START = dt.datetime(2026, 6, 1, 10, 0, tzinfo=dt.UTC)


@pytest.fixture(autouse=True)
def _frozen_now(monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: NOW)


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def _salon(*, slug: str, main: str, enabled: list[str]) -> Salon:
    return Salon.objects.create(
        name={"uk": "Салон", "ka": "KA salon", "en": "Salon"} if main == "uk" else {"en": "Salon"},
        slug=slug,
        currency="UAH",
        contact_email=f"owner@{slug}.example",
        main_language=main,
        enabled_languages=enabled,
    )


@dataclass
class World:
    salon: Salon
    category: ServiceCategory
    service: Service
    specialist: Specialist
    account: Account
    guest_appointment_id: int
    guest_token: str


@pytest.fixture
def world() -> World:
    salon = _salon(slug="uk-main", main="uk", enabled=["uk", "en"])
    salon.assistant_starters = [{"uk": "Записатися", "ka": "KA start"}]
    salon.save(update_fields=["assistant_starters"])
    with tenant_context(salon.id):
        category = ServiceCategory.objects.create(
            salon=salon, name={"uk": "Нігті", "ka": "KA nails"}
        )
        service = Service.objects.create(
            salon=salon,
            category=category,
            name={"uk": "Манікюр", "ka": "KA manicure"},
            duration_minutes=60,
            price="500.00",
        )
        specialist = Specialist.objects.create(
            salon=salon,
            name={"uk": "Яна", "ka": "KA Jane"},
            bio={"uk": "Майстриня", "ka": "KA bio"},
        )
        SpecialistService.objects.create(salon=salon, specialist=specialist, service=service)
        account_customer = Customer.objects.create(
            salon=salon, name="Olena", email="olena@example.com", phone="+380000000001"
        )
        account = Account.objects.create_account(
            salon=salon,
            email="olena@example.com",
            password="a-strong-passw0rd!",
            role=AccountRole.CLIENT,
            customer=account_customer,
        )
        guest = Customer.objects.create(
            salon=salon, name="Iryna", email="iryna@example.com", phone="+380000000002"
        )
    make_working_hours(
        salon=salon,
        specialist=specialist,
        day_of_week=MONDAY.weekday(),
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )
    make_appointment(
        salon=salon,
        customer=account_customer,
        specialist=specialist,
        service=service,
        start=FUTURE_START,
    )
    guest_appointment = make_appointment(
        salon=salon,
        customer=guest,
        specialist=specialist,
        service=service,
        start=FUTURE_START + dt.timedelta(days=1),
    )
    reviewed = make_appointment(
        salon=salon,
        customer=account_customer,
        specialist=specialist,
        service=service,
        start=PAST_START,
        status=AppointmentStatus.COMPLETED,
    )
    with tenant_context(salon.id):
        Review.objects.create(
            salon=salon,
            appointment=reviewed,
            customer=account_customer,
            specialist=specialist,
            rating=5,
            text="",
        )
        raw_token, _row = issue_guest_token(guest_appointment)
    return World(
        salon=salon,
        category=category,
        service=service,
        specialist=specialist,
        account=account,
        guest_appointment_id=guest_appointment.id,
        guest_token=raw_token,
    )


def _get(client: APIClient, world: World, path: str, **extra) -> object:
    response = client.get(f"/api/v1/salons/{world.salon.slug}/{path}", {"lang": "ka"}, **extra)
    assert response.status_code == 200, response.content
    return response.json()


# Each case returns the resolved strings the endpoint sent for `?lang=ka`.


def _categories_list(client, world):
    return [_get(client, world, "categories/")["results"][0]["name"]]


def _category_detail(client, world):
    return [_get(client, world, f"categories/{world.category.id}/")["name"]]


def _services_list(client, world):
    row = _get(client, world, "services/")["results"][0]
    return [row["name"], row["category"]["name"]]


def _service_detail(client, world):
    body = _get(client, world, f"services/{world.service.id}/")
    return [body["name"], body["category"]["name"]]


def _specialists_list(client, world):
    return [_get(client, world, "specialists/")["results"][0]["name"]]


def _specialist_detail(client, world):
    body = _get(client, world, f"specialists/{world.specialist.id}/")
    return [body["name"], body["bio"], body["services_detail"][0]["name"]]


def _reviews(client, world):
    group = _get(client, world, "reviews/")[0]
    return [group["specialist"]["name"], group["reviews"][0]["service"]["name"]]


def _specialists_at_time(client, world):
    response = client.get(
        f"/api/v1/salons/{world.salon.slug}/availability/specialists/",
        {"lang": "ka", "service": world.service.id, "datetime": AT_TIME},
    )
    assert response.status_code == 200, response.content
    row = response.json()["specialists"][0]
    return [row["name"], row["bio"]]


def _appointments_mine(client, world):
    client.force_authenticate(user=world.account)
    row = _get(client, world, "appointments/mine/")["results"][0]
    return [row["specialist"]["name"], row["service"]["name"]]


def _guest_detail(client, world):
    body = _get(
        client,
        world,
        f"guest/appointments/{world.guest_appointment_id}/",
        HTTP_X_GUEST_TOKEN=world.guest_token,
    )
    return [body["specialist"]["name"], body["service"]["name"]]


def _salon_info(client, world):
    body = _get(client, world, "")
    return [body["name"], *body["assistant_starters"]]


ENDPOINTS = {
    "categories_list": (_categories_list, ["Нігті"]),
    "category_detail": (_category_detail, ["Нігті"]),
    "services_list": (_services_list, ["Манікюр", "Нігті"]),
    "service_detail": (_service_detail, ["Манікюр", "Нігті"]),
    "specialists_list": (_specialists_list, ["Яна"]),
    "specialist_detail": (_specialist_detail, ["Яна", "Майстриня", "Манікюр"]),
    "reviews": (_reviews, ["Яна", "Манікюр"]),
    "specialists_at_time": (_specialists_at_time, ["Яна", "Майстриня"]),
    "appointments_mine": (_appointments_mine, ["Яна", "Манікюр"]),
    "guest_detail": (_guest_detail, ["Яна", "Манікюр"]),
    "salon_info": (_salon_info, ["Салон", "Записатися"]),
}


@pytest.mark.parametrize("endpoint", list(ENDPOINTS))
def test_a_not_enabled_requested_language_is_answered_as_the_main_language(client, world, endpoint):
    read, expected = ENDPOINTS[endpoint]

    assert read(client, world) == expected


# --- The rule itself, on one endpoint --------------------------------------------


def _category(salon: Salon, name: dict[str, str]) -> ServiceCategory:
    with tenant_context(salon.id):
        return ServiceCategory.objects.create(salon=salon, name=name)


def _category_name(client, salon, category, lang=None) -> str:
    params = {} if lang is None else {"lang": lang}
    response = client.get(f"/api/v1/salons/{salon.slug}/categories/{category.id}/", params)
    assert response.status_code == 200
    return response.json()["name"]


def test_an_enabled_requested_language_is_used(client):
    salon = _salon(slug="uk-main", main="uk", enabled=["uk", "en"])
    category = _category(salon, {"uk": "Нігті", "en": "Nails"})

    assert _category_name(client, salon, category, "en") == "Nails"


def test_an_empty_requested_language_falls_back_to_main_and_logs_a_warning(client, caplog):
    salon = _salon(slug="uk-main", main="uk", enabled=["uk", "en"])
    category = _category(salon, {"uk": "Нігті-секрет"})

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        name = _category_name(client, salon, category, "en")

    assert name == "Нігті-секрет"
    records = [r for r in caplog.records if r.name == "core.i18n"]
    assert len(records) == 1
    message = records[0].getMessage()
    assert f"salon_id={salon.id}" in message
    assert "model=catalog.ServiceCategory" in message
    assert "field=name" in message
    assert "requested=en" in message
    assert "main=uk" in message
    assert "Нігті-секрет" not in message


def test_empty_in_requested_and_main_gives_empty_and_logs_nothing(client, caplog):
    salon = _salon(slug="uk-main", main="uk", enabled=["uk", "en"])
    category = _category(salon, {"ru": "Ногти"})

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        name = _category_name(client, salon, category, "en")

    assert name == ""
    assert [r for r in caplog.records if r.name == "core.i18n"] == []


def test_a_read_serializer_without_a_request_raises(salon):
    category = _category(salon, {"en": "Nails"})

    with pytest.raises(RuntimeError):
        ServiceCategoryMiniSerializer(category).data  # noqa: B018


def test_each_salon_resolves_with_its_own_main_language(client):
    uk_salon = _salon(slug="uk-main", main="uk", enabled=["uk", "en"])
    en_salon = _salon(slug="en-main", main="en", enabled=["en", "uk"])
    name = {"uk": "Нігті", "en": "Nails"}
    uk_category = _category(uk_salon, name)
    en_category = _category(en_salon, name)

    assert _category_name(client, uk_salon, uk_category) == "Нігті"
    assert _category_name(client, en_salon, en_category) == "Nails"
