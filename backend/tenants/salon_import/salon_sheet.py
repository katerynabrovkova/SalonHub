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

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from django.core.exceptions import ValidationError

from core.i18n import SUPPORTED_LANGUAGES, enabled_languages_error, main_language_error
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
from tenants.salon_import.cells import (
    NO_VALUE,
    REQUIRED,
    YES_NO,
    CellReader,
    CellValue,
    InvalidValueError,
    Rule,
    by_model,
    cell_of,
    decimal,
    default_of,
    focus,
    model_field,
    one_of,
    photo_name,
    text_cells,
    text_of,
    whole,
    yes_or_no,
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

_PHOTO_FIELDS = ("cover", "logo")

# Excel replaces every further digit of a typed number, so a longer id is wrong.
_EXCEL_DIGITS = 15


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
    # Allowed, but worth a look; in the same order.
    warnings: tuple[WorkbookError, ...] = ()


# --- rules only this sheet has -----------------------------------------------------------


def _slug(value: CellValue) -> object:
    try:
        salon_slug_validator(text_of(value))
    except ValidationError as error:
        raise InvalidValueError("invalid_value", SALON_SLUG_MESSAGE) from error
    return text_of(value)


def _enabled_languages(value: CellValue) -> object:
    languages = [code.strip() for code in text_of(value).split(",") if code.strip()]
    problem = enabled_languages_error(languages)
    if problem is not None:
        raise InvalidValueError(
            "invalid_languages",
            f"{problem.removesuffix('.')}. "
            f"Allowed values: {', '.join(SUPPORTED_LANGUAGES)}, separated by commas.",
        )
    return languages


def _contact(normalise: Callable[[str], str]) -> Rule:
    def rule(value: CellValue) -> object:
        try:
            return normalise(text_of(value))
        except ContactError as error:
            raise InvalidValueError("invalid_contact", str(error)) from error

    return rule


# --- the fields --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Field:
    name: str
    rule: Rule
    required: bool = False
    allowed: tuple[str, ...] = ()


@dataclass(frozen=True)
class _TranslatedField:
    name: str
    # In characters, per language.
    max_length: int | None


def _choice(name: str) -> _Field:
    values = tuple(str(value) for value, _ in model_field(Salon, name).choices or ())
    return _Field(name, one_of({value: value for value in values}), allowed=values)


def _switch(name: str) -> _Field:
    return _Field(name, yes_or_no, allowed=tuple(YES_NO))


def _number_of(name: str) -> _Field:
    return _Field(name, _contact(normalise_number))


def _account(name: str) -> _Field:
    by_text = _contact(lambda raw: normalise_account(name, raw))

    def rule(value: CellValue) -> object:
        if isinstance(value, Decimal) and value.adjusted() >= _EXCEL_DIGITS:
            raise InvalidValueError(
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
    return _Field(name, decimal(Salon, name, message, -limit, limit, rounded=True))


def _focus(name: str) -> _Field:
    return _Field(name, focus(Salon, name))


# In the order of the template.
_FIELDS: tuple[_Field | _TranslatedField, ...] = (
    _Field("slug", _slug, required=True),
    _Field(
        "main_language",
        one_of({language: language for language in SUPPORTED_LANGUAGES}),
        required=True,
        allowed=tuple(SUPPORTED_LANGUAGES),
    ),
    _Field("enabled_languages", _enabled_languages, required=True),
    # Also has the code "name": one name for all languages.
    _TranslatedField("name", None),
    _Field(
        "timezone",
        by_model(
            Salon,
            "timezone",
            "Unknown time zone. Enter an area and a city, for example Asia/Tbilisi.",
        ),
        required=True,
    ),
    _Field(
        "currency",
        by_model(
            Salon,
            "currency",
            "Enter a three-letter currency code in capital letters, for example GEL.",
        ),
        required=True,
    ),
    _Field(
        "contact_email",
        by_model(Salon, "contact_email", "Enter a valid email address."),
        required=True,
    ),
    _Field(
        "deposit_percentage",
        decimal(
            Salon,
            "deposit_percentage",
            f"Enter a number from {PERCENT_MIN} to {PERCENT_MAX} with at most 2 decimal places, "
            "without %.",
            PERCENT_MIN,
            PERCENT_MAX,
        ),
    ),
    _Field(
        "min_lead_time_hours",
        whole(Salon, "min_lead_time_hours", "Enter a whole number, 0 or more."),
    ),
    _Field(
        "max_advance_days",
        whole(
            Salon,
            "max_advance_days",
            f"Enter a whole number from 0 to {MAX_ADVANCE_DAYS_LIMIT}.",
            high=MAX_ADVANCE_DAYS_LIMIT,
        ),
    ),
    _Field(
        "slot_granularity_minutes",
        whole(Salon, "slot_granularity_minutes", SLOT_STEP_MESSAGE),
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
    _Field("cover", photo_name),
    _focus("cover_focus_x"),
    _focus("cover_focus_y"),
    _Field("logo", photo_name),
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

# Salon fields that another sheet of the workbook fills (content_sheets.py).
FIELDS_FROM_OTHER_SHEETS = frozenset({"assistant_starters"})


def _codes_of(field: _Field | _TranslatedField) -> list[SalonCode]:
    if isinstance(field, _Field):
        default = None if field.required else default_of(Salon, field.name)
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
        self._cells = CellReader(SHEET_NAME)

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
        errors = sorted(self._cells.errors, key=lambda error: error.row or 0)
        warning = self._cells.focus_without_photo(
            self._row, "cover", "a cover photo", photos, self._values
        )
        warnings = () if warning is None else (warning,)
        return SalonSheet(self._values, photos, tuple(errors), warnings)

    def _add_error(self, on: str, code: str, message: str) -> None:
        self._cells.add_error(self._row[on], code, message)

    def _read_field(self, field: _Field) -> None:
        value = self._cells.read(
            cell_of(self._row, field.name),
            field.rule,
            required=field.required,
            default=None if field.required else default_of(Salon, field.name),
        )
        if value is not NO_VALUE:
            self._values[field.name] = value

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
        cells = text_cells(self._row, field.name)
        if field.name == "name" and self._read_single_name(cells):
            return
        texts = self._cells.read_texts(cells, self._enabled(), max_length=field.max_length)
        if texts is not None:
            self._values[field.name] = texts

    def _read_single_name(self, cells: dict[str, WorkbookCell]) -> bool:
        """The code "name", one name for all languages; False when each language has its own."""
        single = cell_of(self._row, "name")
        if single.refused:
            return True
        if single.value is None:
            if any(cell.value is not None or cell.refused for cell in cells.values()):
                return False
            self._add_error("name", "required", REQUIRED)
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
            self._values["name"] = dict.fromkeys(enabled, text_of(single.value))
        return True
