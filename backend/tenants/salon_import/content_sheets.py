"""
The content sheets of the salon import (docs/DECISIONS.md § Salon onboarding,
"Content sheets"): Gallery, FAQ and Starters. Turns the cells the reader
returned into typed values, plus errors and warnings that name the sheet, row
and column. No database access.

All three may have no rows: a salon can start without works, FAQ or starters.

One mistake gives one error, as in tables.py: a work is compared with its
service and specialist only when both references and the rows they name could
be read.
"""

import unicodedata
from dataclasses import dataclass

from core.i18n import SUPPORTED_LANGUAGES
from gallery.models import GalleryItem
from gallery.services import HOME_WORKS_LIMIT
from tenants.models import (
    ASSISTANT_STARTER_MAX_LENGTH,
    ASSISTANT_STARTERS_MAX_ITEMS,
    FAQ_ITEMS_MAX_ACTIVE,
    FAQItem,
)
from tenants.salon_import.cells import (
    YES_NO,
    cell_of,
    focus,
    model_field,
    photo_name,
    text_cells,
    text_of,
    text_within,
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
    codes_of,
    row_number,
)
from tenants.salon_import.salon_sheet import SalonSheet
from tenants.salon_import.tables import SalonTables
from tenants.salon_import.workbook import SheetSpec, WorkbookContents, WorkbookError


@dataclass(frozen=True)
class SalonContent:
    # In the order of their rows, the top one first. The site shows the newest
    # work first, so the rows are created in reverse: reversed(gallery).
    # `service` and `specialist` are keys, the latter None when there is none.
    gallery: tuple[TableRow, ...]
    # In the order of their rows, which is also their `ordering`.
    faq: tuple[TableRow, ...]
    # The value of Salon.assistant_starters: language -> text, one per row
    # without an error.
    starters: tuple[dict[str, str], ...]
    # This layer's errors only, in workbook order; the reader's and those of
    # the other sheets are not repeated.
    errors: tuple[WorkbookError, ...]
    # Allowed, but worth a look; in the same order.
    warnings: tuple[WorkbookError, ...] = ()


# --- the columns -------------------------------------------------------------------------


def _focus(name: str) -> Column:
    return Column(name, name, focus(GalleryItem, name))


def _faq_text(name: str) -> Column:
    max_length = model_field(FAQItem, name).max_length
    assert max_length is not None
    return Column(name, name, text_within(max_length), required=True)


_GALLERY = ItemSheet(
    "Gallery",
    None,
    GalleryItem,
    (
        KEY,
        Reference("service", ("GalleryItem.service",)),
        Reference("specialist", ("GalleryItem.specialist",), required=False),
        Column("photo", "photo", photo_name, required=True),
        _focus("photo_focus_x"),
        _focus("photo_focus_y"),
        Column("before_photo", "before_photo", photo_name),
        _focus("before_photo_focus_x"),
        _focus("before_photo_focus_y"),
        Column("show_on_home", "show_on_home", yes_or_no, allowed=tuple(YES_NO)),
    ),
)
# One language, English, whatever the salon's languages are.
_FAQ = ItemSheet("FAQ", None, FAQItem, (_faq_text("question"), _faq_text("answer")), ordered=True)
_STARTERS = "Starters"

# Sheet name -> its columns, both in the order of the template.
CONTENT_CODES: dict[str, tuple[TableCode, ...]] = {
    _GALLERY.name: codes_of(_GALLERY),
    _FAQ.name: codes_of(_FAQ),
    _STARTERS: tuple(
        TableCode(f"text_{language}", ("Salon.assistant_starters",), language, required=True)
        for language in SUPPORTED_LANGUAGES
    ),
}

CONTENT_SHEET_SPECS: tuple[SheetSpec, ...] = tuple(
    SheetSpec(sheet, tuple(code.code for code in codes)) for sheet, codes in CONTENT_CODES.items()
)

_MODELS = (GalleryItem, FAQItem)

# Fields of these models that no column fills: the code sets the first ones,
# the others keep their defaults or belong to the photo pipeline.
FIELDS_SET_BY_CODE: frozenset[str] = frozenset(
    {*(f"{model.__name__}.salon" for model in _MODELS), "FAQItem.ordering"}
)
FIELDS_NEVER_IMPORTED: frozenset[str] = frozenset(
    {
        *(
            f"{model.__name__}.{name}"
            for model in _MODELS
            for name in ("id", "created_at", "updated_at")
        ),
        "GalleryItem.photo_source_sha256",
        "GalleryItem.before_photo_source_sha256",
        # Every question of the file is active.
        "FAQItem.is_active",
    }
)


def _has_foreign_letters(text: str) -> bool:
    return any(
        character.isalpha() and unicodedata.name(character, "").startswith(("CYRILLIC", "GEORGIAN"))
        for character in text
    )


# --- the sheets --------------------------------------------------------------------------


def parse_content(
    contents: WorkbookContents, salon: SalonSheet, tables: SalonTables
) -> SalonContent:
    """Every problem of the sheets is an error in the result, never an exception."""
    return _ContentParser(contents, salon, CONTENT_CODES).parse(tables)


