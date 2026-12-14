"""
Stage 18 sub-step 3a: Django admin display costs no query per row
(docs/DECISIONS.md § Localization (content), "Django admin display").

Admin names follow the operator languages (uk, ru, en), then the object's own
salon's main language. Reaching that last step reads `obj.salon`, so every
page that renders translatable names must have the salon already joined:
- changelists: Django's automatic `select_related()` (every non-null FK in
  `list_display`, followed recursively);
- add/change form dropdowns: `SalonScopedAdmin.formfield_for_foreignkey`
  joins `salon` on the related model's queryset, which also covers the
  add-form labels "<object> @ <salon>" (Stage 19).

Every row here is named only in `ka`, so display always reaches the
main-language step. Each page is rendered with 1 row, then again after 2
more rows are added (one in a second salon with a different main language),
and the two query counts must be equal. Comparing counts, not a fixed
number, catches exactly a per-row query.
"""

import datetime as dt
import itertools
from collections.abc import Callable

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Customer
from booking.guest_tokens import issue_guest_token
from booking.models import Appointment, AppointmentStatus
from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from payments.models import Payment, PaymentStatus
from reviews.models import Review
from specialists.models import Specialist, SpecialistService
from tenants.models import Salon
from tests.conftest import make_appointment, make_time_off, make_working_hours

pytestmark = pytest.mark.django_db

START = dt.datetime(2026, 9, 1, 10, 0, tzinfo=dt.UTC)
_counter = itertools.count(1)


def _salon(main: str) -> Salon:
    n = next(_counter)
    return Salon.objects.create(
        name={"ka": f"სალონი {n}"},
        slug=f"qc-salon-{n}",
        currency="GEL",
        contact_email=f"owner@qc-salon-{n}.example",
        main_language=main,
        enabled_languages=[main],
    )


def _specialist(salon: Salon) -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(salon=salon, name={"ka": f"სპეც {next(_counter)}"})


def _category(salon: Salon) -> ServiceCategory:
    with tenant_context(salon.id):
        return ServiceCategory.objects.create(salon=salon, name={"ka": f"კატ {next(_counter)}"})


def _service(salon: Salon) -> Service:
    category = _category(salon)
    with tenant_context(salon.id):
        return Service.objects.create(
            salon=salon,
            category=category,
            name={"ka": f"სერვ {next(_counter)}"},
            duration_minutes=30,
            price="100.00",
        )


def _customer(salon: Salon) -> Customer:
    n = next(_counter)
    with tenant_context(salon.id):
        return Customer.objects.create(
            salon=salon, name=f"Customer {n}", email=f"c{n}@example.com", phone="+10000000000"
        )


def _appointment(salon: Salon, status: str = AppointmentStatus.CONFIRMED) -> Appointment:
    return make_appointment(
        salon=salon,
        customer=_customer(salon),
        specialist=_specialist(salon),
        service=_service(salon),
        start=START + dt.timedelta(days=next(_counter)),
        status=status,
    )


# --- One row of each changelist ---------------------------------------------------


def _row_salon(salon: Salon) -> None:
    _salon(salon.main_language)


def _row_category(salon: Salon) -> None:
    _category(salon)


def _row_service(salon: Salon) -> None:
    _service(salon)


def _row_specialist(salon: Salon) -> None:
    _specialist(salon)


def _row_specialist_service(salon: Salon) -> None:
    specialist, service = _specialist(salon), _service(salon)
    with tenant_context(salon.id):
        SpecialistService.objects.create(salon=salon, specialist=specialist, service=service)


def _row_working_hours(salon: Salon) -> None:
    make_working_hours(
        salon=salon,
        specialist=_specialist(salon),
        day_of_week=0,
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )


def _row_time_off(salon: Salon) -> None:
    make_time_off(
        salon=salon,
        specialist=_specialist(salon),
        start_datetime=START,
        end_datetime=START + dt.timedelta(hours=2),
    )


def _row_appointment(salon: Salon) -> None:
    _appointment(salon)


def _row_payment(salon: Salon) -> None:
    appointment = _appointment(salon)
    with tenant_context(salon.id):
        Payment.objects.create(
            salon=salon,
            appointment=appointment,
            amount="20.00",
            currency=salon.currency,
            status=PaymentStatus.SUCCEEDED,
            provider_reference_id=f"ref-{appointment.id}",
        )


def _row_review(salon: Salon) -> None:
    appointment = _appointment(salon, AppointmentStatus.COMPLETED)
    with tenant_context(salon.id):
        Review.objects.create(
            salon=salon,
            appointment=appointment,
            customer=appointment.customer,
            specialist=appointment.specialist,
            rating=5,
            text="",
        )


