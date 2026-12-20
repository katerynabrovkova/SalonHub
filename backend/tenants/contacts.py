"""
The salon's contact account names (docs/DECISIONS.md § "Salon look",
"Contact fields on `Salon`"). Each pattern is defined once here and used by
both the field's RegexValidator and its DB check, so the two can't drift.

The patterns are written for both Python `re` and PostgreSQL regular
expressions: `\\A` and `\\Z` anchor the whole value in both (Python's `$`
would also match before a trailing newline), and the Instagram length is a
lookahead, which both support. The length limits live only here: the columns
are wider (see Salon), so an over-long value reaches the named check instead
of the varchar limit.

The link builders (docs/DECISIONS.md § "Salon look", "Contact fields on
`Salon`" and "Map location") are pure functions of the stored values: an
empty value gives None, every contact value and the Apple Maps label is
percent-encoded (only unreserved characters kept, so a space is %20) even
though the validators already restrict the contacts, and coordinates are
formatted from the Decimal with exactly 6 decimals, never through a float.

Stays free of model imports (and settings): tenants.models imports this
module.
"""

from decimal import Decimal
from urllib.parse import quote

from django.core.validators import RegexValidator

# 5-32 characters of A-Z a-z 0-9 _, starting with a letter, not ending with _.
TELEGRAM_PATTERN = r"\A[A-Za-z][A-Za-z0-9_]{3,30}[A-Za-z0-9]\Z"

# 1-30 characters of a-z 0-9 . _ (lowercase only), no leading, trailing or
# double dot.
INSTAGRAM_PATTERN = r"\A(?=.{1,30}\Z)[a-z0-9_]+(\.[a-z0-9_]+)*\Z"

# A page username or a numeric page id: 5-50 characters of A-Z a-z 0-9 .
FACEBOOK_PATTERN = r"\A[A-Za-z0-9.]{5,50}\Z"

telegram_validator = RegexValidator(
    TELEGRAM_PATTERN,
    "Enter a Telegram username only (5-32 letters, digits or _, starting with a "
    "letter, not ending with _), without @ or a link.",
)
instagram_validator = RegexValidator(
    INSTAGRAM_PATTERN,
    "Enter an Instagram username only (1-30 lowercase letters, digits, . or _, "
    "no dot at the start or end and no two dots together), without @ or a link.",
)
facebook_validator = RegexValidator(
    FACEBOOK_PATTERN,
    "Enter a Facebook page username or numeric id only (5-50 letters, digits "
    "or dots), without @ or a link.",
)


def _encode(value: str, *, safe: str = "") -> str:
    return quote(value, safe=safe)


def phone_link(e164: str) -> str | None:
    """`tel:<E.164>`; the `+` stays, the URI scheme allows it."""
    return f"tel:{_encode(e164, safe='+')}" if e164 else None


def whatsapp_link(e164: str) -> str | None:
    """`https://wa.me/<digits>`: the E.164 number without its `+`."""
    return f"https://wa.me/{_encode(e164.removeprefix('+'))}" if e164 else None


def viber_link(e164: str) -> str | None:
    """`viber://chat?number=<E.164, URL-encoded>` (the `+` as %2B)."""
    return f"viber://chat?number={_encode(e164)}" if e164 else None


def telegram_link(name: str) -> str | None:
    return f"https://t.me/{_encode(name)}" if name else None


def instagram_link(name: str) -> str | None:
    return f"https://www.instagram.com/{_encode(name)}/" if name else None


def facebook_link(value: str) -> str | None:
    return f"https://www.facebook.com/{_encode(value)}" if value else None


_SIX_PLACES = Decimal("0.000001")


def _coordinate(value: Decimal) -> str:
    """Exactly 6 decimals, from the Decimal itself (fixed-point, never an
    exponent like 1E-6)."""
    return f"{value.quantize(_SIX_PLACES):f}"


def google_maps_link(latitude: Decimal | None, longitude: Decimal | None) -> str | None:
    """`https://www.google.com/maps/search/?api=1&query=<lat>,<lng>`, the
    query encoded (the comma as %2C)."""
    if latitude is None or longitude is None:
        return None
    query = _encode(f"{_coordinate(latitude)},{_coordinate(longitude)}")
    return f"https://www.google.com/maps/search/?api=1&query={query}"


def apple_maps_link(latitude: Decimal | None, longitude: Decimal | None, label: str) -> str | None:
    """`https://maps.apple.com/?ll=<lat>,<lng>&q=<label, encoded>`. The label
    is a plain string: the caller resolves the salon name for ?lang=."""
    if latitude is None or longitude is None:
        return None
    ll = f"{_coordinate(latitude)},{_coordinate(longitude)}"
    return f"https://maps.apple.com/?ll={ll}&q={_encode(label)}"
