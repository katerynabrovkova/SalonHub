"""
Stage 19 block D, sub-step D4: the salon's map location (docs/DECISIONS.md §
"Salon look", "Map location").

- `Salon.latitude` DecimalField(max_digits=8, decimal_places=6) and
  `Salon.longitude` DecimalField(max_digits=9, decimal_places=6), both
  null/blank.
- Ranges -90..90 and -180..180: a field validator (the error on that field)
  and a DB check each (`salon_latitude_range`, `salon_longitude_range`).
- Both set or both empty: the DB check `salon_coordinates_both_or_neither`.
- The Salon admin Contacts fieldset has both.

The out-of-range values are ones the column can still hold (8 and 9 digits
with 6 decimals: up to 99.999999 and 999.999999), so the named check fires,
not a numeric overflow. The DB cases write with .objects.create(), never
full_clean(); each failing create() runs in its own transaction.atomic()
savepoint and asserts the constraint name, so a failure from another
constraint can't satisfy it.

Not here: the link builders (tests/test_salon_contact_links.py), the profile
keys (tests/test_salon_profile_contact_keys.py), the seed (no coordinates).
"""

from decimal import Decimal

import pytest
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from tenants.models import Salon
from tests.admin_forms import change_url, form_post_data, rendered_form

pytestmark = pytest.mark.django_db

# (field, value just outside the range, the check that must refuse it).
OUT_OF_RANGE = [
    ("latitude", Decimal("90.000001"), "salon_latitude_range"),
    ("latitude", Decimal("-90.000001"), "salon_latitude_range"),
    ("longitude", Decimal("180.000001"), "salon_longitude_range"),
    ("longitude", Decimal("-180.000001"), "salon_longitude_range"),
]
OUT_OF_RANGE_IDS = ["lat-above", "lat-below", "lng-above", "lng-below"]

# A valid partner for the other coordinate, so only the tested one is wrong.
VALID = {"latitude": Decimal("41.716667"), "longitude": Decimal("44.783333")}

RANGE_ENDS = [
    (Decimal("90.000000"), Decimal("180.000000")),
    (Decimal("-90.000000"), Decimal("-180.000000")),
]


def _create_salon(*, slug: str, **fields) -> Salon:
    return Salon.objects.create(
        name={"en": "Map Salon"},
        slug=slug,
        currency="UAH",
        contact_email=f"owner@{slug}.example",
        main_language="en",
        enabled_languages=["en"],
        **fields,
    )


# --- the database checks ----------------------------------------------------------


def test_db_accepts_the_range_ends_and_no_coordinates():
    for index, (latitude, longitude) in enumerate(RANGE_ENDS):
        salon = _create_salon(slug=f"ends-{index}", latitude=latitude, longitude=longitude)
        salon.refresh_from_db()
        assert (salon.latitude, salon.longitude) == (latitude, longitude)

    salon = _create_salon(slug="no-location")
    salon.refresh_from_db()
    assert (salon.latitude, salon.longitude) == (None, None)


@pytest.mark.parametrize(("field", "value", "constraint"), OUT_OF_RANGE, ids=OUT_OF_RANGE_IDS)
def test_db_check_refuses_an_out_of_range_coordinate(field, value, constraint):
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_salon(slug="out-of-range", **{**VALID, field: value})

    assert constraint in str(exc_info.value)


@pytest.mark.parametrize("field", ["latitude", "longitude"])
def test_db_check_refuses_one_coordinate_without_the_other(field):
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_salon(slug="half-location", **{field: VALID[field]})

    assert "salon_coordinates_both_or_neither" in str(exc_info.value)


# --- the field validators ---------------------------------------------------------


@pytest.mark.parametrize(("field", "value", "constraint"), OUT_OF_RANGE, ids=OUT_OF_RANGE_IDS)
def test_full_clean_refuses_an_out_of_range_coordinate_on_that_field(field, value, constraint):
    salon = _create_salon(slug="validated", **VALID)
    setattr(salon, field, value)

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert set(exc_info.value.message_dict) == {field}


def test_full_clean_accepts_the_range_ends():
    for index, (latitude, longitude) in enumerate(RANGE_ENDS):
        salon = _create_salon(
            slug=f"validated-ends-{index}", latitude=latitude, longitude=longitude
        )
        salon.full_clean()


# --- the admin --------------------------------------------------------------------


def test_salon_admin_contacts_fieldset_has_the_coordinates():
    fieldsets = dict(admin.site._registry[Salon].fieldsets)

    assert {"latitude", "longitude"} <= set(fieldsets["Contacts"]["fields"])


def test_salon_admin_refuses_one_coordinate_with_a_readable_message(client, superuser, salon):
    client.force_login(superuser)
    updated_at = salon.updated_at
    payload = form_post_data(rendered_form(client, change_url(salon)))
    payload["latitude"] = "41.716667"

    response = client.post(change_url(salon), payload)

    assert response.status_code == 200
    assert "Enter both latitude and longitude, or leave both empty." in response.content.decode()
    salon.refresh_from_db()
    assert salon.updated_at == updated_at
