"""
The completeness rule for translatable fields (docs/DECISIONS.md §
Localization (content), "Completeness rule"): a translatable field with text
in any language must have text in the salon's main language and in every
enabled language, and must be a dict of supported language codes to strings.
Checked in one shared place (core.translation_completeness, core.i18n), used
by Django admin through each model's clean(), by the staff write serializers,
and later by the Stage 19 import and the owner dashboard.

`core.i18n` is imported as a module and its new helpers are read as
attributes, so a missing helper fails each test on its own instead of the
whole file failing to import.
"""

import json

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import models
from rest_framework.test import APIClient

from accounts.models import Account, AccountRole
from catalog.models import Service, ServiceCategory
from core import i18n
from core.tenancy import tenant_context
from specialists.models import Specialist
from tenants.models import Salon

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


def _make_salon(slug: str, *, main: str, enabled: list[str], **fields) -> Salon:
    fields.setdefault("name", dict.fromkeys(enabled, f"Salon {slug}"))
    return Salon.objects.create(
        slug=slug,
        currency="UAH",
        contact_email=f"owner@{slug}.example",
        main_language=main,
        enabled_languages=enabled,
        **fields,
    )


def _category(salon: Salon, name: dict, **fields) -> ServiceCategory:
    with tenant_context(salon.id):
        return ServiceCategory.objects.create(salon=salon, name=name, **fields)


def _service(salon: Salon, category: ServiceCategory, name: dict, **fields) -> Service:
    with tenant_context(salon.id):
        return Service.objects.create(
            salon=salon,
            category=category,
            name=name,
            duration_minutes=60,
            price="500.00",
            **fields,
        )


def _specialist(salon: Salon, name: dict, bio: dict | None = None, **fields) -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(
            salon=salon, name=name, bio={} if bio is None else bio, **fields
        )


def _full_clean(obj) -> None:
    # A tenant-scoped row's unique checks go through its tenant-scoped
    # manager, so bind the row's salon, as the admin form does
    # (core.admin.TenantBoundModelForm). A Salon has no salon_id.
    salon_id = getattr(obj, "salon_id", None)
    if salon_id is None:
        obj.full_clean()
        return
    with tenant_context(salon_id):
        obj.full_clean()


def _errors(obj) -> dict[str, list[str]]:
    with pytest.raises(ValidationError) as exc_info:
        _full_clean(obj)
    return exc_info.value.message_dict


@pytest.fixture
def en_uk_salon(db) -> Salon:
    return _make_salon("en-uk-salon", main="en", enabled=["en", "uk"])


# --- A. missing_languages: the rule itself --------------------------------------


def test_missing_languages_lists_enabled_languages_without_text_in_enabled_order():
    result = i18n.missing_languages(
        {"en": "Nails"}, main_language="en", enabled_languages=["en", "uk", "ru"]
    )

    assert result == ["uk", "ru"]


@pytest.mark.parametrize("value", [{}, {"en": "", "uk": ""}])
def test_missing_languages_is_empty_when_no_language_has_text(value):
    assert i18n.missing_languages(value, main_language="en", enabled_languages=["en", "uk"]) == []


def test_missing_languages_requires_the_main_language_when_only_another_language_has_text():
    # bella-demo's salon name before the fix: {"en": ...} on a uk-main salon.
    result = i18n.missing_languages(
        {"en": "BellaBeauty"}, main_language="uk", enabled_languages=["uk"]
    )

    assert result == ["uk"]


def test_missing_languages_counts_a_non_string_value_as_no_text():
    result = i18n.missing_languages(
        {"en": "Nails", "uk": 5}, main_language="en", enabled_languages=["en", "uk"]
    )

    assert result == ["uk"]


def test_missing_languages_returns_empty_for_a_non_dict_instead_of_raising():
    assert i18n.missing_languages("Nails", main_language="en", enabled_languages=["en"]) == []


# --- B. translation_shape_error -------------------------------------------------


