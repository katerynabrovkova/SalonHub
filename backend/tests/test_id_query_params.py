"""
Id filters in query parameters: one shared parser (docs/DECISIONS.md
§ "Catalog API", "Id filters in query parameters share one parser"; § "Salon
look", "Gallery of works", "Filter ids").

Only ASCII digits are an id. The parser has three outcomes, and a caller
cannot take one for another:
- an int: filter by it;
- IdParam.NO_FILTER: the value is missing or not a number, so it is ignored;
- IdParam.NO_MATCH: a number too large for the id column, so nothing matches.
  It must never turn into "no filter", which would answer with everything.

The value matrix is tested on the parser alone; each endpoint has one case per
outcome.
"""

from dataclasses import dataclass
from typing import Any

import pytest
from rest_framework.test import APIClient

from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from specialists.models import Specialist

MAX_ID = 2**63 - 1  # the largest value of a BigAutoField
UNKNOWN_ID = 999_999_999


# --- the parser -------------------------------------------------------------------


def _parse(raw: str | None) -> Any:
    from core.query_params import parse_id_param

    return parse_id_param(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        pytest.param("7", 7, id="normal"),
        pytest.param("007", 7, id="leading_zeros"),
        # More than int() accepts as text (4300 digits), but still the id 7.
        pytest.param("0" * 5000 + "7", 7, id="5000_leading_zeros"),
        pytest.param("0", 0, id="zero"),
        pytest.param(str(MAX_ID), MAX_ID, id="largest_id"),
    ],
)
def test_ascii_digits_are_an_id(raw, expected):
    assert _parse(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(None, id="missing"),
        pytest.param("", id="empty"),
        pytest.param("abc", id="letters"),
        pytest.param("²", id="superscript_two"),
        pytest.param("٥", id="arabic_five"),
        pytest.param("-1", id="minus"),
        pytest.param("+5", id="plus"),
        pytest.param("1_000", id="underscore"),
        pytest.param(" 1 ", id="spaces"),
        pytest.param("1\n", id="trailing_newline"),
    ],
)
def test_a_missing_or_non_numeric_value_is_no_filter(raw):
    from core.query_params import IdParam

    assert _parse(raw) is IdParam.NO_FILTER


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(str(MAX_ID + 1), id="one_above_the_largest"),
        pytest.param("9" * 5000, id="5000_digits"),
    ],
)
def test_a_too_large_number_matches_nothing(raw):
    from core.query_params import IdParam

    assert _parse(raw) is IdParam.NO_MATCH


@pytest.mark.parametrize("name", ["NO_FILTER", "NO_MATCH"])
def test_an_outcome_used_as_an_id_fails_loudly(name):
    """A caller that forgets an outcome gets an error, not a wrong list:
    `if parsed:` does not skip it, and a filter refuses it."""
    from core.query_params import IdParam

    outcome = IdParam[name]

    assert bool(outcome) is True
    with pytest.raises(TypeError):
        Service.unscoped_objects.filter(category_id=outcome)


# --- the endpoints ----------------------------------------------------------------


@dataclass(frozen=True)
class Endpoint:
    """One list with an id filter: two rows, and the id that keeps the first."""

    url: str
    param: str
    all_ids: list[int]
    filter_id: int
    filtered_ids: list[int]


@pytest.fixture
def endpoint(request, salon) -> Endpoint:
    with tenant_context(salon.id):
        services = [
            Service.objects.create(
                salon=salon,
                category=ServiceCategory.objects.create(salon=salon, name={"en": name}),
                name={"en": name},
                duration_minutes=30,
                price="300.00",
            )
            for name in ("Nails", "Hair")
        ]
        specialists = [
            Specialist.objects.create(salon=salon, name={"en": name}) for name in ("Jane", "Ann")
        ]
        for specialist, service in zip(specialists, services, strict=True):
            specialist.services.set([service], through_defaults={"salon_id": salon.id})
    base = f"/api/v1/salons/{salon.slug}"
    if request.param == "services_by_category":
        ids = [service.id for service in services]
        return Endpoint(f"{base}/services/", "category", ids, services[0].category_id, ids[:1])
    ids = [specialist.id for specialist in specialists]
    return Endpoint(f"{base}/specialists/", "service", ids, services[0].id, ids[:1])


ENDPOINTS = pytest.mark.parametrize(
    "endpoint", ["services_by_category", "specialists_by_service"], indirect=True
)


def _ids(endpoint: Endpoint, value: object = None) -> list[int]:
    """The ids the list answers with; a server error fails the status check."""
    client = APIClient(raise_request_exception=False)
    response = client.get(endpoint.url, {} if value is None else {endpoint.param: value})
    assert response.status_code == 200
    ids = sorted(row["id"] for row in response.data["results"])
    assert response.data["count"] == len(ids)
    return ids


@pytest.mark.django_db
@ENDPOINTS
def test_a_superscript_digit_gives_the_unfiltered_list(endpoint):
    assert _ids(endpoint, "²") == _ids(endpoint) == endpoint.all_ids


@pytest.mark.django_db
@ENDPOINTS
@pytest.mark.parametrize(
    "value",
    [
        pytest.param(str(MAX_ID + 1), id="one_above_the_largest"),
        pytest.param("9" * 5000, id="5000_digits"),
    ],
)
def test_a_too_large_id_gives_an_empty_list_like_an_unknown_one(endpoint, value):
    assert _ids(endpoint, value) == _ids(endpoint, UNKNOWN_ID) == []


@pytest.mark.django_db
@ENDPOINTS
def test_a_normal_id_still_filters(endpoint):
    assert _ids(endpoint, endpoint.filter_id) == endpoint.filtered_ids
