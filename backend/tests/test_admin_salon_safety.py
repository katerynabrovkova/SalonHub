"""
Stage 19 Django admin safety (docs/DECISIONS.md § Django admin):

- on change forms, dropdowns of tenant-owned rows list only the object's own
  salon's rows, and `salon` itself is read-only (rows never move between
  salons);
- on add forms, each option is labelled "<object> @ <salon>", and saving
  checks that every chosen row belongs to the selected salon, with a field
  error instead of the composite FK's IntegrityError (500);
- that one-salon check lives in TenantScopedModel.clean(), so the salon
  import (full model validation) gets it too.

Isolation cases use two salons; within-salon cases use two rows in one
salon, the expected one with the higher pk.
"""

import datetime as dt
import itertools
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db.models import Model
from django.test import Client

from accounts.models import Account, AccountRole, Customer
from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from notifications.models import Notification, NotificationChannel, NotificationTrigger
from specialists.models import Specialist, SpecialistService, TimeOff, WorkingHours
from tenants.models import FAQItem, Salon
from tests.admin_forms import change_url, form_post_data, rendered_form
from tests.conftest import make_time_off, make_working_hours

pytestmark = pytest.mark.django_db

START = dt.datetime(2026, 9, 1, 10, 0, tzinfo=dt.UTC)
_n = itertools.count(1)

MISMATCH_MESSAGE = "This {field} belongs to a different salon than the one selected."


@pytest.fixture
def admin_client(superuser) -> Client:
    """A logged-in operator whose requests answer 500 instead of raising, so
    a missing check fails on an assertion, not on the IntegrityError."""
    client = Client(raise_request_exception=False)
    client.force_login(superuser)
    return client


# --- Row builders ------------------------------------------------------------------


def _category(salon: Salon) -> ServiceCategory:
    with tenant_context(salon.id):
        return ServiceCategory.objects.create(salon=salon, name={"en": f"Category {next(_n)}"})


def _service(salon: Salon) -> Service:
    category = _category(salon)
    with tenant_context(salon.id):
        return Service.objects.create(
            salon=salon,
            category=category,
            name={"en": f"Service {next(_n)}"},
            duration_minutes=60,
            price="500.00",
        )


def _specialist(salon: Salon) -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(salon=salon, name={"en": f"Specialist {next(_n)}"})


def _specialist_service(salon: Salon) -> SpecialistService:
    specialist, service = _specialist(salon), _service(salon)
    with tenant_context(salon.id):
        return SpecialistService.objects.create(salon=salon, specialist=specialist, service=service)


def _working_hours(salon: Salon) -> WorkingHours:
    return make_working_hours(
        salon=salon,
        specialist=_specialist(salon),
        day_of_week=0,
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )


def _time_off(salon: Salon) -> TimeOff:
    return make_time_off(
        salon=salon,
        specialist=_specialist(salon),
        start_datetime=START,
        end_datetime=START + dt.timedelta(hours=2),
    )


def _faq_item(salon: Salon) -> FAQItem:
    with tenant_context(salon.id):
        return FAQItem.objects.create(salon=salon, question="Parking?", answer="Yes.")


def _customer(salon: Salon) -> Customer:
    n = next(_n)
    with tenant_context(salon.id):
        return Customer.objects.create(
            salon=salon, name=f"Customer {n}", email=f"c{n}@example.com", phone="+10000000000"
        )


def _account(salon: Salon) -> Account:
    with tenant_context(salon.id):
        return Account.objects.create_account(
            salon=salon,
            email=f"staff{next(_n)}@example.com",
            password="a-strong-passw0rd!",
            role=AccountRole.ADMIN,
        )


# --- Add-form payloads: every tenant-owned field defaults to a row of `salon` -----


def _service_payload(salon: Salon, fk: dict[str, int]) -> dict[str, Any]:
    return {
        "salon": str(salon.pk),
        "category": str(fk.get("category") or _category(salon).pk),
        "name": json.dumps({"en": f"Service {next(_n)}"}),
        "duration_minutes": "60",
        "price": "500.00",
        "buffer_minutes": "0",
        "ordering": "0",
        "is_active": "on",
        "_save": "Save",
    }


