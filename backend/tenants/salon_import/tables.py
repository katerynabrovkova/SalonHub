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
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import pairwise

from django.db import models

from catalog.models import SERVICE_DESCRIPTION_MAX_LENGTH, Service, ServiceCategory
from core.models import DayOfWeek
from core.validators import SERVICE_DURATION_MESSAGE, SERVICE_PRICE_MIN
from specialists.hours import Interval, fits_opening_hours, outside_opening_hours_message
from specialists.models import (
    SPECIALIST_ROLE_MAX_LENGTH,
    Specialist,
    SpecialistService,
    WorkingHours,
)
from tenants.models import OpeningHours
from tenants.salon_import.cells import (
    REQUIRED,
    YES_NO,
    CellValue,
    InvalidValueError,
    Rule,
    cell_of,
    decimal,
    focus,
    model_field,
    one_of,
    photo_name,
    text_of,
    whole,
    yes_or_no,
)
from tenants.salon_import.item_sheets import (
    KEY,
    Column,
    Item,
    Items,
    ItemSheet,
    Reference,
    SheetsParser,
    TableCode,
    TableRow,
    Texts,
    codes_of,
    row_number,
)
from tenants.salon_import.salon_sheet import SalonSheet
from tenants.salon_import.workbook import SheetSpec, WorkbookContents, WorkbookError, WorkbookRow

# No working day is longer, so a longer service could never be booked. The
# model has no upper limit.
SERVICE_MAX_MINUTES = 24 * 60

_WEEKDAYS = {day.name.lower(): day.value for day in DayOfWeek}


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
    # The same rows by key, for the sheets that refer to them (Gallery).
    service_items: Items = field(repr=False, compare=False)
    specialist_items: Items = field(repr=False, compare=False)
    # This layer's errors only, in workbook order; the reader's are not repeated.
    errors: tuple[WorkbookError, ...]
    # Allowed, but worth a look; in the same order.
    warnings: tuple[WorkbookError, ...] = ()


# --- rules only these sheets have --------------------------------------------------------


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


_ACTIVE = Column("active", "is_active", yes_or_no, allowed=tuple(YES_NO))

_CATEGORIES = ItemSheet(
    "Categories",
    "category",
    ServiceCategory,
    (KEY, Texts("name", required=True), _ACTIVE),
    unique_names=True,
    ordered=True,
)
_SERVICES = ItemSheet(
    "Services",
    "service",
    Service,
    (
        KEY,
        Reference("category", ("Service.category",)),
        Texts("name", required=True),
        Texts("description", SERVICE_DESCRIPTION_MAX_LENGTH),
        Column(
            "duration_minutes",
            "duration_minutes",
            whole(Service, "duration_minutes", SERVICE_DURATION_MESSAGE),
            required=True,
        ),
        Column(
            "buffer_minutes",
            "buffer_minutes",
            whole(Service, "buffer_minutes", "Enter a whole number, 0 or more."),
        ),
        Column("price", "price", _price(), required=True),
        Reference(
            "specialists",
            ("SpecialistService.service", "SpecialistService.specialist", "Specialist.services"),
        ),
        _ACTIVE,
    ),
    unique_names=True,
    ordered=True,
)
_SPECIALISTS = ItemSheet(
    "Specialists",
    "specialist",
    Specialist,
    (
        KEY,
        Texts("name", required=True),
        Texts("role", SPECIALIST_ROLE_MAX_LENGTH, required=True),
        Texts("bio"),
        Column("photo", "photo", photo_name),
        Column("photo_focus_x", "photo_focus_x", focus(Specialist, "photo_focus_x")),
        Column("photo_focus_y", "photo_focus_y", focus(Specialist, "photo_focus_y")),
        _ACTIVE,
    ),
)
_OPENING_HOURS = "OpeningHours"
_WORKING_HOURS = "WorkingHours"


