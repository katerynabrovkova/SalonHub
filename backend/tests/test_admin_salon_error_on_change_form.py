"""
Stage 19 block F, sub-step F2: an error on `salon` on an admin change form
(docs/DECISIONS.md § Django admin).

The change form shows `salon` read-only, so it is not a form field, but
TenantBoundModelForm still validates it, to check the per-salon unique
constraints. Django raises ValueError for an error on a field the form does
not have; the form shows such an error at its top instead.
"""

import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from accounts.models import Customer
from catalog.models import ServiceCategory
from tests.admin_forms import change_url, form_post_data, rendered_form

pytestmark = pytest.mark.django_db


def test_change_form_shows_a_salon_error_at_the_top(superuser, service_category, monkeypatch):
    client = Client(raise_request_exception=False)
    client.force_login(superuser)
    url = change_url(service_category)
    data = form_post_data(rendered_form(client, url))
    data["name"] = '{"en": "Renamed"}'

    # What Django's own check of the key does when the salon row is gone.
    def refuse(value, instance):
        raise ValidationError("The salon does not exist.", code="invalid")

    monkeypatch.setattr(ServiceCategory._meta.get_field("salon"), "validate", refuse)
    response = client.post(url, data)

    assert response.status_code == 200
    errors = response.context["adminform"].form.errors
    assert errors == {"__all__": ["The salon does not exist."]}
    stored = ServiceCategory.unscoped_objects.get(pk=service_category.pk)
    assert stored.name == {"en": "Nails"}


def test_customer_change_form_refuses_an_email_repeated_in_the_salon(superuser, salon):
    """The (salon, email) constraint is checked there only because the form
    validates `salon`; without that a guest's repeated email is a 500."""
    client = Client(raise_request_exception=False)
    client.force_login(superuser)
    first, second = (
        Customer.unscoped_objects.create(
            salon=salon, name=name, email=f"{name}@guest.example", phone="+380501112233"
        )
        for name in ("first", "second")
    )
    data = form_post_data(rendered_form(client, change_url(second)))
    data.update(name="renamed", email=first.email)

    response = client.post(change_url(second), data)

    assert response.status_code == 200
    errors = response.context["adminform"].form.errors
    assert errors == {"__all__": ["Customer with this Salon and Email already exists."]}
    second.refresh_from_db()
    assert (second.name, second.email) == ("second", "second@guest.example")