def _specialist_service_payload(salon: Salon, fk: dict[str, int]) -> dict[str, Any]:
    return {
        "salon": str(salon.pk),
        "specialist": str(fk.get("specialist") or _specialist(salon).pk),
        "service": str(fk.get("service") or _service(salon).pk),
        "_save": "Save",
    }


def _working_hours_payload(salon: Salon, fk: dict[str, int]) -> dict[str, Any]:
    return {
        "salon": str(salon.pk),
        "specialist": str(fk.get("specialist") or _specialist(salon).pk),
        "day_of_week": "0",
        "start_time": "09:00",
        "end_time": "18:00",
        "_save": "Save",
    }


def _time_off_payload(salon: Salon, fk: dict[str, int]) -> dict[str, Any]:
    return {
        "salon": str(salon.pk),
        "specialist": str(fk.get("specialist") or _specialist(salon).pk),
        "start_datetime_0": "2026-09-01",
        "start_datetime_1": "10:00",
        "end_datetime_0": "2026-09-01",
        "end_datetime_1": "12:00",
        "reason": "",
        "_save": "Save",
    }


@dataclass(frozen=True)
class FkCase:
    model: type[Model]
    field: str
    make_related: Callable[[Salon], Model]
    make_object: Callable[[Salon], Model]
    add_payload: Callable[[Salon, dict[str, int]], dict[str, Any]]

    @property
    def add_url(self) -> str:
        meta = self.model._meta
        return f"/admin/{meta.app_label}/{meta.model_name}/add/"


FK_CASES = {
    "service.category": FkCase(Service, "category", _category, _service, _service_payload),
    "specialistservice.specialist": FkCase(
        SpecialistService,
        "specialist",
        _specialist,
        _specialist_service,
        _specialist_service_payload,
    ),
    "specialistservice.service": FkCase(
        SpecialistService, "service", _service, _specialist_service, _specialist_service_payload
    ),
    "workinghours.specialist": FkCase(
        WorkingHours, "specialist", _specialist, _working_hours, _working_hours_payload
    ),
    "timeoff.specialist": FkCase(TimeOff, "specialist", _specialist, _time_off, _time_off_payload),
}

fk_cases = pytest.mark.parametrize("case", list(FK_CASES.values()), ids=list(FK_CASES))


def _reload(obj: Model) -> Any:
    return type(obj).unscoped_objects.get(pk=obj.pk)  # type: ignore[attr-defined]


def _rows_of(model: type[Model]) -> int:
    return model.unscoped_objects.count()  # type: ignore[attr-defined]


# --- Change forms: only the object's own salon's rows -----------------------------


@fk_cases
def test_change_form_dropdown_lists_only_the_objects_salon(admin_client, salon, other_salon, case):
    obj = case.make_object(salon)
    current = getattr(obj, case.field)
    same_salon_row = case.make_related(salon)  # higher pk than `current`
    other_salon_row = case.make_related(other_salon)

    form = rendered_form(admin_client, change_url(obj))

    listed = set(form.fields[case.field].queryset.values_list("pk", flat=True))
    assert listed == {current.pk, same_salon_row.pk}
    assert other_salon_row.pk not in listed


@fk_cases
def test_change_form_rejects_another_salons_row_with_a_field_error(
    admin_client, salon, other_salon, case
):
    obj = case.make_object(salon)
    original_id = getattr(obj, f"{case.field}_id")
    other_salon_row = case.make_related(other_salon)
    data = form_post_data(rendered_form(admin_client, change_url(obj)))
    data[case.field] = str(other_salon_row.pk)

    response = admin_client.post(change_url(obj), data)

    assert response.status_code == 200
    assert case.field in response.context["adminform"].form.errors
    assert getattr(_reload(obj), f"{case.field}_id") == original_id


# --- Add forms: rows labelled with their salon, one-salon check on save ---------


@fk_cases
def test_add_form_labels_each_row_with_its_salon(admin_client, salon, other_salon, case):
    own_row = case.make_related(salon)
    other_salon_row = case.make_related(other_salon)

    form = rendered_form(admin_client, case.add_url)

    field = form.fields[case.field]
    assert field.label_from_instance(own_row) == f"{own_row} @ {salon}"
    assert field.label_from_instance(other_salon_row) == f"{other_salon_row} @ {other_salon}"


