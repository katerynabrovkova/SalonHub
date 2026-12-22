"""
Id filters in query parameters (`?category=12`): one parser for every list,
so a malformed or oversized value never reaches the database or int().
"""

from enum import Enum

from django.db.models import BigIntegerField, Model, Q, QuerySet

# The largest value of an id column (every model uses BigAutoField).
MAX_ID = BigIntegerField.MAX_BIGINT
_MAX_ID_LENGTH = len(str(MAX_ID))


class IdParam(Enum):
    """
    What parse_id_param returns instead of an id. Not None or a number on
    purpose: a caller that forgets one of them gets a TypeError from the
    filter, never a wrong list.
    """

    # Missing or not a number: the parameter is ignored.
    NO_FILTER = "no_filter"
    # A number no id column can hold: the same as an unknown id.
    NO_MATCH = "no_match"


def parse_id_param(raw: str | None) -> int | IdParam:
    """The id in a query parameter. Only ASCII digits are an id: isdigit()
    alone also accepts "²", which int() refuses, and "٥", which it reads as
    5."""
    if raw is None or not (raw.isascii() and raw.isdigit()):
        return IdParam.NO_FILTER
    digits = raw.lstrip("0") or "0"
    # By length first: int() raises for text of more than 4300 digits.
    if len(digits) > _MAX_ID_LENGTH:
        return IdParam.NO_MATCH
    value = int(digits)
    return value if value <= MAX_ID else IdParam.NO_MATCH


def filter_by_id[M: Model](
    queryset: QuerySet[M], field: str, raw: str | None, *, only: Q | None = None
) -> QuerySet[M]:
    """`queryset` filtered by the id in the query parameter value `raw`:
    unchanged when there is no usable value, empty when no row can match.
    `only` is one more condition, applied only together with a real id: the
    unfiltered list never sees it."""
    parsed = parse_id_param(raw)
    if parsed is IdParam.NO_FILTER:
        return queryset
    if parsed is IdParam.NO_MATCH:
        return queryset.none()
    return queryset.filter(only or Q(), **{field: parsed})
