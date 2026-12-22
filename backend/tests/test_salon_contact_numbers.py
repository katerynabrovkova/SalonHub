"""
Stage 19 block D, sub-step D2a: the salon's contact numbers `Salon.phone`
(existing), `Salon.whatsapp` and `Salon.viber` (docs/DECISIONS.md § "Salon
look", "Contact fields on `Salon`"). Each is optional, `""` when empty, and
otherwise stored in E.164.

- full_clean() turns input with a leading `+` in any spacing into E.164 and
  refuses a number the `phonenumbers` library calls invalid, with the error
  on that field only. Input without a `+` is refused: the model never guesses
  a country.
- The DB checks `salon_phone_format`, `salon_whatsapp_format` and
  `salon_viber_format` allow `""` or the E.164 shape only: `+`, a first digit
  1-9, 8 to 15 digits in all. They check the shape, not validity.
- The Salon admin form (the only write path for these fields in D2a) saves
  E.164 and shows the error on the field.

Every expected value is a literal, printed once by phonenumbers 9.0.45 in the
backend container; no test computes it with the library.

The DB cases write with .objects.create(), never full_clean(): that is the
proof the rule holds at the database level. Each failing create() runs in its
own transaction.atomic() savepoint and asserts the constraint name, so a
failure from another constraint can't satisfy it.

The display format (international) is tested through the email footer in the
three notification email test files, the links in
tests/test_salon_contact_links.py and the profile keys in
tests/test_salon_profile_contact_keys.py.
"""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from tenants.models import Salon
from tests.admin_forms import form_post_data, rendered_form

pytestmark = pytest.mark.django_db

CONTACT_FIELDS = ("phone", "whatsapp", "viber")

# A Georgian mobile and a Kyiv number: input -> E.164, as phonenumbers 9.0.45
# gives it (the Georgian one in three spacings).
NORMALISED = [
    ("+995 555 12 34 56", "+995555123456"),
    ("+995 555 123 456", "+995555123456"),
    ("+995555123456", "+995555123456"),
    ("+380 44 123 4567", "+380441234567"),
]

# In the E.164 shape once the spaces are gone (12, 8 and 12 digits), but
# phonenumbers 9.0.45 says is_valid_number() is False for each: the model
# check is validity, not only the shape.
INVALID_NUMBERS = ["+380 00 000 00 00", "+995 555 12", "+380000000000"]

# No leading "+": phonenumbers would need a default region to read these.
WITHOUT_PLUS = ["995555123456", "380441234567", "0441234567", "0 44 123 4567"]

# Not in the E.164 shape, so the DB check refuses each.
BAD_SHAPES = [
    "+995 555 12 34 56",  # spaces
    "995555123456",  # no "+"
    "+0995555123",  # first digit 0
    "+1234567",  # 7 digits
    "+1234567890123456",  # 16 digits
    "+99555512345a",  # a letter
]

# The DB check's boundaries: empty, 8 and 15 digits (shape only, so these
# need not be real numbers), and a real number.
GOOD_SHAPES = ["", "+12345678", "+123456789012345", "+995555123456"]

ADD_URL = "/admin/tenants/salon/add/"


def _unsaved_salon(**contacts: str) -> Salon:
    return Salon(
        name={"en": "Contact Salon"},
        slug="contact-salon",
        currency="UAH",
        contact_email="owner@contact-salon.example",
        main_language="en",
        enabled_languages=["en"],
        **contacts,
    )


def _create_salon(**contacts: str) -> Salon:
    return Salon.objects.create(
        name={"en": "Contact Salon"},
        slug="contact-salon",
        currency="UAH",
        contact_email="owner@contact-salon.example",
        main_language="en",
        enabled_languages=["en"],
        **contacts,
    )


def _constraint(field: str) -> str:
    return f"salon_{field}_format"


# --- defaults --------------------------------------------------------------------


