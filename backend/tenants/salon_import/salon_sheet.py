"""
The Salon sheet of the salon import (docs/DECISIONS.md § Salon onboarding,
"Salon sheet" and "Salon sheet values"): turns the cells the reader returned
into typed, normalised values for `Salon`, plus errors that name the sheet, row
and column. No database access.

_FIELDS is the one list of the fields and their rules; SALON_CODES, which the
template (F8) is generated from, is derived from it. A rule that `Salon` or a
shared module already has is called here, never written again.

Every problem of the sheet is reported at once, in the order of its rows. What
the reader has already reported (a refused cell, a missing code, a missing
sheet) is not reported again; such a field just has no value.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import models

from core.i18n import (
    SUPPORTED_LANGUAGES,
    enabled_languages_error,
    main_language_error,
    missing_languages,
)
from core.validators import (
    PERCENT_MAX,
    PERCENT_MIN,
    SALON_SLUG_MESSAGE,
    SLOT_STEP_MESSAGE,
    SLOT_STEPS_MINUTES,
    salon_slug_validator,
)
from tenants.models import (
    LATITUDE_LIMIT,
    LONGITUDE_LIMIT,
    SALON_ABOUT_MAX_LENGTH,
    SALON_ADDRESS_MAX_LENGTH,
    SALON_HOME_HEADLINE_MAX_LENGTH,
    SALON_HOW_TO_FIND_US_MAX_LENGTH,
    Salon,
)
from tenants.salon_import.contacts import ContactError, normalise_account, normalise_number
from tenants.salon_import.workbook import (
    SheetLayout,
    SheetSpec,
    WorkbookCell,
    WorkbookContents,
    WorkbookError,
    WorkbookRow,
)

SHEET_NAME = "Salon"

# The model has no upper limit; a mistyped number would open years of booking.
MAX_ADVANCE_DAYS_LIMIT = 365

# By name only: what the file really is, the photo pipeline checks.
PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
_PHOTO_FIELDS = ("cover", "logo")

_YES_NO = {"yes": True, "no": False}
# Decimal() alone would also take "1_0", "1e1" and the digits of other scripts.
_NUMBER = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?")
# Excel replaces every further digit of a typed number, so a longer id is wrong.
_EXCEL_DIGITS = 15
_REQUIRED = "This field is required."


@dataclass(frozen=True)
class SalonCode:
    """One line of the sheet. The template (F8) is generated from these."""

    # What column A holds, e.g. "about_uk".
    code: str
    # The Salon field it fills, e.g. "about".
    field: str
    # Set for one language's text of a translated field.
    language: str | None = None
    required: bool = False
    # The value of an empty optional cell.
    default: object = None
    # Every accepted value, in dropdown order; empty when there is no fixed list.
    allowed: tuple[str, ...] = ()


@dataclass(frozen=True)
class SalonSheet:
    # Salon field -> its value, only for fields without an error.
    values: dict[str, object]
    # "cover" and "logo" -> the file name in the salon's folder, "" for none.
    # Apart from `values`: only the photo pipeline may write those fields.
    photos: dict[str, str]
    # This layer's errors only, in sheet order; the reader's are not repeated.
    errors: tuple[WorkbookError, ...]


# --- the value of one filled cell --------------------------------------------------------


class _InvalidValueError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


type _CellValue = str | Decimal
type _Rule = Callable[[_CellValue], object]


def _text(value: _CellValue) -> str:
    """A number typed into a text cell keeps every digit, never 1E+14."""
    return value if isinstance(value, str) else format(value, "f")


def _model_field(name: str) -> "models.Field[Any, Any]":
    field = Salon._meta.get_field(name)
    assert isinstance(field, models.Field)
    return field


def _by_model(name: str, message: str) -> _Rule:
    """The Salon field's own rule, with a message for the operator."""

    def rule(value: _CellValue) -> object:
        try:
            return _model_field(name).clean(_text(value), None)
        except ValidationError as error:
            raise _InvalidValueError("invalid_value", message) from error

    return rule


def _slug(value: _CellValue) -> object:
    try:
        salon_slug_validator(_text(value))
    except ValidationError as error:
        raise _InvalidValueError("invalid_value", SALON_SLUG_MESSAGE) from error
    return _text(value)


def _exact(value: _CellValue, message: str) -> Decimal:
    if isinstance(value, str) and not _NUMBER.fullmatch(value):
        raise _InvalidValueError("invalid_number", message)
    return Decimal(value)