# Sheet name -> its columns, both in the order of the template.
TABLE_CODES: dict[str, tuple[TableCode, ...]] = {
    _OPENING_HOURS: (
        TableCode("weekday", ("OpeningHours.weekday",), required=True, allowed=tuple(_WEEKDAYS)),
        TableCode("hours", ("OpeningHours.opens", "OpeningHours.closes"), required=True),
    ),
    _CATEGORIES.name: codes_of(_CATEGORIES),
    _SERVICES.name: codes_of(_SERVICES),
    _SPECIALISTS.name: codes_of(_SPECIALISTS),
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
    return _TablesParser(contents, salon, TABLE_CODES).parse()


class _TablesParser(SheetsParser):
    def parse(self) -> SalonTables:
        opening_hours, certain_days = self._read_opening_hours()
        categories = self._read_items(_CATEGORIES)
        specialists = self._read_items(_SPECIALISTS)
        for specialist in specialists.rows:
            self._check_focus(_SPECIALISTS.name, specialist, "photo", "a photo")
        self._check_same_names(specialists)
        services = self._read_items(_SERVICES)
        for service in services.rows:
            self._read_references(service, categories, specialists)
            self._check_length(service)
        self._check_services(specialists, services)
        working_hours = self._read_working_hours(specialists, certain_days)
        return SalonTables(
            opening_hours=opening_hours,
            categories=categories.results(),
            services=services.results(),
            specialists=specialists.results(),
            working_hours=working_hours,
            service_items=services,
            specialist_items=specialists,
            errors=self._all_errors(),
            warnings=self._all_warnings(),
        )

    # Specialists

    def _check_same_names(self, specialists: Items) -> None:
        """Warns about active specialists whom clients cannot tell apart."""
        # Language and name -> the first row that has it.
        first: dict[tuple[str, str], int] = {}
        for specialist in specialists.rows:
            row, values = specialist.result.row, specialist.result.values
            names = values.get("name")
            # A row with an error in its key may be a copy that is not finished.
            if not specialist.active or KEY.field not in values or not isinstance(names, dict):
                continue
            earlier = {
                language: first[language, name]
                for language, name in names.items()
                if first.setdefault((language, name), row) != row
            }
            if earlier:
                language, other = next(iter(earlier.items()))
                self._warnings.append(
                    self._readers[_SPECIALISTS.name].problem(
                        cell_of(specialist.cells, f"name_{language}"),
                        "same_name",
                        f"The active specialist in row {other} has exactly the same name, "
                        "so clients cannot tell them apart on the site and in emails. "
                        "Add a surname or an initial.",
                    )
                )

    # Services

    def _read_references(self, service: Item, categories: Items, specialists: Items) -> None:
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
        key = values.get(KEY.field)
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

    def _read_specialists(self, service: Item, specialists: Items) -> tuple[str, ...] | None:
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

    def _check_length(self, service: Item) -> None:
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

    def _check_services(self, specialists: Items, services: Items) -> None:
        """Warns about active specialists whom no active service lists."""
        listed: set[str] = set()
        for service in services.rows:
            keys = service.result.values.get("specialists")
            if not isinstance(keys, tuple):
                # This row may list them.
                return
            # With an error in "active" the service may be active.
            if service.active is not False:
                listed.update(keys)
        if not services.all_rows:
            return
        for key, specialist in specialists.by_key.items():
            if key not in listed and specialists.active(key):
                self._warnings.append(
                    self._readers[_SPECIALISTS.name].problem(
                        cell_of(specialist.cells, KEY.code),
                        "no_services",
                        "This specialist is active but no active service lists them, "
                        "so clients cannot book a time.",
                    )
                )

    # OpeningHours, WorkingHours

    def _read_opening_hours(
        self,
    ) -> tuple[dict[int, Interval | None], dict[int, Interval | None]]:
        """The first line of every weekday, and those of weekdays with one line only."""
        reader = self._readers[_OPENING_HOURS]
        rows, complete = self._rows(_OPENING_HOURS)
        opening_hours: dict[int, Interval | None] = {}
        # Weekday -> its first row.
        lines: dict[int, int] = {}
        repeated: set[int] = set()
        for row in rows:
            cell = cell_of(row, "weekday")
            weekday = reader.read(cell, one_of(_WEEKDAYS, any_case=True), required=True)
            hours = reader.read(cell_of(row, "hours"), _opening_hours, required=True)
            if not isinstance(weekday, int):
                # It may be the one that seems to be missing.
                complete = False
            elif weekday in lines:
                repeated.add(weekday)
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
        certain = {day: hours for day, hours in opening_hours.items() if day not in repeated}
        return opening_hours, certain

    def _read_working_hours(
        self, specialists: Items, opening_hours: dict[int, Interval | None]
    ) -> tuple[SpecialistWeek, ...]:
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
            weeks.append(SpecialistWeek(row_number(row), specialist, days))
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
            if specialists.active(week.specialist):
                self._check_inside_opening_hours(row, week, opening_hours)
        return tuple(weeks)

    def _check_inside_opening_hours(
        self, row: WorkbookRow, week: SpecialistWeek, opening_hours: dict[int, Interval | None]
    ) -> None:
        """Not on a day whose opening hours have an error: that is one mistake."""
        for name, weekday in _WEEKDAYS.items():
            if weekday not in week.days or weekday not in opening_hours:
                continue
            working, opening = week.days[weekday], opening_hours[weekday]
            if fits_opening_hours(working, opening):
                continue
            del week.days[weekday]
            message = outside_opening_hours_message("The specialist", weekday, working, opening)
            self._readers[_WORKING_HOURS].add_error(
                cell_of(row, name),
                "outside_opening_hours",
                f"{message} Correct this cell or the OpeningHours sheet.",
            )

    def _check_lines(self, specialists: Items, lines: dict[str, int]) -> None:
        for key, specialist in specialists.by_key.items():
            if key not in lines:
                self._readers[_SPECIALISTS.name].add_error(
                    cell_of(specialist.cells, KEY.code),
                    "missing_working_hours",
                    "This specialist has no line in the WorkingHours sheet.",
                )
