"""
Stage 19 block E, sub-step E4: the public gallery list
(docs/DECISIONS.md § "Salon look", "Gallery of works"):
`GET /api/v1/salons/<slug>/gallery/?category=&specialist=&page=&page_size=`.

- Public (no authentication), GET only, the standard page; `count` follows
  the filters. Two queries besides the middleware's salon lookup.
- One work is exactly id, photo, photo_focus, before_photo,
  before_photo_focus, service {id, name, is_active}, specialist {id, name} or
  null.
- Newest first, `id` breaks ties. A work without its main photo is neither
  listed nor counted.
- An inactive service or category keeps the work; an inactive specialist is
  null. Filtering by an inactive row, another salon's row, an unknown id or a
  too large id gives the same empty page.

No specialist here is linked to the service of her work, so every test that
sees her name also shows that a work keeps a specialist who does not perform
its service.

Not here, because generic tests cover it: which values are an id
(tests/test_id_query_params.py), an unknown or inactive slug
(tests/test_tenant_resolution_middleware.py), the language fallback
(tests/test_request_language.py, tests/test_core_i18n.py), the default
manager and ordering of the model (tests/test_gallery_item_model.py). The
home and filters endpoints are E5 and E6.
"""

import datetime as dt
import uuid
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from catalog.models import Service, ServiceCategory
from gallery.models import GalleryItem
from specialists.models import Specialist
from tenants.models import Salon
from tests.conftest import TEST_MEDIA_URL, enable_uk

pytestmark = pytest.mark.django_db

VALID_SHA256 = "0123456789abcdef" * 4
UNKNOWN_ID = 999_999_999
TOO_LARGE_ID = 2**63  # one above the largest BigAutoField value

EMPTY_PAGE = {"count": 0, "next": None, "previous": None, "results": []}


def _url(salon: Salon) -> str:
    return f"/api/v1/salons/{salon.slug}/gallery/"


def _get(salon: Salon, **params: object) -> dict[str, Any]:
    response = APIClient().get(_url(salon), params)
    assert response.status_code == 200
    return response.json()


def _ids(salon: Salon, **params: object) -> list[int]:
    """The ids of a list that fits on one page, whose count must agree."""
    body = _get(salon, **params)
    ids = [work["id"] for work in body["results"]]
    assert body["count"] == len(ids)
    return ids


def _category(salon: Salon, name: str, **fields: Any) -> ServiceCategory:
    return ServiceCategory.unscoped_objects.create(salon=salon, name={"en": name}, **fields)


def _translations(name: str | dict[str, str]) -> dict[str, str]:
    return {"en": name} if isinstance(name, str) else name


def _service(category: ServiceCategory, name: str | dict[str, str], **fields: Any) -> Service:
    return Service.unscoped_objects.create(
        salon=category.salon,
        category=category,
        name=_translations(name),
        duration_minutes=30,
        price="300.00",
        **fields,
    )


def _specialist(salon: Salon, name: str | dict[str, str], **fields: Any) -> Specialist:
    return Specialist.unscoped_objects.create(salon=salon, name=_translations(name), **fields)


def _photo_name(salon: Salon, kind: str) -> str:
    """A stored name as the photo pipeline writes it; no file is needed."""
    return f"salons/{salon.id}/{kind}/{uuid.uuid4().hex}.webp"


def _unsaved_work(service: Service, specialist: Specialist | None, **fields: Any) -> GalleryItem:
    values: dict[str, Any] = {
        "photo": _photo_name(service.salon, "gallery"),
        "photo_source_sha256": VALID_SHA256,
    }
    return GalleryItem(
        salon=service.salon, service=service, specialist=specialist, **(values | fields)
    )


def _work(service: Service, specialist: Specialist | None = None, **fields: Any) -> GalleryItem:
    """A work with a main photo; a later one is newer."""
    work = _unsaved_work(service, specialist, **fields)
    work.save()
    return work


# --- one work ---------------------------------------------------------------------


