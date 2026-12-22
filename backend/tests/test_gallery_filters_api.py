"""
Stage 19 block E, sub-step E6: the filter options of the works page
(docs/DECISIONS.md § "Salon look", "Gallery of works"):
`GET /api/v1/salons/<slug>/gallery/filters/`.

- Exactly {"categories": [{id, name}], "specialists": [{id, name}]}: the
  active ones with at least one work the API returns. The two lists do not
  narrow each other.
- The order is that of the categories and specialists endpoints: categories
  by `ordering, id`, specialists by `created_at, id`.
- Two queries besides the middleware's salon lookup.
- Public (no authentication), GET only; `show_gallery` off changes nothing.

Which works the API returns, and what filtering by an id gives, is tested on
the list (tests/test_gallery_list_api.py).
"""

import datetime as dt
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from specialists.models import Specialist
from tenants.models import Salon
from tests.conftest import enable_uk
from tests.test_gallery_list_api import _category, _service, _specialist, _work

pytestmark = pytest.mark.django_db

NO_PHOTO = {"photo": "", "photo_source_sha256": ""}


def _url(salon: Salon) -> str:
    return f"/api/v1/salons/{salon.slug}/gallery/filters/"


def _get(salon: Salon, **params: object) -> dict[str, Any]:
    response = APIClient().get(_url(salon), params)
    assert response.status_code == 200
    return response.json()


def _ids(salon: Salon, **params: object) -> dict[str, list[int]]:
    return {
        key: [option["id"] for option in options] for key, options in _get(salon, **params).items()
    }


# --- the response -----------------------------------------------------------------


def test_the_response_has_exactly_the_agreed_keys_and_values(salon):
    nails = _category(salon, "Nails")
    ann = _specialist(salon, "Ann")
    _work(_service(nails, "Manicure"), ann)

    assert _get(salon) == {
        "categories": [{"id": nails.id, "name": "Nails"}],
        "specialists": [{"id": ann.id, "name": "Ann"}],
    }


def test_names_follow_lang(salon):
    enable_uk(salon)
    nails = _category(salon, "Nails")
    nails.name = {"en": "Nails", "uk": "Нігті"}
    nails.save()
    _work(_service(nails, "Manicure"), _specialist(salon, {"en": "Ann", "uk": "Анна"}))

    body = _get(salon, lang="uk")

    assert [option["name"] for option in body["categories"]] == ["Нігті"]
    assert [option["name"] for option in body["specialists"]] == ["Анна"]


# --- which options ----------------------------------------------------------------


def test_only_rows_with_a_visible_work_and_each_once(salon):
    nails = _category(salon, "Nails")
    ann = _specialist(salon, "Ann")
    # Two services, so the category is reached by more than one path.
    for name in ("Manicure", "Pedicure"):
        service = _service(nails, name)
        for _ in range(2):
            _work(service, ann)
    # A service and a specialist without works, and with only a photoless one.
    _service(_category(salon, "No works"), "No works")
    _specialist(salon, "No works")
    _work(
        _service(_category(salon, "No photo"), "No photo"),
        _specialist(salon, "No photo"),
        **NO_PHOTO,
    )

    assert _ids(salon) == {"categories": [nails.id], "specialists": [ann.id]}


def test_inactive_rows_are_not_options_and_the_specialist_is_named_nowhere(salon):
    nails = _category(salon, "Nails")
    old_category = _category(salon, "Old category", is_active=False)
    ann = _specialist(salon, "Ann")
    # An id no other number in the response can contain.
    former = _specialist(salon, "Zoryana", id=987_654_321, is_active=False)
    # Each work has one inactive side; its other side is still an option.
    _work(_service(nails, "Manicure"), former)
    _work(_service(old_category, "Old service"), ann)

    response = APIClient().get(_url(salon))

    assert response.status_code == 200
    assert response.json() == {
        "categories": [{"id": nails.id, "name": "Nails"}],
        "specialists": [{"id": ann.id, "name": "Ann"}],
    }
    text = response.content.decode()
    assert "Zoryana" not in text
    assert str(former.id) not in text


def test_a_work_of_an_inactive_service_still_counts(salon):
    nails = _category(salon, "Nails")
    ann = _specialist(salon, "Ann")
    _work(_service(nails, "Manicure", is_active=False), ann)

    assert _ids(salon) == {"categories": [nails.id], "specialists": [ann.id]}


def test_the_lists_do_not_narrow_each_other(salon):
    nails, hair = _category(salon, "Nails"), _category(salon, "Hair")
    jane, ann = _specialist(salon, "Jane"), _specialist(salon, "Ann")
    _work(_service(nails, "Manicure"), jane)
    _work(_service(hair, "Haircut"), ann)
    everything = {"categories": [nails.id, hair.id], "specialists": [jane.id, ann.id]}

    assert _ids(salon) == everything
    assert _ids(salon, category=hair.id) == everything
    assert _ids(salon, specialist=ann.id) == everything
    assert _ids(salon, category=hair.id, specialist=ann.id) == everything


