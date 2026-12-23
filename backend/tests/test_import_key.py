"""
Stage 19 block F, sub-step F2: `import_key` on ServiceCategory, Service,
Specialist and GalleryItem (docs/DECISIONS.md § Salon onboarding, "Stable
keys").

- Text, "" by default. A non-empty key is 1-50 lowercase Latin letters,
  digits and single hyphens between them: the DB check
  `<model>_import_key_format` and the field validator.
- Unique per salon when not empty: `<model>_salon_import_key_uniq`.
- Django admin edits it on the first three models and shows it read-only on
  GalleryItem. A bad or repeated key is a form error, never a 500.
- Internal: no API response or assistant tool contains it, and the write API
  ignores it.

The DB cases write with .create() or .update(), never full_clean(). Each
refused write runs in its own transaction.atomic() savepoint and asserts the
name of the constraint PostgreSQL reports, so another constraint can't
satisfy it.

Before the field exists, _require_field fails each test on an assertion.

Not here: a missing migration (test_no_missing_migrations in
tests/test_per_language_db_constraints.py).
"""

import itertools
from typing import Any

import psycopg
import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client
from rest_framework.serializers import ModelSerializer
from rest_framework.test import APIClient

from ai_assistant.tools import get_specialist_info, list_services
from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from gallery.models import GalleryItem
from specialists.models import Specialist, SpecialistService
from tests.admin_forms import change_url, form_post_data, rendered_form
from tests.test_admin_photo_previews import _readonly_contents

pytestmark = pytest.mark.django_db

EDITABLE_MODELS = (ServiceCategory, Service, Specialist)
MODELS = (*EDITABLE_MODELS, GalleryItem)

for_each_model = pytest.mark.parametrize("model", MODELS, ids=lambda m: m._meta.model_name)
for_each_editable_model = pytest.mark.parametrize(
    "model", EDITABLE_MODELS, ids=lambda m: m._meta.model_name
)

FORMAT_MESSAGE = "Enter 1-50 lowercase letters (a-z), digits or single hyphens between them."
DUPLICATE_MESSAGE = "Another row of this salon already has this import key."

VALID_KEYS = [
    "a",  # 1, the minimum; a letter alone
    "7",  # a digit alone
    "gel-polish-2",  # several inner hyphens
    "a" * 50,  # 50, the maximum
]

# Each breaks exactly one rule.
INVALID_KEYS = [
    "Hair",  # uppercase
    "волосся",  # not Latin
    "manicür",  # a Latin letter outside a-z
    "hair٣",  # a digit outside 0-9
    "hair_1",  # an underscore
    "hair 1",  # a space
    "-hair",  # a leading hyphen
    "hair-",  # a trailing hyphen
    "hair--1",  # two hyphens together
    "hair\n",  # a trailing newline
    "a" * 51,  # 51
]

_n = itertools.count(1)


def _require_field(model: Any) -> None:
    names = {field.name for field in model._meta.concrete_fields}
    assert "import_key" in names, f"{model.__name__} has no import_key field"


def _row(model: Any, salon, **fields: Any) -> Any:
    """A new row with its own name and, unless given, its own parent rows."""
    if "import_key" in fields:
        _require_field(model)
    if model is GalleryItem:
        if "service" not in fields:
            fields["service"] = _row(Service, salon)
    else:
        fields.setdefault("name", {"en": f"Row {next(_n)}"})
    if model is Service:
        if "category" not in fields:
            fields["category"] = _row(ServiceCategory, salon)
        fields.update(duration_minutes=30, price="300.00")
    return model.unscoped_objects.create(salon=salon, **fields)


def _stored_key(obj: Any) -> str:
    return type(obj).unscoped_objects.values_list("import_key", flat=True).get(pk=obj.pk)


def _stored_rows(model: Any) -> list[dict[str, Any]]:
    return list(model.unscoped_objects.order_by("pk").values())


# --- the database: unique per salon ------------------------------------------------


def test_several_rows_of_a_salon_may_have_no_key(salon):
    for model in MODELS:
        _require_field(model)
        rows = [_row(model, salon), _row(model, salon)]
        assert [_stored_key(row) for row in rows] == ["", ""], model
        # Validation must not count two empty keys as a repeated one either.
        with tenant_context(salon.id):
            rows[1].full_clean()


@for_each_model
def test_db_refuses_a_repeated_key_in_one_salon(salon, model):
    _row(model, salon, import_key="hair-1")
    second = _row(model, salon)

    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            model.unscoped_objects.filter(pk=second.pk).update(import_key="hair-1")

    cause = exc_info.value.__cause__
    assert isinstance(cause, psycopg.errors.UniqueViolation)
    assert cause.diag.constraint_name == f"{model._meta.model_name}_salon_import_key_uniq"


def test_the_same_key_is_allowed_in_two_salons_and_on_two_models(salon, other_salon):
    for model in MODELS:
        rows = [_row(model, each, import_key="hair-1") for each in (salon, other_salon)]
        assert [_stored_key(row) for row in rows] == ["hair-1", "hair-1"], model


