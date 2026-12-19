"""
Stage 19 block D, sub-step D1: the specialist role, `Specialist.role`
(docs/DECISIONS.md § "Salon look", "Contacts and specialists on the site";
§ Localization (content), "Translatable"): a translatable `{lang: text}`
dict, `{}` allowed in the DB (the import requires it, the model does not),
at most 60 characters per language as a DB check
(`specialist_role_max_length_60_per_language`, built from
SUPPORTED_LANGUAGES), under the completeness rule.

The API: SpecialistWriteSerializer takes the full dict and refuses an
over-long text with a 400 on `role` (with the DB check alone it would be a
500: the exception handler turns only UniqueViolation into a 400).
SpecialistReadSerializer returns it resolved for `?lang=`, `""` when empty,
in the specialists list and detail. Not in the availability specialists
endpoint in Stage 19, and not in the assistant tools in D1.

The DB cases write with .objects.create(), never full_clean(): that is the
proof the rule holds at the database level. Each failing create() runs in its
own transaction.atomic() savepoint and asserts the constraint name, so a
failure from another constraint can't satisfy it.
"""

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from core.i18n import SUPPORTED_LANGUAGES
from core.tenancy import tenant_context
from specialists.models import Specialist, SpecialistService
from tests.conftest import make_working_hours

pytestmark = pytest.mark.django_db

# docs/DECISIONS.md: at most 60 characters per language. A literal, not the
# model constant: this pins the decided number.
ROLE_MAX_LENGTH = 60
CONSTRAINT = "specialist_role_max_length_60_per_language"

# One letter of each language's own script where it has one: a 60-letter
# Georgian text is 180 bytes in UTF-8, so passing it proves the check counts
# characters, not bytes.
LETTER = {"uk": "ї", "ru": "ж", "ka": "ა"}


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def _list_url(salon) -> str:
    return f"/api/v1/salons/{salon.slug}/specialists/"


def _detail_url(salon, specialist) -> str:
    return f"/api/v1/salons/{salon.slug}/specialists/{specialist.id}/"


def _create(salon, *, name: dict[str, str] | None = None, **fields) -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(
            salon=salon, name={"en": "Jane"} if name is None else name, **fields
        )


def _enable(salon, languages: list[str]) -> None:
    # A `?lang=` read needs the language enabled: a language the salon has
    # not enabled is answered as the main language (docs/DECISIONS.md §
    # Localization (content), "Request language").
    salon.enabled_languages = languages
    salon.save(update_fields=["enabled_languages"])


# --- the database check ----------------------------------------------------------


def test_role_db_check_allows_60_characters_and_refuses_61_in_every_language(salon):
    for lang in SUPPORTED_LANGUAGES:
        letter = LETTER.get(lang, "x")

        at_limit = {lang: letter * ROLE_MAX_LENGTH}
        specialist = _create(salon, role=at_limit)
        specialist.refresh_from_db()
        assert specialist.role == at_limit, lang

        with pytest.raises(IntegrityError) as exc_info:
            with transaction.atomic():
                _create(salon, role={lang: letter * (ROLE_MAX_LENGTH + 1)})
        assert CONSTRAINT in str(exc_info.value), lang


def test_empty_role_is_the_default_and_passes_validation(salon):
    _enable(salon, ["en", "uk"])

    bilingual_name = {"en": "Jane", "uk": "Джейн"}
    unset = _create(salon, name=bilingual_name)
    explicit = _create(salon, name=bilingual_name, role={})
    unset.refresh_from_db()
    explicit.refresh_from_db()

    assert unset.role == {}
    assert explicit.role == {}
    # {} has no text in any language, so the completeness rule asks for
    # none: the model allows an empty role, only the import requires one.
    with tenant_context(salon.id):
        explicit.full_clean()


# --- the completeness rule --------------------------------------------------------


def test_full_clean_rejects_a_role_missing_an_enabled_language(salon):
    _enable(salon, ["en", "uk"])
    specialist = _create(salon, name={"en": "Jane", "uk": "Джейн"}, role={"en": "Colourist"})

    with tenant_context(salon.id):
        with pytest.raises(ValidationError) as exc_info:
            specialist.full_clean()

    assert exc_info.value.message_dict == {"role": ["Missing text in: uk."]}


