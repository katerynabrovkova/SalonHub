"""
Stage 19 block D, sub-step D3: the salon address and the "how to find us"
hint, both translatable (docs/DECISIONS.md § "Salon look", "Contacts and
specialists on the site" and "The 'how to find us' hint"; § Localization
(content), "Translatable").

- `Salon.address`: a `{lang: text}` dict, `{}` allowed, at most 255
  characters per language (`salon_address_max_length_255_per_language`).
- `Salon.how_to_find_us`: the same, at most 200 per language
  (`salon_how_to_find_us_max_length_200_per_language`).
- Both are declared translatable, so the completeness rule applies.
- The email footer resolves the address in the email language with the
  usual fallback, including the temporary English guard (a ka or ru email is
  built for en, then falls back to the main language).
- The assistant's get_salon_info resolves the address for the language it
  is given, with the same fallback; the tool's how_to_find_us is tested in
  tests/test_ai_assistant_salon_hours_role.py.

The DB cases write with .objects.create(), never full_clean(): that is the
proof the rule holds at the database level. Each failing create() runs in its
own transaction.atomic() savepoint and asserts the constraint name, so a
failure from another constraint can't satisfy it.

Not tested here: the hand-written migration (copy into the main language,
reverse refused while another language has text), proven on the dev DB in
GREEN. The profile keys are tested in
tests/test_salon_profile_contact_keys.py.
"""

import datetime as dt
import json
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import Customer
from ai_assistant.tools import get_salon_info
from core.i18n import SUPPORTED_LANGUAGES
from core.tenancy import tenant_context
from notifications.models import Notification, NotificationTrigger
from notifications.services import _build_message
from payments.models import Payment, PaymentStatus
from tenants.models import Salon
from tests.admin_forms import change_url, form_post_data, rendered_form
from tests.conftest import make_appointment

pytestmark = pytest.mark.django_db

# docs/DECISIONS.md: at most 255 (address) and 200 (how_to_find_us)
# characters per language. Literals, not model constants: they pin the
# decided numbers.
MAX_LENGTH = {"address": 255, "how_to_find_us": 200}
CONSTRAINT = {
    "address": "salon_address_max_length_255_per_language",
    "how_to_find_us": "salon_how_to_find_us_max_length_200_per_language",
}

NOW = dt.datetime(2026, 11, 10, 9, 0, tzinfo=dt.UTC)
START = dt.datetime(2026, 11, 14, 12, 0, tzinfo=dt.UTC)

ADDRESS_EN = "1 Khreshchatyk St, Kyiv"
ADDRESS_UK = "вул. Хрещатик, 1, Київ"
ADDRESS_KA = "ხრეშჩატიკის ქ. 1, კიევი"


def _create_salon(*, slug: str, **fields) -> Salon:
    fields.setdefault("name", {"en": "Address Salon"})
    fields.setdefault("enabled_languages", ["en"])
    return Salon.objects.create(
        slug=slug,
        currency="UAH",
        contact_email=f"owner@{slug}.example",
        main_language="en",
        **fields,
    )


# --- the database checks ----------------------------------------------------------


@pytest.mark.parametrize("field", ["address", "how_to_find_us"])
def test_db_check_limits_each_language(field):
    limit = MAX_LENGTH[field]
    for lang in SUPPORTED_LANGUAGES:
        at_limit = {lang: "x" * limit}
        salon = _create_salon(slug=f"limit-{lang}", **{field: at_limit})
        salon.refresh_from_db()
        assert getattr(salon, field) == at_limit, lang

        with pytest.raises(IntegrityError) as exc_info:
            with transaction.atomic():
                _create_salon(slug=f"limit-{lang}-over", **{field: {lang: "x" * (limit + 1)}})
        assert CONSTRAINT[field] in str(exc_info.value), lang


def test_db_check_counts_characters_not_bytes():
    # 200 Georgian letters are 600 bytes in UTF-8: passing proves the check
    # counts characters.
    hint = {"ka": "ა" * MAX_LENGTH["how_to_find_us"]}

    salon = _create_salon(slug="georgian-hint", how_to_find_us=hint)
    salon.refresh_from_db()

    assert salon.how_to_find_us == hint


# --- the completeness rule --------------------------------------------------------


@pytest.mark.parametrize("field", ["address", "how_to_find_us"])
def test_full_clean_rejects_a_value_missing_an_enabled_language(field):
    salon = _create_salon(
        slug="partly-filled", name={"en": "Salon", "uk": "Салон"}, enabled_languages=["en", "uk"]
    )
    setattr(salon, field, {"en": "Only English"})

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert exc_info.value.message_dict == {field: ["Missing text in: uk."]}


def test_full_clean_accepts_empty_values():
    # Both are optional in the model: {} has no text in any language, so the
    # completeness rule asks for none.
    salon = _create_salon(
        slug="empty-values",
        name={"en": "Salon", "uk": "Салон"},
        enabled_languages=["en", "uk"],
        address={},
        how_to_find_us={},
    )

    salon.full_clean()

    salon.refresh_from_db()
    assert (salon.address, salon.how_to_find_us) == ({}, {})