def _whole(name: str, message: str, low: int = 0, high: int | None = None) -> _Rule:
    def rule(value: _CellValue) -> object:
        number = _exact(value, message)
        # The model would cut a fraction off without a word.
        if number != number.to_integral_value() or number < low:
            raise _InvalidValueError("invalid_number", message)
        if high is not None and number > high:
            raise _InvalidValueError("invalid_number", message)
        try:
            # The slot steps, and the largest number the column holds.
            return _model_field(name).clean(int(number), None)
        except ValidationError as error:
            raise _InvalidValueError("invalid_number", message) from error

    return rule


def _decimal(
    name: str, message: str, low: int | Decimal, high: int | Decimal, *, rounded: bool = False
) -> _Rule:
    """A number with the field's decimal places; more are refused, or ``rounded``."""

    def rule(value: _CellValue) -> object:
        number = _exact(value, message)
        # Before rounding: 90.0000001 is outside the range.
        if not low <= number <= high:
            raise _InvalidValueError("invalid_number", message)
        field = _model_field(name)
        assert isinstance(field, models.DecimalField)
        places = Decimal(1).scaleb(-field.decimal_places)
        result = number.quantize(places, rounding=ROUND_HALF_UP)
        if result != number and not rounded:
            raise _InvalidValueError("invalid_number", message)
        return result

    return rule


def _one_of(values: Mapping[str, object]) -> _Rule:
    def rule(value: _CellValue) -> object:
        text = _text(value)
        if text not in values:
            raise _InvalidValueError("not_allowed", f"Allowed values: {', '.join(values)}.")
        return values[text]

    return rule


def _enabled_languages(value: _CellValue) -> object:
    languages = [code.strip() for code in _text(value).split(",") if code.strip()]
    problem = enabled_languages_error(languages)
    if problem is not None:
        raise _InvalidValueError(
            "invalid_languages",
            f"{problem.removesuffix('.')}. "
            f"Allowed values: {', '.join(SUPPORTED_LANGUAGES)}, separated by commas.",
        )
    return languages


def _contact(normalise: Callable[[str], str]) -> _Rule:
    def rule(value: _CellValue) -> object:
        try:
            return normalise(_text(value))
        except ContactError as error:
            raise _InvalidValueError("invalid_contact", str(error)) from error

    return rule


def _photo_name(value: _CellValue) -> object:
    """A bare file name; whether the file exists is checked later (F9)."""
    name = _text(value)
    if name in (".", "..") or any(character in name for character in "/\\:"):
        raise _InvalidValueError(
            "invalid_photo",
            "Enter only the file name, without a folder. The photo lies next to the workbook.",
        )
    stem, dot, extension = name.rpartition(".")
    if not stem or dot + extension.lower() not in PHOTO_EXTENSIONS:
        *first, last = PHOTO_EXTENSIONS
        raise _InvalidValueError(
            "invalid_photo", f"The photo must be a {', '.join(first)} or {last} file."
        )
    return name


# --- the fields --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Field:
    name: str
    rule: _Rule
    required: bool = False
    allowed: tuple[str, ...] = ()


@dataclass(frozen=True)
class _TranslatedField:
    name: str
    # In characters, per language.
    max_length: int | None


def _choice(name: str) -> _Field:
    values = tuple(str(value) for value, _ in _model_field(name).choices or ())
    return _Field(name, _one_of({value: value for value in values}), allowed=values)


def _switch(name: str) -> _Field:
    return _Field(name, _one_of(_YES_NO), allowed=tuple(_YES_NO))


def _number_of(name: str) -> _Field:
    return _Field(name, _contact(normalise_number))


def _account(name: str) -> _Field:
    by_text = _contact(lambda raw: normalise_account(name, raw))

    def rule(value: _CellValue) -> object:
        if isinstance(value, Decimal) and value.adjusted() >= _EXCEL_DIGITS:
            raise _InvalidValueError(
                "invalid_contact",
                "Excel changes the last digits of a number this long. Format the cell as text "
                "and type the account again.",
            )
        return by_text(value)

    return _Field(name, rule)


def _coordinate(name: str, limit: Decimal, example: str) -> _Field:
    message = (
        f"Enter a number from -{limit} to {limit} with a decimal point, for example {example}."
    )
    return _Field(name, _decimal(name, message, -limit, limit, rounded=True))


def _focus(name: str) -> _Field:
    message = f"Enter a whole number from {PERCENT_MIN} to {PERCENT_MAX}, without %."
    return _Field(name, _whole(name, message, PERCENT_MIN, PERCENT_MAX))


