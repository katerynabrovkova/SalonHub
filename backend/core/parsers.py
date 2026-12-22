"""
The JSON body parser of every endpoint (DEFAULT_PARSER_CLASSES). The payment
webhook reads its raw signed body itself and doesn't go through it.
"""

import codecs
import json
import math
from collections.abc import Mapping
from typing import IO, Any, NoReturn

from django.conf import settings
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser

# Far more than any request needs. A deeper body can be parsed, but the code
# behind it may walk the value recursively and fail.
MAX_JSON_DEPTH = 100
_TOO_DEEP = "JSON parse error - Nested too deeply"


def _is_nested_too_deeply(value: Any) -> bool:
    """Whether lists and objects are nested more than MAX_JSON_DEPTH levels,
    the outermost one being the first. Goes level by level: recursion would
    fail on exactly the values it has to refuse."""
    containers = [value] if isinstance(value, dict | list) else []
    depth = 0
    while containers:
        depth += 1
        if depth > MAX_JSON_DEPTH:
            return True
        containers = [
            child
            for container in containers
            for child in (container.values() if isinstance(container, dict) else container)
            if isinstance(child, dict | list)
        ]
    return False


def _finite_float(text: str) -> float:
    value = float(text)
    if math.isinf(value):
        raise ValueError("Number out of range")
    return value


def _refuse_constant(name: str) -> NoReturn:
    raise ValueError(f"Not a JSON value: {name}")


class SafeJSONParser(JSONParser):
    """
    DRF's JSONParser, which also answers 400 "parse_error" to:
    - a number too large for a float (1e400). Python reads it as infinity,
      which DRF's id fields fail on and text fields store as "inf";
    - nesting deeper than MAX_JSON_DEPTH, or than the JSON decoder can go.

    DRF gives no hook for either, so parse() is written out in full.
    Infinity and NaN are always refused, as with DRF's STRICT_JSON default.
    """

    def parse(
        self,
        stream: IO[bytes],
        media_type: str | None = None,
        parser_context: Mapping[str, Any] | None = None,
    ) -> Any:
        encoding = (parser_context or {}).get("encoding", settings.DEFAULT_CHARSET)
        try:
            data = json.load(
                codecs.getreader(encoding)(stream),
                parse_float=_finite_float,
                parse_constant=_refuse_constant,
            )
        except ValueError as exc:
            raise ParseError(f"JSON parse error - {exc}") from exc
        except RecursionError as exc:
            raise ParseError(_TOO_DEEP) from exc
        if _is_nested_too_deeply(data):
            raise ParseError(_TOO_DEEP)
        return data