# --- the write API ----------------------------------------------------------------


def test_staff_can_create_a_specialist_with_a_role(client, salon, admin_account):
    client.force_authenticate(user=admin_account)

    response = client.post(
        _list_url(salon),
        {"name": {"en": "Jane"}, "role": {"en": "Stylist, colourist"}},
        format="json",
    )

    assert response.status_code == 201
    with tenant_context(salon.id):
        row = Specialist.objects.get(pk=response.data["id"])
    assert row.role == {"en": "Stylist, colourist"}


def test_a_role_over_60_characters_is_a_400_on_role(client, salon, admin_account, specialist):
    client.force_authenticate(user=admin_account)

    response = client.patch(
        _detail_url(salon, specialist),
        {"role": {"en": "x" * (ROLE_MAX_LENGTH + 1)}},
        format="json",
    )

    assert response.status_code == 400
    assert list(response.data["error"]["details"]) == ["role"]
    with tenant_context(salon.id):
        specialist.refresh_from_db()
    assert specialist.role == {}


# --- the read API -----------------------------------------------------------------


def test_detail_resolves_role_for_the_requested_language(client, salon):
    # Main language en; ka is enabled but has no role text, so it falls back
    # to the main language (docs/DECISIONS.md § Localization (content),
    # "Fallback per field").
    _enable(salon, ["en", "uk", "ka"])
    specialist = _create(salon, role={"en": "Colourist", "uk": "Колористка"})

    en = client.get(_detail_url(salon, specialist), {"lang": "en"})
    uk = client.get(_detail_url(salon, specialist), {"lang": "uk"})
    ka = client.get(_detail_url(salon, specialist), {"lang": "ka"})

    assert en.status_code == uk.status_code == ka.status_code == 200
    assert en.data["role"] == "Colourist"
    assert uk.data["role"] == "Колористка"
    assert ka.data["role"] == "Colourist"


def test_list_resolves_role_for_the_requested_language(client, salon):
    _enable(salon, ["en", "uk", "ka"])
    _create(salon, role={"en": "Colourist", "uk": "Колористка"})

    en = client.get(_list_url(salon), {"lang": "en"})
    uk = client.get(_list_url(salon), {"lang": "uk"})
    ka = client.get(_list_url(salon), {"lang": "ka"})

    assert en.status_code == uk.status_code == ka.status_code == 200
    assert en.data["results"][0]["role"] == "Colourist"
    assert uk.data["results"][0]["role"] == "Колористка"
    assert ka.data["results"][0]["role"] == "Colourist"


def test_role_is_an_empty_string_when_unset(client, salon):
    specialist = _create(salon)

    listed = client.get(_list_url(salon))
    detail = client.get(_detail_url(salon, specialist))

    assert listed.status_code == detail.status_code == 200
    assert listed.data["results"][0]["role"] == ""
    assert detail.data["role"] == ""


# --- not in the availability specialists endpoint ---------------------------------


def test_availability_specialists_endpoint_does_not_return_the_role(
    client, monkeypatch, salon, service
):
    # Frozen a day before the Monday asked about, well inside the salon's
    # lead time and advance window (as in test_availability_specialists_endpoint.py).
    monkeypatch.setattr(timezone, "now", lambda: dt.datetime(2026, 8, 16, 0, 0, tzinfo=dt.UTC))
    specialist = _create(salon, role={"en": "Colourist"})
    with tenant_context(salon.id):
        SpecialistService.objects.create(salon=salon, specialist=specialist, service=service)
    make_working_hours(
        salon=salon,
        specialist=specialist,
        day_of_week=dt.date(2026, 8, 17).weekday(),
        start_time=dt.time(9, 0),
        end_time=dt.time(10, 15),
    )

    response = client.get(
        f"/api/v1/salons/{salon.slug}/availability/specialists/",
        {"service": service.id, "datetime": "2026-08-17T09:00:00+03:00"},
    )

    assert response.status_code == 200
    assert response.data == {"specialists": [{"photo": None, "name": "Jane", "bio": ""}]}