def _row_guest_token(salon: Salon) -> None:
    appointment = _appointment(salon)
    with tenant_context(salon.id):
        issue_guest_token(appointment)


CHANGELISTS: dict[str, tuple[str, Callable[[Salon], None]]] = {
    "salon": ("/admin/tenants/salon/", _row_salon),
    "category": ("/admin/catalog/servicecategory/", _row_category),
    "service": ("/admin/catalog/service/", _row_service),
    "specialist": ("/admin/specialists/specialist/", _row_specialist),
    "specialist_service": ("/admin/specialists/specialistservice/", _row_specialist_service),
    "working_hours": ("/admin/specialists/workinghours/", _row_working_hours),
    "time_off": ("/admin/specialists/timeoff/", _row_time_off),
    "appointment": ("/admin/booking/appointment/", _row_appointment),
    "payment": ("/admin/payments/payment/", _row_payment),
    "review": ("/admin/reviews/review/", _row_review),
    "guest_token": ("/admin/booking/guestaccesstoken/", _row_guest_token),
}


def _query_count(client, url: str) -> int:
    with CaptureQueriesContext(connection) as queries:
        response = client.get(url)
    assert response.status_code == 200
    return len(queries)


def _assert_no_query_per_row(client, superuser, url_for: Callable[[Salon], str], add_row) -> None:
    ka_salon, en_salon = _salon("ka"), _salon("en")
    add_row(ka_salon)
    client.force_login(superuser)
    # A change page is opened on an object of `ka_salon`, the salon whose
    # rows are added, so its dropdowns (limited to the object's own salon)
    # really grow from one option to two.
    url = url_for(ka_salon)
    # Warm-up render, not measured: the first render of a form fills
    # one-time caches (one query fewer on every later render), which would
    # otherwise hide a per-row query or report one that is not there.
    _query_count(client, url)
    one_row = _query_count(client, url)

    add_row(ka_salon)
    add_row(en_salon)
    three_rows = _query_count(client, url)

    assert three_rows == one_row


@pytest.mark.parametrize("page", list(CHANGELISTS))
def test_changelist_has_no_query_per_row(client, superuser, page):
    url, add_row = CHANGELISTS[page]

    _assert_no_query_per_row(client, superuser, lambda _salon: url, add_row)


# --- Form dropdowns: one option per row -------------------------------------------


def _option_specialist_and_service(salon: Salon) -> None:
    _specialist(salon)
    _service(salon)


# Change pages: the object lives in the salon whose rows are added (see
# _assert_no_query_per_row), so the measured dropdowns list those rows.


def _service_change_page(salon: Salon) -> str:
    return f"/admin/catalog/service/{_service(salon).id}/change/"


def _specialist_service_change_page(salon: Salon) -> str:
    specialist, service = _specialist(salon), _service(salon)
    with tenant_context(salon.id):
        row = SpecialistService.objects.create(salon=salon, specialist=specialist, service=service)
    return f"/admin/specialists/specialistservice/{row.id}/change/"


def _working_hours_change_page(salon: Salon) -> str:
    row = make_working_hours(
        salon=salon,
        specialist=_specialist(salon),
        day_of_week=0,
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )
    return f"/admin/specialists/workinghours/{row.id}/change/"


def _time_off_change_page(salon: Salon) -> str:
    row = make_time_off(
        salon=salon,
        specialist=_specialist(salon),
        start_datetime=START,
        end_datetime=START + dt.timedelta(hours=2),
    )
    return f"/admin/specialists/timeoff/{row.id}/change/"


FORMS: dict[str, tuple[Callable[[Salon], str], Callable[[Salon], None]]] = {
    "service_add_category": (lambda _salon: "/admin/catalog/service/add/", _row_category),
    "specialist_service_add": (
        lambda _salon: "/admin/specialists/specialistservice/add/",
        _option_specialist_and_service,
    ),
    "working_hours_add": (lambda _salon: "/admin/specialists/workinghours/add/", _row_specialist),
    "time_off_add": (lambda _salon: "/admin/specialists/timeoff/add/", _row_specialist),
    "service_change_category": (_service_change_page, _row_category),
    "specialist_service_change": (
        _specialist_service_change_page,
        _option_specialist_and_service,
    ),
    "working_hours_change": (_working_hours_change_page, _row_specialist),
    "time_off_change": (_time_off_change_page, _row_specialist),
}


@pytest.mark.parametrize("form", list(FORMS))
def test_form_dropdown_has_no_query_per_option(client, superuser, form):
    url_for, add_option = FORMS[form]

    _assert_no_query_per_row(client, superuser, url_for, add_option)