# --- the format --------------------------------------------------------------------


def test_valid_keys_pass_the_db_check_and_validation(salon):
    for key in VALID_KEYS:
        category = _row(ServiceCategory, salon, import_key=key)
        assert _stored_key(category) == key
        with tenant_context(salon.id):
            category.full_clean()


def _db_check_refusing(row: Any, key: str) -> str | None:
    """The name of the check that refuses the key; "" when it was stored."""
    try:
        with transaction.atomic():
            type(row).unscoped_objects.filter(pk=row.pk).update(import_key=key)
    except IntegrityError as error:
        assert isinstance(error.__cause__, psycopg.errors.CheckViolation)
        return error.__cause__.diag.constraint_name
    return ""


def _validation_errors(row: Any, key: str) -> dict[str, list[str]]:
    row.import_key = key
    try:
        with tenant_context(row.salon_id):
            row.full_clean()
    except ValidationError as error:
        return error.message_dict
    return {}


def test_db_check_refuses_each_invalid_key(salon):
    _require_field(ServiceCategory)
    category = _row(ServiceCategory, salon)

    refused_by = {key: _db_check_refusing(category, key) for key in INVALID_KEYS}

    assert refused_by == dict.fromkeys(INVALID_KEYS, "servicecategory_import_key_format")


def test_validation_refuses_each_invalid_key(salon):
    _require_field(ServiceCategory)
    category = _row(ServiceCategory, salon)

    errors = {key: _validation_errors(category, key) for key in INVALID_KEYS}

    assert errors == {key: {"import_key": [FORMAT_MESSAGE]} for key in INVALID_KEYS}


def test_every_model_has_the_db_check_and_the_validator(salon):
    for model in MODELS:
        _require_field(model)
    rows = [_row(model, salon) for model in MODELS]

    assert [_db_check_refusing(row, "Hair") for row in rows] == [
        f"{model._meta.model_name}_import_key_format" for model in MODELS
    ]
    assert [_validation_errors(row, "Hair") for row in rows] == [
        {"import_key": [FORMAT_MESSAGE]} for _ in MODELS
    ]


# --- the admin forms ---------------------------------------------------------------


@pytest.fixture
def operator(superuser) -> Client:
    """Answers 500 instead of raising, so a missing form check fails on an
    assertion, not on the IntegrityError."""
    client = Client(raise_request_exception=False)
    client.force_login(superuser)
    return client


def _add_page(operator: Client, model: Any, salon) -> tuple[str, dict[str, Any]]:
    """The add page's URL and data for a valid new row without a key."""
    url = f"/admin/{model._meta.app_label}/{model._meta.model_name}/add/"
    category = _row(ServiceCategory, salon) if model is Service else None
    data = form_post_data(rendered_form(operator, url))
    data.update(salon=str(salon.pk), name=f'{{"en": "Row {next(_n)}"}}')
    if category is not None:
        data.update(category=str(category.pk), duration_minutes="30", price="300.00")
    return url, data


def _change_page(operator: Client, obj: Any) -> tuple[str, dict[str, Any]]:
    url = change_url(obj)
    return url, form_post_data(rendered_form(operator, url))


def _assert_form_refuses(
    operator: Client, model: Any, url: str, data: dict[str, Any], errors: dict[str, list[str]]
) -> None:
    before = _stored_rows(model)

    response = operator.post(url, data)

    assert response.status_code == 200
    assert response.context["adminform"].form.errors == errors
    assert _stored_rows(model) == before


@for_each_editable_model
def test_admin_add_form_refuses_a_repeated_key(operator, salon, model):
    _row(model, salon, import_key="hair-1")
    url, data = _add_page(operator, model, salon)
    data["import_key"] = "hair-1"

    _assert_form_refuses(operator, model, url, data, {"__all__": [DUPLICATE_MESSAGE]})


@for_each_editable_model
def test_admin_change_form_refuses_a_repeated_key(operator, salon, model):
    # `salon` is read-only here, and Django skips a unique constraint when one
    # of its fields is not in the form.
    _row(model, salon, import_key="hair-1")
    second = _row(model, salon, import_key="hair-2")
    url, data = _change_page(operator, second)
    data["import_key"] = "hair-1"

    _assert_form_refuses(operator, model, url, data, {"__all__": [DUPLICATE_MESSAGE]})


@pytest.mark.parametrize("model", [ServiceCategory, Service], ids=lambda m: m._meta.model_name)
def test_admin_change_form_refuses_a_repeated_name(operator, salon, model):
    # Not about the key: the names' unique constraints were skipped on the
    # change form for the same reason, so a repeated name was a 500.
    _row(model, salon, name={"en": "Hair"})
    second = _row(model, salon, name={"en": "Nails"})
    url, data = _change_page(operator, second)
    data["name"] = '{"en": "Hair"}'

    constraint = f"{model._meta.model_name}_salon_name_en_uniq"
    message = f"Constraint “{constraint}” is violated."
    _assert_form_refuses(operator, model, url, data, {"__all__": [message]})


