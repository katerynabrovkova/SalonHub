"""
Django admin never deletes a salon (docs/DECISIONS.md § Identity): salons are
paused, not deleted.

The salon here is empty. Rows that other admins refuse to delete, such as an
account, would block the delete by themselves and hide a missing rule.
"""

import pytest

from tenants.models import Salon
from tests.admin_forms import change_url

pytestmark = pytest.mark.django_db

LIST_URL = "/admin/tenants/salon/"


@pytest.fixture
def operator(client, superuser):
    client.force_login(superuser)
    return client


def _delete_url(salon: Salon) -> str:
    return f"{LIST_URL}{salon.pk}/delete/"


def test_delete_page_of_an_empty_salon_is_refused(operator, salon):
    response = operator.get(_delete_url(salon))

    assert response.status_code == 403


def test_posting_the_delete_page_of_an_empty_salon_deletes_nothing(operator, salon):
    response = operator.post(_delete_url(salon), {"post": "yes"})

    assert Salon.objects.filter(pk=salon.pk).exists()
    assert response.status_code == 403


def test_change_page_has_no_delete_button(operator, salon):
    response = operator.get(change_url(salon))

    assert response.status_code == 200
    assert _delete_url(salon) not in response.content.decode()


def test_list_has_no_delete_action_and_ignores_a_posted_one(operator, salon):
    page = operator.get(LIST_URL)
    operator.post(
        LIST_URL,
        {"action": "delete_selected", "index": "0", "_selected_action": salon.pk, "post": "yes"},
    )

    assert Salon.objects.filter(pk=salon.pk).exists()
    assert page.status_code == 200
    assert "delete_selected" not in page.content.decode()