@pytest.mark.parametrize("value", [{}, {"en": "Nails", "uk": ""}])
def test_shape_error_is_none_for_a_dict_of_supported_codes_to_strings(value):
    assert i18n.translation_shape_error(value) is None


@pytest.mark.parametrize("value", ["Nails", ["Nails"], None])
def test_shape_error_rejects_a_value_that_is_not_a_dict(value):
    assert i18n.translation_shape_error(value) == "Must be an object of language code to text."


def test_shape_error_names_an_unsupported_language_code():
    assert i18n.translation_shape_error({"en": "Nails", "de": "Nägel"}) == (
        "Unsupported language code: 'de'"
    )


def test_shape_error_rejects_a_non_string_text():
    assert i18n.translation_shape_error({"en": 5}) == "Each text must be a string."


# --- C. one object: model clean() -----------------------------------------------


@pytest.mark.parametrize(
    ("kind", "field"),
    [
        ("category", "name"),
        ("service", "name"),
        ("service", "description"),
        ("specialist", "name"),
        ("specialist", "bio"),
    ],
)
def test_full_clean_rejects_a_field_missing_an_enabled_language(en_uk_salon, kind, field):
    category = _category(en_uk_salon, {"en": "Nails", "uk": "Нігті"})
    if kind == "category":
        obj = category
    elif kind == "service":
        obj = _service(en_uk_salon, category, {"en": "Manicure", "uk": "Манікюр"})
    else:
        obj = _specialist(en_uk_salon, {"en": "Anna", "uk": "Анна"}, {"en": "Bio", "uk": "Біо"})
    setattr(obj, field, {"en": "Only English"})

    errors = _errors(obj)

    assert set(errors) == {field}
    assert errors[field] == ["Missing text in: uk."]


def test_full_clean_accepts_objects_complete_in_every_enabled_language(en_uk_salon):
    category = _category(en_uk_salon, {"en": "Nails", "uk": "Нігті"})
    service = _service(en_uk_salon, category, {"en": "Manicure", "uk": "Манікюр"})
    specialist = _specialist(en_uk_salon, {"en": "Anna", "uk": "Анна"})

    for obj in (category, service, specialist):
        _full_clean(obj)


def test_full_clean_accepts_an_empty_description_on_a_two_language_salon(en_uk_salon):
    # A description is optional: {} has no text in any language, so the
    # completeness rule asks for none.
    category = _category(en_uk_salon, {"en": "Nails", "uk": "Нігті"})
    service = _service(en_uk_salon, category, {"en": "Manicure", "uk": "Манікюр"}, description={})

    _full_clean(service)


def test_full_clean_rejects_text_only_in_a_language_other_than_the_main_one(salon):
    # The fixture salon is en / [en]; a uk-only name has no main-language text.
    specialist = _specialist(salon, {"en": "Jane"})
    specialist.name = {"uk": "Джейн"}

    assert _errors(specialist) == {"name": ["Missing text in: en."]}


def test_full_clean_checks_against_the_objects_own_salon(salon, en_uk_salon):
    english_only = {"en": "Nails"}
    in_en_salon = _category(salon, english_only)
    in_en_uk_salon = _category(en_uk_salon, english_only)

    _full_clean(in_en_salon)
    assert _errors(in_en_uk_salon) == {"name": ["Missing text in: uk."]}


@pytest.mark.parametrize(
    ("kind", "field", "value", "message"),
    [
        ("category", "name", "Nails", "Must be an object of language code to text."),
        ("specialist", "bio", {"en": "Bio", "de": "Bio"}, "Unsupported language code: 'de'"),
        ("service", "name", {"en": "Manicure", "uk": 5}, "Each text must be a string."),
    ],
)
def test_full_clean_reports_a_malformed_field_as_a_field_error(
    en_uk_salon, kind, field, value, message
):
    category = _category(en_uk_salon, {"en": "Nails", "uk": "Нігті"})
    if kind == "category":
        obj = category
    elif kind == "service":
        obj = _service(en_uk_salon, category, {"en": "Manicure", "uk": "Манікюр"})
    else:
        obj = _specialist(en_uk_salon, {"en": "Anna", "uk": "Анна"})
    setattr(obj, field, value)

    # Only the shape error: a malformed value is never also checked for gaps.
    assert _errors(obj) == {field: [message]}


