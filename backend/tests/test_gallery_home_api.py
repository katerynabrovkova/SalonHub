"""
Stage 19 block E, sub-step E5: the works on the home page
(docs/DECISIONS.md § "Salon look", "Gallery of works"):
`GET /api/v1/salons/<slug>/gallery/home/`.

- A plain list of 0 to 6 works, newest first: the flagged ones only, even
  when fewer than 6; when none is flagged, the 6 newest. A work without its
  main photo does not count as flagged.
- One query besides the middleware's salon lookup.
- Public (no authentication), GET only; `show_gallery` off changes nothing.

What one work looks like is tested on the list (tests/test_gallery_list_api.py);
here only that both endpoints give the same JSON.
"""

import datetime as dt
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from catalog.models import Service
from gallery.models import GalleryItem
from tenants.models import Salon
from tests.conftest import enable_uk
from tests.test_gallery_list_api import (
    VALID_SHA256,
    _category,
    _photo_name,
    _service,
    _specialist,
    _work,
)

pytestmark = pytest.mark.django_db


def _url(salon: Salon) -> str:
    return f"/api/v1/salons/{salon.slug}/gallery/home/"


def _get(salon: Salon, **params: object) -> list[dict[str, Any]]:
    response = APIClient().get(_url(salon), params)
    assert response.status_code == 200
    return response.json()


def _ids(salon: Salon) -> list[int]:
    return [work["id"] for work in _get(salon)]


@pytest.fixture
def manicure(salon) -> Service:
    return _service(_category(salon, "Nails"), "Manicure")


# --- which works ------------------------------------------------------------------


def test_the_6_newest_when_none_is_flagged(salon, manicure):
    works = [_work(manicure) for _ in range(7)]
    # The newest has the lowest id, so ordering by id alone fails.
    for day, work in enumerate(reversed(works), start=1):
        GalleryItem.unscoped_objects.filter(pk=work.pk).update(
            created_at=dt.datetime(2026, 5, day, 10, 0, tzinfo=dt.UTC)
        )

    assert _ids(salon) == [work.id for work in works[:6]]


def test_only_the_flagged_works_even_when_they_are_older_and_fewer_than_6(salon, manicure):
    older, newer = (_work(manicure, show_on_home=True) for _ in range(2))
    for _ in range(6):
        _work(manicure)

    assert _ids(salon) == [newer.id, older.id]


def test_the_6_newest_flagged_when_more_are_flagged(salon, manicure):
    flagged = [_work(manicure, show_on_home=True) for _ in range(7)]
    _work(manicure)

    assert _ids(salon) == [work.id for work in reversed(flagged[1:])]


def test_a_flagged_work_without_a_main_photo_does_not_count_as_flagged(salon, manicure):
    works = [_work(manicure) for _ in range(7)]
    _work(manicure, show_on_home=True, photo="", photo_source_sha256="")

    assert _ids(salon) == [work.id for work in reversed(works[1:])]


def test_works_of_an_inactive_service_or_category_stay(salon, manicure):
    old_service = _service(manicure.category, "Old service", is_active=False)
    old_category = _category(salon, "Old category", is_active=False)
    of_old_service = _work(old_service)
    in_old_category = _work(_service(old_category, "Haircut"))

    assert _ids(salon) == [in_old_category.id, of_old_service.id]


def test_a_salon_without_works_gets_an_empty_list(salon):
    assert _get(salon) == []


def test_another_salons_works_and_flags_change_nothing(salon, other_salon, manicure):
    ours = [_work(manicure) for _ in range(2)]
    theirs = _service(_category(other_salon, "Hair"), "Haircut")
    their_flagged = _work(theirs, show_on_home=True)
    _work(theirs)

    # Their flag does not hide our unflagged works, and ours do not join theirs.
    assert _ids(salon) == [ours[1].id, ours[0].id]
    assert _ids(other_salon) == [their_flagged.id]


# --- one work ---------------------------------------------------------------------


def test_works_have_the_same_json_as_in_the_list(salon):
    enable_uk(salon)
    service = _service(_category(salon, "Nails"), {"en": "Manicure", "uk": "Манікюр"})
    _work(
        service,
        _specialist(salon, {"en": "Ann", "uk": "Анна"}),
        before_photo=_photo_name(salon, "before"),
        before_photo_source_sha256=VALID_SHA256,
    )
    _work(service, _specialist(salon, "Former", is_active=False))

    home = _get(salon, lang="uk")

    listed = APIClient().get(f"/api/v1/salons/{salon.slug}/gallery/", {"lang": "uk"})
    assert home == listed.json()["results"]
    # Not equal because both are wrong or empty.
    assert [work["service"]["name"] for work in home] == ["Манікюр", "Манікюр"]
    assert [work["specialist"] and work["specialist"]["name"] for work in home] == [None, "Анна"]


# --- the query --------------------------------------------------------------------


def test_the_query_orders_by_the_flag_then_created_at_then_id(salon, manicure):
    """Read from the SQL: rows can come in the right order by chance."""
    _work(manicure)

    with CaptureQueriesContext(connection) as queries:
        assert APIClient().get(_url(salon)).status_code == 200

    _, order_by = queries[-1]["sql"].split(" ORDER BY ")
    assert order_by.split(" LIMIT ")[0] == (
        '"gallery_galleryitem"."show_on_home" DESC, '
        '"gallery_galleryitem"."created_at" DESC, '
        '"gallery_galleryitem"."id" DESC'
    )


@pytest.mark.parametrize("works", [1, 7])
def test_query_count_does_not_grow_with_the_works(salon, django_assert_num_queries, works):
    # Every work has its own category, service and specialist.
    for i in range(works):
        service = _service(_category(salon, f"Category {i}"), f"Service {i}")
        _work(service, _specialist(salon, f"Specialist {i}"))

    # The salon lookup in TenantResolutionMiddleware and the works.
    with django_assert_num_queries(2):
        response = APIClient().get(_url(salon))
        assert response.status_code == 200
    assert len(response.json()) == min(works, 6)


# --- access -----------------------------------------------------------------------


def test_it_answers_when_show_gallery_is_off(salon, manicure):
    work = _work(manicure)
    Salon.objects.filter(pk=salon.pk).update(show_gallery=False)

    assert _ids(salon) == [work.id]


@pytest.mark.parametrize("credential", ["cookie", "bearer_header"])
def test_an_invalid_credential_is_ignored(salon, manicure, credential):
    work = _work(manicure)
    client = APIClient()
    if credential == "cookie":
        client.cookies["access_token"] = "this-is-not-a-jwt"
    else:
        client.credentials(HTTP_AUTHORIZATION="Bearer this-is-not-a-jwt")

    response = client.get(_url(salon))

    assert response.status_code == 200
    assert [listed["id"] for listed in response.json()] == [work.id]


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_writes_are_refused(salon, method):
    response = getattr(APIClient(), method)(_url(salon), {}, format="json")

    assert response.status_code == 405
