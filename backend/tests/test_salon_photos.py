"""
Stage 19 photo pipeline, sub-step 5: Salon.cover and Salon.logo
(docs/DECISIONS.md § Salon onboarding, "Photo storage and processing").

- Salon.cover is a PhotoField of kind "cover" with a focus point
  (cover_focus_x / cover_focus_y, percent, default 50) and the SHA-256 of
  its source file (cover_source_sha256, "" when there is no cover).
- Salon.logo is a PhotoField of kind "logo" with logo_source_sha256 and no
  focus point.
- Database checks: each cover focus value is 0..100; each hash is "" exactly
  when its photo is "", otherwise 64 lowercase hex digits; a stored name is
  exactly salons/<the row's own id>/cover/<32 lowercase hex>.webp, or
  salons/<the row's own id>/logo/<32 lowercase hex>.png.

A salon's id is not known before its insert, so the tests write the photo
fields with an UPDATE of an existing salon (the checks run on updates too).
The stored name is set directly: no real file is needed. Each failing write
runs in its own savepoint (Postgres aborts the surrounding transaction after
an IntegrityError) and names the check it expects, so a row rejected by
another check does not pass.
"""

from collections.abc import Callable
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from core.fields import PhotoField
from core.photos import PhotoKind
from tenants.models import Salon

pytestmark = pytest.mark.django_db

VALID_SHA256 = "0123456789abcdef" * 4

# The pipeline's file name: 32 lowercase hex digits and the kind's extension.
HEX32 = "3f2a9c4e" * 4

FOCUS_X_CHECK = "salon_cover_focus_x_range"
FOCUS_Y_CHECK = "salon_cover_focus_y_range"

# Per photo field: its kind, file extension, hash field, the two checks, a
# wrong-but-real kind folder for the "other kind" case, and the extensions
# the field must refuse.
PHOTO_FIELDS: dict[str, dict[str, Any]] = {
    "cover": {
        "kind": PhotoKind.COVER,
        "extension": "webp",
        "hash_field": "cover_source_sha256",
        "hash_check": "salon_cover_source_sha256_matches_cover",
        "path_check": "salon_cover_path_own_salon",
        "other_kind": "logo",
        "wrong_extensions": ["png", "jpeg"],
    },
    "logo": {
        "kind": PhotoKind.LOGO,
        "extension": "png",
        "hash_field": "logo_source_sha256",
        "hash_check": "salon_logo_source_sha256_matches_logo",
        "path_check": "salon_logo_path_own_salon",
        "other_kind": "cover",
        "wrong_extensions": ["webp", "jpeg"],
    },
}

FIELD_NAMES = list(PHOTO_FIELDS)


def _photo_name(field: str, salon_id: int, kind: str | None = None) -> str:
    spec = PHOTO_FIELDS[field]
    return f"salons/{salon_id}/{kind or field}/{HEX32}.{spec['extension']}"


def _update(salon: Salon, **fields: Any) -> None:
    Salon.objects.filter(pk=salon.pk).update(**fields)


def _assert_rejected_by(check: str, salon: Salon, **fields: Any) -> None:
    with pytest.raises(IntegrityError) as exc_info, transaction.atomic():
        _update(salon, **fields)
    assert check in str(exc_info.value)


def _stored(salon: Salon, *fields: str) -> dict[str, Any]:
    return Salon.objects.filter(pk=salon.pk).values(*fields).get()


def _assert_name_rejected(field: str, salon: Salon, name: str) -> None:
    spec = PHOTO_FIELDS[field]
    _assert_rejected_by(
        spec["path_check"], salon, **{field: name, spec["hash_field"]: VALID_SHA256}
    )


# --- the fields -------------------------------------------------------------------


@pytest.mark.parametrize("field", FIELD_NAMES)
def test_salon_photo_is_a_photo_field_of_its_kind(field):
    model_field = Salon._meta.get_field(field)

    assert isinstance(model_field, PhotoField)
    assert model_field.kind == PHOTO_FIELDS[field]["kind"]


def test_new_salon_has_no_cover_or_logo_and_a_centred_cover_focus(salon):
    assert _stored(
        salon,
        "cover",
        "cover_source_sha256",
        "cover_focus_x",
        "cover_focus_y",
        "logo",
        "logo_source_sha256",
    ) == {
        "cover": "",
        "cover_source_sha256": "",
        "cover_focus_x": 50,
        "cover_focus_y": 50,
        "logo": "",
        "logo_source_sha256": "",
    }


# --- database checks: cover focus point ---------------------------------------------


@pytest.mark.parametrize(
    ("field", "value", "check"),
    [
        ("cover_focus_x", -1, FOCUS_X_CHECK),
        ("cover_focus_x", 101, FOCUS_X_CHECK),
        ("cover_focus_y", -1, FOCUS_Y_CHECK),
        ("cover_focus_y", 101, FOCUS_Y_CHECK),
    ],
)
def test_cover_focus_outside_0_to_100_is_rejected(salon, field, value, check):
    _assert_rejected_by(check, salon, **{field: value})


