"""
Stage 19 block F, sub-step F1: the limits on the slot step and the service
duration (docs/DECISIONS.md § "Business rules", "Slot granularity").

- `Salon.slot_granularity_minutes` is one of 5, 10, 15, 20, 30, 60: the DB
  check `salon_slot_granularity_minutes_valid`.
- `Service.duration_minutes` is at least 5 and a multiple of 5: the DB check
  `service_duration_minutes_min_5_multiple_of_5`.
- The service write API answers 400 and Django admin shows a form error, both
  on the field and with a readable message, never a 500.

The DB cases write with .objects.create(), never full_clean(). Each refused
create() runs in its own transaction.atomic() savepoint and asserts the name
of the constraint PostgreSQL reports, so another constraint can't satisfy it
(0 passes Django's own `>= 0` check of a PositiveIntegerField).
"""

import psycopg
import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from catalog.models import Service
from core.tenancy import tenant_context
from tenants.models import Salon
from tests.admin_forms import change_url, form_post_data, rendered_form

pytestmark = pytest.mark.django_db

SLOT_STEP_CONSTRAINT = "salon_slot_granularity_minutes_valid"
DURATION_CONSTRAINT = "service_duration_minutes_min_5_multiple_of_5"

SLOT_STEP_MESSAGE = "The slot step must be 5, 10, 15, 20, 30 or 60 minutes."
DURATION_MESSAGE = "The duration must be at least 5 minutes and a multiple of 5."


def _create_salon(slot_step: int) -> Salon:
    return Salon.objects.create(
        name={"en": "Step Salon"},
        slug=f"step-{slot_step}",
        currency="UAH",
        contact_email="owner@step-salon.example",
        main_language="en",
        enabled_languages=["en"],
        slot_granularity_minutes=slot_step,
    )


def _create_service(salon, category, duration: int) -> Service:
    with tenant_context(salon.id):
        return Service.objects.create(
            salon=salon,
            category=category,
            name={"en": f"Service {duration}"},
            duration_minutes=duration,
            price="100.00",
        )


def _violated_constraint(exc_info) -> str | None:
    cause = exc_info.value.__cause__
    assert isinstance(cause, psycopg.errors.CheckViolation)
    return cause.diag.constraint_name


# --- the database checks ----------------------------------------------------------


def test_db_accepts_every_allowed_slot_step():
    # full_clean() too: validation must not be stricter than the DB check.
    for slot_step in (5, 10, 15, 20, 30, 60):
        salon = _create_salon(slot_step)
        salon.refresh_from_db()
        assert salon.slot_granularity_minutes == slot_step
        salon.full_clean()


@pytest.mark.parametrize("slot_step", [0, 1, 7, 25, 45, 120])
def test_db_check_refuses_another_slot_step(slot_step):
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_salon(slot_step)

    assert _violated_constraint(exc_info) == SLOT_STEP_CONSTRAINT


def test_db_accepts_the_shortest_and_an_odd_multiple_of_5_duration(salon, service_category):
    for duration in (5, 65):
        service = _create_service(salon, service_category, duration)
        with tenant_context(salon.id):
            service.refresh_from_db()
            assert service.duration_minutes == duration
            service.full_clean()


@pytest.mark.parametrize("duration", [0, 1, 4, 62])
def test_db_check_refuses_another_duration(salon, service_category, duration):
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_service(salon, service_category, duration)

    assert _violated_constraint(exc_info) == DURATION_CONSTRAINT


# --- the service write API --------------------------------------------------------


@pytest.fixture
def staff_client(admin_account) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=admin_account)
    return client


def _services_url(salon) -> str:
    return f"/api/v1/salons/{salon.slug}/services/"


def _stored_services(salon) -> list[dict]:
    with tenant_context(salon.id):
        return list(Service.objects.order_by("id").values())


def test_api_create_refuses_a_duration_that_is_not_a_multiple_of_5(
    staff_client, salon, service_category
):
    response = staff_client.post(
        _services_url(salon),
        {
            "category_id": service_category.id,
            "name": {"en": "Pedicure"},
            "duration_minutes": 62,
            "price": "100.00",
        },
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["details"] == {"duration_minutes": [DURATION_MESSAGE]}
    assert _stored_services(salon) == []


def test_api_partial_update_refuses_a_duration_below_5(staff_client, salon, service):
    before = _stored_services(salon)

    # The price in the same request is valid and must not be saved either.
    response = staff_client.patch(
        f"{_services_url(salon)}{service.id}/",
        {"duration_minutes": 0, "price": "650.00"},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["details"] == {"duration_minutes": [DURATION_MESSAGE]}
    assert _stored_services(salon) == before


def test_api_create_and_partial_update_store_a_valid_duration(
    staff_client, salon, service_category
):
    created = staff_client.post(
        _services_url(salon),
        {
            "category_id": service_category.id,
            "name": {"en": "Pedicure"},
            "duration_minutes": 65,
            "price": "100.00",
        },
        format="json",
    )
    assert created.status_code == 201
    assert _stored_services(salon)[0]["duration_minutes"] == 65

    updated = staff_client.patch(
        f"{_services_url(salon)}{created.data['id']}/", {"duration_minutes": 5}, format="json"
    )
    assert updated.status_code == 200
    assert _stored_services(salon)[0]["duration_minutes"] == 5


def test_api_partial_update_without_a_duration_keeps_it(staff_client, salon, service):
    response = staff_client.patch(
        f"{_services_url(salon)}{service.id}/", {"price": "650.00"}, format="json"
    )

    assert response.status_code == 200
    stored = _stored_services(salon)[0]
    assert (str(stored["price"]), stored["duration_minutes"]) == ("650.00", 60)


# --- the admin forms --------------------------------------------------------------


def _assert_admin_refuses(client, superuser, obj, field: str, value: str, message: str) -> None:
    model = type(obj)
    manager = getattr(model, "unscoped_objects", model.objects)
    before = manager.filter(pk=obj.pk).values().get()
    client.force_login(superuser)
    payload = form_post_data(rendered_form(client, change_url(obj)))
    payload[field] = value

    response = client.post(change_url(obj), payload)

    assert response.status_code == 200
    assert response.context["adminform"].form.errors == {field: [message]}
    assert manager.filter(pk=obj.pk).values().get() == before


def test_salon_admin_refuses_another_slot_step_on_the_field(client, superuser, salon):
    _assert_admin_refuses(
        client, superuser, salon, "slot_granularity_minutes", "25", SLOT_STEP_MESSAGE
    )


def test_service_admin_refuses_another_duration_on_the_field(client, superuser, service):
    _assert_admin_refuses(client, superuser, service, "duration_minutes", "62", DURATION_MESSAGE)
