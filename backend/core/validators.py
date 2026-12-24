"""
Shared field validators and the constants behind them: the currency format,
the salon time zone, the slot step, the service duration, the percentage, the
salon slug and the import key (docs/DECISIONS.md § Currency, § Timezone,
§ Business rules, § Salon onboarding).

A validator is Python-level: it fires on full_clean() (Django admin, the
salon import) and where a serializer uses it. For the currency, the slot
step, the duration and the import key, the models build a CheckConstraint
from the same constants (database-level, fires on every write regardless of
path), so each rule has one source. The time zone has only its validator.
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


# The slot step and service duration rules (docs/DECISIONS.md § Business
# rules, "Slot granularity"). The constants are the one source: the field
# validators below and the CheckConstraints in tenants.models and
# catalog.models are both built from them, so changing one needs a migration.
SLOT_STEPS_MINUTES = (5, 10, 15, 20, 30, 60)
SLOT_STEP_MESSAGE = (
    f"The slot step must be {', '.join(map(str, SLOT_STEPS_MINUTES[:-1]))} "
    f"or {SLOT_STEPS_MINUTES[-1]} minutes."
)
SERVICE_DURATION_MIN_MINUTES = 5
SERVICE_DURATION_MULTIPLE_MINUTES = 5
SERVICE_DURATION_MESSAGE = (
    f"The duration must be at least {SERVICE_DURATION_MIN_MINUTES} minutes and a "
    f"multiple of {SERVICE_DURATION_MULTIPLE_MINUTES}."
)

# The lowest service price, 0 for a free one: for the write API and the salon
# import. `Service.price` has no such rule, so Django admin still takes less.
SERVICE_PRICE_MIN = 0


def validate_slot_step(value: int) -> None:
    """The `Salon.slot_granularity_minutes` field validator."""
    if value not in SLOT_STEPS_MINUTES:
        raise ValidationError(SLOT_STEP_MESSAGE, code="invalid_slot_step")


def validate_service_duration(value: int) -> None:
    """The `Service.duration_minutes` field validator, also used by the
    service write serializer: there the DB check alone would be a 500."""
    if value < SERVICE_DURATION_MIN_MINUTES or value % SERVICE_DURATION_MULTIPLE_MINUTES != 0:
        raise ValidationError(SERVICE_DURATION_MESSAGE, code="invalid_service_duration")


# A percentage: the cover focus checks of `Salon`, and the salon import's focus
# points and deposit. Changing it needs a migration.
PERCENT_MIN = 0
PERCENT_MAX = 100

# A slug that can be a subdomain: one lowercase DNS label, never "www"
# (docs/DECISIONS.md § Frontend, "Host rules"; the frontend has the same rule in
# resolveSlugFromHost.ts). At most the 50 characters of the column. Only the
# salon import uses it: `Salon.slug` still takes any SlugField value (see the
# Open items register).
SALON_SLUG_PATTERN = r"\A(?!www\Z)[a-z0-9]([a-z0-9-]{0,48}[a-z0-9])?\Z"
SALON_SLUG_MESSAGE = (
    "Enter 1-50 lowercase letters (a-z), digits or hyphens, with no hyphen at the start or end. "
    '"www" is reserved.'
)
salon_slug_validator = RegexValidator(SALON_SLUG_PATTERN, SALON_SLUG_MESSAGE)

# The salon import's stable row key (docs/DECISIONS.md § Salon onboarding,
# "Stable keys"): 1-50 characters of a-z 0-9 and single hyphens between them.
# The one source for the validator, the four DB checks
# (core.models.import_key_constraints) and the import. Written for both Python
# `re` and PostgreSQL, which share \A, \Z (never before a trailing newline)
# and the length lookahead. Changing it needs a migration.
IMPORT_KEY_MAX_LENGTH = 50
IMPORT_KEY_PATTERN = rf"\A(?=.{{1,{IMPORT_KEY_MAX_LENGTH}}}\Z)[a-z0-9]+(-[a-z0-9]+)*\Z"
import_key_validator = RegexValidator(
    IMPORT_KEY_PATTERN,
    f"Enter 1-{IMPORT_KEY_MAX_LENGTH} lowercase letters (a-z), digits or single hyphens "
    "between them.",
)
