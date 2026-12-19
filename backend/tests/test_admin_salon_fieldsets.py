"""
Stage 19 block C, sub-step C4b: the Salon admin change form grouped into
fieldsets (docs/DECISIONS.md § "Django admin").

The guard: every concrete Salon field except the auto `id` sits in exactly one
fieldset, so a field added to the model later can't silently fall off the
admin page (Django shows only the fields listed in `fieldsets`). A photo field
(`PhotoField`) is never on the form itself (PhotoPreviewAdminMixin leaves its
file input out): it counts as present only through its own read-only
`<field>_preview`, and the raw photo field in a fieldset is an error.
"""

from collections import Counter

import pytest
from django.contrib import admin

from core.fields import PhotoField
from tenants.models import Salon
from tests.admin_forms import form_post_data, rendered_form

pytestmark = pytest.mark.django_db

ADD_URL = "/admin/tenants/salon/add/"


def _salon_admin() -> admin.ModelAdmin:
    return admin.site._registry[Salon]


def _declared_fieldsets() -> list[tuple[str | None, dict]]:
    fieldsets = _salon_admin().fieldsets
    assert fieldsets, "SalonAdmin declares no fieldsets"
    return list(fieldsets)


def _fieldset_entries() -> list[str]:
    names: list[str] = []
    for _title, options in _declared_fieldsets():
        for entry in options["fields"]:
            if isinstance(entry, list | tuple):
                names.extend(entry)
            else:
                names.append(entry)
    return names


def test_every_salon_field_is_in_exactly_one_fieldset():
    concrete = [field for field in Salon._meta.concrete_fields if field.name != "id"]
    photo_fields = {field.name for field in concrete if isinstance(field, PhotoField)}
    expected = {
        f"{field.name}_preview" if field.name in photo_fields else field.name for field in concrete
    }

    entries = _fieldset_entries()

    assert sorted(photo_fields & set(entries)) == [], "a raw photo field sits in a fieldset"
    assert sorted(name for name, count in Counter(entries).items() if count > 1) == [], (
        "a field sits in more than one fieldset"
    )
    assert sorted(expected - set(entries)) == [], "a field is missing from the fieldsets"
    assert sorted(set(entries) - expected) == [], "a fieldset names an unknown field"


def test_salon_fieldsets_have_the_agreed_headings_in_order():
    titles = [title for title, _options in _declared_fieldsets()]

    assert titles == [
        "Basics",
        "Texts",
        "Contacts",
        "Look",
        "Photos",
        "Booking and payments",
        "Assistant",
    ]


def test_salon_add_form_creates_a_salon(client, superuser):
    client.force_login(superuser)
    payload = form_post_data(rendered_form(client, ADD_URL))
    payload.update(
        {
            "name": '{"uk": "Новий салон"}',
            "slug": "new-salon",
            # The zone dropdown has no initial value; a browser sends the
            # option the operator picked.
            "timezone": "Asia/Tbilisi",
            "currency": "GEL",
            "contact_email": "owner@new-salon.example",
        }
    )

    response = client.post(ADD_URL, payload)

    assert response.status_code == 302
    salon = Salon.objects.get(slug="new-salon")
    assert salon.name == {"uk": "Новий салон"}