def test_works_have_exactly_the_agreed_keys_and_values(salon):
    """The whole body is compared, so any extra key (a hash, salon,
    show_on_home, created_at...) fails here, at every level."""
    category = _category(salon, "Nails")
    manicure = _service(category, "Manicure")
    pedicure = _service(category, "Pedicure")
    _specialist(salon, "Jane")
    ann = _specialist(salon, "Ann")
    # The focus point stored for a missing "before" photo must not show.
    bare = _work(manicure, before_photo_focus_x=11, before_photo_focus_y=12)
    full = _work(
        pedicure,
        ann,
        show_on_home=True,
        photo_focus_x=20,
        photo_focus_y=80,
        before_photo=_photo_name(salon, "before"),
        before_photo_source_sha256=VALID_SHA256,
        before_photo_focus_x=30,
        before_photo_focus_y=70,
    )

    assert _get(salon) == {
        "count": 2,
        "next": None,
        "previous": None,
        "results": [
            {
                "id": full.id,
                "photo": f"{TEST_MEDIA_URL}{full.photo.name}",
                "photo_focus": {"x": 20, "y": 80},
                "before_photo": f"{TEST_MEDIA_URL}{full.before_photo.name}",
                "before_photo_focus": {"x": 30, "y": 70},
                "service": {"id": pedicure.id, "name": "Pedicure", "is_active": True},
                "specialist": {"id": ann.id, "name": "Ann"},
            },
            {
                "id": bare.id,
                "photo": f"{TEST_MEDIA_URL}{bare.photo.name}",
                "photo_focus": {"x": 50, "y": 50},
                "before_photo": None,
                "before_photo_focus": None,
                "service": {"id": manicure.id, "name": "Manicure", "is_active": True},
                "specialist": None,
            },
        ],
    }


def test_service_and_specialist_names_follow_lang(salon):
    enable_uk(salon)
    service = _service(_category(salon, "Nails"), {"en": "Manicure", "uk": "Манікюр"})
    _work(service, _specialist(salon, {"en": "Ann", "uk": "Анна"}))

    [work] = _get(salon, lang="uk")["results"]

    assert work["service"]["name"] == "Манікюр"
    assert work["specialist"]["name"] == "Анна"


# --- order and pages --------------------------------------------------------------


def test_newest_first_and_id_breaks_ties_across_a_page_boundary(salon):
    service = _service(_category(salon, "Nails"), "Manicure")
    newest, tied_1, tied_2, tied_3, oldest = (_work(service) for _ in range(5))
    # The newest has the lowest id and the oldest the highest, so ordering by
    # id alone fails too.
    works = GalleryItem.unscoped_objects
    for day, tied in ((3, [newest]), (2, [tied_1, tied_2, tied_3]), (1, [oldest])):
        works.filter(pk__in=[work.pk for work in tied]).update(
            created_at=dt.datetime(2026, 5, day, 10, 0, tzinfo=dt.UTC)
        )

    pages = [_get(salon, page=page, page_size=2) for page in (1, 2, 3)]

    # Pages 1 and 2 meet inside the tie.
    assert [[work["id"] for work in page["results"]] for page in pages] == [
        [newest.id, tied_3.id],
        [tied_2.id, tied_1.id],
        [oldest.id],
    ]
    assert [page["count"] for page in pages] == [5, 5, 5]


def test_the_list_query_orders_by_created_at_then_id(salon):
    """Read from the SQL: without the id PostgreSQL may still return tied rows
    in the right order by chance, so the rows alone cannot show it."""
    _work(_service(_category(salon, "Nails"), "Manicure"))

    with CaptureQueriesContext(connection) as queries:
        assert APIClient().get(_url(salon)).status_code == 200

    _, order_by = queries[-1]["sql"].split(" ORDER BY ")
    assert order_by.split(" LIMIT ")[0] == (
        '"gallery_galleryitem"."created_at" DESC, "gallery_galleryitem"."id" DESC'
    )


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        pytest.param({}, 20, id="default"),
        pytest.param({"page_size": 5}, 5, id="page_size"),
        pytest.param({"page_size": 1000}, 100, id="at_most_100"),
    ],
)
def test_page_size(salon, params, expected):
    service = _service(_category(salon, "Nails"), "Manicure")
    GalleryItem.unscoped_objects.bulk_create(_unsaved_work(service, None) for _ in range(101))

    body = _get(salon, **params)

    assert len(body["results"]) == expected
    assert body["count"] == 101


def test_count_is_of_the_filtered_works_not_of_the_page(salon):
    nails = _category(salon, "Nails")
    hair = _category(salon, "Hair")
    _work(_service(nails, "Manicure"))
    haircut = _service(hair, "Haircut")
    for _ in range(3):
        _work(haircut)

    body = _get(salon, category=hair.id, page_size=2)

    assert len(body["results"]) == 2
    assert body["count"] == 3