@pytest.mark.parametrize("field", ["name", "about"])
def test_salon_full_clean_rejects_its_own_field_missing_an_enabled_language(en_uk_salon, field):
    setattr(en_uk_salon, field, {"en": "Only English"})

    assert _errors(en_uk_salon) == {field: ["Missing text in: uk."]}


def test_salon_full_clean_names_the_starter_missing_a_language(en_uk_salon):
    en_uk_salon.assistant_starters = [
        {"en": "What do you offer?", "uk": "Що у вас є?"},
        {"en": "Book a manicure"},
    ]

    assert _errors(en_uk_salon) == {"assistant_starters": ["Starter 2: missing text in: uk."]}


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "Bella", "Must be an object of language code to text."),
        (
            "about",
            {"en": "About", "uk": "Про нас", "de": "Über"},
            "Unsupported language code: 'de'",
        ),
    ],
)
def test_salon_full_clean_reports_its_own_malformed_field(en_uk_salon, field, value, message):
    setattr(en_uk_salon, field, value)

    assert _errors(en_uk_salon) == {field: [message]}


def test_salon_full_clean_reports_only_the_shape_error_for_a_malformed_starter(en_uk_salon):
    en_uk_salon.assistant_starters = ["Book a manicure"]

    errors = _errors(en_uk_salon)

    assert set(errors) == {"assistant_starters"}
    assert len(errors["assistant_starters"]) == 1


# --- D. the whole salon: enabling a language and every save afterwards -----------


def _enable(salon: Salon, enabled: list[str]) -> dict[str, list[str]]:
    salon.enabled_languages = enabled
    salon.name = dict.fromkeys(enabled, "Salon")
    return _errors(salon)


def test_enabling_a_language_lists_the_row_without_it(salon):
    category = _category(salon, {"en": "Nails", "uk": "Нігті"})
    service = _service(salon, category, {"en": "Manicure"})

    errors = _enable(salon, ["en", "uk"])

    assert errors == {
        "enabled_languages": [f"Service #{service.pk} «Manicure», name: missing text in: uk."]
    }


def test_enabling_a_language_lists_gaps_across_every_translatable_model(salon):
    complete_category = _category(salon, {"en": "Nails", "uk": "Нігті"})
    incomplete_category = _category(salon, {"en": "Brows"})
    _service(salon, complete_category, {"en": "Manicure", "uk": "Манікюр"})
    service = _service(salon, complete_category, {"en": "Pedicure"})
    specialist = _specialist(salon, {"en": "Anna", "uk": "Анна"}, {"en": "Nail artist"})
    assert incomplete_category.pk > complete_category.pk

    errors = _enable(salon, ["en", "uk"])

    assert errors == {
        "enabled_languages": [
            f"ServiceCategory #{incomplete_category.pk} «Brows», name: missing text in: uk.",
            f"Service #{service.pk} «Pedicure», name: missing text in: uk.",
            # The label follows the admin display order (uk, ru, en first).
            f"Specialist #{specialist.pk} «Анна», bio: missing text in: uk.",
        ]
    }


def test_enabling_a_language_lists_a_service_description_without_it(salon):
    category = _category(salon, {"en": "Nails", "uk": "Нігті"})
    service = _service(
        salon, category, {"en": "Manicure", "uk": "Манікюр"}, description={"en": "Soft hands."}
    )

    errors = _enable(salon, ["en", "uk"])

    assert errors == {
        "enabled_languages": [f"Service #{service.pk} «Манікюр», description: missing text in: uk."]
    }