@fk_cases
def test_add_form_rejects_a_row_of_another_salon_with_a_field_error(
    admin_client, salon, other_salon, case
):
    other_salon_row = case.make_related(other_salon)
    payload = case.add_payload(salon, {case.field: other_salon_row.pk})
    rows_before = _rows_of(case.model)

    response = admin_client.post(case.add_url, payload)

    assert response.status_code == 200
    errors = response.context["adminform"].form.errors
    assert errors.get(case.field) == [MISMATCH_MESSAGE.format(field=case.field)]
    assert _rows_of(case.model) == rows_before


@fk_cases
def test_add_form_saves_a_row_of_the_selected_salon(admin_client, salon, other_salon, case):
    case.make_related(salon)
    chosen = case.make_related(salon)  # the higher pk of the two
    case.make_related(other_salon)
    payload = case.add_payload(salon, {case.field: chosen.pk})

    response = admin_client.post(case.add_url, payload)

    assert response.status_code == 302, (
        response.context["adminform"].form.errors if response.status_code == 200 else response
    )
    created = case.model.unscoped_objects.order_by("-pk").first()  # type: ignore[attr-defined]
    assert getattr(created, f"{case.field}_id") == chosen.pk
    assert created.salon_id == salon.pk


# --- The check itself is model validation, shared with the salon import ---------


def test_full_clean_rejects_a_foreign_key_to_another_salons_row(salon, other_salon):
    other_salon_category = _category(other_salon)
    service = Service(
        salon=salon,
        category=other_salon_category,
        name={"en": "Manicure"},
        duration_minutes=60,
        price="500.00",
    )

    with tenant_context(salon.id), pytest.raises(ValidationError) as excinfo:
        service.full_clean()

    assert excinfo.value.message_dict.get("category") == [MISMATCH_MESSAGE.format(field="category")]


def test_full_clean_reports_a_key_to_a_missing_row_on_the_field(salon):
    missing_id = 10**9  # no category has this id
    assert not ServiceCategory.unscoped_objects.filter(pk=missing_id).exists()
    service = Service(
        salon=salon,
        category_id=missing_id,
        name={"en": "Manicure"},
        duration_minutes=60,
        price="500.00",
    )

    with tenant_context(salon.id), pytest.raises(ValidationError) as excinfo:
        service.full_clean()

    assert "category" in excinfo.value.message_dict


def test_full_clean_skips_a_null_tenant_owned_key(salon):
    customer = _customer(salon)
    notification = Notification(
        salon=salon,
        appointment=None,  # nullable tenant-owned key: skipped by the one-salon check
        customer=customer,
        channel=NotificationChannel.EMAIL,
        trigger_type=NotificationTrigger.EMAIL_VERIFICATION,
        dedup_key=f"customer:{customer.pk}",
    )

    with tenant_context(salon.id):
        notification.full_clean()


# --- `salon` is read-only on every change form ------------------------------------

EDITABLE_TENANT_OBJECTS: dict[str, Callable[[Salon], Model]] = {
    "servicecategory": _category,
    "service": _service,
    "specialist": _specialist,
    "specialistservice": _specialist_service,
    "workinghours": _working_hours,
    "timeoff": _time_off,
    "faqitem": _faq_item,
    "customer": _customer,
    "account": _account,
}


@pytest.mark.parametrize(
    "make_object", list(EDITABLE_TENANT_OBJECTS.values()), ids=list(EDITABLE_TENANT_OBJECTS)
)
def test_change_form_shows_salon_read_only_and_a_post_cannot_move_the_row(
    admin_client, salon, other_salon, make_object
):
    obj = make_object(salon)
    form = rendered_form(admin_client, change_url(obj))

    assert "salon" not in form.fields

    data = form_post_data(form)
    data["salon"] = str(other_salon.pk)  # smuggled: not a form field
    response = admin_client.post(change_url(obj), data)

    assert response.status_code == 302
    assert _reload(obj).salon_id == salon.pk
