"""
The salon's contact numbers (`Salon.phone`, `Salon.whatsapp`, `Salon.viber`):
parsing into E.164 and the international display format, through the
`phonenumbers` library (docs/DECISIONS.md § "Salon look", "Contact fields on
`Salon`").

The model only accepts a number written with a leading `+` and digits in any
spacing; it never guesses a country. Pasted formats with dashes or brackets
are the import's normalisers (block F), not the model's.
"""

import re

import phonenumbers

# The DB check's shape (salon_<field>_format): "+", a first digit 1-9, 8 to 15
# digits in all. Only the shape: validity is checked by normalise_e164().
E164_PATTERN = r"^\+[1-9][0-9]{7,14}$"

# What the model accepts as input: "+" first, then digits and spaces.
_INPUT_RE = re.compile(r"^\+[0-9 ]+$")

NOT_INTERNATIONAL_MESSAGE = (
    "Enter the number in international format, starting with + and the country code."
)
INVALID_MESSAGE = "This is not a valid phone number."


class PhoneNumberError(ValueError):
    """The input is not a number the model accepts; str() is the message."""


def normalise_e164(raw: str) -> str:
    """`raw` as E.164 (e.g. "+995 555 12 34 56" -> "+995555123456").

    Raises PhoneNumberError when `raw` doesn't start with "+" followed by
    digits and spaces, or when phonenumbers says it is not a valid number."""
    if not _INPUT_RE.fullmatch(raw):
        raise PhoneNumberError(NOT_INTERNATIONAL_MESSAGE)
    try:
        parsed = phonenumbers.parse(raw, None)
    except phonenumbers.NumberParseException as exc:
        raise PhoneNumberError(INVALID_MESSAGE) from exc
    if not phonenumbers.is_valid_number(parsed):
        raise PhoneNumberError(INVALID_MESSAGE)
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def international_format(e164: str) -> str:
    """A stored E.164 value in the library's international format
    ("+995555123456" -> "+995 555 12 34 56"); `""` stays `""`.

    Never raises: the email builders call it, and a raising build would fail
    the send. A value the library can't parse is returned unchanged."""
    if not e164:
        return ""
    try:
        parsed = phonenumbers.parse(e164, None)
    except phonenumbers.NumberParseException:
        return e164
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