def test_enabling_a_language_includes_inactive_rows(salon):
    category = _category(salon, {"en": "Nails", "uk": "Нігті"})
    inactive = _service(salon, category, {"en": "Old manicure"}, is_active=False)

    errors = _enable(salon, ["en", "uk"])

    assert errors == {
        "enabled_languages": [f"Service #{inactive.pk} «Old manicure», name: missing text in: uk."]
    }


def test_enabling_a_language_ignores_another_salons_rows(salon, other_salon):
    _category(salon, {"en": "Nails", "uk": "Нігті"})
    _category(other_salon, {"en": "Brows"})
    _specialist(other_salon, {"en": "Jane"})

    salon.enabled_languages = ["en", "uk"]
    salon.name = {"en": "Salon", "uk": "Салон"}
    salon.full_clean()


def test_every_salon_save_checks_rows_even_with_one_language(salon):
    # One enabled language, nothing changed on the salon: a row with text
    # only in another language still has no main-language text.
    specialist = _specialist(salon, {"uk": "Джейн"})

    assert _errors(salon) == {
        "enabled_languages": [f"Specialist #{specialist.pk} «Джейн», name: missing text in: en."]
    }


def test_the_list_of_rows_stops_after_20_lines(salon):
    categories = [_category(salon, {"en": f"Category {i}"}) for i in range(22)]

    lines = _enable(salon, ["en", "uk"])["enabled_languages"]

    assert len(lines) == 21
    assert (
        lines[0] == f"ServiceCategory #{categories[0].pk} «Category 0», name: missing text in: uk."
    )
    assert lines[-1] == "…and 2 more."


def test_a_malformed_row_does_not_crash_the_salon_check(salon):
    _category(salon, "Nails")  # written past validation; never possible through admin now

    salon.enabled_languages = ["en", "uk"]
    salon.name = {"en": "Salon", "uk": "Салон"}
    salon.full_clean()


# --- E. Django admin ----------------------------------------------------------------


def _salon_admin_payload(salon: Salon, **overrides) -> dict[str, str]:
    payload = {
        "name": json.dumps(salon.name),
        "slug": salon.slug,
        "about": json.dumps(salon.about),
        "is_active": "on",
        "timezone": salon.timezone,
        "currency": salon.currency,
        "contact_email": salon.contact_email,
        "deposit_percentage": str(salon.deposit_percentage),
        "min_lead_time_hours": str(salon.min_lead_time_hours),
        "max_advance_days": str(salon.max_advance_days),
        "slot_granularity_minutes": str(salon.slot_granularity_minutes),
        "assistant_starters": json.dumps(salon.assistant_starters),
        "phone": salon.phone,
        "address": salon.address,
        "instagram_url": salon.instagram_url,
        "main_language": salon.main_language,
        "enabled_languages": ",".join(salon.enabled_languages),
        "_save": "Save",
    }
    payload.update(overrides)
    return payload


def _form_errors(response) -> dict[str, list[str]]:
    return {key: list(value) for key, value in response.context["adminform"].form.errors.items()}


def test_admin_salon_form_refuses_to_enable_a_language_with_gaps(client, superuser, salon):
    category = _category(salon, {"en": "Nails"})
    client.force_login(superuser)

    response = client.post(
        f"/admin/tenants/salon/{salon.pk}/change/",
        _salon_admin_payload(
            salon, name=json.dumps({"en": "Salon", "uk": "Салон"}), enabled_languages="en,uk"
        ),
    )

    assert response.status_code == 200
    assert _form_errors(response) == {
        "enabled_languages": [f"ServiceCategory #{category.pk} «Nails», name: missing text in: uk."]
    }
    salon.refresh_from_db()
    assert salon.enabled_languages == ["en"]


