"""
Stage 19 photo pipeline, sub-step 4: core.fields.PhotoField and
Specialist.photo (docs/DECISIONS.md § Salon onboarding, "Photo storage and
processing").

- Specialist.photo is a PhotoField of kind "specialist": its stored name is
  "" when there is no photo, and writing a file through the field
  (FileField.save) raises: files are written only by the photo pipeline.
- The row keeps a focus point (photo_focus_x / photo_focus_y, percent,
  default 50) and the SHA-256 of the photo's source file
  (photo_source_sha256, "" when there is no photo).
- Database checks: each focus value is 0..100; the hash is "" exactly when
  the photo is "", otherwise 64 lowercase hex digits; a stored photo name
  starts with salons/<the row's own salon id>/specialist/.
- The list, detail and availability responses give `photo` as the absolute
  URL from the storage (MEDIA_URL), whatever the request's Host header, or
  null when there is no photo.

The tests set the stored name directly: no real file is needed. Each failing
insert runs in its own savepoint (Postgres aborts the surrounding
transaction after an IntegrityError) and names the check it expects, so a
row rejected by another check does not pass.
"""

import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from core.fields import PhotoField, PhotoWriteOutsidePipelineError
from core.photos import PhotoKind
from core.tenancy import tenant_context
from specialists.models import Specialist
from tenants.models import Salon
from tests.conftest import TEST_MEDIA_URL, make_working_hours

pytestmark = pytest.mark.django_db

VALID_SHA256 = "0123456789abcdef" * 4

FOCUS_X_CHECK = "specialist_photo_focus_x_range"
FOCUS_Y_CHECK = "specialist_photo_focus_y_range"
HASH_CHECK = "specialist_photo_source_sha256_matches_photo"
PATH_CHECK = "specialist_photo_path_own_salon"


# The pipeline's file name: 32 lowercase hex digits and the kind's extension.
HEX32 = "3f2a9c4e" * 4
PHOTO_FILE_NAME = f"{HEX32}.webp"


def _photo_name(salon_id: int, kind: str = "specialist") -> str:
    return f"salons/{salon_id}/{kind}/{PHOTO_FILE_NAME}"


def _create(salon: Salon, **fields: Any) -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(salon=salon, name={"en": "Jane"}, **fields)


def _assert_rejected_by(check: str, salon: Salon, **fields: Any) -> None:
    with pytest.raises(IntegrityError) as exc_info, transaction.atomic():
        _create(salon, **fields)
    assert check in str(exc_info.value)


def _stored(specialist: Specialist, *fields: str) -> dict[str, Any]:
    return Specialist.unscoped_objects.filter(pk=specialist.pk).values(*fields).get()


# --- the field ------------------------------------------------------------------


def test_specialist_photo_is_a_specialist_photo_field():
    field = Specialist._meta.get_field("photo")

    assert isinstance(field, PhotoField)
    assert field.kind == PhotoKind.SPECIALIST


def test_saving_a_file_through_the_field_raises_and_writes_nothing(settings, specialist):
    with pytest.raises(PhotoWriteOutsidePipelineError):
        specialist.photo.save("jane.webp", ContentFile(b"photo-bytes"), save=False)

    media_root = Path(settings.MEDIA_ROOT)
    assert [path for path in media_root.rglob("*") if path.is_file()] == []


def test_new_specialist_has_no_photo_and_a_centred_focus(specialist):
    assert _stored(
        specialist, "photo", "photo_source_sha256", "photo_focus_x", "photo_focus_y"
    ) == {"photo": "", "photo_source_sha256": "", "photo_focus_x": 50, "photo_focus_y": 50}


# --- database checks: focus point ---------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value", "check"),
    [
        ("photo_focus_x", -1, FOCUS_X_CHECK),
        ("photo_focus_x", 101, FOCUS_X_CHECK),
        ("photo_focus_y", -1, FOCUS_Y_CHECK),
        ("photo_focus_y", 101, FOCUS_Y_CHECK),
    ],
)
def test_focus_outside_0_to_100_is_rejected(salon, field, value, check):
    _assert_rejected_by(check, salon, **{field: value})