def test_contact_numbers_default_to_empty_and_empty_passes_full_clean():
    salon = Salon.objects.create(
        name={"en": "Fresh Salon"},
        slug="fresh-salon",
        currency="UAH",
        contact_email="owner@fresh-salon.example",
        main_language="en",
        enabled_languages=["en"],
    )
    salon.refresh_from_db()

    assert (salon.phone, salon.whatsapp, salon.viber) == ("", "", "")
    salon.full_clean()
    assert (salon.phone, salon.whatsapp, salon.viber) == ("", "", "")


# --- full_clean(): normalise, refuse invalid, refuse without "+" ------------------


@pytest.mark.parametrize("field", CONTACT_FIELDS)
def test_full_clean_normalises_input_with_a_plus_to_e164(field):
    for raw, expected in NORMALISED:
        salon = _unsaved_salon(**{field: raw})

        salon.full_clean()
        assert getattr(salon, field) == expected, raw

        salon.save()
        salon.refresh_from_db()
        assert getattr(salon, field) == expected, raw
        salon.delete()


@pytest.mark.parametrize("field", CONTACT_FIELDS)
def test_full_clean_refuses_a_number_phonenumbers_calls_invalid(field):
    for raw in INVALID_NUMBERS:
        salon = _unsaved_salon(**{field: raw})

        with pytest.raises(ValidationError) as exc_info:
            salon.full_clean()

        assert set(exc_info.value.message_dict) == {field}, raw


@pytest.mark.parametrize("field", CONTACT_FIELDS)
def test_full_clean_refuses_a_number_without_a_plus(field):
    for raw in WITHOUT_PLUS:
        salon = _unsaved_salon(**{field: raw})

        with pytest.raises(ValidationError) as exc_info:
            salon.full_clean()

        assert set(exc_info.value.message_dict) == {field}, raw


# --- the database checks ---------------------------------------------------------


@pytest.mark.parametrize("field", CONTACT_FIELDS)
def test_db_check_refuses_a_value_not_in_e164_shape(field):
    for value in BAD_SHAPES:
        with pytest.raises(IntegrityError) as exc_info:
            with transaction.atomic():
                _create_salon(**{field: value})
        assert _constraint(field) in str(exc_info.value), value


@pytest.mark.parametrize("field", CONTACT_FIELDS)
def test_db_check_allows_empty_and_the_e164_shape_boundaries(field):
    # Without this the test would pass before the check exists.
    assert _constraint(field) in {c.name for c in Salon._meta.constraints}

    for value in GOOD_SHAPES:
        salon = _create_salon(**{field: value})
        salon.refresh_from_db()
        assert getattr(salon, field) == value
        salon.delete()


# --- the Salon admin form --------------------------------------------------------


def _admin_add_payload(client) -> dict:
    payload = form_post_data(rendered_form(client, ADD_URL))
    payload.update(
        {
            "name": '{"uk": "Новий салон"}',
            "slug": "new-salon",
            "timezone": "Asia/Tbilisi",
            "currency": "GEL",
            "contact_email": "owner@new-salon.example",
        }
    )
    return payload


def test_salon_admin_saves_the_three_numbers_in_e164(client, superuser):
    client.force_login(superuser)
    payload = _admin_add_payload(client)
    payload.update(
        {
            "phone": "+995 555 12 34 56",
            "whatsapp": "+380 44 123 4567",
            "viber": "+995 555 123 456",
        }
    )

    response = client.post(ADD_URL, payload)

    assert response.status_code == 302
    salon = Salon.objects.get(slug="new-salon")
    assert (salon.phone, salon.whatsapp, salon.viber) == (
        "+995555123456",
        "+380441234567",
        "+995555123456",
    )


def test_salon_admin_shows_an_invalid_number_error_on_its_field(client, superuser):
    client.force_login(superuser)
    payload = _admin_add_payload(client)
    payload.update({"phone": "+995 555 12 34 56", "whatsapp": "+380 00 000 00 00", "viber": ""})

    response = client.post(ADD_URL, payload)

    assert response.status_code == 200
    assert set(response.context["adminform"].form.errors) == {"whatsapp"}
    assert not Salon.objects.filter(slug="new-salon").exists()
