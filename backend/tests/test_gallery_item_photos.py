"""
Stage 19 block E, sub-step E2: the two photos of a gallery work
(docs/DECISIONS.md § "Salon look", "Gallery of works"; § Salon onboarding,
"Photo storage and processing").

- `photo` (kind "gallery") and `before_photo` (kind "before"), each with its
  own focus point and source hash; both may be "" in the database.
- Four database checks per photo: each focus value is 0..100; the hash is ""
  exactly when the photo is "", otherwise 64 lowercase hex digits; the stored
  name is the pipeline's own in the row's salon folder for that photo's kind.
- The photo pipeline works on each photo alone: storing, replacing or
  clearing one leaves the other as it is. Deleting a work deletes both files
  after the transaction commits.

The database checks are tested with names set directly: no real file is
needed. Each refused insert runs in its own savepoint and names the check it
expects, so a row refused by another check does not pass.

Not here: what the pipeline does for every kind (tests/test_photo_processing.py)
or whatever the field is (tests/test_photo_storage.py), the admin previews
(E3), the API (E4 to E6).
"""

import hashlib
import io
import re
from collections.abc import Callable
from typing import Any

import pytest
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from PIL import Image

from catalog.models import Service
from gallery.models import GalleryItem
from tenants.models import Salon
from tests.test_photo_storage import (
    BLUE,
    GREEN,
    RED,
    _clear,
    _jpeg,
    _media_files,
    _run,
    _set_committed,
    _stored,
    _stored_name,
)

pytestmark = pytest.mark.django_db

VALID_SHA256 = "0123456789abcdef" * 4

# The pipeline's file name: 32 lowercase hex digits and the kind's extension.
HEX32 = "3f2a9c4e" * 4

# Each photo field with its kind, which is also its folder.
KINDS = {"photo": "gallery", "before_photo": "before"}
OTHER = {"photo": "before_photo", "before_photo": "photo"}
FIELDS = list(KINDS)


def _name(salon_id: int, kind: str) -> str:
    return f"salons/{salon_id}/{kind}/{HEX32}.webp"


def _create(salon: Salon, service: Service, **fields: Any) -> GalleryItem:
    return GalleryItem.unscoped_objects.create(salon=salon, service=service, **fields)


def _assert_rejected_by(check: str, salon: Salon, service: Service, **fields: Any) -> None:
    with pytest.raises(IntegrityError) as exc_info, transaction.atomic():
        _create(salon, service, **fields)
    assert check in str(exc_info.value)


def _columns(field: str) -> list[str]:
    """Every column that belongs to one photo."""
    return [field, f"{field}_source_sha256", f"{field}_focus_x", f"{field}_focus_y"]


def _empty(field: str) -> dict[str, Any]:
    return dict(zip(_columns(field), ("", "", 50, 50), strict=True))


def _work_with_both_photos(capture: Any, salon: Salon, service: Service) -> GalleryItem:
    item = _create(
        salon,
        service,
        photo_focus_x=20,
        photo_focus_y=80,
        before_photo_focus_x=30,
        before_photo_focus_y=70,
    )
    _set_committed(capture, item, "photo", _jpeg(RED))
    _set_committed(capture, item, "before_photo", _jpeg(BLUE))
    return item


def _files(item: GalleryItem) -> set[str]:
    return {_stored_name(item, field) for field in FIELDS}


# --- empty photos -----------------------------------------------------------------


def test_a_work_without_photos_is_stored_with_centred_focus_points(salon, service):
    item = _create(salon, service)

    assert _stored(item, *_columns("photo")) == _empty("photo")
    assert _stored(item, *_columns("before_photo")) == _empty("before_photo")


def test_a_work_with_only_the_main_photo_is_stored(salon, service):
    name = _name(salon.id, "gallery")

    item = _create(salon, service, photo=name, photo_source_sha256=VALID_SHA256)

    assert _stored(item, "photo", "photo_source_sha256") == {
        "photo": name,
        "photo_source_sha256": VALID_SHA256,
    }
    assert _stored(item, *_columns("before_photo")) == _empty("before_photo")


# --- database checks: focus point -------------------------------------------------


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.parametrize("value", [-1, 101])
def test_focus_outside_0_to_100_is_rejected(salon, service, field, axis, value):
    _assert_rejected_by(
        f"galleryitem_{field}_focus_{axis}_range",
        salon,
        service,
        **{f"{field}_focus_{axis}": value},
    )


@pytest.mark.parametrize(("low", "high"), [(0, 100), (100, 0)])
def test_focus_at_the_bounds_is_accepted(salon, service, low, high):
    focus = {
        "photo_focus_x": low,
        "photo_focus_y": high,
        "before_photo_focus_x": high,
        "before_photo_focus_y": low,
    }

    item = _create(salon, service, **focus)

    assert _stored(item, *focus) == focus


# --- database checks: source hash together with the photo -------------------------


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize(
    ("has_photo", "sha256"),
    [
        pytest.param(False, VALID_SHA256, id="hash_without_photo"),
        pytest.param(True, "", id="photo_without_hash"),
        pytest.param(True, VALID_SHA256 + "0", id="65_hex_digits"),
        pytest.param(True, VALID_SHA256.upper(), id="uppercase_hex"),
    ],
)
def test_source_hash_not_matching_the_photo_is_rejected(salon, service, field, has_photo, sha256):
    name = _name(salon.id, KINDS[field]) if has_photo else ""

    _assert_rejected_by(
        f"galleryitem_{field}_source_sha256_matches_{field}",
        salon,
        service,
        **{field: name, f"{field}_source_sha256": sha256},
    )


