"""
Stage 19 photo pipeline, sub-step 7: read-only photo previews in the Django
admin (docs/DECISIONS.md § Salon onboarding, "Photo storage and processing").

- every PhotoField of Salon (cover, logo) and Specialist (photo) is shown on
  its change page as a read-only preview, "<name>_preview": an <img> with the
  storage URL, or "—" when there is no photo;
- the raw file field is never in the form (no file input), and the focus
  point and source hash are read-only, so a POST carrying photo, focus or
  hash values changes none of them;
- the preview HTML escapes the URL (tested on the function itself: the
  database checks no longer let such a name be stored).
"""

from dataclasses import dataclass
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Model
from django.test import Client
from django.utils.html import escape

from specialists.models import Specialist
from tenants.models import Salon
from tests.admin_forms import change_url, form_post_data, rendered_form

pytestmark = pytest.mark.django_db

PREVIEW_TEMPLATE = '<img src="{}" alt="" style="max-width:160px;max-height:160px">'
EMPTY_PREVIEW = "—"

# The pipeline's file names: 32 lowercase hex digits and the kind's extension.
STORED_HEX = "3f2a9c4e" * 4
STORED_SHA256 = "0123456789abcdef" * 4
POSTED_SHA256 = "fedcba9876543210" * 4


@dataclass(frozen=True)
class PhotoCase:
    model: str  # "salon" or "specialist"
    field: str
    extension: str
    focus_fields: tuple[str, ...]
    hash_field: str

    def __str__(self) -> str:
        return f"{self.model}.{self.field}"

    def name(self, salon_id: int) -> str:
        kind = "specialist" if self.model == "specialist" else self.field
        return f"salons/{salon_id}/{kind}/{STORED_HEX}.{self.extension}"


COVER = PhotoCase(
    "salon", "cover", "webp", ("cover_focus_x", "cover_focus_y"), "cover_source_sha256"
)
LOGO = PhotoCase("salon", "logo", "png", (), "logo_source_sha256")
PHOTO = PhotoCase(
    "specialist", "photo", "webp", ("photo_focus_x", "photo_focus_y"), "photo_source_sha256"
)
CASES = [pytest.param(case, id=str(case)) for case in (COVER, LOGO, PHOTO)]
CASES_BY_MODEL = {"salon": (COVER, LOGO), "specialist": (PHOTO,)}


@pytest.fixture
def admin_client(superuser) -> Client:
    """A logged-in operator whose requests answer 500 instead of raising, so
    an upload through the field fails on an assertion."""
    client = Client(raise_request_exception=False)
    client.force_login(superuser)
    return client


@pytest.fixture
def objects(salon: Salon) -> dict[str, Model]:
    specialist = Specialist.unscoped_objects.create(salon=salon, name={"en": "Specialist"})
    return {"salon": salon, "specialist": specialist}


def _salon_id(obj: Model) -> int:
    return obj.pk if isinstance(obj, Salon) else obj.salon_id  # type: ignore[attr-defined]


def _store(obj: Model, **fields: Any) -> None:
    type(obj)._base_manager.filter(pk=obj.pk).update(**fields)


def _stored(obj: Model, *fields: str) -> dict[str, Any]:
    return type(obj)._base_manager.filter(pk=obj.pk).values(*fields).get()


def _store_photo(obj: Model, case: PhotoCase) -> str:
    name = case.name(_salon_id(obj))
    focus = dict(zip(case.focus_fields, (30, 70)[: len(case.focus_fields)], strict=True))
    _store(obj, **{case.field: name, case.hash_field: STORED_SHA256}, **focus)
    return name


def _readonly_contents(response: Any, name: str) -> str:
    for fieldset in response.context["adminform"]:
        for line in fieldset:
            for field in line:
                if field.is_readonly and field.field["name"] == name:
                    return str(field.contents())
    raise AssertionError(f"no read-only field {name!r} on the page")


# --- the preview --------------------------------------------------------------------


@pytest.mark.parametrize("case", CASES)
def test_change_page_shows_a_preview_of_the_stored_photo(admin_client, objects, case):
    obj = objects[case.model]
    name = _store_photo(obj, case)
    url = type(obj)._meta.get_field(case.field).storage.url(name)  # type: ignore[attr-defined]
    expected = PREVIEW_TEMPLATE.format(escape(url))

    response = admin_client.get(change_url(obj))

    assert response.status_code == 200
    assert _readonly_contents(response, f"{case.field}_preview") == expected
    assert expected in response.content.decode()


@pytest.mark.parametrize("case", CASES)
def test_empty_photo_shows_a_dash(admin_client, objects, case):
    response = admin_client.get(change_url(objects[case.model]))

    assert response.status_code == 200
    assert _readonly_contents(response, f"{case.field}_preview") == EMPTY_PREVIEW


# --- what the form holds ------------------------------------------------------------


@pytest.mark.parametrize("case", CASES)
def test_focus_and_hash_fields_are_read_only(admin_client, objects, case):
    obj = objects[case.model]
    _store_photo(obj, case)

    response = admin_client.get(change_url(obj))

    assert response.status_code == 200
    form_fields = response.context["adminform"].form.fields
    for field in (*case.focus_fields, case.hash_field):
        assert field not in form_fields
    for field in case.focus_fields:
        assert _readonly_contents(response, field) in {"30", "70"}
    assert _readonly_contents(response, case.hash_field) == STORED_SHA256


@pytest.mark.parametrize("model", list(CASES_BY_MODEL))
def test_change_page_has_no_file_input(admin_client, objects, model):
    obj = objects[model]
    for case in CASES_BY_MODEL[model]:
        _store_photo(obj, case)

    response = admin_client.get(change_url(obj))

    assert response.status_code == 200
    assert 'type="file"' not in response.content.decode()
    form_fields = response.context["adminform"].form.fields
    for case in CASES_BY_MODEL[model]:
        assert case.field not in form_fields


@pytest.mark.parametrize("model", list(CASES_BY_MODEL))
def test_post_with_photo_focus_and_hash_values_changes_none_of_them(admin_client, objects, model):
    obj = objects[model]
    cases = CASES_BY_MODEL[model]
    for case in cases:
        _store_photo(obj, case)
    fields = [f for case in cases for f in (case.field, *case.focus_fields, case.hash_field)]
    before = _stored(obj, *fields)
    url = change_url(obj)
    data = form_post_data(rendered_form(admin_client, url))
    for case in cases:
        data[case.field] = SimpleUploadedFile(
            f"upload.{case.extension}", b"not processed", content_type="image/webp"
        )
        data[case.hash_field] = POSTED_SHA256
        for focus in case.focus_fields:
            data[focus] = "10"

    response = admin_client.post(url, data)

    assert response.status_code == 302, response.content.decode()[:2000]
    assert _stored(obj, *fields) == before


# --- the preview function -----------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        pytest.param('/media/a"onerror="alert(1).webp', id="double_quote"),
        pytest.param("/media/a'b.webp", id="single_quote"),
        pytest.param("/media/<script>x</script>.webp", id="angle_brackets"),
        pytest.param("/media/a.webp?x=1&y=2", id="ampersand"),
    ],
)
def test_preview_html_escapes_the_url(url):
    from core.admin import photo_preview_html

    html = photo_preview_html(url)

    assert html == PREVIEW_TEMPLATE.format(escape(url))
    # Only the template's own three attributes open and close quotes, and the
    # only tag is the template's <img>.
    assert html.count('"') == 6
    assert html.count("<") == 1


def test_preview_html_of_no_url_is_a_dash():
    from core.admin import photo_preview_html

    assert photo_preview_html("") == EMPTY_PREVIEW