@pytest.mark.parametrize(("focus_x", "focus_y"), [(0, 100), (100, 0)])
def test_focus_at_the_bounds_is_accepted(salon, focus_x, focus_y):
    specialist = _create(salon, photo_focus_x=focus_x, photo_focus_y=focus_y)

    assert _stored(specialist, "photo_focus_x", "photo_focus_y") == {
        "photo_focus_x": focus_x,
        "photo_focus_y": focus_y,
    }


# --- database checks: source hash together with the photo -----------------------------


@pytest.mark.parametrize(
    ("has_photo", "sha256"),
    [
        pytest.param(False, VALID_SHA256, id="hash_without_photo"),
        pytest.param(True, "", id="photo_without_hash"),
        pytest.param(True, VALID_SHA256[:-1], id="63_hex_digits"),
        pytest.param(True, VALID_SHA256 + "0", id="65_hex_digits"),
        pytest.param(True, VALID_SHA256.upper(), id="uppercase_hex"),
        pytest.param(True, "g" * 64, id="not_hex"),
    ],
)
def test_source_hash_not_matching_the_photo_is_rejected(salon, has_photo, sha256):
    photo = _photo_name(salon.id) if has_photo else ""

    _assert_rejected_by(HASH_CHECK, salon, photo=photo, photo_source_sha256=sha256)


# --- database checks: the path belongs to the row's own salon -------------------------


@pytest.mark.parametrize(
    "make_name",
    [
        pytest.param(lambda own, other: _photo_name(other.id), id="other_salon_id"),
        pytest.param(lambda own, other: _photo_name(int(f"{own.id}0")), id="own_id_plus_digit"),
        pytest.param(lambda own, other: _photo_name(own.id, kind="cover"), id="other_kind"),
        pytest.param(lambda own, other: "/" + _photo_name(own.id), id="leading_slash"),
        pytest.param(lambda own, other: "https://example.com/photos/jane.jpg", id="old_url"),
    ],
)
def test_photo_path_outside_own_salon_specialist_folder_is_rejected(
    salon, other_salon, make_name: Callable[[Salon, Salon], str]
):
    _assert_rejected_by(
        PATH_CHECK,
        salon,
        photo=make_name(salon, other_salon),
        photo_source_sha256=VALID_SHA256,
    )


@pytest.mark.parametrize(
    "make_name",
    [
        pytest.param(
            lambda own, other: (
                f"salons/{own.id}/specialist/../../{other.id}/specialist/{HEX32}.webp"
            ),
            id="dot_dot",
        ),
        pytest.param(
            lambda own, other: f"salons/{own.id}/specialist/sub/{HEX32}.webp", id="subfolder"
        ),
        pytest.param(
            lambda own, other: f"salons/{own.id}/specialist/{HEX32[:15]}/{HEX32[:16]}.webp",
            id="slash_inside_32",
        ),
        pytest.param(lambda own, other: f"salons/{own.id}/specialist/{HEX32}.png", id="png"),
        pytest.param(lambda own, other: f"salons/{own.id}/specialist/{HEX32}.jpeg", id="jpeg"),
        pytest.param(
            lambda own, other: f"salons/{own.id}/specialist/{HEX32.upper()}.webp",
            id="uppercase_hex",
        ),
        pytest.param(
            lambda own, other: f"salons/{own.id}/specialist/{HEX32[:-1]}.webp", id="31_hex"
        ),
        pytest.param(lambda own, other: f"salons/{own.id}/specialist/{HEX32}0.webp", id="33_hex"),
        pytest.param(lambda own, other: f"salons/{own.id}/specialist/{HEX32}", id="no_extension"),
        pytest.param(lambda own, other: _photo_name(own.id) + "/../x", id="dot_dot_suffix"),
    ],
)
def test_photo_name_not_in_the_pipeline_format_is_rejected(
    salon, other_salon, make_name: Callable[[Salon, Salon], str]
):
    """Inside the own salon's folder, only the pipeline's exact file name is
    accepted: 32 lowercase hex digits and .webp, no further path."""
    _assert_rejected_by(
        PATH_CHECK,
        salon,
        photo=make_name(salon, other_salon),
        photo_source_sha256=VALID_SHA256,
    )


