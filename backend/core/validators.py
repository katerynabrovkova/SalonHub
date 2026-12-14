"""
Shared ISO 4217 currency-format validation (docs/DECISIONS.md § Stage 8
decisions). One source of truth for the format, used by both enforcement
layers: iso_4217_validator (Python-level, fires on full_clean()) and
ISO_4217_PATTERN directly in each currency field's CheckConstraint
(database-level, fires on every write regardless of path).
"""

import zoneinfo
from functools import cache

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

ISO_4217_PATTERN = r"^[A-Z]{3}$"
iso_4217_validator = RegexValidator(ISO_4217_PATTERN)

# The areas whose "Area/City" names are valid salon zones (docs/DECISIONS.md
# § Timezone). Everything else zoneinfo knows is left out: Etc/* (inverted
# signs), US/* and other legacy names, UTC/GMT aliases, "localtime" (the
# server's own time) and "Factory".
TIMEZONE_AREAS = (
    "Africa",
    "America",
    "Antarctica",
    "Asia",
    "Atlantic",
    "Australia",
    "Europe",
    "Indian",
    "Pacific",
)


@cache
def valid_timezones() -> frozenset[str]:
    """
    The "Area/City" names of zoneinfo.available_timezones() under
    TIMEZONE_AREAS, aliases inside those areas (Europe/Kiev) included, so
    existing values keep working. The validator and the admin dropdown both
    use this list. Cached: available_timezones() walks the zone files on
    every call.
    """
    return frozenset(
        zone
        for zone in zoneinfo.available_timezones()
        if "/" in zone and zone.split("/", 1)[0] in TIMEZONE_AREAS
    )


def validate_timezone(value: str) -> None:
    """The `Salon.timezone` field validator; runs on full_clean() (Django
    admin and the salon import)."""
    if value not in valid_timezones():
        raise ValidationError("Unknown time zone.", code="unknown_timezone")