def test_works_without_a_main_photo_are_neither_listed_nor_counted(salon):
    category = _category(salon, "Nails")
    service = _service(category, "Manicure")
    ann = _specialist(salon, "Ann")
    no_photo = {"photo": "", "photo_source_sha256": ""}
    shown = _work(service, ann)
    _work(service, ann, **no_photo)
    _work(
        service,
        ann,
        show_on_home=True,
        before_photo=_photo_name(salon, "before"),
        before_photo_source_sha256=VALID_SHA256,
        **no_photo,
    )

    # _ids also compares the count.
    assert _ids(salon) == [shown.id]
    assert _ids(salon, category=category.id, specialist=ann.id) == [shown.id]


# --- filters ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        pytest.param(["category"], ["dye_nobody", "cut_ann", "cut_jane"], id="category"),
        pytest.param(["specialist"], ["cut_ann", "nails_ann"], id="specialist"),
        pytest.param(["category", "specialist"], ["cut_ann"], id="both"),
    ],
)
def test_filters(salon, filters, expected):
    """Each filter uses the row with the higher id. Hair has two services, so
    filtering by a service instead of its category fails."""
    nails = _category(salon, "Nails")
    hair = _category(salon, "Hair")
    manicure = _service(nails, "Manicure")
    cut = _service(hair, "Haircut")
    dye = _service(hair, "Dyeing")
    jane = _specialist(salon, "Jane")
    ann = _specialist(salon, "Ann")
    works = {
        "nails_jane": _work(manicure, jane),
        "nails_ann": _work(manicure, ann),
        "cut_jane": _work(cut, jane),
        "cut_ann": _work(cut, ann),
        "dye_nobody": _work(dye),
    }
    values = {"category": hair.id, "specialist": ann.id}

    ids = _ids(salon, **{name: values[name] for name in filters})

    assert ids == [works[name].id for name in expected]


@pytest.fixture
def works_with_inactive_rows(salon) -> dict[str, Any]:
    """An ordinary work, one in an inactive category and one by an inactive
    specialist, newest last."""
    nails = _category(salon, "Nails")
    old_category = _category(salon, "Old category", is_active=False)
    ann = _specialist(salon, "Ann")
    former = _specialist(salon, "Former", is_active=False)
    manicure = _service(nails, "Manicure")
    return {
        "ordinary": _work(manicure, ann),
        "in_inactive_category": _work(_service(old_category, "Old service"), ann),
        "by_inactive_specialist": _work(manicure, former),
        "category": old_category,
        "specialist": former,
    }


@pytest.mark.parametrize("param", ["category", "specialist"])
def test_ids_that_match_nothing_cannot_be_told_apart(
    salon, other_salon, works_with_inactive_rows, param
):
    their_category = _category(other_salon, "Theirs")
    their_specialist = _specialist(other_salon, "Theirs")
    _work(_service(their_category, "Theirs"), their_specialist)
    theirs = {"category": their_category, "specialist": their_specialist}
    ids = {
        "inactive": works_with_inactive_rows[param].id,
        "other_salon": theirs[param].id,
        "unknown": UNKNOWN_ID,
        "too_large": TOO_LARGE_ID,
    }

    responses = {case: APIClient().get(_url(salon), {param: value}) for case, value in ids.items()}

    assert {case: response.status_code for case, response in responses.items()} == dict.fromkeys(
        ids, 200
    )
    assert {case: response.json() for case, response in responses.items()} == dict.fromkeys(
        ids, EMPTY_PAGE
    )


@pytest.mark.parametrize("param", ["category", "specialist"])
def test_a_non_numeric_filter_is_ignored(salon, works_with_inactive_rows, param):
    """Ignored completely: the works of an inactive category or specialist
    stay, as without a filter."""
    works = works_with_inactive_rows

    assert _ids(salon, **{param: "abc"}) == [
        works["by_inactive_specialist"].id,
        works["in_inactive_category"].id,
        works["ordinary"].id,
    ]


# --- inactive rows ----------------------------------------------------------------


def test_a_work_of_an_inactive_service_stays_with_is_active_false(salon):
    category = _category(salon, "Nails")
    service = _service(category, "Manicure", is_active=False)
    ann = _specialist(salon, "Ann")
    work = _work(service, ann)

    [listed] = _get(salon)["results"]

    assert listed["id"] == work.id
    assert listed["service"] == {"id": service.id, "name": "Manicure", "is_active": False}
    # Its category and specialist are active, so both filters find it.
    assert _ids(salon, category=category.id, specialist=ann.id) == [work.id]