class _ContentParser(SheetsParser):
    def parse(self, tables: SalonTables) -> SalonContent:
        gallery = self._read_gallery(tables.service_items, tables.specialist_items)
        faq = self._read_faq()
        starters = self._read_starters()
        return SalonContent(
            gallery=gallery.results(),
            faq=faq.results(),
            starters=starters,
            errors=self._all_errors(),
            warnings=self._all_warnings(),
        )

    def _check_count(self, sheet: str, items: str, count: int, limit: int) -> None:
        if count > limit:
            message = f"At most {limit} {items} are allowed; this sheet has {count}."
            self._sheet_errors.append(WorkbookError("too_many_rows", message, sheet))

    # Gallery

    def _read_gallery(self, services: Items, specialists: Items) -> Items:
        gallery = self._read_items(_GALLERY)
        for work in gallery.rows:
            self._read_reference(work, "service", services, required=True)
            self._read_reference(work, "specialist", specialists, required=False)
            self._check_performed(work, services, specialists)
            self._check_focus(_GALLERY.name, work, "before_photo", 'a "before" photo')
            self._check_service_on_home(work, services)
        self._check_photos(gallery)
        self._check_home_limit(gallery)
        return gallery

    def _warn(self, work: Item, on: str, code: str, message: str) -> None:
        cell = cell_of(work.cells, on)
        self._warnings.append(self._readers[_GALLERY.name].problem(cell, code, message))

    def _read_reference(self, work: Item, code: str, items: Items, *, required: bool) -> None:
        reader = self._readers[_GALLERY.name]
        cell = cell_of(work.cells, code)
        key = reader.read(cell, text_of, required=required)
        if key is None or (isinstance(key, str) and self._find(reader, cell, key, items)):
            work.result.values[code] = key

    def _check_performed(self, work: Item, services: Items, specialists: Items) -> None:
        service, specialist = (work.result.values.get(code) for code in ("service", "specialist"))
        if not isinstance(service, str) or not isinstance(specialist, str):
            return
        if service in services.repeated or specialist in specialists.repeated:
            return
        # Empty only for an inactive service, which needs no specialists.
        performed = services.by_key[service].result.values.get("specialists")
        if isinstance(performed, tuple) and performed and specialist not in performed:
            self._warn(
                work,
                "specialist",
                "service_not_performed",
                f'The Services sheet does not list the specialist "{specialist}" '
                f'for the service "{service}".',
            )

    def _check_service_on_home(self, work: Item, services: Items) -> None:
        values = work.result.values
        service = values.get("service")
        if not values.get("show_on_home") or not isinstance(service, str):
            return
        if services.active(service) is False:
            self._warn(
                work,
                "show_on_home",
                "inactive_on_home",
                f'The service "{service}" is not active, '
                "so on the home page this work has no booking button.",
            )

    def _check_photos(self, gallery: Items) -> None:
        # File name -> the first row that uses it. Compared exactly, letter case
        # included.
        first: dict[str, int] = {}
        for work in gallery.rows:
            row, photos = work.result.row, work.result.photos
            before = photos.get("before_photo")
            if before and before == photos.get("photo"):
                del photos["before_photo"]
                self._readers[_GALLERY.name].add_error(
                    cell_of(work.cells, "before_photo"),
                    "same_photo",
                    'The main photo and the "before" photo of a work must be two different files.',
                )
            for code, name in photos.items():
                if name and first.setdefault(name, row) != row:
                    message = f"This photo is already used in row {first[name]}."
                    self._warn(work, code, "repeated_photo", message)

    def _check_home_limit(self, gallery: Items) -> None:
        rows = [work.result.row for work in gallery.rows if work.result.values.get("show_on_home")]
        if len(rows) > HOME_WORKS_LIMIT:
            message = (
                f"At most {HOME_WORKS_LIMIT} works can have yes in show_on_home. "
                f"These rows have it: {', '.join(map(str, rows))}."
            )
            self._sheet_errors.append(WorkbookError("too_many_on_home", message, _GALLERY.name))

    # FAQ

    def _read_faq(self) -> Items:
        faq = self._read_items(_FAQ)
        self._check_count(_FAQ.name, "questions", len(faq.rows), FAQ_ITEMS_MAX_ACTIVE)
        # Question -> the first row that has it.
        first: dict[str, int] = {}
        for item in faq.rows:
            self._check_english(item)
            question, row = item.result.values.get("question"), item.result.row
            if isinstance(question, str) and first.setdefault(question, row) != row:
                del item.result.values["question"]
                self._readers[_FAQ.name].add_error(
                    cell_of(item.cells, "question"),
                    "duplicate_question",
                    f"This question is already used in row {first[question]}.",
                )
        return faq

    def _check_english(self, item: Item) -> None:
        """One warning per row, on its first cell with Cyrillic or Georgian letters."""
        for code in ("question", "answer"):
            cell = cell_of(item.cells, code)
            if isinstance(cell.value, str) and _has_foreign_letters(cell.value):
                message = (
                    "This row has Cyrillic or Georgian letters. The assistant's FAQ is stored in "
                    "English, so translate the row before the import."
                )
                self._warnings.append(
                    self._readers[_FAQ.name].problem(cell, "not_in_english", message)
                )
                return

    # Starters

    def _read_starters(self) -> tuple[dict[str, str], ...]:
        rows, _ = self._rows(_STARTERS)
        self._check_count(_STARTERS, "starters", len(rows), ASSISTANT_STARTERS_MAX_ITEMS)
        starters: list[dict[str, str]] = []
        # The texts of a starter -> the first row that has them.
        first: dict[frozenset[tuple[str, str]], int] = {}
        for cells in rows:
            texts = self._readers[_STARTERS].read_texts(
                text_cells(cells, "text"),
                self._enabled,
                max_length=ASSISTANT_STARTER_MAX_LENGTH,
                required=True,
            )
            if texts is None:
                continue
            row = row_number(cells)
            first_row = first.setdefault(frozenset(texts.items()), row)
            if first_row == row:
                starters.append(texts)
            else:
                message = f"This starter is already used in row {first_row}."
                self._sheet_errors.append(
                    WorkbookError("duplicate_starter", message, _STARTERS, row)
                )
        return tuple(starters)
