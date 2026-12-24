"""
What the sheets of the salon import have in common (docs/DECISIONS.md § Salon
onboarding): the rules for the value of one cell, and CellReader, which applies
them and collects the errors of one sheet. No database access.

A rule that a model or a shared module already has is called here, never
written again. What the workbook reader has already reported (a refused cell, a
missing code) is not reported again: such a cell just has no value.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import models

from core.i18n import SUPPORTED_LANGUAGES, missing_languages
from core.validators import PERCENT_MAX, PERCENT_MIN
from tenants.salon_import.workbook import (
    WorkbookCell,
    WorkbookError,
    WorkbookRow,
    without_invisible,
)

# By name only: what the file really is, the photo pipeline checks.
PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")

YES_NO = {"yes": True, "no": False}
REQUIRED = "This field is required."
# Decimal() alone would also take "1_0", "1e1" and the digits of other scripts.
_NUMBER = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?")


class InvalidValueError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


type CellValue = str | Decimal
type Rule = Callable[[CellValue], object]


# --- the value of one filled cell --------------------------------------------------------


def text_of(value: CellValue) -> str:
    """A number typed into a text cell keeps every digit, never 1E+14."""
    return value if isinstance(value, str) else format(value, "f")


def model_field(model: type[models.Model], name: str) -> "models.Field[Any, Any]":
    field = model._meta.get_field(name)
    assert isinstance(field, models.Field)
    return field


def default_of(model: type[models.Model], name: str) -> object:
    field = model_field(model, name)
    return field.to_python(field.get_default())


def by_model(model: type[models.Model], name: str, message: str) -> Rule:
    """The model field's own rule, with a message for the operator."""

    def rule(value: CellValue) -> object:
        try:
            return model_field(model, name).clean(text_of(value), None)
        except ValidationError as error:
            raise InvalidValueError("invalid_value", message) from error

    return rule


def _exact(value: CellValue, message: str) -> Decimal:
    if isinstance(value, str) and not _NUMBER.fullmatch(value):
        raise InvalidValueError("invalid_number", message)
    return Decimal(value)


def whole(
    model: type[models.Model], name: str, message: str, low: int = 0, high: int | None = None
) -> Rule:
    def rule(value: CellValue) -> object:
        number = _exact(value, message)
        # The model would cut a fraction off without a word.
        if number != number.to_integral_value() or number < low:
            raise InvalidValueError("invalid_number", message)
        if high is not None and number > high:
            raise InvalidValueError("invalid_number", message)
        try:
            # The field's own steps, and the largest number the column holds.
            return model_field(model, name).clean(int(number), None)
        except ValidationError as error:
            raise InvalidValueError("invalid_number", message) from error

    return rule


def decimal(
    model: type[models.Model],
    name: str,
    message: str,
    low: int | Decimal,
    high: int | Decimal,
    *,
    rounded: bool = False,
) -> Rule:
    """A number with the field's decimal places; more are refused, or ``rounded``."""

    def rule(value: CellValue) -> object:
        number = _exact(value, message)
        # Before rounding: 90.0000001 is outside the range.
        if not low <= number <= high:
            raise InvalidValueError("invalid_number", message)
        field = model_field(model, name)
        assert isinstance(field, models.DecimalField)
        places = Decimal(1).scaleb(-field.decimal_places)
        result = number.quantize(places, rounding=ROUND_HALF_UP)
        if result != number and not rounded:
            raise InvalidValueError("invalid_number", message)
        return result

    return rule


def focus(model: type[models.Model], name: str) -> Rule:
    message = f"Enter a whole number from {PERCENT_MIN} to {PERCENT_MAX}, without %."
    return whole(model, name, message, PERCENT_MIN, PERCENT_MAX)


def one_of(values: Mapping[str, object], *, any_case: bool = False) -> Rule:
    """``any_case`` for lowercase ``values`` only."""

    def rule(value: CellValue) -> object:
        text = text_of(value)
        if any_case:
            text = text.lower()
        if text not in values:
            raise InvalidValueError("not_allowed", f"Allowed values: {', '.join(values)}.")
        return values[text]

    return rule


# In any letter case: phones write the first letter as a capital.
yes_or_no = one_of(YES_NO, any_case=True)


def _too_long(text: str, max_length: int) -> str | None:
    """The error text for more than ``max_length`` characters."""
    if len(text) <= max_length:
        return None
    return f"The text has {len(text)} characters; at most {max_length} are allowed."


def text_within(max_length: int) -> Rule:
    def rule(value: CellValue) -> object:
        text = text_of(value)
        message = _too_long(text, max_length)
        if message is not None:
            raise InvalidValueError("too_long", message)
        return text

    return rule