# --- database checks: the path belongs to the row's own salon and the photo's kind


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize(
    "make_name",
    [
        pytest.param(lambda field, own, other: _name(other.id, KINDS[field]), id="other_salon"),
        pytest.param(
            lambda field, own, other: _name(int(f"{own.id}0"), KINDS[field]),
            id="own_id_plus_digit",
        ),
        # A "before" file as the main photo, and the reverse.
        pytest.param(lambda field, own, other: _name(own.id, KINDS[OTHER[field]]), id="other_kind"),
        pytest.param(
            lambda field, own, other: (
                f"salons/{own.id}/{KINDS[field]}/../../{other.id}/{KINDS[field]}/{HEX32}.webp"
            ),
            id="dot_dot",
        ),
        pytest.param(
            lambda field, own, other: f"salons/{own.id}/{KINDS[field]}/{HEX32}.png", id="png"
        ),
        pytest.param(
            lambda field, own, other: "/" + _name(own.id, KINDS[field]), id="leading_slash"
        ),
        pytest.param(
            lambda field, own, other: _name(own.id, KINDS[field]) + "/../x", id="dot_dot_suffix"
        ),
    ],
)
def test_photo_path_outside_own_folder_or_format_is_rejected(
    salon, other_salon, service, field, make_name: Callable[[str, Salon, Salon], str]
):
    _assert_rejected_by(
        f"galleryitem_{field}_path_own_salon",
        salon,
        service,
        **{field: make_name(field, salon, other_salon), f"{field}_source_sha256": VALID_SHA256},
    )


# --- the pipeline on each photo ---------------------------------------------------


@pytest.mark.parametrize("field", FIELDS)
def test_set_photo_stores_a_1600_px_webp_in_the_photos_own_folder_and_fields(
    salon, service, django_capture_on_commit_callbacks, field
):
    item = _create(salon, service, **{f"{field}_focus_x": 20, f"{field}_focus_y": 80})
    source = _jpeg(size=(3200, 1600))

    _set_committed(django_capture_on_commit_callbacks, item, field, source)

    name = _stored_name(item, field)
    assert re.fullmatch(rf"salons/{salon.id}/{KINDS[field]}/[0-9a-f]{{32}}\.webp", name)
    assert _media_files() == {name}
    with default_storage.open(name) as stored_file:
        image = Image.open(io.BytesIO(stored_file.read()))
    assert (image.format, image.size) == ("WEBP", (1600, 800))
    assert _stored(item, *_columns(field)) == {
        field: name,
        f"{field}_source_sha256": hashlib.sha256(source).hexdigest(),
        f"{field}_focus_x": 20,
        f"{field}_focus_y": 80,
    }
    assert _stored(item, *_columns(OTHER[field])) == _empty(OTHER[field])


@pytest.mark.parametrize("field", FIELDS)
def test_replacing_one_photo_leaves_the_other(
    salon, service, django_capture_on_commit_callbacks, field
):
    item = _work_with_both_photos(django_capture_on_commit_callbacks, salon, service)
    other = OTHER[field]
    old, other_before = _stored_name(item, field), _stored(item, *_columns(other))

    _set_committed(django_capture_on_commit_callbacks, item, field, _jpeg(GREEN))

    new = _stored_name(item, field)
    assert new != old
    assert _stored(item, *_columns(other)) == other_before
    assert _media_files() == {new, other_before[other]}


@pytest.mark.parametrize("field", FIELDS)
def test_clearing_one_photo_resets_its_focus_and_leaves_the_other(
    salon, service, django_capture_on_commit_callbacks, field
):
    item = _work_with_both_photos(django_capture_on_commit_callbacks, salon, service)
    other = OTHER[field]
    other_before = _stored(item, *_columns(other))

    with django_capture_on_commit_callbacks(execute=True):
        assert _clear(item, field) is True

    assert _stored(item, *_columns(field)) == _empty(field)
    assert _stored(item, *_columns(other)) == other_before
    assert _media_files() == {other_before[other]}


# --- deleting a work --------------------------------------------------------------

DELETES = [
    pytest.param(lambda item: item.delete(), id="instance"),
    pytest.param(
        lambda item: GalleryItem.unscoped_objects.filter(pk=item.pk).delete(), id="queryset"
    ),
]


@pytest.mark.parametrize("delete", DELETES)
def test_deleting_a_work_deletes_both_its_files_after_commit(
    salon, service, django_capture_on_commit_callbacks, delete: Callable[[GalleryItem], Any]
):
    kept = _work_with_both_photos(django_capture_on_commit_callbacks, salon, service)
    deleted = _work_with_both_photos(django_capture_on_commit_callbacks, salon, service)
    assert deleted.pk > kept.pk
    kept_files, deleted_files = _files(kept), _files(deleted)
    assert len(kept_files | deleted_files) == 4

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        delete(deleted)
    assert list(GalleryItem.unscoped_objects.all()) == [kept]
    assert _media_files() == kept_files | deleted_files

    _run(callbacks)

    assert _media_files() == kept_files


@pytest.mark.parametrize("delete", DELETES)
def test_rolled_back_delete_keeps_the_work_and_both_files(
    salon, service, django_capture_on_commit_callbacks, delete: Callable[[GalleryItem], Any]
):
    item = _work_with_both_photos(django_capture_on_commit_callbacks, salon, service)
    pk, files = item.pk, _files(item)
    assert len(files) == 2

    class Rollback(Exception):
        pass

    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Rollback), transaction.atomic():
            delete(item)
            raise Rollback

    assert GalleryItem.unscoped_objects.filter(pk=pk).exists()
    assert _media_files() == files
