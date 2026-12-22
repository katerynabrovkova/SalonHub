"""
Stage 19 block E, sub-step E3: gallery works in the Django admin, read-only
(docs/DECISIONS.md § "Django admin"; § "Salon look", "Gallery of works").

- nobody adds, changes or deletes a work here, a superuser included, and the
  list offers no bulk delete: photos and works change only through the salon
  import;
- the work page shows both photos as previews with their focus points and
  hashes; the list shows no photos;
- the list costs no query per row, although `specialist` may be empty.

Not here: the preview's HTML and escaping (tests/test_admin_photo_previews.py),
reading across salons and the name order (tests/test_admin_tenant_scoping.py).
"""

import re
from typing import Any

import pytest

from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from gallery.models import GalleryItem
from tenants.models import Salon
from tests.admin_forms import change_url
from tests.test_admin_photo_previews import EMPTY_PREVIEW, PREVIEW_TEMPLATE, _readonly_contents
from tests.test_admin_query_counts import _assert_no_query_per_row, _service, _specialist

pytestmark = pytest.mark.django_db

LIST_URL = "/admin/gallery/galleryitem/"
PHOTO_SHA256 = "0123456789abcdef" * 4
BEFORE_SHA256 = "fedcba9876543210" * 4


def _create(salon: Salon, service: Service, **fields: Any) -> GalleryItem:
    return GalleryItem.unscoped_objects.create(salon=salon, service=service, **fields)


def _stored_rows() -> list[dict[str, Any]]:
    return list(GalleryItem.unscoped_objects.order_by("pk").values())


@pytest.fixture
def operator(client, superuser):
    client.force_login(superuser)
    return client


@pytest.fixture
def work(salon, service, specialist) -> GalleryItem:
    """A work with a specialist and both photos."""
    return _create(
        salon,
        service,
        specialist=specialist,
        photo=f"salons/{salon.id}/gallery/{'3f2a9c4e' * 4}.webp",
        photo_source_sha256=PHOTO_SHA256,
        photo_focus_x=20,
        photo_focus_y=80,
        before_photo=f"salons/{salon.id}/before/{'5b7d1e60' * 4}.webp",
        before_photo_source_sha256=BEFORE_SHA256,
        before_photo_focus_x=30,
        before_photo_focus_y=70,
    )


@pytest.fixture
def bare_work(other_salon) -> GalleryItem:
    """The other salon's work, without a specialist or photos."""
    with tenant_context(other_salon.id):
        category = ServiceCategory.objects.create(salon=other_salon, name={"en": "Hair"})
        service = Service.objects.create(
            salon=other_salon,
            category=category,
            name={"en": "Balayage"},
            duration_minutes=30,
            price="300.00",
        )
    return _create(other_salon, service, show_on_home=True)


# --- the work page ----------------------------------------------------------------


def test_work_page_shows_both_previews_focus_points_and_hashes(operator, work):
    response = operator.get(change_url(work))

    assert response.status_code == 200
    shown = {
        name: _readonly_contents(response, name)
        for photo in ("photo", "before_photo")
        for name in (
            f"{photo}_preview",
            f"{photo}_focus_x",
            f"{photo}_focus_y",
            f"{photo}_source_sha256",
        )
    }
    assert shown == {
        "photo_preview": PREVIEW_TEMPLATE.format(work.photo.url),
        "photo_focus_x": "20",
        "photo_focus_y": "80",
        "photo_source_sha256": PHOTO_SHA256,
        "before_photo_preview": PREVIEW_TEMPLATE.format(work.before_photo.url),
        "before_photo_focus_x": "30",
        "before_photo_focus_y": "70",
        "before_photo_source_sha256": BEFORE_SHA256,
    }


def test_page_of_a_work_without_photos_or_specialist_shows_dashes(operator, bare_work):
    response = operator.get(change_url(bare_work))

    assert response.status_code == 200
    assert _readonly_contents(response, "photo_preview") == EMPTY_PREVIEW
    assert _readonly_contents(response, "before_photo_preview") == EMPTY_PREVIEW


def test_work_page_has_no_file_input_raw_file_or_save_and_delete_buttons(operator, work):
    response = operator.get(change_url(work))

    assert response.status_code == 200
    html = response.content.decode()
    names = {
        field.field["name"]
        for fieldset in response.context["adminform"]
        for line in fieldset
        for field in line
    }
    assert names.isdisjoint({"photo", "before_photo"})
    assert 'type="file"' not in html
    assert 'name="_save"' not in html
    assert "deletelink" not in html


# --- nothing can be written -------------------------------------------------------


@pytest.mark.parametrize(
    ("action", "method"),
    [
        # GET on "change" is the read-only page above.
        ("add", "get"),
        ("add", "post"),
        ("change", "post"),
        ("delete", "get"),
        ("delete", "post"),
    ],
)
def test_add_change_and_delete_are_refused_for_a_superuser(operator, work, action, method):
    before = _stored_rows()
    url = f"{LIST_URL}add/" if action == "add" else f"{LIST_URL}{work.pk}/{action}/"
    data = {
        "salon": work.salon_id,
        "service": work.service_id,
        "show_on_home": "on",
        "_save": "Save",
        "post": "yes",  # the delete confirmation
    }

    response = getattr(operator, method)(url, data if method == "post" else None)

    assert response.status_code == 403
    assert _stored_rows() == before


def test_list_has_no_delete_action_and_ignores_a_posted_one(operator, work):
    before = _stored_rows()

    response = operator.get(LIST_URL)
    assert response.status_code == 200
    assert "delete_selected" not in response.content.decode()

    operator.post(
        LIST_URL,
        {"action": "delete_selected", "index": "0", "_selected_action": work.pk, "post": "yes"},
    )
    assert _stored_rows() == before


# --- the list ---------------------------------------------------------------------


def test_list_shows_works_of_every_salon_with_and_without_a_specialist(
    operator, work, bare_work, service, specialist
):
    response = operator.get(LIST_URL)

    assert response.status_code == 200
    assert list(response.context["cl"].list_display) == [
        "salon",
        "service",
        "specialist",
        "show_on_home",
        "created_at",
    ]
    html = response.content.decode()
    # Newest first; "-" is Django's own empty value.
    assert re.findall(r'class="field-service[^"]*">([^<]*)<', html) == ["Balayage", str(service)]
    assert re.findall(r'class="field-specialist[^"]*">([^<]*)<', html) == ["-", str(specialist)]
    assert work.photo.url not in html


def test_list_has_no_query_per_row(client, superuser):
    """Names only in the salon's own language, so each one also reads the
    salon of the service and of the specialist."""

    def add_row(salon: Salon) -> None:
        _create(salon, _service(salon), specialist=_specialist(salon))

    _assert_no_query_per_row(client, superuser, lambda _salon: LIST_URL, add_row)


# --- __str__ ----------------------------------------------------------------------


def test_str_names_the_work_without_a_query(work, django_assert_num_queries):
    fresh = GalleryItem.unscoped_objects.get(pk=work.pk)

    with django_assert_num_queries(0):
        assert str(fresh) == f"Work {work.pk}"
