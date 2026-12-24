"""
What the sheets with one row per item have in common (docs/DECISIONS.md § Salon
onboarding, "Item sheets"): how their columns are described, and SheetsParser,
which reads the rows, looks up keys of other sheets and puts the errors in
workbook order. No database access.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import models
from openpyxl.utils import column_index_from_string

from core.fields import PhotoField
from core.i18n import SUPPORTED_LANGUAGES
from core.validators import import_key_validator
from tenants.salon_import.cells import (
    NO_VALUE,
    CellReader,
    CellValue,
    InvalidValueError,
    Rule,
    cell_of,
    default_of,
    model_field,
    text_cells,
    text_of,
)
from tenants.salon_import.salon_sheet import SalonSheet
from tenants.salon_import.workbook import (
    WorkbookCell,
    WorkbookContents,
    WorkbookError,
    WorkbookRow,
    without_invisible,
)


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
class TableRow:
    """One item: a category, service, specialist, work or question."""

    # As Excel shows it.
    row: int
    # Model field -> its value, only for fields without an error. A foreign key
    # is a key, and a service's `specialists` a tuple of keys.
    values: dict[str, object]
    # Photo field -> the file name in the salon's folder, "" for none. Apart
    # from `values`: only the photo pipeline may write those fields.
    photos: dict[str, str] = field(default_factory=dict)


# --- the columns -------------------------------------------------------------------------


@dataclass(frozen=True)
class Column:
    code: str
    # The model field it fills, and its name in TableRow.
    field: str
    rule: Rule
    required: bool = False
    allowed: tuple[str, ...] = ()


@dataclass(frozen=True)
class Texts:
    """A translated field, one column per language."""

    field: str
    # In characters, per language.
    max_length: int | None = None
    required: bool = False


@dataclass(frozen=True)
class Reference:
    """Keys of another sheet; read once that sheet is known."""

    code: str
    fields: tuple[str, ...]
    required: bool = True


@dataclass(frozen=True)
class ItemSheet:
    name: str
    # What one row is, for the error about a sheet without rows; None when the
    # sheet may have none.
    item: str | None
    model: type[models.Model]
    # In the order of the template.
    columns: tuple[Column | Texts | Reference, ...]
    # Two rows may not have the same name in one language (a DB constraint).
    unique_names: bool = False
    # The model has an `ordering`, set from the position of the row.
    ordered: bool = False


def _key(value: CellValue) -> object:
    text = text_of(value)
    try:
        import_key_validator(text)
    except ValidationError as error:
        message = error.messages[0]
        if _is_key(without_invisible(text)):
            message = "The key holds an invisible character. Empty the cell and type the key again."
        raise InvalidValueError("invalid_key", message) from error
    return text


def _is_key(text: str) -> bool:
    try:
        import_key_validator(text)
    except ValidationError:
        return False
    return True


KEY = Column("key", "import_key", _key, required=True)


def codes_of(sheet: ItemSheet) -> tuple[TableCode, ...]:
    model = sheet.model.__name__
    codes = []
    for column in sheet.columns:
        if isinstance(column, Texts):
            codes += [
                TableCode(
                    f"{column.field}_{language}",
                    (f"{model}.{column.field}",),
                    language,
                    column.required,
                )
                for language in SUPPORTED_LANGUAGES
            ]
        elif isinstance(column, Reference):
            codes.append(TableCode(column.code, column.fields, required=column.required))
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


def _default(sheet: ItemSheet, column: Column) -> object:
    return None if column.required else default_of(sheet.model, column.field)


# --- the rows ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Item:
    cells: WorkbookRow
    result: TableRow

    @property
    def active(self) -> bool | None:
        """None when it is not known."""
        active = self.result.values.get("is_active")
        return active if isinstance(active, bool) else None


@dataclass
class Items:
    """The rows of one item sheet, to look up what other sheets refer to."""

    sheet: str
    # False when some row could not be read, or there is none.
    all_rows: bool
    # False when besides that some key is wrong, empty or repeated: any unknown
    # key may then be meant for its row.
    all_keys: bool
    rows: list[Item] = field(default_factory=list)
    by_key: dict[str, Item] = field(default_factory=dict)
    # Which of its rows a repeated key means is not known.
    repeated: set[str] = field(default_factory=set)

    def active(self, key: str) -> bool | None:
        return None if key in self.repeated else self.by_key[key].active

    def results(self) -> tuple[TableRow, ...]:
        return tuple(item.result for item in self.rows)


def row_number(cells: WorkbookRow) -> int:
    return next(iter(cells.values())).row


class SheetsParser:
    """Reads ``sheets`` and collects their errors and warnings."""

    def __init__(
        self, contents: WorkbookContents, salon: SalonSheet, sheets: Iterable[str]
    ) -> None:
        self._contents = contents
        enabled = salon.values.get("enabled_languages")
        self._enabled: list[str] | None = enabled if isinstance(enabled, list) else None
        self._readers = {sheet: CellReader(sheet) for sheet in sheets}
        self._sheet_errors: list[WorkbookError] = []
        self._warnings: list[WorkbookError] = []

    def _all_errors(self) -> tuple[WorkbookError, ...]:
        errors = [error for reader in self._readers.values() for error in reader.errors]
        return self._in_workbook_order([*self._sheet_errors, *errors])

    def _all_warnings(self) -> tuple[WorkbookError, ...]:
        return self._in_workbook_order(self._warnings)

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

    def _read_items(self, sheet: ItemSheet) -> Items:
        """Every column but the references."""
        rows, complete = self._rows(sheet.name)
        if complete and not rows and sheet.item is not None:
            self._add_empty_sheet(sheet.name, f"Enter at least one {sheet.item}.")
            complete = False
        items = Items(sheet.name, all_rows=complete, all_keys=complete)
        # Language and name -> the row that has it first.
        names: dict[tuple[str, str], int] = {}
        for position, cells in enumerate(rows):
            item = Item(cells, TableRow(row_number(cells), {}))
            items.rows.append(item)
            if sheet.ordered:
                item.result.values["ordering"] = position
            for column in sheet.columns:
                if isinstance(column, Texts):
                    self._read_texts(sheet, column, item, names)
                elif isinstance(column, Column):
                    self._read_column(sheet, column, item)
            if KEY in sheet.columns:
                self._add_key(items, item)
        return items

    def _read_column(self, sheet: ItemSheet, column: Column, item: Item) -> None:
        value = self._readers[sheet.name].read(
            cell_of(item.cells, column.code),
            column.rule,
            required=column.required,
            default=_default(sheet, column),
        )
        if value is NO_VALUE:
            return
        if isinstance(model_field(sheet.model, column.field), PhotoField):
            item.result.photos[column.field] = str(value)
        else:
            item.result.values[column.field] = value

    def _read_texts(
        self,
        sheet: ItemSheet,
        column: Texts,
        item: Item,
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

    def _add_key(self, items: Items, item: Item) -> None:
        cell = cell_of(item.cells, KEY.code)
        key = item.result.values.get(KEY.field)
        if isinstance(key, str):
            first = items.by_key.setdefault(key, item)
            if first is not item:
                items.repeated.add(key)
                del item.result.values[KEY.field]
                message = f"This key is already used in row {first.result.row}."
                self._readers[items.sheet].add_error(cell, "duplicate_key", message)
                items.all_keys = False
        else:
            items.all_keys = False

    def _find(
        self, reader: CellReader, cell: WorkbookCell, key: str, items: Items, hint: str = ""
    ) -> bool:
        """Whether the key exists; an error when it certainly does not."""
        if key in items.by_key:
            return True
        if items.all_keys:
            message = f'The {items.sheet} sheet has no key "{key}".{hint}'
            seen = without_invisible(key)
            if seen in items.by_key:
                # The operator can see that very key there.
                message = (
                    "The cell holds an invisible character. Without it, this is the key "
                    f'"{seen}" of the {items.sheet} sheet. Empty the cell and type its text again.'
                )
            reader.add_error(cell, "unknown_key", message)
        return False

    def _check_focus(self, sheet: str, item: Item, photo: str, called: str) -> None:
        warning = self._readers[sheet].focus_without_photo(
            item.cells, photo, called, item.result.photos, item.result.values
        )
        if warning is not None:
            self._warnings.append(warning)