@pytest.mark.parametrize(("focus_x", "focus_y"), [(0, 100), (100, 0)])
def test_cover_focus_at_the_bounds_is_accepted(salon, focus_x, focus_y):
    _update(salon, cover_focus_x=focus_x, cover_focus_y=focus_y)

    assert _stored(salon, "cover_focus_x", "cover_focus_y") == {
        "cover_focus_x": focus_x,
        "cover_focus_y": focus_y,
    }


# --- database checks: source hash together with the photo -----------------------------


@pytest.mark.parametrize("field", FIELD_NAMES)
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
def test_source_hash_not_matching_the_photo_is_rejected(salon, field, has_photo, sha256):
    spec = PHOTO_FIELDS[field]
    name = _photo_name(field, salon.id) if has_photo else ""

    _assert_rejected_by(spec["hash_check"], salon, **{field: name, spec["hash_field"]: sha256})


# --- database checks: the path belongs to the row's own id ---------------------------


@pytest.mark.parametrize("field", FIELD_NAMES)
@pytest.mark.parametrize(
    "make_name",
    [
        pytest.param(lambda field, own, other: _photo_name(field, other.id), id="other_salon_id"),
        pytest.param(
            lambda field, own, other: _photo_name(field, int(f"{own.id}0")),
            id="own_id_plus_digit",
        ),
        pytest.param(
            lambda field, own, other: _photo_name(
                field, own.id, kind=PHOTO_FIELDS[field]["other_kind"]
            ),
            id="other_kind",
        ),
        pytest.param(
            lambda field, own, other: "/" + _photo_name(field, own.id), id="leading_slash"
        ),
        pytest.param(
            lambda field, own, other: "https://example.com/photos/salon.jpg", id="old_url"
        ),
    ],
)
def test_photo_path_outside_own_folder_is_rejected(
    salon, other_salon, field, make_name: Callable[[str, Salon, Salon], str]
):
    _assert_name_rejected(field, salon, make_name(field, salon, other_salon))


@pytest.mark.parametrize("field", FIELD_NAMES)
@pytest.mark.parametrize(
    "make_name",
    [
        pytest.param(
            lambda field, own, other, ext: (
                f"salons/{own.id}/{field}/../../{other.id}/{field}/{HEX32}.{ext}"
            ),
            id="dot_dot",
        ),
        pytest.param(
            lambda field, own, other, ext: f"salons/{own.id}/{field}/sub/{HEX32}.{ext}",
            id="subfolder",
        ),
        pytest.param(
            lambda field, own, other, ext: (
                f"salons/{own.id}/{field}/{HEX32[:15]}/{HEX32[:16]}.{ext}"
            ),
            id="slash_inside_32",
        ),
        pytest.param(
            lambda field, own, other, ext: f"salons/{own.id}/{field}/{HEX32.upper()}.{ext}",
            id="uppercase_hex",
        ),
        pytest.param(
            lambda field, own, other, ext: f"salons/{own.id}/{field}/{HEX32[:-1]}.{ext}",
            id="31_hex",
        ),
        pytest.param(
            lambda field, own, other, ext: f"salons/{own.id}/{field}/{HEX32}0.{ext}",
            id="33_hex",
        ),
        pytest.param(
            lambda field, own, other, ext: f"salons/{own.id}/{field}/{HEX32}",
            id="no_extension",
        ),
        pytest.param(
            lambda field, own, other, ext: f"salons/{own.id}/{field}/{HEX32}.{ext}/../x",
            id="dot_dot_suffix",
        ),
    ],
)
def test_photo_name_not_in_the_pipeline_format_is_rejected(
    salon, other_salon, field, make_name: Callable[[str, Salon, Salon, str], str]
):
    """Inside the own folder, only the pipeline's exact file name is
    accepted: 32 lowercase hex digits and the kind's extension, no further
    path."""
    extension = PHOTO_FIELDS[field]["extension"]

    _assert_name_rejected(field, salon, make_name(field, salon, other_salon, extension))


@pytest.mark.parametrize(
    ("field", "extension"),
    [
        (field, extension)
        for field, spec in PHOTO_FIELDS.items()
        for extension in spec["wrong_extensions"]
    ],
)
def test_photo_name_with_another_extension_is_rejected(salon, field, extension):
    _assert_name_rejected(field, salon, f"salons/{salon.id}/{field}/{HEX32}.{extension}")


@pytest.mark.parametrize("field", FIELD_NAMES)
@pytest.mark.parametrize("salon_fixture", ["salon", "other_salon"])
def test_photo_in_own_folder_is_accepted(request, salon_fixture, field):
    own_salon = request.getfixturevalue(salon_fixture)
    hash_field = PHOTO_FIELDS[field]["hash_field"]
    name = _photo_name(field, own_salon.id)

    _update(own_salon, **{field: name, hash_field: VALID_SHA256})

    assert _stored(own_salon, field, hash_field) == {field: name, hash_field: VALID_SHA256}