# --- the email footer ---------------------------------------------------------------


def _footer_contact_line(
    salon, specialist, service, *, lang: str, start: dt.datetime = START
) -> str:
    """The `<address>` line of a BOOKING_CONFIRMED email to a customer whose
    stored language is `lang` (no phone, so the line is the address alone)."""
    with tenant_context(salon.id):
        customer = Customer.objects.create(
            salon=salon,
            name="Olena",
            email=f"olena-{lang}@example.com",
            phone="+380000000001",
            preferred_language=lang,
        )
    appointment = make_appointment(
        salon=salon, customer=customer, specialist=specialist, service=service, start=start
    )
    with tenant_context(salon.id):
        # Read back so the price is the stored Decimal, as in a real build.
        appointment.refresh_from_db()
        Payment.objects.create(
            salon=salon,
            appointment=appointment,
            amount=Decimal("24.00"),
            currency=salon.currency,
            status=PaymentStatus.SUCCEEDED,
            provider_reference_id=f"ref-{appointment.id}",
        )
        notification = Notification.objects.create(
            salon=salon,
            customer=customer,
            appointment=appointment,
            trigger_type=NotificationTrigger.BOOKING_CONFIRMED,
            channel="email",
            dedup_key=f"confirmed:{appointment.id}",
        )
        _subject, body = _build_message(notification, now=NOW)
    # The footer ends: salon name, contact line, last line.
    return body.splitlines()[-2]


@pytest.fixture
def _frozen_now(monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: NOW)


@pytest.mark.usefixtures("_frozen_now")
def test_email_footer_address_is_in_the_email_language(salon, specialist, service):
    salon.name = {"en": "Bella", "uk": "Белла"}
    salon.enabled_languages = ["en", "uk"]
    salon.address = {"en": ADDRESS_EN, "uk": ADDRESS_UK}
    salon.save(update_fields=["name", "enabled_languages", "address"])

    assert _footer_contact_line(salon, specialist, service, lang="uk") == ADDRESS_UK
    assert (
        _footer_contact_line(
            salon, specialist, service, lang="en", start=START + dt.timedelta(hours=2)
        )
        == ADDRESS_EN
    )


@pytest.mark.usefixtures("_frozen_now")
def test_email_footer_address_without_email_texts_resolves_for_en_then_the_main_language(
    salon, specialist, service
):
    """TEMPORARY English guard (docs/DECISIONS.md § Localization (content)):
    a ka email is built for en. The address has ka text but none in en, so
    it falls back to the main language (uk), never to the ka text."""
    salon.name = {"uk": "Белла", "en": "Bella", "ka": "ბელა"}
    salon.main_language = "uk"
    salon.enabled_languages = ["uk", "en", "ka"]
    salon.address = {"uk": ADDRESS_UK, "ka": ADDRESS_KA}
    salon.save(update_fields=["name", "main_language", "enabled_languages", "address"])

    assert _footer_contact_line(salon, specialist, service, lang="ka") == ADDRESS_UK


# --- the assistant ------------------------------------------------------------------


def test_get_salon_info_resolves_the_address(salon):
    salon.name = {"en": "Bella", "uk": "Белла"}
    salon.enabled_languages = ["en", "uk"]
    salon.address = {"en": ADDRESS_EN, "uk": ADDRESS_UK}
    salon.how_to_find_us = {"en": "Second floor", "uk": "Другий поверх"}
    salon.save(update_fields=["name", "enabled_languages", "address", "how_to_find_us"])

    with tenant_context(salon.id):
        result = get_salon_info(lang="uk")

    assert result["address"] == ADDRESS_UK


def test_get_salon_info_address_falls_back_to_the_main_language(salon):
    # Main language en; uk is enabled but the address has no uk text.
    salon.name = {"en": "Bella", "uk": "Белла"}
    salon.enabled_languages = ["en", "uk"]
    salon.address = {"en": ADDRESS_EN}
    salon.save(update_fields=["name", "enabled_languages", "address"])

    with tenant_context(salon.id):
        result = get_salon_info(lang="uk")

    assert result["address"] == ADDRESS_EN


# --- the Salon admin form -----------------------------------------------------------


def test_salon_admin_saves_address_and_how_to_find_us_as_translations(client, superuser, salon):
    client.force_login(superuser)
    payload = form_post_data(rendered_form(client, change_url(salon)))
    payload["address"] = json.dumps({"en": ADDRESS_EN})
    payload["how_to_find_us"] = json.dumps({"en": "Second floor, door on the left"})

    response = client.post(change_url(salon), payload)

    assert response.status_code == 302
    salon.refresh_from_db()
    assert salon.address == {"en": ADDRESS_EN}
    assert salon.how_to_find_us == {"en": "Second floor, door on the left"}