def test_a_work_of_an_inactive_category_leaves_only_the_category_filter(salon):
    category = _category(salon, "Nails", is_active=False)
    service = _service(category, "Manicure")
    ann = _specialist(salon, "Ann")
    work = _work(service, ann)

    [listed] = _get(salon)["results"]

    assert listed["id"] == work.id
    # The booking button follows the service only, not its category.
    assert listed["service"] == {"id": service.id, "name": "Manicure", "is_active": True}
    assert _ids(salon, specialist=ann.id) == [work.id]
    assert _get(salon, category=category.id) == EMPTY_PAGE
    assert _get(salon, category=category.id, specialist=ann.id) == EMPTY_PAGE


def test_an_inactive_specialist_is_null_and_named_nowhere(salon):
    category = _category(salon, "Nails")
    # An id no other number in the response can contain.
    former = _specialist(salon, "Zoryana", id=987_654_321, is_active=False)
    work = _work(_service(category, "Manicure"), former)

    for params in ({}, {"category": category.id}):
        response = APIClient().get(_url(salon), params)

        assert response.status_code == 200
        [listed] = response.json()["results"]
        assert listed["id"] == work.id
        assert listed["specialist"] is None
        text = response.content.decode()
        assert "Zoryana" not in text
        assert str(former.id) not in text
    assert _get(salon, specialist=former.id) == EMPTY_PAGE
    assert _get(salon, category=category.id, specialist=former.id) == EMPTY_PAGE


# --- two salons -------------------------------------------------------------------


def test_each_salon_lists_only_its_own_works(salon, other_salon):
    expected = {}
    for owner, prefix in ((salon, "Bella"), (other_salon, "Other")):
        service = _service(_category(owner, f"{prefix} category"), f"{prefix} service")
        specialist = _specialist(owner, f"{prefix} specialist")
        works = [_work(service, specialist) for _ in range(2)]
        expected[owner.slug] = [
            (work.id, f"{prefix} service", f"{prefix} specialist") for work in reversed(works)
        ]

    for owner in (salon, other_salon):
        body = _get(owner)
        listed = [
            (work["id"], work["service"]["name"], work["specialist"]["name"])
            for work in body["results"]
        ]
        assert listed == expected[owner.slug]
        assert body["count"] == 2


# --- access -----------------------------------------------------------------------


def test_the_list_answers_when_show_gallery_is_off(salon):
    work = _work(_service(_category(salon, "Nails"), "Manicure"))
    Salon.objects.filter(pk=salon.pk).update(show_gallery=False)

    assert _ids(salon) == [work.id]


@pytest.mark.parametrize("credential", ["cookie", "bearer_header"])
def test_an_invalid_credential_is_ignored(salon, credential):
    """No authentication at all: the views that only relax the cookie still
    answer 401 to an invalid header."""
    work = _work(_service(_category(salon, "Nails"), "Manicure"))
    client = APIClient()
    if credential == "cookie":
        client.cookies["access_token"] = "this-is-not-a-jwt"
    else:
        client.credentials(HTTP_AUTHORIZATION="Bearer this-is-not-a-jwt")

    response = client.get(_url(salon))

    assert response.status_code == 200
    assert [listed["id"] for listed in response.json()["results"]] == [work.id]


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_writes_are_refused(salon, method):
    response = getattr(APIClient(), method)(_url(salon), {}, format="json")

    assert response.status_code == 405


# --- query count ------------------------------------------------------------------

# The salon lookup in TenantResolutionMiddleware, the count, and the page with
# its services and specialists joined.
QUERIES = 3


@pytest.mark.parametrize("works", [1, 20])
def test_query_count_does_not_grow_with_the_works(salon, django_assert_num_queries, works):
    # Every work has its own category, service and specialist.
    for i in range(works):
        service = _service(_category(salon, f"Category {i}"), f"Service {i}")
        _work(service, _specialist(salon, f"Specialist {i}"))

    with django_assert_num_queries(QUERIES):
        response = APIClient().get(_url(salon))
        assert response.status_code == 200
    assert len(response.json()["results"]) == works


def test_filters_add_no_query(salon, django_assert_num_queries):
    category = _category(salon, "Nails")
    ann = _specialist(salon, "Ann")
    work = _work(_service(category, "Manicure"), ann)

    with django_assert_num_queries(QUERIES):
        response = APIClient().get(_url(salon), {"category": category.id, "specialist": ann.id})
        assert response.status_code == 200
    assert [listed["id"] for listed in response.json()["results"]] == [work.id]
