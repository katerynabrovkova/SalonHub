"""
Stage 18 sub-step 1: database CheckConstraints on Salon.main_language and
Salon.enabled_languages (docs/DECISIONS.md § Localization (content)).

Every case calls .objects.create() directly, never full_clean(): that is the
proof the rule holds at the database level, on the write paths that skip
model validation (.create(), bulk_create(), raw SQL). Duplicates have no DB
constraint and are covered by the full_clean tests in
test_tenants_salon_model.py.

Each failing create() runs in its own transaction.atomic() savepoint inside
pytest.raises(IntegrityError): Postgres aborts the surrounding transaction
after an IntegrityError, and pytest-django wraps each test in one. Each case
asserts the constraint name, so a failure from another constraint can't
satisfy it.
"""

import pytest
from django.db import IntegrityError, transaction

from tenants.models import Salon

pytestmark = pytest.mark.django_db


def _create_salon(*, main_language: str, enabled_languages: list[str]) -> Salon:
    return Salon.objects.create(
        name={"en": "Language Salon"},
        slug="language-salon",
        currency="UAH",
        contact_email="owner@language-salon.example",
        main_language=main_language,
        enabled_languages=enabled_languages,
    )


def test_salon_valid_languages_are_saved():
    salon = _create_salon(main_language="en", enabled_languages=["uk", "en"])
    salon.refresh_from_db()

    assert salon.main_language == "en"
    assert salon.enabled_languages == ["uk", "en"]


def test_salon_empty_enabled_languages_rejected():
    # An empty list also breaks salon_main_language_enabled; Postgres checks
    # CHECK constraints in name order, so salon_enabled_languages_not_empty
    # is the one reported.
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_salon(main_language="en", enabled_languages=[])

    assert "salon_enabled_languages_not_empty" in str(exc_info.value)


def test_salon_unsupported_enabled_language_rejected():
    # Main "de" is in the list, so only the supported-codes rule is broken.
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_salon(main_language="de", enabled_languages=["de"])

    assert "salon_enabled_languages_supported" in str(exc_info.value)


def test_salon_main_language_not_enabled_rejected():
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_salon(main_language="uk", enabled_languages=["en"])

    assert "salon_main_language_enabled" in str(exc_info.value)


def test_salon_georgian_and_russian_can_be_enabled_and_main():
    salon = _create_salon(main_language="ka", enabled_languages=["ka", "ru"])
    salon.refresh_from_db()

    assert salon.main_language == "ka"
    assert salon.enabled_languages == ["ka", "ru"]
