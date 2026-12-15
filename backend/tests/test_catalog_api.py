"""
Catalog API tests (docs/ARCHITECTURE.md § 4, § 13; Stage 4 sub-step 5).
"""

import psycopg
import pytest
from django.db import IntegrityError
from rest_framework.test import APIClient

from catalog.models import Service, ServiceCategory
from catalog.serializers import ServiceCategoryMiniSerializer, ServiceCategoryWriteSerializer
from core.exceptions import exception_handler
from core.tenancy import tenant_context
from specialists.serializers import ServiceMiniSerializer
from tests.conftest import enable_uk, serializer_context

pytestmark = pytest.mark.django_db


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def _category_list_url(salon) -> str:
    return f"/api/v1/salons/{salon.slug}/categories/"


def _category_detail_url(salon, category) -> str:
    return f"/api/v1/salons/{salon.slug}/categories/{category.id}/"


def _service_list_url(salon) -> str:
    return f"/api/v1/salons/{salon.slug}/services/"


def _service_detail_url(salon, service) -> str:
    return f"/api/v1/salons/{salon.slug}/services/{service.id}/"


@pytest.fixture
def other_salon_service_category(other_salon):
    with tenant_context(other_salon.id):
        return ServiceCategory.objects.create(salon=other_salon, name={"en": "Nails"})


@pytest.fixture
def other_salon_service(other_salon, other_salon_service_category):
    with tenant_context(other_salon.id):
        return Service.objects.create(
            salon=other_salon,
            category=other_salon_service_category,
            name={"en": "Foreign Manicure"},
            duration_minutes=60,
            price="500.00",
            buffer_minutes=15,
        )


# --- public reads / write authorization ------------------------------------


def test_guest_can_list_categories_without_auth(client, salon, service_category):
    response = client.get(_category_list_url(salon))

    assert response.status_code == 200
    assert response.data["count"] == 1
    assert response.data["results"][0]["id"] == service_category.id


def test_guest_can_retrieve_a_service_without_auth(client, salon, service):
    response = client.get(_service_detail_url(salon, service))

    assert response.status_code == 200
    assert response.data["id"] == service.id


def test_guest_cannot_create_a_category(client, salon):
    response = client.post(_category_list_url(salon), {"name": "New Cat"})

    assert response.status_code == 401


def test_guest_cannot_create_a_service(client, salon, service_category):
    response = client.post(
        _service_list_url(salon),
        {
            "category_id": service_category.id,
            "name": "New Service",
            "duration_minutes": 30,
            "price": "100.00",
        },
    )

    assert response.status_code == 401


# --- cross-salon staff: no elevated visibility ------------------------------


def test_cross_salon_staff_include_inactive_gets_ordinary_public_result(
    client, salon, other_salon, other_salon_admin_account, service_category
):
    with tenant_context(salon.id):
        ServiceCategory.objects.filter(pk=service_category.pk).update(is_active=False)

    client.force_authenticate(user=other_salon_admin_account)
    response = client.get(_category_list_url(salon) + "?include_inactive=true")

    assert response.status_code == 200
    assert response.data["results"] == []


def test_cross_salon_get_on_service_detail_returns_404_not_the_foreign_service(
    client, salon, other_salon, other_salon_service
):
    # Control: the same id, fetched through its own salon's tenant, succeeds
    # -- proves the id is real and the URL shape is right, so the 404 below
    # can only be tenant isolation, not a typo'd id or path.
    control_response = client.get(_service_detail_url(other_salon, other_salon_service))
    assert control_response.status_code == 200
    assert control_response.data["id"] == other_salon_service.id

    response = client.get(_service_detail_url(salon, other_salon_service))

    assert response.status_code == 404
    body = response.content.decode()
    assert "Foreign Manicure" not in body
    assert "500.00" not in body


# --- soft delete -------------------------------------------------------------


def test_soft_deleted_service_hidden_from_public_but_row_persists(
    client, salon, admin_account, service
):
    client.force_authenticate(user=admin_account)
    delete_response = client.delete(_service_detail_url(salon, service))
    assert delete_response.status_code == 204

    client.force_authenticate(user=None)
    public_response = client.get(_service_detail_url(salon, service))
    assert public_response.status_code == 404

    with tenant_context(salon.id):
        service.refresh_from_db()
    assert service.is_active is False


