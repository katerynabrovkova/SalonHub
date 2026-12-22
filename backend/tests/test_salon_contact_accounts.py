"""
Stage 19 block D, sub-step D2b: the salon's contact account names
`Salon.telegram`, `Salon.instagram` and `Salon.facebook`, the removal of
`Salon.instagram_url`, and the contact set in the assistant's
get_salon_info (docs/DECISIONS.md § "Salon look", "Contact fields on
`Salon`").

Each name is optional, `""` when empty, stored exactly as given: a field
validator plus a DB check refuse anything else, and the model never
normalises (no lowercasing, no stripping of "@" or a pasted URL; those
normalisers belong to the block F import).

- telegram: 5-32 characters of A-Z a-z 0-9 _, starting with a letter, not
  ending with "_" (salon_telegram_format).
- instagram: 1-30 characters of a-z 0-9 . _, no leading, trailing or double
  dot; uppercase is refused, not lowercased (salon_instagram_format).
- facebook: [A-Za-z0-9.]{5,50}, a numeric page id included
  (salon_facebook_format).

The validator cases go through full_clean() and assert the error is on that
field only. The DB cases write with .objects.create(), never full_clean():
that is the proof the rule holds at the database level. Each failing
create() runs in its own transaction.atomic() savepoint and asserts the
constraint name, so a failure from another constraint can't satisfy it.

Not tested here: the migration's data step (it refuses to run while any
`instagram_url` is non-empty), proven on the dev DB in GREEN. The links are
tested in tests/test_salon_contact_links.py, the profile keys in
tests/test_salon_profile_contact_keys.py.
"""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from ai_assistant.tools import TOOLS, get_salon_info
from core.tenancy import tenant_context
from tenants.models import Salon
from tests.admin_forms import form_post_data, rendered_form

pytestmark = pytest.mark.django_db

ACCOUNT_FIELDS = ("telegram", "instagram", "facebook")

VALID = {
    "telegram": [
        "abcde",  # 5, the minimum
        "a" + "b" * 31,  # 32, the maximum
        "Bella_Demo_2",  # mixed case, digits, an inner "_"
    ],
    "instagram": [
        "a",  # 1, the minimum
        "a" * 30,  # 30, the maximum
        "bella.demo",  # an inner dot
        "_bella_2",  # "_" and digits anywhere
        "2bella",  # a digit first
    ],
    # The numeric page id has its own test below.
    "facebook": [
        "abcde",  # 5, the minimum
        "a" * 50,  # 50, the maximum
        "Bella.Demo.Salon",  # mixed case, dots
    ],
}

INVALID = {
    "telegram": [
        "abcd",  # 4
        "a" * 33,  # 33
        "1bella",  # starts with a digit
        "_bella",  # starts with "_"
        "bella_",  # ends with "_"
        "bella.demo",  # a dot
        "bella-demo",  # a dash
        "bella demo",  # a space
        "белла_демо",  # not A-Z a-z
        "bella_demo\n",  # a trailing newline
    ],
    "instagram": [
        "a" * 31,  # 31
        "Bella.Demo",  # uppercase: refused, not lowercased
        ".bella",  # leading dot
        "bella.",  # trailing dot
        "bella..demo",  # double dot
        "bella-demo",  # a dash
        "bella demo",  # a space
        "белла",  # not a-z
        "bella.demo\n",  # a trailing newline
    ],
    "facebook": [
        "abcd",  # 4
        "a" * 51,  # 51
        "bella_demo",  # "_"
        "bella-demo",  # a dash
        "bella demo",  # a space
        "белла.демо",  # not A-Z a-z
        "BellaDemo\n",  # a trailing newline
    ],
}

# What a salon would paste: a profile URL (with and without the scheme) or an
# "@name". The model refuses each; the import (block F) normalises them.
PASTED = {
    "telegram": ["https://t.me/bella_demo", "t.me/bella_demo", "@bella_demo"],
    "instagram": [
        "https://www.instagram.com/bella.demo/",
        "instagram.com/bella.demo",
        "@bella.demo",
    ],
    "facebook": [
        "https://www.facebook.com/BellaDemo",
        "facebook.com/BellaDemo",
        "@BellaDemo",
    ],
}

NUMERIC_FACEBOOK_PAGE_ID = "100064123456789"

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


