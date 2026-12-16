"""
Stage 19 photo pipeline, sub-step 6: set_photo, clear_photo and file deletion
(docs/DECISIONS.md § Salon onboarding, "Photo storage and processing").

- set_photo(obj, field_name, source) processes the source with process_photo
  for the field's kind and stores the result at
  salons/<salon id>/<kind>/<32 random hex>.<ext> (the salon id is a Salon's
  own id, otherwise the row's salon_id). It returns "saved", or "unchanged"
  when the source hash matches the stored one and the stored file exists.
  It sets the field and the source hash, saves only those fields, never
  changes the focus point, and deletes the old file only after the
  transaction commits. A failed save deletes the new file; a storage that
  renames the file makes it raise and leave nothing behind. An unsaved
  object or a field that is not a PhotoField raises ValueError.
- clear_photo(obj, field_name) empties the field and the hash, resets the
  focus point to 50/50 where the field has one, and deletes the file after
  commit. It returns whether there was a photo.
- Deleting a row with a PhotoField (directly or by cascade) deletes its
  files after commit.

Every test writes under its own MEDIA_ROOT (conftest's _media_storage), so
listing that folder shows exactly the files the test left. on_commit
callbacks never run inside a test's transaction on their own: they are
captured with django_capture_on_commit_callbacks and run explicitly.
"""

import hashlib
import io
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage
from django.db import connection, models, transaction
from django.db.models.signals import post_save
from django.test.utils import CaptureQueriesContext
from PIL import Image

from core.photo_kinds import PHOTO_SPECS, PhotoKind
from core.photos import (
    PhotoError,
    PhotoStorageRenamedError,
    clear_photo,
    process_photo,
    set_photo,
)
from core.tenancy import tenant_context
from specialists.models import Specialist
from tenants.models import Salon

pytestmark = pytest.mark.django_db

RED = (220, 30, 30)
BLUE = (30, 30, 220)
GREEN = (30, 200, 30)

EXPECTED_FORMAT = {PhotoKind.COVER: "WEBP", PhotoKind.SPECIALIST: "WEBP", PhotoKind.LOGO: "PNG"}

# (owner fixture, field name, kind) for every photo field this sub-step covers.
TARGETS = [
    pytest.param("salon", "cover", PhotoKind.COVER, id="cover"),
    pytest.param("salon", "logo", PhotoKind.LOGO, id="logo"),
    pytest.param("specialist", "photo", PhotoKind.SPECIALIST, id="specialist"),
]


# --- helpers ---------------------------------------------------------------------------


def _jpeg(colour: tuple[int, int, int] = RED, size: tuple[int, int] = (40, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, "JPEG")
    return buffer.getvalue()


def _salon_id(obj: models.Model) -> int:
    return obj.pk if isinstance(obj, Salon) else obj.salon_id  # type: ignore[attr-defined]


def _set(obj: models.Model, field: str, data: bytes) -> str:
    with tenant_context(_salon_id(obj)):
        return set_photo(obj, field, io.BytesIO(data))


def _set_committed(capture: Any, obj: models.Model, field: str, data: bytes) -> str:
    with capture(execute=True):
        return _set(obj, field, data)


def _clear(obj: models.Model, field: str) -> bool:
    with tenant_context(_salon_id(obj)):
        return clear_photo(obj, field)


def _manager(model: type[models.Model]) -> Any:
    return getattr(model, "unscoped_objects", model._default_manager)


def _stored(obj: models.Model, *fields: str) -> dict[str, Any]:
    return _manager(type(obj)).filter(pk=obj.pk).values(*fields).get()


def _stored_name(obj: models.Model, field: str) -> str:
    return _stored(obj, field)[field]


def _media_files() -> set[str]:
    root = Path(settings.MEDIA_ROOT)
    if not root.exists():
        return set()
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}


def _name_pattern(salon_id: int, kind: PhotoKind) -> str:
    return rf"^salons/{salon_id}/{kind}/[0-9a-f]{{32}}\.{PHOTO_SPECS[kind].extension}$"