def test_deleting_category_with_active_services_returns_409(
    client, salon, admin_account, service_category, service
):
    client.force_authenticate(user=admin_account)
    response = client.delete(_category_detail_url(salon, service_category))

    assert response.status_code == 409
    assert response.data["error"]["code"] == "category_has_active_services"
    with tenant_context(salon.id):
        service_category.refresh_from_db()
    assert service_category.is_active is True


def test_deactivate_then_reactivate_round_trip(client, salon, admin_account, service_category):
    client.force_authenticate(user=admin_account)

    delete_response = client.delete(_category_detail_url(salon, service_category))
    assert delete_response.status_code == 204

    hidden = client.get(_category_detail_url(salon, service_category))
    assert hidden.status_code == 404

    reactivate_response = client.patch(
        _category_detail_url(salon, service_category), {"is_active": True}, format="json"
    )
    assert reactivate_response.status_code == 200
    assert reactivate_response.data["is_active"] is True

    visible_again = client.get(_category_detail_url(salon, service_category))
    assert visible_again.status_code == 200


# --- duplicate name: validate_name path and IntegrityError path ------------


def test_duplicate_category_name_returns_400_via_validate_name(
    client, salon, admin_account, service_category
):
    client.force_authenticate(user=admin_account)
    response = client.post(
        _category_list_url(salon), {"name": service_category.name}, format="json"
    )

    assert response.status_code == 400
    assert response.data["error"]["details"]["name"] == [
        "A category with this name already exists."
    ]


