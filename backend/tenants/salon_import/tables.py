"""
The sheets of the salon import with one row per item (docs/DECISIONS.md
§ Salon onboarding, "Item sheets" and "Hours"): OpeningHours, Categories,
Services, Specialists and WorkingHours, and the references between them. Turns
the cells the reader returned into typed values, plus errors and warnings that
name the sheet, row and column. No database access.

A reference stays a key: what it points to is looked up when rows are written.

One mistake gives one error. A cell that depends on another one (a reference to
a key, "active" of a service, "this line is missing") is judged only when
everything it depends on could be read.
"""

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import pairwise

from django.core.exceptions import ValidationError
from django.db import models
from openpyxl.utils import column_index_from_string

from catalog.models import SERVICE_DESCRIPTION_MAX_LENGTH, Service, ServiceCategory
from core.i18n import SUPPORTED_LANGUAGES
from core.models import DayOfWeek
from core.validators import SERVICE_DURATION_MESSAGE, SERVICE_PRICE_MIN, import_key_validator
from specialists.models import (
    SPECIALIST_ROLE_MAX_LENGTH,
    Specialist,
    SpecialistService,
    WorkingHours,
)
from tenants.models import OpeningHours
from tenants.salon_import.cells import (
    NO_VALUE,
    REQUIRED,
    YES_NO,
    CellReader,
    CellValue,
    InvalidValueError,
    Rule,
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
from tenants.salon_import.salon_sheet import SalonSheet
from tenants.salon_import.workbook import (
    SheetSpec,
    WorkbookCell,
    WorkbookContents,
    WorkbookError,
    WorkbookRow,
)

# No working day is longer, so a longer service could never be booked. The
# model has no upper limit.
SERVICE_MAX_MINUTES = 24 * 60

_WEEKDAYS = {day.name.lower(): day.value for day in DayOfWeek}


@dataclass(frozen=True)
class TableCode:
    """One column of a sheet. The template (F8) is generated from these."""

    # What row 1 holds, e.g. "name_uk".
    code: str
    # The model fields it fills, e.g. "Service.name".
    fields: tuple[str, ...]
    # Set for one language's text of a translated field.
    language: str | None = None
    # A text: when its language is enabled. The specialists of a service: when
    # the service is active.
    required: bool = False
    # The value of an empty optional cell.
    default: object = None
    # Every accepted value, in dropdown order; empty when there is no fixed list.
    allowed: tuple[str, ...] = ()


@dataclass(frozen=True)
class Interval:
    start: dt.time
    end: dt.time

    def __str__(self) -> str:
        return f"{self.start:%H:%M}-{self.end:%H:%M}"


@dataclass(frozen=True)
class TableRow:
    """A category, service or specialist."""

    # As Excel shows it.
    row: int
    # Model field -> its value, only for fields without an error. `category` is
    # a key, and a service's `specialists` a tuple of keys.
    values: dict[str, object]
    # "photo" -> the file name in the salon's folder, "" for none. Apart from
    # `values`: only the photo pipeline may write that field.
    photos: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class SpecialistWeek:
    """One line of WorkingHours."""

    row: int
    # The specialist's key; None when that cell has an error.
    specialist: str | None
    # Weekday (0 = Monday) -> its intervals in time order, () for "off". A day
    # with an error is missing.
    days: dict[int, tuple[Interval, ...]]


@dataclass(frozen=True)
class SalonTables:
    # Weekday (0 = Monday) -> its interval, None for "off". A weekday with an
    # error is missing.
    opening_hours: dict[int, Interval | None]
    # In the order of their rows.
    categories: tuple[TableRow, ...]
    services: tuple[TableRow, ...]
    specialists: tuple[TableRow, ...]
    working_hours: tuple[SpecialistWeek, ...]
    # This layer's errors only, in workbook order; the reader's are not repeated.
    errors: tuple[WorkbookError, ...]
    # Allowed, but worth a look; in the same order.
    warnings: tuple[WorkbookError, ...] = ()


# --- rules only these sheets have --------------------------------------------------------


def _key(value: CellValue) -> object:
    text = text_of(value)
    try:
        import_key_validator(text)
    except ValidationError as error:
        raise InvalidValueError("invalid_key", error.messages[0]) from error
    return text


def _price() -> Rule:
    price = model_field(Service, "price")
    assert isinstance(price, models.DecimalField)
    # The largest number the column holds.
    highest = Decimal(10**price.max_digits - 1).scaleb(-price.decimal_places)
    message = (
        f"Enter a number from {SERVICE_PRICE_MIN} to {highest} with a decimal point and at most "
        f"{price.decimal_places} decimal places, for example 45.50."
    )
    return decimal(Service, "price", message, SERVICE_PRICE_MIN, highest)


# A hyphen, an en dash or an em dash, with ordinary or no-break spaces around it.
_SPACES = " \u00a0"
_INTERVAL = re.compile(
    rf"([0-9]{{1,2}}):([0-9]{{2}})[{_SPACES}]*[-\u2013\u2014][{_SPACES}]*([0-9]{{1,2}}):([0-9]{{2}})"
)


def _intervals(value: CellValue, message: str) -> list[Interval]:
    """The intervals as typed, [] for "off"."""
    text = text_of(value)
    if text.lower() == "off":
        return []
    intervals = []
    for part in text.split(","):
        match = _INTERVAL.fullmatch(part.strip(_SPACES))
        if match is None:
            raise InvalidValueError("invalid_hours", message)
        hour, minute, end_hour, end_minute = map(int, match.groups())
        try:
            interval = Interval(dt.time(hour, minute), dt.time(end_hour, end_minute))
        except ValueError as error:
            raise InvalidValueError("invalid_hours", message) from error
        intervals.append(interval)
    for interval in intervals:
        if interval.start >= interval.end:
            raise InvalidValueError(
                "reversed_hours",
                f"In {interval} the end is not later than the start. "
                "Hours past midnight are not supported.",
            )
    return intervals


def _opening_hours(value: CellValue) -> Interval | None:
    intervals = _intervals(value, "Enter the hours as 9:00-18:00, or off.")
    if len(intervals) > 1:
        raise InvalidValueError(
            "several_intervals",
            "Enter one interval, from opening to closing. Breaks belong in the WorkingHours sheet.",
        )
    return intervals[0] if intervals else None


def _working_hours(value: CellValue) -> tuple[Interval, ...]:
    intervals = _intervals(
        value,
        "Enter the hours as 9:00-18:00, several intervals as 9:00-13:00, 14:00-18:00, or off.",
    )
    intervals.sort(key=lambda interval: interval.start)
    for first, second in pairwise(intervals):
        if second.start < first.end:
            raise InvalidValueError(
                "overlapping_hours", f"The intervals {first} and {second} overlap."
            )
        if second.start == first.end:
            raise InvalidValueError(
                "touching_hours",
                f"The interval {second} starts when {first} ends. Enter them as one interval.",
            )
    return tuple(intervals)


# --- the columns -------------------------------------------------------------------------


@dataclass(frozen=True)
class _Column:
    code: str
    # The model field it fills, and its name in TableRow.
    field: str
    rule: Rule
    required: bool = False
    allowed: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Texts:
    """A translated field, one column per language."""

    field: str
    # In characters, per language.
    max_length: int | None = None
    required: bool = False


@dataclass(frozen=True)
class _Reference:
    """Keys of another sheet; read once that sheet is known."""

    code: str
    fields: tuple[str, ...]


@dataclass(frozen=True)
class _ItemSheet:
    name: str
    # What one row is, for a message.
    item: str
    model: type[models.Model]
    # In the order of the template.
    columns: tuple[_Column | _Texts | _Reference, ...]
    # Two rows may not have the same name in one language (a DB constraint).
    unique_names: bool = False
    # The model has an `ordering`, set from the position of the row.
    ordered: bool = False


_KEY = _Column("key", "import_key", _key, required=True)
_ACTIVE = _Column("active", "is_active", yes_or_no, allowed=tuple(YES_NO))

_CATEGORIES = _ItemSheet(
    "Categories",
    "category",
    ServiceCategory,
    (_KEY, _Texts("name", required=True), _ACTIVE),
    unique_names=True,
    ordered=True,
)
_SERVICES = _ItemSheet(
    "Services",
    "service",
    Service,
    (
        _KEY,
        _Reference("category", ("Service.category",)),
        _Texts("name", required=True),
        _Texts("description", SERVICE_DESCRIPTION_MAX_LENGTH),
        _Column(
            "duration_minutes",
            "duration_minutes",
            whole(Service, "duration_minutes", SERVICE_DURATION_MESSAGE),
            required=True,
        ),
        _Column(
            "buffer_minutes",
            "buffer_minutes",
            whole(Service, "buffer_minutes", "Enter a whole number, 0 or more."),
        ),
        _Column("price", "price", _price(), required=True),
        _Reference(
            "specialists",
            ("SpecialistService.service", "SpecialistService.specialist", "Specialist.services"),
        ),
        _ACTIVE,
    ),
    unique_names=True,
    ordered=True,
)
_SPECIALISTS = _ItemSheet(
    "Specialists",
    "specialist",
    Specialist,
    (
        _KEY,
        _Texts("name", required=True),
        _Texts("role", SPECIALIST_ROLE_MAX_LENGTH, required=True),
        _Texts("bio"),
        _Column("photo", "photo", photo_name),
        _Column("photo_focus_x", "photo_focus_x", focus(Specialist, "photo_focus_x")),
        _Column("photo_focus_y", "photo_focus_y", focus(Specialist, "photo_focus_y")),
        _ACTIVE,
    ),
)
_OPENING_HOURS = "OpeningHours"
_WORKING_HOURS = "WorkingHours"


def _codes_of(sheet: _ItemSheet) -> tuple[TableCode, ...]:
    model = sheet.model.__name__
    codes = []
    for column in sheet.columns:
        if isinstance(column, _Texts):
            codes += [
                TableCode(
                    f"{column.field}_{language}",
                    (f"{model}.{column.field}",),
                    language,
                    column.required,
                )
                for language in SUPPORTED_LANGUAGES
            ]
        elif isinstance(column, _Reference):
            codes.append(TableCode(column.code, column.fields, required=True))
        else:
            codes.append(
                TableCode(
                    column.code,
                    (f"{model}.{column.field}",),
                    required=column.required,
                    default=_default(sheet, column),
                    allowed=column.allowed,
                )
            )
    return tuple(codes)


def _default(sheet: _ItemSheet, column: _Column) -> object:
    return None if column.required else default_of(sheet.model, column.field)


# Sheet name -> its columns, both in the order of the template.
TABLE_CODES: dict[str, tuple[TableCode, ...]] = {
    _OPENING_HOURS: (
        TableCode("weekday", ("OpeningHours.weekday",), required=True, allowed=tuple(_WEEKDAYS)),
        TableCode("hours", ("OpeningHours.opens", "OpeningHours.closes"), required=True),
    ),
    _CATEGORIES.name: _codes_of(_CATEGORIES),
    _SERVICES.name: _codes_of(_SERVICES),
    _SPECIALISTS.name: _codes_of(_SPECIALISTS),
    _WORKING_HOURS: (
        TableCode("specialist", ("WorkingHours.specialist",), required=True),
        *(
            TableCode(
                day,
                ("WorkingHours.day_of_week", "WorkingHours.start_time", "WorkingHours.end_time"),
                required=True,
            )
            for day in _WEEKDAYS
        ),
    ),
}

TABLE_SHEET_SPECS: tuple[SheetSpec, ...] = tuple(
    SheetSpec(sheet, tuple(code.code for code in codes)) for sheet, codes in TABLE_CODES.items()
)

_MODELS = (OpeningHours, ServiceCategory, Service, Specialist, SpecialistService, WorkingHours)

# Fields of these models that no column fills: the code sets the first ones,
# the import never touches the others.
FIELDS_SET_BY_CODE: frozenset[str] = frozenset(
    {
        *(f"{model.__name__}.salon" for model in _MODELS),
        "ServiceCategory.ordering",
        "Service.ordering",
    }
)
FIELDS_NEVER_IMPORTED: frozenset[str] = frozenset(
    {
        *(
            f"{model.__name__}.{name}"
            for model in _MODELS
            for name in ("id", "created_at", "updated_at")
        ),
        "Specialist.photo_source_sha256",
    }
)


# --- the sheets --------------------------------------------------------------------------


def parse_tables(contents: WorkbookContents, salon: SalonSheet) -> SalonTables:
    """Every problem of the sheets is an error in the result, never an exception."""
    return _TablesParser(contents, salon).parse()


@dataclass(frozen=True)
class _Item:
    cells: WorkbookRow
    result: TableRow

    @property
    def active(self) -> bool | None:
        """None when it is not known."""
        active = self.result.values.get("is_active")
        return active if isinstance(active, bool) else None


@dataclass
class _Items:
    """The rows of one item sheet, to look up what other sheets refer to."""

    sheet: str
    # False when some row could not be read, or there is none.
    all_rows: bool
    # False when besides that some key is wrong, empty or repeated: any unknown
    # key may then be meant for its row.
    all_keys: bool
    rows: list[_Item] = field(default_factory=list)
    by_key: dict[str, _Item] = field(default_factory=dict)
    # Which of its rows a repeated key means is not known.
    repeated: set[str] = field(default_factory=set)

    def active(self, key: str) -> bool | None:
        return None if key in self.repeated else self.by_key[key].active

    def results(self) -> tuple[TableRow, ...]:
        return tuple(item.result for item in self.rows)


class _TablesParser:
    def __init__(self, contents: WorkbookContents, salon: SalonSheet) -> None:
        self._contents = contents
        enabled = salon.values.get("enabled_languages")
        self._enabled: list[str] | None = enabled if isinstance(enabled, list) else None
        self._readers = {sheet: CellReader(sheet) for sheet in TABLE_CODES}
        self._sheet_errors: list[WorkbookError] = []
        self._warnings: list[WorkbookError] = []

    def parse(self) -> SalonTables:
        opening_hours = self._read_opening_hours()
        categories = self._read_items(_CATEGORIES)
        specialists = self._read_items(_SPECIALISTS)
        services = self._read_items(_SERVICES)
        for service in services.rows:
            self._read_references(service, categories, specialists)
            self._check_length(service)
        self._check_services(specialists, services)
        working_hours = self._read_working_hours(specialists)
        errors = [error for reader in self._readers.values() for error in reader.errors]
        return SalonTables(
            opening_hours=opening_hours,
            categories=categories.results(),
            services=services.results(),
            specialists=specialists.results(),
            working_hours=working_hours,
            errors=self._in_workbook_order([*self._sheet_errors, *errors]),
            warnings=self._in_workbook_order(self._warnings),
        )

    def _in_workbook_order(self, problems: Sequence[WorkbookError]) -> tuple[WorkbookError, ...]:
        sheets = list(self._contents.sheets)

        def position(problem: WorkbookError) -> tuple[int, int, int]:
            column = column_index_from_string(problem.column) if problem.column else 0
            return sheets.index(problem.sheet or ""), problem.row or 0, column

        return tuple(sorted(problems, key=position))

    def _rows(self, sheet: str) -> tuple[list[WorkbookRow], bool]:
        """
        The rows of the sheet, and whether these are all. They are not when
        the sheet is missing, or when a row holds data only in columns whose
        codes the reader did not know (it has reported both).
        """
        found = self._contents.sheets.get(sheet)
        if found is None:
            return [], False
        rows = [
            row
            for row in found
            if any(cell.refused or cell.value is not None for cell in row.values())
        ]
        return rows, len(rows) == len(found)

    def _add_empty_sheet(self, sheet: str, advice: str) -> None:
        message = f"This sheet has no rows. {advice}"
        self._sheet_errors.append(WorkbookError("empty_sheet", message, sheet))

    # Categories, Services, Specialists

    def _read_items(self, sheet: _ItemSheet) -> _Items:
        rows, complete = self._rows(sheet.name)
        if complete and not rows:
            self._add_empty_sheet(sheet.name, f"Enter at least one {sheet.item}.")
            complete = False
        items = _Items(sheet.name, all_rows=complete, all_keys=complete)
        # Language and name -> the row that has it first.
        names: dict[tuple[str, str], int] = {}
        for position, cells in enumerate(rows):
            item = _Item(cells, TableRow(_row_number(cells), {}))
            items.rows.append(item)
            if sheet.ordered:
                item.result.values["ordering"] = position
            for column in sheet.columns:
                if isinstance(column, _Texts):
                    self._read_texts(sheet, column, item, names)
                elif isinstance(column, _Column):
                    self._read_column(sheet, column, item)
            self._add_key(items, item)
        return items

    def _read_column(self, sheet: _ItemSheet, column: _Column, item: _Item) -> None:
        value = self._readers[sheet.name].read(
            cell_of(item.cells, column.code),
            column.rule,
            required=column.required,
            default=_default(sheet, column),
        )
        if value is NO_VALUE:
            return
        if column.field == "photo":
            item.result.photos["photo"] = str(value)
        else:
            item.result.values[column.field] = value

    def _read_texts(
        self,
        sheet: _ItemSheet,
        column: _Texts,
        item: _Item,
        names: dict[tuple[str, str], int],
    ) -> None:
        reader = self._readers[sheet.name]
        cells = text_cells(item.cells, column.field)
        texts = reader.read_texts(
            cells, self._enabled, max_length=column.max_length, required=column.required
        )
        repeated = False
        if column.field == "name" and sheet.unique_names:
            for language, cell in cells.items():
                if cell.value is None or (self._enabled and language not in self._enabled):
                    continue
                # The exact text, as the DB constraint compares it.
                first = names.setdefault((language, text_of(cell.value)), cell.row)
                if first != cell.row:
                    repeated = True
                    message = f"This name is already used in row {first}."
                    reader.add_error(cell, "duplicate_name", message)
        if texts is not None and not repeated:
            item.result.values[column.field] = texts

    def _add_key(self, items: _Items, item: _Item) -> None:
        cell = cell_of(item.cells, _KEY.code)
        key = item.result.values.get(_KEY.field)
        if isinstance(key, str):
            first = items.by_key.setdefault(key, item)
            if first is not item:
                items.repeated.add(key)
                del item.result.values[_KEY.field]
                message = f"This key is already used in row {first.result.row}."
                self._readers[items.sheet].add_error(cell, "duplicate_key", message)
                items.all_keys = False
        else:
            items.all_keys = False

    def _find(
        self, reader: CellReader, cell: WorkbookCell, key: str, items: _Items, hint: str = ""
    ) -> bool:
        """Whether the key exists; an error when it certainly does not."""
        if key in items.by_key:
            return True
        if items.all_keys:
            message = f'The {items.sheet} sheet has no key "{key}".{hint}'
            reader.add_error(cell, "unknown_key", message)
        return False

    # Services

    def _read_references(self, service: _Item, categories: _Items, specialists: _Items) -> None:
        reader = self._readers[_SERVICES.name]
        values = service.result.values
        cell = cell_of(service.cells, "category")
        category = reader.read(cell, text_of, required=True)
        if isinstance(category, str) and self._find(reader, cell, category, categories):
            values["category"] = category
        keys = self._read_specialists(service, specialists)
        if keys is not None:
            values["specialists"] = keys

        # An active service has to be bookable. With a wrong key of its own the
        # message could not name it.
        key = values.get(_KEY.field)
        if not service.active or key is None:
            return
        problems = []
        if "category" in values and categories.active(str(category)) is False:
            problems.append(
                (
                    "inactive_category",
                    f'The category "{category}" is not active. '
                    "Enter no here, or make the category active.",
                )
            )
        if keys and all(specialists.active(name) is False for name in keys):
            problems.append(
                (
                    "no_active_specialist",
                    f'No active specialist performs the service "{key}". '
                    "Enter no here, or add an active specialist.",
                )
            )
        for code, message in problems:
            values.pop(_ACTIVE.field, None)
            reader.add_error(cell_of(service.cells, _ACTIVE.code), code, message)

    def _read_specialists(self, service: _Item, specialists: _Items) -> tuple[str, ...] | None:
        """The keys in the cell, or None when it has an error."""
        reader = self._readers[_SERVICES.name]
        cell = cell_of(service.cells, "specialists")
        if cell.refused:
            return None
        text = "" if cell.value is None else text_of(cell.value)
        names = [name.strip() for name in text.split(",") if name.strip()]
        if not names:
            if service.active:
                reader.add_error(cell, "required", REQUIRED)
            # Whether it is needed is not known when "active" has an error.
            return () if service.active is False else None
        correct = True
        for name in dict.fromkeys(names):
            if names.count(name) > 1:
                message = f'The specialist "{name}" is listed twice.'
                reader.add_error(cell, "listed_twice", message)
                correct = False
            hint = " Separate several keys with commas."
            correct &= self._find(reader, cell, name, specialists, hint)
        return tuple(names) if correct else None

    def _check_length(self, service: _Item) -> None:
        values = service.result.values
        duration, buffer = values.get("duration_minutes"), values.get("buffer_minutes")
        if not isinstance(duration, int) or not isinstance(buffer, int):
            return
        if duration + buffer <= SERVICE_MAX_MINUTES:
            return
        # The larger one is the likely mistake.
        name = "duration_minutes" if duration >= buffer else "buffer_minutes"
        del values[name]
        self._readers[_SERVICES.name].add_error(
            cell_of(service.cells, name),
            "service_too_long",
            f"The duration and the buffer together can be at most {SERVICE_MAX_MINUTES // 60} "
            f"hours ({SERVICE_MAX_MINUTES} minutes).",
        )

    def _check_services(self, specialists: _Items, services: _Items) -> None:
        """Warns about active specialists whom no service lists."""
        lists = [service.result.values.get("specialists") for service in services.rows]
        if not services.all_rows or None in lists:
            # The row that cannot be read may list them.
            return
        listed = {key for keys in lists if isinstance(keys, tuple) for key in keys}
        for key, specialist in specialists.by_key.items():
            if key not in listed and specialists.active(key):
                self._warnings.append(
                    self._readers[_SPECIALISTS.name].problem(
                        cell_of(specialist.cells, _KEY.code),
                        "no_services",
                        "This specialist is active but no service lists them, "
                        "so clients cannot book a time.",
                    )
                )

    # OpeningHours, WorkingHours

    def _read_opening_hours(self) -> dict[int, Interval | None]:
        reader = self._readers[_OPENING_HOURS]
        rows, complete = self._rows(_OPENING_HOURS)
        opening_hours: dict[int, Interval | None] = {}
        # Weekday -> its first row.
        lines: dict[int, int] = {}
        repeated = False
        for row in rows:
            cell = cell_of(row, "weekday")
            weekday = reader.read(cell, one_of(_WEEKDAYS, any_case=True), required=True)
            hours = reader.read(cell_of(row, "hours"), _opening_hours, required=True)
            if not isinstance(weekday, int):
                # It may be the one that seems to be missing.
                complete = False
            elif weekday in lines:
                repeated = True
                message = f"This weekday is already in row {lines[weekday]}."
                reader.add_error(cell, "duplicate_weekday", message)
            else:
                lines[weekday] = cell.row
                if hours is None or isinstance(hours, Interval):
                    opening_hours[weekday] = hours
        missing = [name for name, weekday in _WEEKDAYS.items() if weekday not in lines]
        if complete and missing:
            message = f"There is no line for: {', '.join(missing)}. Enter off for a closed day."
            self._sheet_errors.append(WorkbookError("missing_weekday", message, _OPENING_HOURS))
        every_day_known = len(opening_hours) == len(_WEEKDAYS) and not repeated
        if every_day_known and not any(opening_hours.values()):
            message = "The salon is closed on every day of the week."
            self._warnings.append(WorkbookError("closed_every_day", message, _OPENING_HOURS))
        return opening_hours

    def _read_working_hours(self, specialists: _Items) -> tuple[SpecialistWeek, ...]:
        reader = self._readers[_WORKING_HOURS]
        rows, complete = self._rows(_WORKING_HOURS)
        if complete and not rows:
            self._add_empty_sheet(_WORKING_HOURS, "Enter one line for each specialist.")
            return ()
        weeks = []
        # Specialist's key -> her first line, and who has more than one.
        lines: dict[str, int] = {}
        repeated: set[str] = set()
        for row in rows:
            cell = cell_of(row, "specialist")
            key = reader.read(cell, text_of, required=True)
            specialist: str | None = None
            if isinstance(key, str) and self._find(reader, cell, key, specialists):
                if key in lines:
                    repeated.add(key)
                    message = f"This specialist already has a line in row {lines[key]}."
                    reader.add_error(cell, "duplicate_specialist", message)
                else:
                    lines[key] = cell.row
                    specialist = key
            else:
                # It may be the line of a specialist who seems to have none.
                complete = False
            days: dict[int, tuple[Interval, ...]] = {}
            for name, weekday in _WEEKDAYS.items():
                hours = reader.read(cell_of(row, name), _working_hours, required=True)
                if isinstance(hours, tuple):
                    days[weekday] = hours
            weeks.append(SpecialistWeek(_row_number(row), specialist, days))
        if complete:
            self._check_lines(specialists, lines)
        for row, week in zip(rows, weeks, strict=True):
            if week.specialist is None or week.specialist in repeated:
                continue
            every_day_off = len(week.days) == len(_WEEKDAYS) and not any(week.days.values())
            if every_day_off and specialists.active(week.specialist):
                self._warnings.append(
                    reader.problem(
                        cell_of(row, "specialist"),
                        "every_day_off",
                        "This specialist is active but has every day off, "
                        "so clients cannot book a time.",
                    )
                )
        return tuple(weeks)

    def _check_lines(self, specialists: _Items, lines: dict[str, int]) -> None:
        for key, specialist in specialists.by_key.items():
            if key not in lines:
                self._readers[_SPECIALISTS.name].add_error(
                    cell_of(specialist.cells, _KEY.code),
                    "missing_working_hours",
                    "This specialist has no line in the WorkingHours sheet.",
                )


def _row_number(cells: WorkbookRow) -> int:
    return next(iter(cells.values())).row