@for_each_editable_model
def test_admin_add_and_change_forms_refuse_an_invalid_key(operator, salon, model):
    row = _row(model, salon)

    for url, data in (_add_page(operator, model, salon), _change_page(operator, row)):
        data["import_key"] = "Hair"
        _assert_form_refuses(operator, model, url, data, {"import_key": [FORMAT_MESSAGE]})


@for_each_editable_model
def test_admin_change_form_edits_and_clears_the_key(operator, salon, other_salon, model):
    # The other salon's equal key and this salon's other row without a key
    # must not count as repeats.
    _row(model, other_salon, import_key="hair-1")
    first = _row(model, salon, import_key="")
    second = _row(model, salon, import_key="")

    # The second "hair-1" saves the form as it is: a row does not repeat itself.
    for key in ("hair-1", "hair-1", ""):
        url, data = _change_page(operator, second)
        assert "import_key" in data
        data["import_key"] = key
        response = operator.post(url, data)
        assert response.status_code == 302, key
        assert (_stored_key(first), _stored_key(second)) == ("", key)


def test_admin_shows_a_gallery_works_key_read_only(operator, salon):
    work = _row(GalleryItem, salon, import_key="work-1")

    response = operator.get(change_url(work))

    assert response.status_code == 200
    assert _readonly_contents(response, "import_key") == "work-1"
    assert 'name="import_key"' not in response.content.decode()
    assert operator.post(change_url(work), {"import_key": "work-2"}).status_code == 403
    assert _stored_key(work) == "work-1"


# --- the API and the assistant -----------------------------------------------------


def test_public_responses_and_assistant_tools_do_not_contain_the_key(salon):
    category = _row(ServiceCategory, salon, import_key="secret-category")
    service = _row(Service, salon, category=category, import_key="secret-service")
    specialist = _row(Specialist, salon, import_key="secret-specialist")
    SpecialistService.unscoped_objects.create(salon=salon, specialist=specialist, service=service)
    _row(
        GalleryItem,
        salon,
        service=service,
        specialist=specialist,
        import_key="secret-work",
        photo=f"salons/{salon.id}/gallery/{'3f2a9c4e' * 4}.webp",
        photo_source_sha256="0123456789abcdef" * 4,
    )
    texts = {}
    for path in (
        "categories/",
        f"categories/{category.pk}/",
        "services/",
        f"services/{service.pk}/",
        "specialists/",
        f"specialists/{specialist.pk}/",
        "gallery/",
        "gallery/home/",
        "gallery/filters/",
    ):
        response = APIClient().get(f"/api/v1/salons/{salon.slug}/{path}")
        assert response.status_code == 200, path
        texts[path] = response.content.decode()
    with tenant_context(salon.id):
        texts["list_services"] = str(list_services(lang="en"))
        texts["get_specialist_info"] = str(get_specialist_info(lang="en"))

    for source, text in texts.items():
        # The rows are really there, so the absence below means something.
        assert "Row " in text, source
        assert "import_key" not in text, source
        assert "secret-" not in text, source


def test_no_serializer_of_the_four_models_lists_the_key():
    # Also covers the serializers nested in bookings, reviews and availability.
    for model in MODELS:
        _require_field(model)

    def subclasses(cls: type) -> set[type]:
        return {sub for each in cls.__subclasses__() for sub in {each, *subclasses(each)}}

    serializers = {
        cls: cls.Meta.fields  # type: ignore[attr-defined]
        for cls in subclasses(ModelSerializer)
        if getattr(getattr(cls, "Meta", None), "model", None) in MODELS
    }

    assert {cls.Meta.model for cls in serializers} == set(MODELS)  # type: ignore[attr-defined]
    for cls, fields in serializers.items():
        assert fields != "__all__" and "import_key" not in fields, cls


@for_each_editable_model
def test_write_api_ignores_the_key(admin_account, salon, model):
    row = _row(model, salon, import_key="kept-key")
    client = APIClient()
    client.force_authenticate(user=admin_account)
    path = {ServiceCategory: "categories", Service: "services", Specialist: "specialists"}[model]
    url = f"/api/v1/salons/{salon.slug}/{path}/"
    body: dict[str, Any] = {"name": {"en": "Sent by the API"}, "import_key": "sent-key"}
    patch_body = dict(body, name={"en": "Renamed by the API"})
    if model is Service:
        category = _row(ServiceCategory, salon)
        body.update(category_id=category.pk, duration_minutes=30, price="300.00")

    created = client.post(url, body, format="json")
    updated = client.patch(f"{url}{row.pk}/", patch_body, format="json")

    assert (created.status_code, updated.status_code) == (201, 200)
    assert "import_key" not in created.data
    assert "import_key" not in updated.data
    assert _stored_key(model.unscoped_objects.get(pk=created.data["id"])) == ""
    row.refresh_from_db()
    # The rest of the same request was saved.
    assert row.name == {"en": "Renamed by the API"}
    assert _stored_key(row) == "kept-key"