# In the order of the template.
_FIELDS: tuple[_Field | _TranslatedField, ...] = (
    _Field("slug", _slug, required=True),
    _Field(
        "main_language",
        _one_of({language: language for language in SUPPORTED_LANGUAGES}),
        required=True,
        allowed=tuple(SUPPORTED_LANGUAGES),
    ),
    _Field("enabled_languages", _enabled_languages, required=True),
    # Also has the code "name": one name for all languages.
    _TranslatedField("name", None),
    _Field(
        "timezone",
        _by_model(
            "timezone",
            "Unknown time zone. Enter an area and a city, for example Asia/Tbilisi.",
        ),
        required=True,
    ),
    _Field(
        "currency",
        _by_model(
            "currency",
            "Enter a three-letter currency code in capital letters, for example GEL.",
        ),
        required=True,
    ),
    _Field(
        "contact_email",
        _by_model("contact_email", "Enter a valid email address."),
        required=True,
    ),
    _Field(
        "deposit_percentage",
        _decimal(
            "deposit_percentage",
            f"Enter a number from {PERCENT_MIN} to {PERCENT_MAX} with at most 2 decimal places, "
            "without %.",
            PERCENT_MIN,
            PERCENT_MAX,
        ),
    ),
    _Field(
        "min_lead_time_hours",
        _whole("min_lead_time_hours", "Enter a whole number, 0 or more."),
    ),
    _Field(
        "max_advance_days",
        _whole(
            "max_advance_days",
            f"Enter a whole number from 0 to {MAX_ADVANCE_DAYS_LIMIT}.",
            high=MAX_ADVANCE_DAYS_LIMIT,
        ),
    ),
    _Field(
        "slot_granularity_minutes",
        _whole("slot_granularity_minutes", SLOT_STEP_MESSAGE),
        allowed=tuple(str(step) for step in SLOT_STEPS_MINUTES),
    ),
    _TranslatedField("about", SALON_ABOUT_MAX_LENGTH),
    _number_of("phone"),
    _number_of("whatsapp"),
    _number_of("viber"),
    _account("telegram"),
    _account("instagram"),
    _account("facebook"),
    _TranslatedField("address", SALON_ADDRESS_MAX_LENGTH),
    _TranslatedField("how_to_find_us", SALON_HOW_TO_FIND_US_MAX_LENGTH),
    _coordinate("latitude", LATITUDE_LIMIT, "41.641519"),
    _coordinate("longitude", LONGITUDE_LIMIT, "41.637127"),
    _Field("cover", _photo_name),
    _focus("cover_focus_x"),
    _focus("cover_focus_y"),
    _Field("logo", _photo_name),
    _choice("palette"),
    _choice("button_shape"),
    _choice("heading_font"),
    _switch("show_reviews"),
    _switch("show_gallery"),
    _switch("show_team"),
    _choice("headline_placement"),
    _choice("empty_block_display"),
    _choice("specialist_wording"),
    _TranslatedField("home_headline", SALON_HOME_HEADLINE_MAX_LENGTH),
)

# Salon fields the workbook never sets.
FIELDS_NEVER_IMPORTED = frozenset(
    {
        "id",
        "created_at",
        "updated_at",
        "is_active",
        "assistant_enabled",
        "cover_source_sha256",
        "logo_source_sha256",
    }
)

# Salon fields that another sheet of the workbook fills (F7).
FIELDS_FROM_OTHER_SHEETS = frozenset({"assistant_starters"})


def _default(name: str) -> object:
    field = _model_field(name)
    return field.to_python(field.get_default())


def _codes_of(field: _Field | _TranslatedField) -> list[SalonCode]:
    if isinstance(field, _Field):
        default = None if field.required else _default(field.name)
        return [SalonCode(field.name, field.name, None, field.required, default, field.allowed)]
    codes = [
        SalonCode(f"{field.name}_{language}", field.name, language)
        for language in SUPPORTED_LANGUAGES
    ]
    if field.name == "name":
        codes.insert(0, SalonCode("name", "name", required=True))
    return codes


# In the order of the template.
SALON_CODES: tuple[SalonCode, ...] = tuple(code for field in _FIELDS for code in _codes_of(field))

SALON_SHEET_SPEC = SheetSpec(
    SHEET_NAME, tuple(code.code for code in SALON_CODES), SheetLayout.CODES_IN_COLUMN_A
)


# --- the sheet ---------------------------------------------------------------------------


def parse_salon_sheet(contents: WorkbookContents) -> SalonSheet:
    """Every problem of the sheet is an error in the result, never an exception."""
    rows = contents.sheets.get(SHEET_NAME)
    if not rows:
        return SalonSheet({}, {}, ())
    return _SalonSheetParser(rows[0]).parse()