def test_race_that_slips_past_validate_name_still_returns_structured_400(
    client, salon, admin_account, service_category, monkeypatch
):
    """
    validate_name is check-then-write and can't close a real concurrent
    race (docs/DECISIONS.md § Stage 4 decisions). Monkeypatching it to a
    no-op simulates "the check somehow didn't fire," so the duplicate
    reaches the real database constraint, and this asserts
    core.exceptions.exception_handler's UniqueViolation branch — not
    validate_name — is what produces the 400.
    """
    monkeypatch.setattr(ServiceCategoryWriteSerializer, "validate_name", lambda self, value: value)
    client.force_authenticate(user=admin_account)

    response = client.post(
        _category_list_url(salon), {"name": service_category.name}, format="json"
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "unique_violation"


def test_unique_violation_is_translated_to_a_structured_400_not_a_500():
    """Unit-level: exercises core.exceptions.exception_handler's branch directly."""
    try:
        try:
            raise psycopg.errors.UniqueViolation("duplicate key value violates unique constraint")
        except psycopg.errors.UniqueViolation as cause:
            raise IntegrityError("duplicate key") from cause
    except IntegrityError as exc:
        response = exception_handler(exc, {})

    assert response is not None
    assert response.status_code == 400
    assert response.data["error"]["code"] == "unique_violation"


# --- Stage 11.5: translatable name read/write contract ---------------------


def test_category_name_resolves_to_requested_language(client, salon, admin_account):
    enable_uk(salon)
    with tenant_context(salon.id):
        category = ServiceCategory.objects.create(
            salon=salon, name={"en": "Haircut", "uk": "Стрижка"}
        )

    uk = client.get(_category_detail_url(salon, category) + "?lang=uk")
    assert uk.status_code == 200
    assert uk.data["name"] == "Стрижка"

    en = client.get(_category_detail_url(salon, category) + "?lang=en")
    assert en.data["name"] == "Haircut"


def test_category_name_falls_back_to_main_language_without_lang_param(client, salon):
    with tenant_context(salon.id):
        category = ServiceCategory.objects.create(
            salon=salon, name={"en": "Haircut", "uk": "Стрижка"}
        )

    response = client.get(_category_detail_url(salon, category))
    assert response.status_code == 200
    assert response.data["name"] == "Haircut"


def test_category_name_has_no_other_language_fallback(client, salon):
    with tenant_context(salon.id):
        category = ServiceCategory.objects.create(salon=salon, name={"uk": "Стрижка"})

    # Requested "en" is the main language and is empty: the result is "",
    # never another filled language (docs/DECISIONS.md § Localization
    # (content), "Fallback per field").
    response = client.get(_category_detail_url(salon, category) + "?lang=en")
    assert response.status_code == 200
    assert response.data["name"] == ""


def test_category_list_resolves_name_per_lang(client, salon):
    enable_uk(salon)
    with tenant_context(salon.id):
        ServiceCategory.objects.create(salon=salon, name={"en": "Haircut", "uk": "Стрижка"})

    response = client.get(_category_list_url(salon) + "?lang=uk")
    assert response.status_code == 200
    assert response.data["results"][0]["name"] == "Стрижка"


def test_create_category_with_unsupported_language_key_returns_400(client, salon, admin_account):
    client.force_authenticate(user=admin_account)
    response = client.post(
        _category_list_url(salon), {"name": {"en": "Beard", "fr": "Barbe"}}, format="json"
    )

    assert response.status_code == 400
    assert "name" in response.data["error"]["details"]


def test_patch_category_with_unsupported_language_key_returns_400(
    client, salon, admin_account, service_category
):
    client.force_authenticate(user=admin_account)
    response = client.patch(
        _category_detail_url(salon, service_category),
        {"name": {"en": "Nails", "fr": "Ongles"}},
        format="json",
    )

    assert response.status_code == 400
    assert "name" in response.data["error"]["details"]


def test_create_category_colliding_on_uk_only_returns_400(client, salon, admin_account):
    with tenant_context(salon.id):
        ServiceCategory.objects.create(salon=salon, name={"en": "Haircut", "uk": "Стрижка"})

    client.force_authenticate(user=admin_account)
    # Different "en", same "uk" -> the per-language check must reject this.
    response = client.post(
        _category_list_url(salon),
        {"name": {"en": "Trim", "uk": "Стрижка"}},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["details"]["name"] == [
        "A category with this name already exists."
    ]


def test_create_category_with_partial_dict_and_no_collision_succeeds(client, salon, admin_account):
    with tenant_context(salon.id):
        ServiceCategory.objects.create(salon=salon, name={"en": "Haircut", "uk": "Стрижка"})

    client.force_authenticate(user=admin_account)
    # Partial: no "uk" key, which the en-only salon doesn't need (the
    # completeness rule asks only for the main and enabled languages).
    response = client.post(_category_list_url(salon), {"name": {"en": "Manicure"}}, format="json")

    assert response.status_code == 201
    assert response.data["name"] == {"en": "Manicure"}


# --- Stage 11.5: Service translatable name + nested category read/write ----


def _make_service(salon, category, name):
    with tenant_context(salon.id):
        return Service.objects.create(
            salon=salon, category=category, name=name, duration_minutes=30, price="100.00"
        )


def _make_category(salon, name):
    with tenant_context(salon.id):
        return ServiceCategory.objects.create(salon=salon, name=name)


def test_service_name_resolves_to_requested_language(client, salon):
    enable_uk(salon)
    category = _make_category(salon, {"en": "Hair"})
    svc = _make_service(salon, category, {"en": "Haircut", "uk": "Стрижка"})

    uk = client.get(_service_detail_url(salon, svc) + "?lang=uk")
    assert uk.status_code == 200
    assert uk.data["name"] == "Стрижка"
    assert client.get(_service_detail_url(salon, svc) + "?lang=en").data["name"] == "Haircut"


def test_service_name_falls_back_to_main_language_without_lang_param(client, salon):
    category = _make_category(salon, {"en": "Hair"})
    svc = _make_service(salon, category, {"en": "Haircut", "uk": "Стрижка"})

    response = client.get(_service_detail_url(salon, svc))
    assert response.status_code == 200
    assert response.data["name"] == "Haircut"


def test_service_list_resolves_name_per_lang(client, salon):
    enable_uk(salon)
    category = _make_category(salon, {"en": "Hair"})
    _make_service(salon, category, {"en": "Haircut", "uk": "Стрижка"})

    response = client.get(_service_list_url(salon) + "?lang=uk")
    assert response.status_code == 200
    assert response.data["results"][0]["name"] == "Стрижка"


def test_service_detail_nested_category_name_resolves_per_lang(client, salon):
    enable_uk(salon)
    category = _make_category(salon, {"en": "Hair", "uk": "Волосся"})
    svc = _make_service(salon, category, {"en": "Haircut", "uk": "Стрижка"})

    uk = client.get(_service_detail_url(salon, svc) + "?lang=uk")
    assert uk.status_code == 200
    assert uk.data["category"]["name"] == "Волосся"
    en = client.get(_service_detail_url(salon, svc) + "?lang=en")
    assert en.data["category"]["name"] == "Hair"


def test_service_list_nested_category_name_resolves_per_lang(client, salon):
    enable_uk(salon)
    category = _make_category(salon, {"en": "Hair", "uk": "Волосся"})
    _make_service(salon, category, {"en": "Haircut", "uk": "Стрижка"})

    response = client.get(_service_list_url(salon) + "?lang=uk")
    assert response.status_code == 200
    assert response.data["results"][0]["category"]["name"] == "Волосся"


def test_create_service_with_unsupported_language_key_returns_400(
    client, salon, admin_account, service_category
):
    client.force_authenticate(user=admin_account)
    response = client.post(
        _service_list_url(salon),
        {
            "category_id": service_category.id,
            "name": {"en": "Wax", "fr": "Cire"},
            "duration_minutes": 30,
            "price": "100.00",
        },
        format="json",
    )

    assert response.status_code == 400
    assert "name" in response.data["error"]["details"]


def test_patch_service_with_unsupported_language_key_returns_400(
    client, salon, admin_account, service
):
    client.force_authenticate(user=admin_account)
    response = client.patch(
        _service_detail_url(salon, service),
        {"name": {"en": "Wax", "fr": "Cire"}},
        format="json",
    )

    assert response.status_code == 400
    assert "name" in response.data["error"]["details"]


def test_create_service_colliding_on_uk_only_returns_400(
    client, salon, admin_account, service_category
):
    _make_service(salon, service_category, {"en": "Haircut", "uk": "Стрижка"})

    client.force_authenticate(user=admin_account)
    # Different "en", same "uk" -> per-language check must reject this.
    response = client.post(
        _service_list_url(salon),
        {
            "category_id": service_category.id,
            "name": {"en": "Trim", "uk": "Стрижка"},
            "duration_minutes": 30,
            "price": "100.00",
        },
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["details"]["name"] == ["A service with this name already exists."]


def test_create_service_with_partial_dict_and_no_collision_succeeds(
    client, salon, admin_account, service_category
):
    _make_service(salon, service_category, {"en": "Haircut", "uk": "Стрижка"})

    client.force_authenticate(user=admin_account)
    response = client.post(
        _service_list_url(salon),
        {
            "category_id": service_category.id,
            # Partial: no "uk" key, as in the ServiceCategory case.
            "name": {"en": "Manicure"},
            "duration_minutes": 30,
            "price": "100.00",
        },
        format="json",
    )

    # POST echoes the write serializer -> raw dict, like the ServiceCategory case.
    assert response.status_code == 201
    assert response.data["name"] == {"en": "Manicure"}


# --- cross-salon FK / server-assigned salon ---------------------------------


def test_posting_a_category_id_from_another_salon_returns_400(
    client, salon, other_salon, admin_account
):
    with tenant_context(other_salon.id):
        foreign_category = ServiceCategory.objects.create(salon=other_salon, name={"en": "Foreign"})

    client.force_authenticate(user=admin_account)
    response = client.post(
        _service_list_url(salon),
        {
            "category_id": foreign_category.id,
            "name": "Cross Salon Service",
            "duration_minutes": 30,
            "price": "100.00",
        },
    )

    assert response.status_code == 400
    assert "category_id" in response.data["error"]["details"]


def test_client_supplied_salon_in_body_is_ignored(client, salon, other_salon, admin_account):
    client.force_authenticate(user=admin_account)
    response = client.post(
        _category_list_url(salon),
        {"name": {"en": "New Cat"}, "salon": other_salon.id},
        format="json",
    )

    assert response.status_code == 201
    assert response.data["salon"] == salon.id


# --- query count / pagination shape -----------------------------------------


def test_service_list_select_related_avoids_n_plus_one(
    client, salon, service_category, django_assert_num_queries
):
    with tenant_context(salon.id):
        for i in range(5):
            Service.objects.create(
                salon=salon,
                category=service_category,
                name={"en": f"Service {i}"},
                duration_minutes=30,
                price="100.00",
            )

    # 1 Salon lookup (TenantResolutionMiddleware) + 1 COUNT (pagination) + 1
    # SELECT with JOIN — verified empirically, not assumed.
    with django_assert_num_queries(3):
        response = client.get(_service_list_url(salon))
    assert response.status_code == 200
    assert response.data["count"] == 5


def test_category_list_query_count(client, salon, django_assert_num_queries):
    with tenant_context(salon.id):
        for i in range(5):
            ServiceCategory.objects.create(salon=salon, name={"en": f"Category {i}"})

    # 1 Salon lookup (TenantResolutionMiddleware) + 1 COUNT (pagination) + 1 SELECT
    with django_assert_num_queries(3):
        response = client.get(_category_list_url(salon))
    assert response.status_code == 200
    assert response.data["count"] == 5


def test_service_list_response_has_paginated_shape(client, salon, service):
    response = client.get(_service_list_url(salon))

    assert response.status_code == 200
    assert set(response.data.keys()) == {"count", "next", "previous", "results"}
    assert response.data["results"][0]["id"] == service.id


# --- Stage 11.5: ?search= against the translatable JSONField name ----------


def test_search_matches_english_name(client, salon):
    _make_category(salon, {"en": "Haircut", "uk": "Стрижка"})

    response = client.get(_category_list_url(salon) + "?search=Haircut")
    assert response.status_code == 200
    assert response.data["count"] == 1


def test_search_matches_ukrainian_name(client, salon):
    _make_category(salon, {"en": "Haircut", "uk": "Стрижка"})

    response = client.get(_category_list_url(salon) + "?search=Стрижка")
    assert response.status_code == 200
    assert response.data["count"] == 1


def test_search_does_not_match_language_keys_or_json_punctuation(client, salon):
    _make_category(salon, {"en": "Haircut", "uk": "Стрижка"})

    for term in ("en", "uk"):
        response = client.get(_category_list_url(salon) + f"?search={term}")
        assert response.status_code == 200
        assert response.data["count"] == 0, f"?search={term} leaked a match"


def test_search_matches_across_service_and_category(client, salon):
    category = _make_category(salon, {"en": "Hair"})
    _make_service(salon, category, {"en": "Deep Tissue", "uk": "Глибокий масаж"})

    response = client.get(_service_list_url(salon) + "?search=Глибокий")
    assert response.status_code == 200
    assert response.data["count"] == 1


# --- Service.description: these tests cover the decided contract (exposed in
# reads, validated on writes, kept out of the mini serializers).


def test_service_description_field_exposed(client, salon, service_category):
    with tenant_context(salon.id):
        service = Service.objects.create(
            salon=salon,
            category=service_category,
            name={"en": "Massage"},
            duration_minutes=60,
            price="500.00",
            description={"en": "A relaxing full-body massage using warm oils."},
        )

    response = client.get(_service_detail_url(salon, service))

    assert response.status_code == 200
    assert response.data["description"] == "A relaxing full-body massage using warm oils."


def test_service_description_field_is_null(client, salon, service):
    response = client.get(_service_detail_url(salon, service))

    assert response.status_code == 200
    assert response.data["description"] is None


def test_service_description_max_length_validation(client, salon, admin_account, service):
    client.force_authenticate(user=admin_account)
    response = client.patch(
        _service_detail_url(salon, service),
        {"description": {"en": "x" * 601}},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["details"] == {
        "description": ["Ensure each text has at most 600 characters."]
    }


# --- Stage 18 sub-step 5: Service.description is translatable ----------------
# docs/DECISIONS.md § Localization (content), "Translatable": a {lang: text}
# dict, read as the resolved string or null when there is none in the
# resolved language; written like `name` (shape, keys, completeness), at most
# 600 characters per language.


def _description_service(salon, category, description) -> Service:
    with tenant_context(salon.id):
        return Service.objects.create(
            salon=salon,
            category=category,
            name={"en": "Hand care"},
            duration_minutes=60,
            price="500.00",
            description=description,
        )


def test_service_description_resolves_for_the_requested_language(client, salon, service_category):
    enable_uk(salon)
    service = _description_service(
        salon, service_category, {"en": "Soft hands.", "uk": "М'які руки."}
    )

    uk = client.get(_service_detail_url(salon, service) + "?lang=uk")
    en = client.get(_service_detail_url(salon, service) + "?lang=en")

    assert uk.data["description"] == "М'які руки."
    assert en.data["description"] == "Soft hands."


def test_service_description_empty_in_the_resolved_language_is_null(
    client, salon, service_category
):
    service = _description_service(salon, service_category, {"en": ""})

    response = client.get(_service_detail_url(salon, service))

    assert response.status_code == 200
    assert response.data["description"] is None


def test_service_description_at_max_length_is_accepted(client, salon, admin_account, service):
    client.force_authenticate(user=admin_account)

    response = client.patch(
        _service_detail_url(salon, service), {"description": {"en": "x" * 600}}, format="json"
    )

    assert response.status_code == 200
    service.refresh_from_db()
    assert service.description == {"en": "x" * 600}


@pytest.mark.parametrize(
    ("description", "message"),
    [
        ({"en": "Soft hands.", "de": "Weiche Hände."}, "Unsupported language code: 'de'"),
        ({"en": 5}, "Each text must be a string."),
        (None, "This field may not be null."),
    ],
    ids=["unsupported_language", "non_string_text", "null"],
)
def test_service_description_invalid_write_returns_400(
    client, salon, admin_account, service, description, message
):
    client.force_authenticate(user=admin_account)

    response = client.patch(
        _service_detail_url(salon, service), {"description": description}, format="json"
    )

    assert response.status_code == 400
    assert response.data["error"]["details"] == {"description": [message]}
    service.refresh_from_db()
    assert service.description == {}


def test_service_created_without_description_stores_an_empty_dict(
    client, salon, admin_account, service_category
):
    client.force_authenticate(user=admin_account)

    response = client.post(
        _service_list_url(salon),
        {
            "category_id": service_category.id,
            "name": {"en": "Pedicure"},
            "duration_minutes": 30,
            "price": "100.00",
        },
        format="json",
    )

    assert response.status_code == 201
    with tenant_context(salon.id):
        assert Service.objects.get(pk=response.data["id"]).description == {}


# --- Categories have no photo (Stage 19, docs/DECISIONS.md § Salon onboarding,
# "Photo storage and processing"): no `photo` in reads, and a `photo` sent
# in a write is ignored (DRF drops unknown keys) and never stored.


def _stored_category_photo(salon, category_id):
    """The row's `photo` column as stored, or None once the column is gone."""
    with tenant_context(salon.id):
        return ServiceCategory.objects.filter(pk=category_id).values()[0].get("photo")


def test_category_list_has_no_photo_key(client, salon, service_category):
    response = client.get(_category_list_url(salon))

    assert response.status_code == 200
    assert response.data["results"][0]["id"] == service_category.id
    assert "photo" not in response.data["results"][0]


def test_category_detail_has_no_photo_key(client, salon, service_category):
    response = client.get(_category_detail_url(salon, service_category))

    assert response.status_code == 200
    assert "photo" not in response.data


def test_category_create_ignores_photo(client, salon, admin_account):
    client.force_authenticate(user=admin_account)

    response = client.post(
        _category_list_url(salon),
        {"name": {"en": "Brows"}, "photo": "https://example.com/photos/brows.jpg"},
        format="json",
    )

    assert response.status_code == 201
    assert "photo" not in response.data
    assert _stored_category_photo(salon, response.data["id"]) is None


def test_category_patch_ignores_photo(client, salon, admin_account, service_category):
    client.force_authenticate(user=admin_account)

    response = client.patch(
        _category_detail_url(salon, service_category),
        {"photo": "https://example.com/photos/nails.jpg"},
        format="json",
    )

    assert response.status_code == 200
    assert "photo" not in response.data
    assert _stored_category_photo(salon, service_category.id) is None


def test_service_mini_serializer_excludes_new_fields(salon, service_category):
    with tenant_context(salon.id):
        service = Service.objects.create(
            salon=salon,
            category=service_category,
            name={"en": "Massage"},
            duration_minutes=60,
            price="500.00",
        )
        service.description = {"en": "A relaxing full-body massage."}
        service.save(update_fields=["description"])

        data = ServiceMiniSerializer(service, context=serializer_context(salon)).data

    assert set(data.keys()) == {"id", "name"}


def test_service_category_mini_serializer_excludes_new_fields(salon, service_category):
    with tenant_context(salon.id):
        data = ServiceCategoryMiniSerializer(
            service_category, context=serializer_context(salon)
        ).data

    assert set(data.keys()) == {"id", "name"}