def test_admin_service_form_refuses_to_drop_an_enabled_language(client, superuser, en_uk_salon):
    category = _category(en_uk_salon, {"en": "Nails", "uk": "Нігті"})
    service = _service(en_uk_salon, category, {"en": "Manicure", "uk": "Манікюр"})
    client.force_login(superuser)

    response = client.post(
        f"/admin/catalog/service/{service.pk}/change/",
        {
            "salon": str(en_uk_salon.id),
            "category": str(category.id),
            "name": json.dumps({"en": "Manicure"}),
            "duration_minutes": "60",
            "price": "500.00",
            "buffer_minutes": "0",
            "ordering": "0",
            "is_active": "on",
            "_save": "Save",
        },
    )

    assert response.status_code == 200
    assert _form_errors(response) == {"name": ["Missing text in: uk."]}
    service.refresh_from_db()
    assert service.name == {"en": "Manicure", "uk": "Манікюр"}


def test_admin_service_form_refuses_a_description_over_600_characters(client, superuser, salon):
    # The DB CheckConstraint, run by the form's validate_constraints() before
    # the save, so the operator sees an error instead of a 500.
    category = _category(salon, {"en": "Nails"})
    service = _service(salon, category, {"en": "Manicure"})
    client.force_login(superuser)

    response = client.post(
        f"/admin/catalog/service/{service.pk}/change/",
        {
            "salon": str(salon.id),
            "category": str(category.id),
            "name": json.dumps({"en": "Manicure"}),
            "description": json.dumps({"en": "x" * 601}),
            "duration_minutes": "60",
            "price": "500.00",
            "buffer_minutes": "0",
            "ordering": "0",
            "is_active": "on",
            "_save": "Save",
        },
    )

    assert response.status_code == 200
    errors = _form_errors(response)
    assert list(errors) == ["__all__"]
    assert "service_description_max_length_600_per_language" in errors["__all__"][0]
    service.refresh_from_db()
    assert service.description == {}


def test_admin_salon_form_enables_a_language_when_everything_has_it(client, superuser, salon):
    _category(salon, {"en": "Nails", "uk": "Нігті"})
    client.force_login(superuser)

    response = client.post(
        f"/admin/tenants/salon/{salon.pk}/change/",
        _salon_admin_payload(
            salon, name=json.dumps({"en": "Salon", "uk": "Салон"}), enabled_languages="en,uk"
        ),
    )

    assert response.status_code == 302
    salon.refresh_from_db()
    assert salon.enabled_languages == ["en", "uk"]


def test_admin_specialist_form_reports_an_emptied_bio_instead_of_crashing(client, superuser, salon):
    client.force_login(superuser)

    response = client.post(
        "/admin/specialists/specialist/add/",
        {
            "salon": str(salon.id),
            "name": json.dumps({"en": "Jane"}),
            "bio": "",
            "is_active": "on",
            "_save": "Save",
        },
    )

    assert response.status_code == 200
    assert _form_errors(response) == {"bio": ["Must be an object of language code to text."]}


# --- F. staff write API -------------------------------------------------------------


def _details(response) -> dict:
    return response.data["error"]["details"]


def _en_uk_staff(api_client, salon: Salon) -> None:
    with tenant_context(salon.id):
        account = Account.objects.create_account(
            salon=salon,
            email="staff@en-uk.example",
            password="a-strong-passw0rd!",
            role=AccountRole.ADMIN,
        )
    api_client.force_authenticate(user=account)


def test_api_create_category_missing_an_enabled_language_returns_400(api_client, en_uk_salon):
    _en_uk_staff(api_client, en_uk_salon)

    response = api_client.post(
        f"/api/v1/salons/{en_uk_salon.slug}/categories/", {"name": {"en": "Nails"}}, format="json"
    )

    assert response.status_code == 400
    assert _details(response) == {"name": ["Missing text in: uk."]}


def test_api_patch_service_dropping_an_enabled_language_returns_400(api_client, en_uk_salon):
    category = _category(en_uk_salon, {"en": "Nails", "uk": "Нігті"})
    service = _service(en_uk_salon, category, {"en": "Manicure", "uk": "Манікюр"})
    _en_uk_staff(api_client, en_uk_salon)

    response = api_client.patch(
        f"/api/v1/salons/{en_uk_salon.slug}/services/{service.pk}/",
        {"name": {"en": "Manicure"}},
        format="json",
    )

    assert response.status_code == 400
    assert _details(response) == {"name": ["Missing text in: uk."]}
    service.refresh_from_db()
    assert service.name == {"en": "Manicure", "uk": "Манікюр"}


