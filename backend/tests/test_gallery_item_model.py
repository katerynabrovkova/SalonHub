"""
Stage 19 block E, sub-step E1: the GalleryItem model without its photos
(docs/DECISIONS.md § "Salon look", "Gallery of works").

- `gallery.GalleryItem`, tenant-scoped (`salon` from TenantScopedModel), with
  `service` (PROTECT), `specialist` (nullable, SET_NULL) and `show_on_home`.
- One salon: two composite FKs, each refused write asserting its name:
  `gallery_galleryitem_service_composite_fk` and
  `gallery_galleryitem_specialist_composite_fk`. The writes go through
  .create() and a queryset .update(), neither of which runs clean().
- The one-salon check of TenantScopedModel.clean() puts its error on the
  field.
- Default ordering `-created_at, -id`.

The model is looked up inside each test, so before the app exists each test
fails on its own instead of the module failing to import.

Not here: the photo fields and their checks (E2), the admin (E3), the API
(E4 to E6). The `(id, salon)` unique constraint is covered for every
tenant-scoped model by tests/test_tenant_scoped_models.py, and a missing
migration by test_no_missing_migrations in
tests/test_per_language_db_constraints.py.
"""

import datetime as dt
from typing import Any

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from catalog.models import Service, ServiceCategory
from core.models import SALON_MISMATCH_MESSAGE
from core.tenancy import TenantContextMissingError, tenant_context
from specialists.models import Specialist

pytestmark = pytest.mark.django_db


def _model() -> Any:
    return apps.get_model("gallery", "GalleryItem")


def _item(salon, service, specialist=None):
    return _model().unscoped_objects.create(salon=salon, service=service, specialist=specialist)


def _stored(item) -> dict[str, Any]:
    """Every column of the item's row as it is in the database now."""
    return _model().unscoped_objects.filter(pk=item.pk).values().get()


@pytest.fixture
def foreign_rows(other_salon) -> dict[str, Any]:
    """The other salon's own service and specialist, by GalleryItem field."""
    with tenant_context(other_salon.id):
        category = ServiceCategory.objects.create(salon=other_salon, name={"en": "Hair"})
        return {
            "service": Service.objects.create(
                salon=other_salon,
                category=category,
                name={"en": "Haircut"},
                duration_minutes=30,
                price="300.00",
            ),
            "specialist": Specialist.objects.create(salon=other_salon, name={"en": "Outsider"}),
        }


# --- one salon: the database ------------------------------------------------------


@pytest.mark.parametrize("field", ["service", "specialist"])
def test_db_refuses_creating_a_work_with_another_salons_row(
    salon, service, specialist, foreign_rows, field
):
    values = {"service": service, "specialist": specialist, field: foreign_rows[field]}

    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _item(salon, **values)

    assert f"gallery_galleryitem_{field}_composite_fk" in str(exc_info.value)


@pytest.mark.parametrize("field", ["service", "specialist"])
def test_db_refuses_updating_a_work_to_another_salons_row(
    salon, service, specialist, foreign_rows, field
):
    item = _item(salon, service, specialist)

    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _model().unscoped_objects.filter(pk=item.pk).update(**{field: foreign_rows[field]})

    assert f"gallery_galleryitem_{field}_composite_fk" in str(exc_info.value)


def test_db_refuses_moving_a_work_to_another_salon_without_its_service(salon, other_salon, service):
    # No specialist, so only the service can hold the work in its salon.
    item = _item(salon, service)

    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _model().unscoped_objects.filter(pk=item.pk).update(salon=other_salon)

    assert "gallery_galleryitem_service_composite_fk" in str(exc_info.value)


def test_db_refuses_a_work_without_a_service(salon):
    # A null service would also escape its composite FK: PostgreSQL does not
    # check a key with a null column.
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _item(salon, None)

    assert 'null value in column "service_id"' in str(exc_info.value)
    assert "violates not-null constraint" in str(exc_info.value)


# --- one salon: model validation --------------------------------------------------


@pytest.mark.parametrize("field", ["service", "specialist"])
def test_full_clean_puts_another_salons_row_error_on_the_field(
    salon, service, specialist, foreign_rows, field
):
    values = {"service": service, "specialist": specialist, field: foreign_rows[field]}
    item = _model()(salon=salon, **values)

    with tenant_context(salon.id), pytest.raises(ValidationError) as exc_info:
        item.full_clean()

    assert exc_info.value.message_dict == {field: [SALON_MISMATCH_MESSAGE.format(field=field)]}


def test_full_clean_accepts_a_work_without_a_specialist(salon, service):
    item = _model()(salon=salon, service=service)

    with tenant_context(salon.id):
        item.full_clean()

    assert item.specialist_id is None


# --- deleting the related rows ----------------------------------------------------


def test_deleting_a_specialist_only_empties_the_specialist_of_her_works(salon, service, specialist):
    with tenant_context(salon.id):
        leaving = Specialist.objects.create(salon=salon, name={"en": "Kate"})
    assert leaving.pk > specialist.pk
    staying_item = _item(salon, service, specialist)
    leaving_item = _item(salon, service, leaving)
    staying_before, leaving_before = _stored(staying_item), _stored(leaving_item)

    with tenant_context(salon.id):
        leaving.delete()

    # Every other column, `salon` and `service` included, is as it was.
    assert _stored(leaving_item) == {**leaving_before, "specialist_id": None}
    assert _stored(staying_item) == staying_before


def test_deleting_a_service_that_has_works_is_refused(salon, service):
    item = _item(salon, service)
    before = _stored(item)

    with tenant_context(salon.id), pytest.raises(ProtectedError) as exc_info:
        service.delete()

    assert exc_info.value.protected_objects == {item}
    assert _stored(item) == before


# --- defaults and ordering --------------------------------------------------------


def test_a_new_work_is_not_shown_on_the_home_page(salon, service):
    item = _item(salon, service)

    assert _stored(item)["show_on_home"] is False


def test_works_are_ordered_newest_first_then_by_higher_id(salon, service):
    # The newest work has the lowest id, so ordering by id alone fails too.
    newest, tied_lower, tied_higher = (_item(salon, service) for _ in range(3))
    old = dt.datetime(2026, 5, 1, 10, 0, tzinfo=dt.UTC)
    new = dt.datetime(2026, 5, 2, 10, 0, tzinfo=dt.UTC)
    works = _model().unscoped_objects
    works.filter(pk=newest.pk).update(created_at=new)
    works.filter(pk__in=[tied_lower.pk, tied_higher.pk]).update(created_at=old)

    assert list(works.all()) == [newest, tied_higher, tied_lower]
    # Without the id PostgreSQL may still return the tied rows in this order
    # by chance, so the tie-breaker itself is pinned too.
    assert list(_model()._meta.ordering) == ["-created_at", "-id"]


# --- tenant isolation -------------------------------------------------------------


def test_the_default_manager_returns_only_the_bound_salons_works(
    salon, other_salon, service, foreign_rows
):
    ours = _item(salon, service)
    theirs = _item(other_salon, foreign_rows["service"])

    with tenant_context(salon.id):
        assert list(_model().objects.all()) == [ours]
    with tenant_context(other_salon.id):
        assert list(_model().objects.all()) == [theirs]


def test_the_default_manager_raises_without_a_salon_context():
    model = _model()

    with pytest.raises(TenantContextMissingError):
        model.objects.all()