def _photo_name_problem(name: str) -> str | None:
    if name in (".", "..") or any(character in name for character in "/\\:"):
        return "Enter only the file name, without a folder. The photo lies next to the workbook."
    stem, dot, extension = name.rpartition(".")
    if not stem or dot + extension.lower() not in PHOTO_EXTENSIONS:
        *first, last = PHOTO_EXTENSIONS
        return f"The photo must be a {', '.join(first)} or {last} file."
    return None


def photo_name(value: CellValue) -> object:
    """A bare file name; whether the file exists is checked later (F9)."""
    name = text_of(value)
    problem = _photo_name_problem(name)
    if problem is None:
        return name
    if _photo_name_problem(without_invisible(name)) is None:
        problem = (
            "The file name holds an invisible character. Empty the cell and type the name again."
        )
    raise InvalidValueError("invalid_photo", problem)


# --- the cells of one sheet --------------------------------------------------------------


# What a cell with an error gives. Not None, which is a value.
NO_VALUE = object()


def cell_of(row: WorkbookRow, code: str) -> WorkbookCell:
    """The reader has reported a missing code, so it counts as a refused cell."""
    return row.get(code) or WorkbookCell(None, 0, "", refused=True)


class CellReader:
    """Reads the cells of one sheet and collects their errors."""

    def __init__(self, sheet: str) -> None:
        self._sheet = sheet
        self.errors: list[WorkbookError] = []

    def add_error(self, cell: WorkbookCell, code: str, message: str) -> None:
        self.errors.append(self.problem(cell, code, message))

    def problem(self, cell: WorkbookCell, code: str, message: str) -> WorkbookError:
        return WorkbookError(code, message, self._sheet, cell.row, cell.column)

    def read(
        self, cell: WorkbookCell, rule: Rule, *, required: bool = False, default: object = None
    ) -> object:
        """The cell's value, ``default`` for an empty one, or NO_VALUE."""
        if cell.refused:
            return NO_VALUE
        if cell.value is None:
            if not required:
                return default
            self.add_error(cell, "required", REQUIRED)
            return NO_VALUE
        try:
            return rule(cell.value)
        except InvalidValueError as error:
            self.add_error(cell, error.code, error.message)
            return NO_VALUE

    def focus_without_photo(
        self,
        row: WorkbookRow,
        photo: str,
        called: str,
        photos: Mapping[str, str],
        values: Mapping[str, object],
    ) -> WorkbookError | None:
        """
        The warning about focus points of a ``photo`` that is not there. None
        while the photo or one of the points has an error, and so no value.
        """
        points = (f"{photo}_focus_x", f"{photo}_focus_y")
        if photos.get(photo) != "" or any(point not in values for point in points):
            return None
        if all(cell_of(row, point).value is None for point in points):
            return None
        return self.problem(
            cell_of(row, photo),
            "focus_without_photo",
            f"The focus points have no effect without {called}. "
            "Enter its file name here, or empty the focus points.",
        )

    def read_texts(
        self,
        cells: Mapping[str, WorkbookCell],
        enabled: Sequence[str] | None,
        *,
        max_length: int | None = None,
        required: bool = False,
    ) -> dict[str, str] | None:
        """
        The texts of a translated field, given its cell per language: in all
        ``enabled`` languages, or in none unless ``required``. None when a cell
        has an error, or when it is not known which languages are enabled.
        """
        texts = {
            language: text_of(cell.value)
            for language, cell in cells.items()
            if cell.value is not None
        }
        refused = [language for language, cell in cells.items() if cell.refused]
        errors_before = len(self.errors)
        for language, text in texts.items():
            if enabled is not None and language not in enabled:
                self.add_error(
                    cells[language],
                    "language_not_enabled",
                    "This language is not in enabled_languages. Enable it, or empty this cell.",
                )
            elif max_length is not None:
                message = _too_long(text, max_length)
                if message is not None:
                    self.add_error(cells[language], "too_long", message)
        if enabled is not None:
            # A refused cell is not empty, whatever it holds.
            filled = texts | dict.fromkeys(refused, "?")
            if required:
                for language in enabled:
                    if language not in filled:
                        self.add_error(cells[language], "required", REQUIRED)
            else:
                # The enabled list is enough even when the main language is
                # wrong: it includes it.
                for language in missing_languages(
                    filled, main_language=enabled[0], enabled_languages=enabled
                ):
                    self.add_error(
                        cells[language],
                        "missing_text",
                        "This text is filled in for another language, so it is needed here too.",
                    )
        unknown = enabled is None and (required or bool(texts))
        if refused or len(self.errors) > errors_before or unknown:
            return None
        return texts


def text_cells(row: WorkbookRow, field: str) -> dict[str, WorkbookCell]:
    return {language: cell_of(row, f"{field}_{language}") for language in SUPPORTED_LANGUAGES}
