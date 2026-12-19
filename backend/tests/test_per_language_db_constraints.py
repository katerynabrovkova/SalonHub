"""
Stage 18 sub-step 2: these per-language database constraints cover every
language in SUPPORTED_LANGUAGES (docs/DECISIONS.md § Localization (content),
"Storage"): the `Salon.about` and `Service.description` length checks and the
category and service name uniqueness. Parametrized over SUPPORTED_LANGUAGES,
so a language added to the list without its constraints fails here. The
`Salon.home_headline` length check is tested over every language in
tests/test_salon_home_headline.py.

Every case writes with .objects.create(), never full_clean(): that is the
proof the rule holds at the database level. Each failing create() runs in its
own transaction.atomic() savepoint (Postgres aborts the surrounding
transaction after an IntegrityError) and asserts the constraint name, so a
failure from another constraint can't satisfy it.

test_no_missing_migrations: the constraints are built from
SUPPORTED_LANGUAGES, so changing the list changes the models; this fails
until the migration for that change exists.
"""

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from catalog.models import Service, ServiceCategory
from core.i18n import SUPPORTED_LANGUAGES
from core.tenancy import tenant_context
from tenants.models import SALON_ABOUT_MAX_LENGTH, Salon

pytestmark = pytest.mark.django_db


def _create_salon(*, about: dict[str, str], slug: str = "about-salon") -> Salon:
    return Salon.objects.create(
        name={"en": "About Salon"},
        slug=slug,
        currency="UAH",
        contact_email=f"owner@{slug}.example",
        main_language="en",
        enabled_languages=["en"],
        about=about,
    )


# --- Salon.about length -------------------------------------------------------


@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_salon_about_over_max_length_rejected(lang):
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_salon(about={lang: "x" * (SALON_ABOUT_MAX_LENGTH + 1)})

    assert "salon_about_max_length_2000_per_language" in str(exc_info.value)


def test_salon_about_at_max_length_in_every_language_saved():
    about = {lang: "x" * SALON_ABOUT_MAX_LENGTH for lang in SUPPORTED_LANGUAGES}

    salon = _create_salon(about=about)
    salon.refresh_from_db()

    assert salon.about == about


# --- Service.description length -----------------------------------------------

# docs/DECISIONS.md § Localization (content), "Translatable": 600 characters
# per language, also checked by the write serializer. A literal, not the
# model constant: this pins the decided number.
SERVICE_DESCRIPTION_MAX_LENGTH = 600


def _create_service(salon, category, description: dict[str, str]) -> Service:
    with tenant_context(salon.id):
        return Service.objects.create(
            salon=salon,
            category=category,
            name={"en": "Manicure"},
            duration_minutes=60,
            price="500.00",
            description=description,
        )


@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_service_description_over_max_length_rejected(salon, service_category, lang):
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_service(
                salon, service_category, {lang: "x" * (SERVICE_DESCRIPTION_MAX_LENGTH + 1)}
            )

    assert "service_description_max_length_600_per_language" in str(exc_info.value)


def test_service_description_at_max_length_in_every_language_saved(salon, service_category):
    description = {lang: "x" * SERVICE_DESCRIPTION_MAX_LENGTH for lang in SUPPORTED_LANGUAGES}

    service = _create_service(salon, service_category, description)
    service.refresh_from_db()

    assert service.description == description


# --- Category and service name uniqueness per language ------------------------


@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_category_same_name_in_same_language_rejected(salon, lang):
    with tenant_context(salon.id):
        ServiceCategory.objects.create(salon=salon, name={lang: "Brows"})
        with pytest.raises(IntegrityError) as exc_info:
            with transaction.atomic():
                ServiceCategory.objects.create(salon=salon, name={lang: "Brows"})

    assert f"servicecategory_salon_name_{lang}_uniq" in str(exc_info.value)


@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_service_same_name_in_same_language_rejected(salon, service_category, lang):
    def create() -> Service:
        return Service.objects.create(
            salon=salon,
            category=service_category,
            name={lang: "Brow shaping"},
            duration_minutes=30,
            price="200.00",
        )

    with tenant_context(salon.id):
        create()
        with pytest.raises(IntegrityError) as exc_info:
            with transaction.atomic():
                create()

    assert f"service_salon_name_{lang}_uniq" in str(exc_info.value)


def test_same_ka_and_ru_names_in_two_salons_allowed(salon, other_salon):
    names = {"ka": "წარბები", "ru": "Брови"}
    for each in (salon, other_salon):
        with tenant_context(each.id):
            category = ServiceCategory.objects.create(salon=each, name=names)
            Service.objects.create(
                salon=each,
                category=category,
                name=names,
                duration_minutes=30,
                price="200.00",
            )

    for each in (salon, other_salon):
        with tenant_context(each.id):
            assert ServiceCategory.objects.get().name == names
            assert Service.objects.get().name == names


# --- Models and migrations agree ----------------------------------------------


def test_no_missing_migrations():
    try:
        call_command("makemigrations", check=True, dry_run=True, verbosity=0)
    except SystemExit:
        pytest.fail("The models have changes that are not in a migration.")