def test_api_patch_specialist_bio_missing_an_enabled_language_returns_400(api_client, en_uk_salon):
    specialist = _specialist(en_uk_salon, {"en": "Anna", "uk": "Анна"})
    _en_uk_staff(api_client, en_uk_salon)

    response = api_client.patch(
        f"/api/v1/salons/{en_uk_salon.slug}/specialists/{specialist.pk}/",
        {"bio": {"uk": "Майстриня"}},
        format="json",
    )

    assert response.status_code == 400
    assert _details(response) == {"bio": ["Missing text in: en."]}


def test_api_patch_service_description_missing_an_enabled_language_returns_400(
    api_client, en_uk_salon
):
    category = _category(en_uk_salon, {"en": "Nails", "uk": "Нігті"})
    service = _service(en_uk_salon, category, {"en": "Manicure", "uk": "Манікюр"})
    _en_uk_staff(api_client, en_uk_salon)

    response = api_client.patch(
        f"/api/v1/salons/{en_uk_salon.slug}/services/{service.pk}/",
        {"description": {"en": "Soft hands."}},
        format="json",
    )

    assert response.status_code == 400
    assert _details(response) == {"description": ["Missing text in: uk."]}
    service.refresh_from_db()
    assert service.description == {}


def test_api_create_service_with_a_non_string_text_returns_400(
    api_client, salon, admin_account, service_category
):
    api_client.force_authenticate(user=admin_account)

    response = api_client.post(
        f"/api/v1/salons/{salon.slug}/services/",
        {
            "category_id": service_category.id,
            "name": {"en": 5},
            "duration_minutes": 30,
            "price": "100.00",
        },
        format="json",
    )

    assert response.status_code == 400
    assert _details(response) == {"name": ["Each text must be a string."]}


def test_api_create_specialist_with_text_only_in_another_language_returns_400(
    api_client, salon, admin_account
):
    api_client.force_authenticate(user=admin_account)

    response = api_client.post(
        f"/api/v1/salons/{salon.slug}/specialists/", {"name": {"uk": "Джейн"}}, format="json"
    )

    assert response.status_code == 400
    assert _details(response) == {"name": ["Missing text in: en."]}


# --- G. guard: every translatable JSONField is declared -----------------------------

# JSONFields in the project's models that are deliberately not translatable.
# Empty today: every one is a {lang: text} dict or a list of them.
NOT_TRANSLATABLE_JSON_FIELDS: set[str] = set()


def _project_json_fields() -> set[str]:
    return {
        f"{model._meta.label}.{field.name}"
        for model in apps.get_models()
        if not model.__module__.startswith("django.")
        and not model.__module__.startswith("rest_framework")
        for field in model._meta.get_fields()
        if isinstance(field, models.JSONField)
    }


def _declared_translatable_fields() -> set[str]:
    return {
        f"{model._meta.label}.{name}"
        for model in apps.get_models()
        for name in (
            *getattr(model, "translatable_fields", ()),
            *getattr(model, "translatable_list_fields", ()),
        )
    }


def test_every_json_field_is_declared_translatable_or_exempt():
    # A new JSONField (Stage 19's home page headline, for one) fails this
    # until it is declared on its model, so the completeness check covers it.
    undeclared = (
        _project_json_fields() - _declared_translatable_fields() - NOT_TRANSLATABLE_JSON_FIELDS
    )

    assert undeclared == set()


def test_declared_translatable_fields_are_json_fields_and_never_exempt():
    declared = _declared_translatable_fields()

    assert declared  # the declarations exist at all
    assert declared <= _project_json_fields()
    assert declared.isdisjoint(NOT_TRANSLATABLE_JSON_FIELDS)