def _assert_refused_on_field_and_in_db(field: str, value: str) -> None:
    salon = _unsaved_salon(**{field: value})
    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()
    assert set(exc_info.value.message_dict) == {field}, value

    with pytest.raises(IntegrityError) as db_exc_info:
        with transaction.atomic():
            _create_salon(**{field: value})
    assert _constraint(field) in str(db_exc_info.value), value


# --- the field validators -----------------------------------------------------


@pytest.mark.parametrize("field", ACCOUNT_FIELDS)
def test_full_clean_accepts_valid_names_unchanged(field):
    for value in VALID[field]:
        salon = _unsaved_salon(**{field: value})

        salon.full_clean()

        assert getattr(salon, field) == value


@pytest.mark.parametrize("field", ACCOUNT_FIELDS)
def test_full_clean_refuses_invalid_names_on_that_field(field):
    for value in INVALID[field]:
        salon = _unsaved_salon(**{field: value})

        with pytest.raises(ValidationError) as exc_info:
            salon.full_clean()

        assert set(exc_info.value.message_dict) == {field}, value


# --- the database checks ------------------------------------------------------


@pytest.mark.parametrize("field", ACCOUNT_FIELDS)
def test_db_check_refuses_invalid_names(field):
    for value in INVALID[field]:
        with pytest.raises(IntegrityError) as exc_info:
            with transaction.atomic():
                _create_salon(**{field: value})
        assert _constraint(field) in str(exc_info.value), value


@pytest.mark.parametrize("field", ACCOUNT_FIELDS)
def test_db_check_allows_empty_and_valid_names(field):
    # Without this the test would pass before the check exists.
    assert _constraint(field) in {c.name for c in Salon._meta.constraints}

    for value in ["", *VALID[field]]:
        salon = _create_salon(**{field: value})
        salon.refresh_from_db()
        assert getattr(salon, field) == value
        salon.delete()


# --- both: pasted input, the numeric Facebook id --------------------------------


@pytest.mark.parametrize("field", ACCOUNT_FIELDS)
def test_a_pasted_url_or_at_name_is_refused(field):
    for value in PASTED[field]:
        _assert_refused_on_field_and_in_db(field, value)


def test_facebook_accepts_a_numeric_page_id():
    salon = _unsaved_salon(facebook=NUMERIC_FACEBOOK_PAGE_ID)
    salon.full_clean()

    created = _create_salon(facebook=NUMERIC_FACEBOOK_PAGE_ID)
    created.refresh_from_db()
    assert created.facebook == NUMERIC_FACEBOOK_PAGE_ID


# --- instagram_url is gone ------------------------------------------------------


def test_salon_has_no_instagram_url_field():
    assert "instagram_url" not in {field.name for field in Salon._meta.get_fields()}


# --- the Salon admin form -------------------------------------------------------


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


def test_salon_admin_saves_the_three_account_names(client, superuser):
    client.force_login(superuser)
    payload = _admin_add_payload(client)
    payload.update({"telegram": "bella_demo", "instagram": "bella.demo", "facebook": "BellaDemo"})

    response = client.post(ADD_URL, payload)

    assert response.status_code == 302
    salon = Salon.objects.get(slug="new-salon")
    assert (salon.telegram, salon.instagram, salon.facebook) == (
        "bella_demo",
        "bella.demo",
        "BellaDemo",
    )


def test_salon_admin_shows_an_invalid_name_error_on_its_field(client, superuser):
    client.force_login(superuser)
    payload = _admin_add_payload(client)
    payload.update({"telegram": "bella_demo", "instagram": "Bella.Demo", "facebook": ""})

    response = client.post(ADD_URL, payload)

    assert response.status_code == 200
    assert set(response.context["adminform"].form.errors) == {"instagram"}
    assert not Salon.objects.filter(slug="new-salon").exists()


# --- the assistant's get_salon_info ---------------------------------------------


def test_get_salon_info_returns_every_empty_contact_as_an_empty_string(salon):
    # The convention the tool already had for phone and address: the key is
    # always there, "" when the salon has not filled it.
    with tenant_context(salon.id):
        result = get_salon_info(lang="en")

    contacts = ("phone", "whatsapp", "viber", "telegram", "instagram", "facebook", "address")
    assert {key: result[key] for key in contacts} == dict.fromkeys(contacts, "")
    assert "instagram_url" not in result


def test_get_salon_info_description_names_the_contact_set():
    spec, _function = TOOLS["get_salon_info"]

    description = spec.description.lower()
    for contact in ("phone", "whatsapp", "viber", "telegram", "instagram", "facebook", "address"):
        assert contact in description, contact
