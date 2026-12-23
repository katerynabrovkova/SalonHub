"""
Django admin: a delete refused because of protected rows names those rows.

Django's delete page shows missing permissions before protected objects. A
protecting row whose own admin is read-only (an appointment, a gallery work)
counts as a missing permission, so the page used to say only "your account
doesn't have permission" and hid the real reason. The explanation is all that
changes: whatever was refused stays refused, and a real missing permission
is still shown when nothing is protected.
"""

import datetime as dt
from typing import Any

import pytest
from django.contrib.auth.models import Permission

from accounts.models import User
from catalog.models import Service
from gallery.models import GalleryItem
from specialists.models import Specialist, WorkingHours
from tests.admin_forms import change_url
from tests.conftest import make_appointment, make_working_hours

pytestmark = pytest.mark.django_db

SERVICE_LIST = "/admin/catalog/service/"
PROTECTED = "would require deleting the following protected related objects"
NO_PERMISSION = "your account doesn't have permission to delete"


@pytest.fixture
def operator(client, superuser):
    client.force_login(superuser)
    return client


@pytest.fixture
def works(salon, service) -> list[GalleryItem]:
    return [GalleryItem.unscoped_objects.create(salon=salon, service=service) for _ in range(2)]


def _delete_url(obj: Any) -> str:
    return f"/admin/{obj._meta.app_label}/{obj._meta.model_name}/{obj.pk}/delete/"


def _link(obj: Any) -> str:
    return f'<a href="{change_url(obj)}">'


def _assert_names_as_the_reason(response: Any, *protected: Any) -> None:
    html = response.content.decode()
    assert response.status_code == 200
    assert NO_PERMISSION not in html
    assert PROTECTED in html
    for obj in protected:
        assert _link(obj) in html


def _stored() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return (
        list(Service.unscoped_objects.order_by("pk").values()),
        list(GalleryItem.unscoped_objects.order_by("pk").values()),
    )


# --- a service with gallery works -------------------------------------------------


def test_delete_page_of_a_service_names_its_works(operator, service, works):
    response = operator.get(_delete_url(service))

    _assert_names_as_the_reason(response, *works)


def test_posting_the_delete_page_of_a_service_with_works_deletes_nothing(operator, service, works):
    before = _stored()

    response = operator.post(_delete_url(service), {"post": "yes"})

    _assert_names_as_the_reason(response, *works)
    assert _stored() == before


def test_confirmed_bulk_delete_of_a_service_with_works_deletes_nothing(operator, service, works):
    before = _stored()

    response = operator.post(
        SERVICE_LIST,
        {
            "action": "delete_selected",
            "index": "0",
            "_selected_action": service.pk,
            "post": "yes",
        },
    )

    _assert_names_as_the_reason(response, *works)
    assert _stored() == before


# --- a real missing permission ----------------------------------------------------


def test_missing_permission_stays_when_nothing_is_protected(client, salon, specialist):
    """Deleting a specialist also deletes her working hours, which this
    operator may not delete; without appointments nothing is protected."""
    hours = make_working_hours(
        salon=salon,
        specialist=specialist,
        day_of_week=0,
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )
    limited = User.objects.create_user(
        email="limited@example.com", password="a-strong-passw0rd!", is_staff=True
    )
    limited.user_permissions.add(Permission.objects.get(codename="delete_specialist"))
    client.force_login(limited)

    page = client.get(_delete_url(specialist))
    html = page.content.decode()
    assert page.status_code == 200
    assert NO_PERMISSION in html
    assert PROTECTED not in html

    response = client.post(_delete_url(specialist), {"post": "yes"})

    assert response.status_code == 403
    assert Specialist.unscoped_objects.filter(pk=specialist.pk).exists()
    assert WorkingHours.unscoped_objects.filter(pk=hours.pk).exists()


# --- the other admins with protected rows -----------------------------------------


@pytest.mark.parametrize("owner", ["specialist", "customer"])
def test_delete_page_names_the_protecting_appointment(
    operator, salon, customer, specialist, service, owner
):
    appointment = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=dt.datetime(2027, 3, 1, 10, 0, tzinfo=dt.UTC),
    )
    obj = {"specialist": specialist, "customer": customer}[owner]

    response = operator.get(_delete_url(obj))

    _assert_names_as_the_reason(response, appointment)