def _make_specialist(salon: Salon, name: str = "Jane") -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(salon=salon, name={"en": name})


def _owner(request: pytest.FixtureRequest, owner_fixture: str) -> models.Model:
    return request.getfixturevalue(owner_fixture)


def _run(callbacks: list[Callable[[], None]]) -> None:
    for callback in callbacks:
        callback()


# --- set_photo: where and what it stores ---------------------------------------------


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_set_photo_stores_the_file_at_its_kind_path(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)

    result = _set_committed(django_capture_on_commit_callbacks, owner, field, _jpeg())

    name = _stored_name(owner, field)
    assert result == "saved"
    assert re.match(_name_pattern(_salon_id(owner), kind), name)
    assert _media_files() == {name}


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_stored_file_is_the_processed_output_not_the_source(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)
    source = _jpeg()

    _set_committed(django_capture_on_commit_callbacks, owner, field, source)

    name = _stored_name(owner, field)
    assert name != ""
    with default_storage.open(name) as stored_file:
        stored = stored_file.read()
    assert stored != source
    assert stored == process_photo(io.BytesIO(source), kind).content
    assert Image.open(io.BytesIO(stored)).format == EXPECTED_FORMAT[kind]


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_stored_hash_is_the_sha256_of_the_source(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)
    source = _jpeg()

    _set_committed(django_capture_on_commit_callbacks, owner, field, source)

    assert _stored(owner, f"{field}_source_sha256") == {
        f"{field}_source_sha256": hashlib.sha256(source).hexdigest()
    }


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_each_write_gets_a_new_random_name(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)

    _set_committed(django_capture_on_commit_callbacks, owner, field, _jpeg(RED))
    first = _stored_name(owner, field)
    _set_committed(django_capture_on_commit_callbacks, owner, field, _jpeg(BLUE))
    second = _stored_name(owner, field)

    pattern = _name_pattern(_salon_id(owner), kind)
    assert re.match(pattern, first)
    assert re.match(pattern, second)
    assert first != second


# --- set_photo: isolation ----------------------------------------------------------------


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_set_photo_in_the_other_salon_uses_that_salons_id(
    salon, other_salon, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = other_salon if owner_fixture == "salon" else _make_specialist(other_salon)
    untouched = salon if owner_fixture == "salon" else _make_specialist(salon)

    _set_committed(django_capture_on_commit_callbacks, owner, field, _jpeg())

    name = _stored_name(owner, field)
    assert re.match(_name_pattern(other_salon.id, kind), name)
    assert _stored_name(untouched, field) == ""
    assert _media_files() == {name}


def test_two_specialists_in_one_salon_act_on_the_higher_pk(
    salon, django_capture_on_commit_callbacks
):
    first = _make_specialist(salon, "Jane")
    second = _make_specialist(salon, "Olga")
    assert second.pk > first.pk
    _set_committed(django_capture_on_commit_callbacks, first, "photo", _jpeg(RED))
    _set_committed(django_capture_on_commit_callbacks, second, "photo", _jpeg(BLUE))
    first_name = _stored_name(first, "photo")
    second_old = _stored_name(second, "photo")

    _set_committed(django_capture_on_commit_callbacks, second, "photo", _jpeg(GREEN))

    second_new = _stored_name(second, "photo")
    assert _stored_name(first, "photo") == first_name
    assert second_new not in (second_old, first_name)
    assert _media_files() == {first_name, second_new}


# --- set_photo: unchanged source -------------------------------------------------------


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_unchanged_source_is_skipped_with_no_new_file(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)
    source = _jpeg()
    assert _set_committed(django_capture_on_commit_callbacks, owner, field, source) == "saved"
    name = _stored_name(owner, field)

    result = _set_committed(django_capture_on_commit_callbacks, owner, field, source)

    assert result == "unchanged"
    assert _stored_name(owner, field) == name
    assert _media_files() == {name}


def test_same_hash_with_the_stored_file_missing_is_written_again(
    specialist, django_capture_on_commit_callbacks
):
    source = _jpeg()
    _set_committed(django_capture_on_commit_callbacks, specialist, "photo", source)
    lost = _stored_name(specialist, "photo")
    assert lost != ""
    default_storage.delete(lost)

    result = _set_committed(django_capture_on_commit_callbacks, specialist, "photo", source)

    name = _stored_name(specialist, "photo")
    assert result == "saved"
    assert name != lost
    assert _media_files() == {name}


# --- set_photo: the old file and failures ---------------------------------------------


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_old_file_stays_until_commit_and_is_deleted_after(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)
    _set_committed(django_capture_on_commit_callbacks, owner, field, _jpeg(RED))
    old = _stored_name(owner, field)

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        _set(owner, field, _jpeg(BLUE))
    new = _stored_name(owner, field)
    assert new != old
    assert _media_files() == {old, new}

    _run(callbacks)

    assert _media_files() == {new}


def test_rollback_keeps_the_old_file_and_row(specialist, django_capture_on_commit_callbacks):
    source = _jpeg(RED)
    _set_committed(django_capture_on_commit_callbacks, specialist, "photo", source)
    old = _stored_name(specialist, "photo")

    class Rollback(Exception):
        pass

    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Rollback), transaction.atomic():
            _set(specialist, "photo", _jpeg(BLUE))
            raise Rollback

    assert _stored(specialist, "photo", "photo_source_sha256") == {
        "photo": old,
        "photo_source_sha256": hashlib.sha256(source).hexdigest(),
    }
    assert old in _media_files()