@pytest.mark.parametrize("salon_fixture", ["salon", "other_salon"])
def test_photo_in_own_salon_specialist_folder_is_accepted(request, salon_fixture):
    own_salon = request.getfixturevalue(salon_fixture)
    name = _photo_name(own_salon.id)

    specialist = _create(own_salon, photo=name, photo_source_sha256=VALID_SHA256)

    assert _stored(specialist, "photo", "photo_source_sha256") == {
        "photo": name,
        "photo_source_sha256": VALID_SHA256,
    }


# --- API: photo as an absolute storage URL ------------------------------------------

MONDAY_9_KYIV = "2026-08-17T09:00:00+03:00"
FROZEN_NOW = dt.datetime(2026, 8, 16, 0, 0, tzinfo=dt.UTC)

ENDPOINTS = ["list", "detail", "availability"]


def _store_photo_name(specialist: Specialist, name: str) -> None:
    """Sets the stored name directly, as the pipeline would after saving. ""
    leaves the hash at its default ""."""
    rows = Specialist.unscoped_objects.filter(pk=specialist.pk)
    if name:
        rows.update(photo=name, photo_source_sha256=VALID_SHA256)
    else:
        rows.update(photo="")


def _fetch_photo(
    endpoint: str,
    *,
    monkeypatch: pytest.MonkeyPatch,
    salon: Salon,
    specialist: Specialist,
    service: Any,
    **extra: str,
) -> Any:
    """The specialist's `photo` from one of the three responses that carry it.
    `specialist` is linked to `service` by the conftest fixture."""
    client = APIClient()
    base = f"/api/v1/salons/{salon.slug}"
    if endpoint == "list":
        response = client.get(f"{base}/specialists/", **extra)
        assert response.status_code == 200
        return response.data["results"][0]["photo"]
    if endpoint == "detail":
        response = client.get(f"{base}/specialists/{specialist.id}/", **extra)
        assert response.status_code == 200
        return response.data["photo"]
    monkeypatch.setattr(timezone, "now", lambda: FROZEN_NOW)
    make_working_hours(
        salon=salon,
        specialist=specialist,
        day_of_week=dt.date(2026, 8, 17).weekday(),
        start_time=dt.time(9, 0),
        end_time=dt.time(10, 15),
    )
    response = client.get(
        f"{base}/availability/specialists/",
        {"service": service.id, "datetime": MONDAY_9_KYIV},
        **extra,
    )
    assert response.status_code == 200
    return response.data["specialists"][0]["photo"]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_photo_is_the_absolute_storage_url(monkeypatch, salon, specialist, service, endpoint):
    name = _photo_name(salon.id)
    _store_photo_name(specialist, name)

    photo = _fetch_photo(
        endpoint, monkeypatch=monkeypatch, salon=salon, specialist=specialist, service=service
    )

    assert photo == f"{TEST_MEDIA_URL}{name}"


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_photo_url_does_not_follow_the_request_host(
    settings, monkeypatch, salon, specialist, service, endpoint
):
    settings.ALLOWED_HOSTS = ["bella-demo.salonhub.test"]
    name = _photo_name(salon.id)
    _store_photo_name(specialist, name)

    photo = _fetch_photo(
        endpoint,
        monkeypatch=monkeypatch,
        salon=salon,
        specialist=specialist,
        service=service,
        HTTP_HOST="bella-demo.salonhub.test",
    )

    assert photo == f"{TEST_MEDIA_URL}{name}"


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_photo_is_null_when_there_is_none(monkeypatch, salon, specialist, service, endpoint):
    _store_photo_name(specialist, "")

    photo = _fetch_photo(
        endpoint, monkeypatch=monkeypatch, salon=salon, specialist=specialist, service=service
    )

    assert photo is None