class _SalonSheetParser:
    def __init__(self, row: WorkbookRow) -> None:
        self._row = row
        self._values: dict[str, object] = {}
        self._errors: list[WorkbookError] = []

    def parse(self) -> SalonSheet:
        for field in _FIELDS:
            if isinstance(field, _Field):
                self._read_field(field)
        self._check_main_language()
        self._check_coordinates()
        for field in _FIELDS:
            if isinstance(field, _TranslatedField):
                self._read_texts(field)
        photos = {
            name: str(self._values.pop(name)) for name in _PHOTO_FIELDS if name in self._values
        }
        errors = sorted(self._errors, key=lambda error: error.row or 0)
        return SalonSheet(self._values, photos, tuple(errors))

    def _cell(self, code: str) -> WorkbookCell:
        """The reader has reported a missing code, so it counts as a refused cell."""
        return self._row.get(code) or WorkbookCell(None, 0, "", refused=True)

    def _add_error(self, on: str, code: str, message: str) -> None:
        cell = self._row[on]
        self._errors.append(WorkbookError(code, message, SHEET_NAME, cell.row, cell.column))

    def _read_field(self, field: _Field) -> None:
        cell = self._cell(field.name)
        if cell.refused:
            return
        if cell.value is not None:
            try:
                self._values[field.name] = field.rule(cell.value)
            except _InvalidValueError as error:
                self._add_error(field.name, error.code, error.message)
        elif field.required:
            self._add_error(field.name, "required", _REQUIRED)
        else:
            self._values[field.name] = _default(field.name)

    def _enabled(self) -> list[str] | None:
        enabled = self._values.get("enabled_languages")
        return enabled if isinstance(enabled, list) else None

    def _check_main_language(self) -> None:
        main, enabled = self._values.get("main_language"), self._enabled()
        if main is None or enabled is None:
            return
        problem = main_language_error(str(main), enabled)
        if problem is not None:
            del self._values["main_language"]
            self._add_error("main_language", "main_language_not_enabled", problem)

    def _check_coordinates(self) -> None:
        names = ("latitude", "longitude")
        if not all(name in self._values for name in names):
            return
        empty = [name for name in names if self._values[name] is None]
        if len(empty) != 1:
            return
        self._add_error(
            empty[0],
            "missing_coordinate",
            "Enter both latitude and longitude, or leave both empty.",
        )
        for name in names:
            del self._values[name]

    def _read_texts(self, field: _TranslatedField) -> None:
        cells = {
            language: self._cell(f"{field.name}_{language}") for language in SUPPORTED_LANGUAGES
        }
        if field.name == "name" and self._read_single_name(cells):
            return
        texts = {
            language: _text(cell.value)
            for language, cell in cells.items()
            if cell.value is not None
        }
        refused = [language for language, cell in cells.items() if cell.refused]
        enabled = self._enabled()
        errors_before = len(self._errors)
        for language, text in texts.items():
            code = f"{field.name}_{language}"
            if enabled is not None and language not in enabled:
                self._add_error(
                    code,
                    "language_not_enabled",
                    "This language is not in enabled_languages. Enable it, or empty this cell.",
                )
            elif field.max_length is not None and len(text) > field.max_length:
                self._add_error(
                    code,
                    "too_long",
                    f"The text has {len(text)} characters; at most {field.max_length} are allowed.",
                )
        if enabled is not None:
            # A refused cell is not empty, whatever it holds. The enabled list
            # is enough even when the main language is wrong: it includes it.
            filled = texts | dict.fromkeys(refused, "?")
            for language in missing_languages(
                filled, main_language=enabled[0], enabled_languages=enabled
            ):
                self._add_error(
                    f"{field.name}_{language}",
                    "missing_text",
                    "This text is filled in for another language, so it is needed here too.",
                )
        if refused or len(self._errors) > errors_before or (texts and enabled is None):
            return
        self._values[field.name] = texts

    def _read_single_name(self, cells: dict[str, WorkbookCell]) -> bool:
        """The code "name", one name for all languages; False when each language has its own."""
        single = self._cell("name")
        if single.refused:
            return True
        if single.value is None:
            if any(cell.value is not None or cell.refused for cell in cells.values()):
                return False
            self._add_error("name", "required", _REQUIRED)
            return True
        if any(cell.value is not None for cell in cells.values()):
            self._add_error(
                "name",
                "name_twice",
                'Fill in either "name" (one name for all languages) or the name of each language.',
            )
            return True
        enabled = self._enabled()
        if enabled is not None:
            self._values["name"] = dict.fromkeys(enabled, _text(single.value))
        return True