def test_every_option_finds_a_work_in_the_list(salon):
    nails, hair = _category(salon, "Nails"), _category(salon, "Hair")
    old_category = _category(salon, "Old category", is_active=False)
    jane, ann = _specialist(salon, "Jane"), _specialist(salon, "Ann")
    former = _specialist(salon, "Former", is_active=False)
    _work(_service(nails, "Manicure", is_active=False), former)
    _work(_service(old_category, "Old service"), jane)
    _work(_service(hair, "Haircut"), ann, **NO_PHOTO)

    options = _ids(salon)

    assert options == {"categories": [nails.id], "specialists": [jane.id]}
    list_url = f"/api/v1/salons/{salon.slug}/gallery/"
    for param, key in (("category", "categories"), ("specialist", "specialists")):
        for option in options[key]:
            assert APIClient().get(list_url, {param: option}).json()["count"] == 1


def test_another_salons_rows_change_nothing(salon, other_salon):
    expected = {}
    for owner in (salon, other_salon):
        category = _category(owner, "Nails")
        specialist = _specialist(owner, "Ann")
        _work(_service(category, "Manicure"), specialist)
        expected[owner.slug] = {"categories": [category.id], "specialists": [specialist.id]}

    assert _ids(salon) == expected[salon.slug]
    assert _ids(other_salon) == expected[other_salon.slug]


def test_a_salon_without_works_gets_two_empty_lists(salon):
    _service(_category(salon, "Nails"), "Manicure")
    _specialist(salon, "Ann")

    assert _get(salon) == {"categories": [], "specialists": []}


# --- order ------------------------------------------------------------------------


def test_the_order_is_that_of_the_categories_and_specialists_endpoints(salon):
    # The last created comes first in both lists, so ordering by id fails.
    categories = [
        _category(salon, name, ordering=ordering)
        for name, ordering in (("Hair", 2), ("Brows", 2), ("Nails", 1))
    ]
    specialists = [_specialist(salon, name) for name in ("Jane", "Ann", "Eve")]
    for specialist, day in zip(specialists, (2, 3, 1), strict=True):
        Specialist.unscoped_objects.filter(pk=specialist.pk).update(
            created_at=dt.datetime(2026, 5, day, 10, 0, tzinfo=dt.UTC)
        )
    for category, specialist in zip(categories, specialists, strict=True):
        _work(_service(category, "Service of " + category.name["en"]), specialist)

    hair, brows, nails = categories
    jane, ann, eve = specialists
    assert _ids(salon) == {
        "categories": [nails.id, hair.id, brows.id],
        "specialists": [eve.id, jane.id, ann.id],
    }
    base = f"/api/v1/salons/{salon.slug}"
    for key, path in (("categories", "categories"), ("specialists", "specialists")):
        listed = APIClient().get(f"{base}/{path}/").json()["results"]
        assert _ids(salon)[key] == [row["id"] for row in listed]


def test_the_queries_end_their_order_with_the_id(salon):
    """Read from the SQL: tied rows can come in the right order by chance."""
    _work(_service(_category(salon, "Nails"), "Manicure"), _specialist(salon, "Ann"))

    with CaptureQueriesContext(connection) as queries:
        assert APIClient().get(_url(salon)).status_code == 200

    # The first query is the salon lookup.
    assert {query["sql"].split(" ORDER BY ")[-1] for query in queries.captured_queries[1:]} == {
        '"catalog_servicecategory"."ordering" ASC, "catalog_servicecategory"."id" ASC',
        '"specialists_specialist"."created_at" ASC, "specialists_specialist"."id" ASC',
    }


# --- query count ------------------------------------------------------------------


@pytest.mark.parametrize("rows", [1, 10])
def test_query_count_does_not_grow_with_the_works_and_options(
    salon, django_assert_num_queries, rows
):
    for i in range(rows):
        service = _service(_category(salon, f"Category {i}"), f"Service {i}")
        specialist = _specialist(salon, f"Specialist {i}")
        for _ in range(rows):
            _work(service, specialist)

    # The salon lookup in TenantResolutionMiddleware, the categories and the
    # specialists.
    with django_assert_num_queries(3):
        response = APIClient().get(_url(salon))
        assert response.status_code == 200
    assert {key: len(options) for key, options in response.json().items()} == {
        "categories": rows,
        "specialists": rows,
    }


# --- access -----------------------------------------------------------------------


def test_it_answers_when_show_gallery_is_off(salon):
    nails = _category(salon, "Nails")
    _work(_service(nails, "Manicure"))
    Salon.objects.filter(pk=salon.pk).update(show_gallery=False)

    assert _ids(salon) == {"categories": [nails.id], "specialists": []}


@pytest.mark.parametrize("credential", ["cookie", "bearer_header"])
def test_an_invalid_credential_is_ignored(salon, credential):
    client = APIClient()
    if credential == "cookie":
        client.cookies["access_token"] = "this-is-not-a-jwt"
    else:
        client.credentials(HTTP_AUTHORIZATION="Bearer this-is-not-a-jwt")

    response = client.get(_url(salon))

    assert response.status_code == 200
    assert response.json() == {"categories": [], "specialists": []}


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_writes_are_refused(salon, method):
    response = getattr(APIClient(), method)(_url(salon), {}, format="json")

    assert response.status_code == 405