def test_failed_save_deletes_the_new_file(
    monkeypatch, specialist, django_capture_on_commit_callbacks
):
    source = _jpeg(RED)
    _set_committed(django_capture_on_commit_callbacks, specialist, "photo", source)
    old = _stored_name(specialist, "photo")

    def failing_save(self: Specialist, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(Specialist, "save", failing_save)

    with (
        django_capture_on_commit_callbacks(execute=True),
        pytest.raises(RuntimeError, match="boom"),
    ):
        _set(specialist, "photo", _jpeg(BLUE))

    assert _media_files() == {old}
    assert _stored(specialist, "photo", "photo_source_sha256") == {
        "photo": old,
        "photo_source_sha256": hashlib.sha256(source).hexdigest(),
    }


def test_invalid_source_writes_nothing(specialist, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True), pytest.raises(PhotoError):
        _set(specialist, "photo", b"not an image at all")

    assert _media_files() == set()
    assert _stored(specialist, "photo", "photo_source_sha256") == {
        "photo": "",
        "photo_source_sha256": "",
    }


def test_storage_that_renames_the_file_raises_and_leaves_nothing(
    monkeypatch, specialist, django_capture_on_commit_callbacks
):
    def renaming(self: FileSystemStorage, name: str, max_length: int | None = None) -> str:
        stem, dot, extension = name.rpartition(".")
        return f"{stem}_renamed{dot}{extension}"

    monkeypatch.setattr(FileSystemStorage, "get_available_name", renaming)

    with django_capture_on_commit_callbacks(execute=True), pytest.raises(PhotoStorageRenamedError):
        _set(specialist, "photo", _jpeg())

    assert _media_files() == set()
    assert _stored(specialist, "photo", "photo_source_sha256") == {
        "photo": "",
        "photo_source_sha256": "",
    }


# --- set_photo: what it leaves alone -------------------------------------------------


@pytest.mark.parametrize(
    ("owner_fixture", "field"),
    [
        pytest.param("salon", "cover", id="cover"),
        pytest.param("specialist", "photo", id="specialist"),
    ],
)
def test_set_photo_leaves_the_focus_point_unchanged(
    request, django_capture_on_commit_callbacks, owner_fixture, field
):
    owner = _owner(request, owner_fixture)
    _manager(type(owner)).filter(pk=owner.pk).update(
        **{f"{field}_focus_x": 20, f"{field}_focus_y": 80}
    )
    owner.refresh_from_db()

    _set_committed(django_capture_on_commit_callbacks, owner, field, _jpeg())

    assert _stored_name(owner, field) != ""
    assert _stored(owner, f"{field}_focus_x", f"{field}_focus_y") == {
        f"{field}_focus_x": 20,
        f"{field}_focus_y": 80,
    }


def test_set_photo_saves_only_the_photo_fields(specialist, django_capture_on_commit_callbacks):
    specialist.name = {"en": "Changed in memory only"}

    _set_committed(django_capture_on_commit_callbacks, specialist, "photo", _jpeg())

    assert _stored_name(specialist, "photo") != ""
    assert _stored(specialist, "name") == {"name": {"en": "Jane"}}


def test_set_photo_on_an_unsaved_object_raises(salon, django_capture_on_commit_callbacks):
    unsaved = Specialist(salon=salon, name={"en": "Jane"})

    with django_capture_on_commit_callbacks(execute=True), pytest.raises(ValueError):
        _set(unsaved, "photo", _jpeg())

    assert _media_files() == set()


def test_set_photo_on_a_field_that_is_not_a_photo_field_raises(
    specialist, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True), pytest.raises(ValueError):
        _set(specialist, "name", _jpeg())

    assert _media_files() == set()
    assert _stored(specialist, "name") == {"name": {"en": "Jane"}}


# --- clear_photo ---------------------------------------------------------------------------


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_clear_photo_empties_the_field_and_hash_and_deletes_the_file_after_commit(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)
    _set_committed(django_capture_on_commit_callbacks, owner, field, _jpeg())
    name = _stored_name(owner, field)
    focus_fields = [f"{field}_focus_x", f"{field}_focus_y"] if kind != PhotoKind.LOGO else []
    if focus_fields:
        _manager(type(owner)).filter(pk=owner.pk).update(
            **dict(zip(focus_fields, (20, 80), strict=True))
        )
        owner.refresh_from_db()

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        result = _clear(owner, field)
    assert result is True
    assert _media_files() == {name}

    _run(callbacks)

    assert _media_files() == set()
    expected = {field: "", f"{field}_source_sha256": "", **dict.fromkeys(focus_fields, 50)}
    assert _stored(owner, *expected) == expected


def test_clear_photo_without_a_photo_returns_false(specialist, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        result = _clear(specialist, "photo")

    assert result is False
    assert _stored(specialist, "photo", "photo_source_sha256") == {
        "photo": "",
        "photo_source_sha256": "",
    }


def test_clear_photo_on_an_unsaved_object_raises(salon, django_capture_on_commit_callbacks):
    unsaved = Specialist(salon=salon, name={"en": "Jane"})

    with django_capture_on_commit_callbacks(execute=True), pytest.raises(ValueError):
        _clear(unsaved, "photo")


def test_clear_photo_on_a_field_that_is_not_a_photo_field_raises(
    specialist, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True), pytest.raises(ValueError):
        _clear(specialist, "name")

    assert _stored(specialist, "name") == {"name": {"en": "Jane"}}


# --- deleting a row deletes its files ---------------------------------------------------


def test_deleting_a_specialist_deletes_its_photo_after_commit(
    salon, specialist, django_capture_on_commit_callbacks
):
    _set_committed(django_capture_on_commit_callbacks, specialist, "photo", _jpeg())
    name = _stored_name(specialist, "photo")

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        with tenant_context(salon.id):
            specialist.delete()
    assert _media_files() == {name}

    _run(callbacks)

    assert _media_files() == set()


def test_deleting_a_salon_deletes_its_cover_logo_and_specialist_photos(
    salon, other_salon, django_capture_on_commit_callbacks
):
    first = _make_specialist(salon, "Jane")
    second = _make_specialist(salon, "Olga")
    kept = _make_specialist(other_salon, "Ira")
    _set_committed(django_capture_on_commit_callbacks, salon, "cover", _jpeg(RED))
    _set_committed(django_capture_on_commit_callbacks, salon, "logo", _jpeg(BLUE))
    _set_committed(django_capture_on_commit_callbacks, first, "photo", _jpeg(GREEN))
    _set_committed(django_capture_on_commit_callbacks, second, "photo", _jpeg(RED))
    _set_committed(django_capture_on_commit_callbacks, kept, "photo", _jpeg(BLUE))
    kept_name = _stored_name(kept, "photo")
    assert len(_media_files()) == 5

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        salon.delete()
    assert len(_media_files()) == 5

    _run(callbacks)

    assert _media_files() == {kept_name}


# --- one locked transaction per change ------------------------------------------------


def test_failure_after_the_update_keeps_the_old_row_and_file(
    specialist, django_capture_on_commit_callbacks
):
    """A post_save receiver raises after the UPDATE has run: set_photo's own
    transaction rolls the UPDATE back, so the row keeps the old name and hash,
    the old file stays and the new file is deleted."""
    source = _jpeg(RED)
    _set_committed(django_capture_on_commit_callbacks, specialist, "photo", source)
    old = _stored_name(specialist, "photo")

    class AfterUpdate(Exception):
        pass

    def raise_after_update(sender: type[models.Model], **kwargs: Any) -> None:
        raise AfterUpdate

    post_save.connect(raise_after_update, sender=Specialist, dispatch_uid="test_after_update")
    try:
        with django_capture_on_commit_callbacks(execute=True), pytest.raises(AfterUpdate):
            _set(specialist, "photo", _jpeg(BLUE))
    finally:
        post_save.disconnect(sender=Specialist, dispatch_uid="test_after_update")

    assert _stored(specialist, "photo", "photo_source_sha256") == {
        "photo": old,
        "photo_source_sha256": hashlib.sha256(source).hexdigest(),
    }
    assert _media_files() == {old}


_FROM_TABLE = re.compile(r'FROM "(\w+)"')


def _locked_table(sql: str) -> str | None:
    """The table a SELECT ... FOR UPDATE reads from, or None for any other
    statement."""
    if "FOR UPDATE" not in sql.upper():
        return None
    match = _FROM_TABLE.search(sql)
    return match.group(1) if match else sql


def _assert_owner_row_locked_before_update(owner: models.Model, queries: list[dict]) -> None:
    table = type(owner)._meta.db_table
    sqls = [q["sql"] for q in queries]
    lock_idx = next((i for i, s in enumerate(sqls) if _locked_table(s) == table), None)
    assert lock_idx is not None, f"no SELECT ... FOR UPDATE on {table}: {sqls}"
    update_idx = next((i for i, s in enumerate(sqls) if s.startswith(f'UPDATE "{table}"')), None)
    assert update_idx is not None, f"no UPDATE of {table}: {sqls}"
    assert lock_idx < update_idx


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_set_photo_locks_the_owner_row_before_the_update(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)

    with django_capture_on_commit_callbacks(execute=True), CaptureQueriesContext(connection) as ctx:
        _set(owner, field, _jpeg())

    _assert_owner_row_locked_before_update(owner, ctx.captured_queries)


@pytest.mark.parametrize(("owner_fixture", "field", "kind"), TARGETS)
def test_clear_photo_locks_the_owner_row_before_the_update(
    request, django_capture_on_commit_callbacks, owner_fixture, field, kind
):
    owner = _owner(request, owner_fixture)
    _set_committed(django_capture_on_commit_callbacks, owner, field, _jpeg())

    with django_capture_on_commit_callbacks(execute=True), CaptureQueriesContext(connection) as ctx:
        _clear(owner, field)

    _assert_owner_row_locked_before_update(owner, ctx.captured_queries)
