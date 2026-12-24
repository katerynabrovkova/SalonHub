"""
The safe workbook reader of the salon import (docs/DECISIONS.md § Salon
onboarding, "Format", "Cell values", "Untrusted file").

It turns an untrusted .xlsx file into rows of cells with their positions and
a list of errors, each naming its sheet, row and column. It knows nothing
about salon fields or the database: the caller says which sheets and codes to
expect, and puts field rules on top of the result.

Order, and why:
1. Size: at most MAX_FILE_BYTES + 1 bytes are read into memory and the file is
   closed at once, so nothing later can leave it open.
2. The zip: the declared unpacked size, then every part is really unpacked
   once and its checksum compared. zipfile never returns more than a part
   declares, so a part that lies about its size fails here.
3. The kind of workbook, from the content types part.
4. The shared texts and the number formats are read here: openpyxl changes
   both while it reads them.
5. openpyxl opens the workbook in read-only mode, for the list of sheets. The
   cells are read here too: openpyxl's normal mode builds an object for every
   cell of a merge, and its read-only mode knows no merged or hidden cells and
   turns numbers into floats.

Every XML part goes through defusedxml, which refuses entities. openpyxl uses
it only when it is installed and not switched off, so the reader checks that
first and refuses to work without it.

Exceptions: only the calls into zipfile, openpyxl and the XML parser are
caught (_library_calls, _xml_elements). Whatever they raise means a damaged
file and is logged with its traceback. Our own code runs outside them, so a
bug in it surfaces as one.
"""

import io
import logging
import re
import unicodedata
import warnings
import zipfile
from collections import defaultdict
from collections.abc import Iterator, Sequence, Set
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Context, Decimal
from enum import Enum
from functools import lru_cache
from itertools import accumulate
from pathlib import Path
from typing import IO
from xml.etree.ElementTree import Element

import openpyxl
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring, iterparse
from openpyxl.packaging.relationship import get_dependents, get_rels_path
from openpyxl.styles.numbers import BUILTIN_FORMATS, BUILTIN_FORMATS_MAX_SIZE, is_date_format
from openpyxl.utils import column_index_from_string, get_column_letter

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 20 * 1024 * 1024
# By position: rows 3 to 2002 may hold data.
MAX_DATA_ROWS = 2000
MAX_COLUMNS = 100

_EXPLANATION_LINE = 2
FIRST_DATA_LINE = 3
LAST_ROW = FIRST_DATA_LINE + MAX_DATA_ROWS - 1

_EXCEL_MAX_ROW = 1_048_576
_EXCEL_MAX_COLUMN = 16_384
# The largest number a cell can hold is about 1E+308.
_EXCEL_MAX_EXPONENT = 308
_EXCEL_MAX_TEXT = 32_767
_EXCEL_MAX_FORMAT = 255

_CONTENT_TYPES_PART = "[Content_Types].xml"
_WORKBOOK_PART = "xl/workbook.xml"
_STYLES_PART = "xl/styles.xml"
_OFFICE_TYPES = "application/vnd.openxmlformats-officedocument.spreadsheetml"
_XLSX_CONTENT_TYPE = f"{_OFFICE_TYPES}.sheet.main+xml"
_TEMPLATE_CONTENT_TYPE = f"{_OFFICE_TYPES}.template.main+xml"
_TEXTS_CONTENT_TYPE = f"{_OFFICE_TYPES}.sharedStrings+xml"

# Built into East Asian and Thai Excel and unknown to openpyxl. Only what they
# are matters here: dates, and two percentages.
_MORE_BUILTIN_FORMATS = {
    **dict.fromkeys([*range(27, 37), *range(50, 59), *range(71, 82)], "yyyy"),
    **dict.fromkeys([67, 68], "0%"),
}

_NAMESPACE = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
# "Strict Open XML Spreadsheet", a separate choice in Excel's save dialog.
_STRICT_NAMESPACE = "http://purl.oclc.org/ooxml/spreadsheetml/main"
_SHARED_TEXT = f"{{{_NAMESPACE}}}si"
_CUSTOM_FORMATS = f"{{{_NAMESPACE}}}numFmts/{{{_NAMESPACE}}}numFmt"
_CELL_STYLES = f"{{{_NAMESPACE}}}cellXfs/{{{_NAMESPACE}}}xf"
_RELATION_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_WORKSHEET = f"{{{_NAMESPACE}}}worksheet"
_ROW = f"{{{_NAMESPACE}}}row"
_CELL = f"{{{_NAMESPACE}}}c"
_COLUMNS = f"{{{_NAMESPACE}}}col"
_MERGE = f"{{{_NAMESPACE}}}mergeCell"
_VALUE = f"{{{_NAMESPACE}}}v"
_FORMULA = f"{{{_NAMESPACE}}}f"
_INLINE_TEXT = f"{{{_NAMESPACE}}}is"
_TEXT = f"{{{_NAMESPACE}}}t"
_TEXT_RUN = f"{{{_NAMESPACE}}}r"
_EXTENSIONS = f"{{{_NAMESPACE}}}extLst"

_DIGITS = re.compile(r"[0-9]{1,9}")
_WHOLE_NUMBER = re.compile(r"[+-]?[0-9]+")
# No two neighbouring parts can match the same digits: a long malformed number
# would otherwise be tried at every split.
_NUMBER = re.compile(r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([Ee][+-]?[0-9]{1,4})?")
_CELL_REFERENCE = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})")
# How Excel stores a character XML cannot hold, such as a carriage return, and
# the underscore of text that only looks like such an escape.
_ESCAPE = re.compile(r"_x([0-9A-Fa-f]{4})_")
# Control characters except tab and line feed, halves of surrogate pairs and
# two code points that are no characters.
_UNUSABLE_CHARACTER = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff]")
# Invisible, though Unicode counts them as letters, marks or symbols: joiners
# and fillers of Korean and Khmer, the empty Braille cell, variation selectors
# (Mongolian, ordinary and supplementary ones).
# The other invisible ones (zero-width spaces, direction marks) are its
# category Cf.
_BLANK_CHARACTERS = frozenset(
    "\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0"
    + "".join(chr(code) for code in (*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)))
)
# Quoted text, and one character after \, _ (a space as wide) or * (a filler).
_FORMAT_LITERALS = re.compile(r'"[^"]*"|[\\_*].')

# Excel shows 15 significant digits and stores 17.
_SHOWN_DIGITS = Context(prec=15)
_ALL_DIGITS = Context(prec=_EXCEL_MAX_EXPONENT + 2)

_UNHIDE = "Unhide it, or delete it if it is not needed."

# Without it a deleted explanation row would silently hide the first data row.
EXPLANATION_MARKER = "#"

# The template's own page. Never opened, whatever it holds, and not required.
INSTRUCTIONS_SHEET = "Instructions"


class SheetLayout(Enum):
    # Row 1 holds the codes, row 2 an explanation with EXPLANATION_MARKER at the
    # start of A2, data starts in row 3.
    CODES_IN_ROW_1 = "codes_in_row_1"
    # One field per line: column A holds the codes, column B an explanation,
    # column C the values. No heading row.
    CODES_IN_COLUMN_A = "codes_in_column_a"


@dataclass(frozen=True)
class SheetSpec:
    """One expected sheet. Every code is required to be there, in any order."""

    name: str
    codes: tuple[str, ...]
    layout: SheetLayout = SheetLayout.CODES_IN_ROW_1


@dataclass(frozen=True)
class WorkbookCell:
    # Trimmed text, an exact number, or None for an empty or refused cell. A
    # text made only of invisible characters is empty; in any other they stay.
    value: str | Decimal | None
    # As Excel shows them: row 5, column "C".
    row: int
    column: str
    # The cell already has an error, so the caller must not report it as empty.
    refused: bool = False


@dataclass(frozen=True)
class WorkbookError:
    code: str
    message: str
    # None: the error is about the whole file, sheet, column or row.
    sheet: str | None = None
    row: int | None = None
    column: str | None = None


# One data row: a cell for every code found in the sheet, empty ones included.
type WorkbookRow = dict[str, WorkbookCell]


@dataclass(frozen=True)
class WorkbookContents:
    # Sheet name -> its rows. A CODES_IN_COLUMN_A sheet has exactly one row.
    # Empty when the file itself was refused.
    sheets: dict[str, tuple[WorkbookRow, ...]]
    errors: tuple[WorkbookError, ...]


def read_workbook(path: Path, specs: Sequence[SheetSpec]) -> WorkbookContents:
    """Read the workbook at ``path``; a bad file is an error in the result, never an exception."""
    if not openpyxl.DEFUSEDXML or openpyxl.LXML:
        raise RuntimeError(
            "openpyxl does not use defusedxml, so a workbook cannot be read safely. "
            "Check OPENPYXL_DEFUSEDXML, and OPENPYXL_LXML if lxml is installed."
        )
    try:
        data = _read_bytes(path)
        with _open_archive(data) as archive:
            texts = _shared_texts(archive, _check_kind(archive))
            # Before openpyxl, which is slow on a very long number format.
            number_formats = _number_formats(archive)
            book = _Book(_sheet_parts(data), texts, number_formats)
            return _read_sheets(archive, book, specs)
    except _FileRefusedError as refusal:
        return WorkbookContents({}, (WorkbookError(refusal.code, refusal.message),))


# --- refusing the whole file -------------------------------------------------------------


class _FileRefusedError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _not_xlsx() -> _FileRefusedError:
    return _FileRefusedError(
        "not_xlsx",
        "This is not an .xlsx workbook. In Excel, save it as "
        '"Excel Workbook (.xlsx)", without a password.',
    )


def _damaged(reason: str, cause: Exception | None = None) -> _FileRefusedError:
    """The reason goes to the log only; it never contains cell contents."""
    logger.warning("Salon import: damaged workbook: %s", reason, exc_info=cause)
    return _FileRefusedError(
        "file_damaged",
        "The file is damaged and cannot be read. Open it in Excel and save it again.",
    )


def _library_failure(cause: Exception) -> _FileRefusedError:
    # openpyxl turns any ValueError, which DefusedXmlException is, into its own.
    if isinstance(cause, DefusedXmlException) or isinstance(cause.__cause__, DefusedXmlException):
        return _FileRefusedError(
            "unsafe_xml", "The file contains XML entities, which are not accepted."
        )
    return _damaged("a library could not read it", cause)


@contextmanager
def _library_calls() -> Iterator[None]:
    """For calls into zipfile, openpyxl and the XML parser only, never for our own logic."""
    try:
        with warnings.catch_warnings():
            # openpyxl warns about parts it skips.
            warnings.simplefilter("ignore")
            yield
    except Exception as error:
        raise _library_failure(error) from error


def _xml_elements(source: IO[bytes]) -> Iterator[Element]:
    """Every element once it is complete. The caller's code runs outside the try."""
    elements = iterparse(source)
    while True:
        try:
            _, element = next(elements)
        except StopIteration:
            return
        except Exception as error:
            raise _library_failure(error) from error
        yield element


# --- opening the file --------------------------------------------------------------------


def _read_bytes(path: Path) -> bytes:
    try:
        # Only a regular file: opening a named pipe would wait forever.
        if not path.is_file():
            raise FileNotFoundError(path)
        with path.open("rb") as file:
            data = file.read(MAX_FILE_BYTES + 1)
    except OSError as error:
        raise _FileRefusedError(
            "file_not_found", "The file does not exist or cannot be opened."
        ) from error
    if len(data) > MAX_FILE_BYTES:
        raise _FileRefusedError("file_too_large", "The file is larger than 5 MB.")
    if not data.startswith(b"PK"):
        raise _not_xlsx()
    return data


def _open_archive(data: bytes) -> zipfile.ZipFile:
    with _library_calls():
        archive = zipfile.ZipFile(io.BytesIO(data))
    parts = archive.infolist()
    if sum(part.file_size for part in parts) > MAX_UNPACKED_BYTES:
        raise _FileRefusedError(
            "unpacked_too_large",
            "The file is larger than 20 MB when unpacked. "
            "Remove pictures and the formatting of unused rows.",
        )
    if len({part.filename for part in parts}) != len(parts):
        raise _damaged("two parts have the same name")
    with _library_calls():
        broken_part = archive.testzip()
    if broken_part is not None:
        raise _damaged("a part does not match its declared size or checksum")
    return archive


def _check_kind(archive: zipfile.ZipFile) -> str | None:
    """Refuses anything but one plain .xlsx workbook; returns its shared texts part, if any."""
    if _CONTENT_TYPES_PART not in archive.namelist():
        raise _not_xlsx()
    with _library_calls():
        types = fromstring(archive.read(_CONTENT_TYPES_PART))
    parts = {entry.get("ContentType", ""): entry.get("PartName") for entry in types}
    if any("macroenabled" in kind.lower() or "vbaproject" in kind.lower() for kind in parts):
        raise _FileRefusedError(
            "macros_not_accepted",
            "Workbooks with macros are not accepted. "
            'In Excel, save it as "Excel Workbook (.xlsx)".',
        )
    if _XLSX_CONTENT_TYPE not in parts:
        raise _not_xlsx()
    # openpyxl would pick one of several, not always the one checked here.
    kinds = [entry.get("ContentType") for entry in types]
    if sum(kinds.count(kind) for kind in (_XLSX_CONTENT_TYPE, _TEMPLATE_CONTENT_TYPE)) > 1:
        raise _damaged("there are two workbook parts")
    if kinds.count(_TEXTS_CONTENT_TYPE) > 1:
        raise _damaged("there are two shared texts parts")
    name = (parts[_XLSX_CONTENT_TYPE] or _WORKBOOK_PART).removeprefix("/")
    with _library_calls():
        workbook = fromstring(archive.read(name))
    if workbook.tag.startswith(f"{{{_STRICT_NAMESPACE}}}"):
        raise _not_xlsx()
    # openpyxl parses the part of every listed sheet while it opens the
    # workbook: thousands of sheets sharing one big part would take hours.
    with _library_calls():
        relations = get_dependents(archive, get_rels_path(name))
    targets = {relation.Id: relation.target for relation in relations}
    # openpyxl takes everything in the list for a sheet, whatever its name, and
    # ignores namespaces.
    sheets = [sheet for part in workbook if _local_name(part) == "sheets" for sheet in part]
    sheet_parts = [targets.get(sheet.get(_RELATION_ID)) for sheet in sheets]
    if len(set(sheet_parts)) != len(sheet_parts):
        raise _damaged("two sheets share one part")
    # openpyxl leaves such a sheet out without a word.
    if not set(sheet_parts) <= set(archive.namelist()):
        raise _damaged("the part of a sheet is missing")
    texts_part = parts.get(_TEXTS_CONTENT_TYPE)
    return texts_part and texts_part.removeprefix("/")


def _local_name(element: Element) -> str:
    return element.tag.rpartition("}")[2]


def _shared_texts(archive: zipfile.ZipFile, part: str | None) -> list["str | _Refusal | None"]:
    """
    Read here and not by openpyxl, which drops the escape before an underscore.
    Cleaned once, so that all the cells with one text share it.
    """
    if part is None:
        return []
    texts = []
    with _library_calls():
        source = archive.open(part)
    with source:
        for element in _xml_elements(source):
            if element.tag == _SHARED_TEXT:
                texts.append(_clean(_inline_text(element)))
                element.clear()
    return texts


def _number_formats(archive: zipfile.ZipFile) -> list[str]:
    """The format of every cell style, by style number."""
    if _STYLES_PART not in archive.namelist():
        return ["General"]
    with _library_calls():
        styles = fromstring(archive.read(_STYLES_PART))
    codes = BUILTIN_FORMATS | _MORE_BUILTIN_FORMATS
    for custom in styles.iterfind(_CUSTOM_FORMATS):
        code = custom.get("formatCode", "")
        if len(code) > _EXCEL_MAX_FORMAT:
            raise _damaged("a number format is too long")
        codes[_whole(custom.get("numFmtId"))] = code
    formats = []
    for style in styles.iterfind(_CELL_STYLES):
        number = _whole(style.get("numFmtId", "0"))
        # Excel shows an unknown built-in format as General.
        if number not in codes and number >= BUILTIN_FORMATS_MAX_SIZE:
            raise _damaged("a style refers to a number format that does not exist")
        formats.append(codes.get(number, "General"))
    return formats or ["General"]


@dataclass(frozen=True)
class _SheetPart:
    name: str
    part: str
    hidden: bool


@dataclass(frozen=True)
class _Book:
    sheets: list[_SheetPart]
    texts: list["str | _Refusal | None"]
    # By style number.
    number_formats: list[str]


def _sheet_parts(data: bytes) -> list[_SheetPart]:
    with _library_calls():
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, keep_links=False)
    book.close()
    # A private name of openpyxl, whose version is pinned exactly.
    sheets = [
        _SheetPart(sheet.title, sheet._worksheet_path, sheet.sheet_state != "visible")  # type: ignore[attr-defined]
        for sheet in book.worksheets
    ]
    if len({sheet.name for sheet in sheets}) != len(sheets):
        raise _damaged("two sheets have the same name")
    return sheets


# --- reading the cells of one sheet ------------------------------------------------------


@dataclass(frozen=True)
class _Refusal:
    code: str
    message: str


_FORMULA_REFUSED = _Refusal("formula", "The cell holds a formula. Replace it with its value.")
_BOOLEAN_REFUSED = _Refusal(
    "boolean",
    "The cell holds TRUE or FALSE. Format the cell as text and type the value again.",
)
_DATE_REFUSED = _Refusal(
    "date_or_time",
    "The cell holds a date or time. Format the cell as text and type the value again.",
)
_PERCENT_REFUSED = _Refusal(
    "percent",
    "The cell holds a percentage. Format the cell as text and type the number without %.",
)
_TOO_LONG_REFUSED = _Refusal(
    "text_too_long",
    f"The cell holds more than {_EXCEL_MAX_TEXT:,} characters. Shorten the text.",
)
_CHARACTER_REFUSED = _Refusal(
    "unusable_character",
    "The cell holds a character that cannot be shown. Type the text again.",
)


@dataclass(frozen=True)
class _FilledCell:
    row: int
    column: int
    content: str | Decimal | _Refusal


@dataclass(frozen=True)
class _Merge:
    reference: str
    top: int
    left: int
    bottom: int
    right: int


class _SheetReader:
    """The filled cells of one sheet; the rest is complete once cells() is exhausted."""

    def __init__(self, source: IO[bytes], book: _Book) -> None:
        self._source = source
        self._book = book
        self.hidden_rows: set[int] = set()
        self.hidden_columns: list[tuple[int, int]] = []
        self.merges: list[_Merge] = []

    def cells(self) -> Iterator[_FilledCell]:
        row = 0
        tag = ""
        cells_outside_rows = 0
        for element in _xml_elements(self._source):
            tag = element.tag
            if tag == _CELL:
                cells_outside_rows += 1
            elif tag == _ROW:
                # A row is complete after its cells, so they are all counted.
                cells_outside_rows -= len(element.findall(_CELL))
                row = _next_position(element.get("r"), row, _EXCEL_MAX_ROW)
                if _is_on(element.get("hidden")):
                    self.hidden_rows.add(row)
                yield from self._row_cells(element, row)
                element.clear()
            elif tag == _COLUMNS:
                if _is_on(element.get("hidden")):
                    self.hidden_columns.append(
                        (_whole(element.get("min")), _whole(element.get("max")))
                    )
            elif tag == _MERGE:
                self.merges.append(_merge(element.get("ref", "")))
        # The last complete element is the root. A sheet in another namespace
        # would otherwise look empty.
        if tag != _WORKSHEET:
            raise _damaged("a sheet part is not a worksheet")
        if cells_outside_rows:
            raise _damaged("a cell is not in a row")

    def _row_cells(self, element: Element, row: int) -> Iterator[_FilledCell]:
        column = 0
        for cell in element:
            if cell.tag == _EXTENSIONS:
                continue
            if cell.tag != _CELL:
                raise _damaged("a row holds something that is not a cell")
            reference = cell.get("r")
            if reference is None:
                column = _next_position(None, column, _EXCEL_MAX_COLUMN)
            else:
                cell_row, cell_column = _position(reference)
                if cell_row != row or cell_column <= column:
                    raise _damaged("a cell is out of its place")
                column = cell_column
            content = self._content(cell)
            if content is not None:
                yield _FilledCell(row, column, content)

    def _content(self, cell: Element) -> str | Decimal | _Refusal | None:
        tags = {child.tag for child in cell}
        if not tags <= {_VALUE, _FORMULA, _INLINE_TEXT, _EXTENSIONS}:
            raise _damaged("a cell holds something unknown")
        if _FORMULA in tags:
            return _FORMULA_REFUSED
        kind = cell.get("t", "n")
        if (_VALUE if kind == "inlineStr" else _INLINE_TEXT) in tags:
            raise _damaged("a cell holds a value that does not fit its type")
        if kind == "inlineStr":
            return _clean(_inline_text(cell.find(_INLINE_TEXT)))
        value = cell.findtext(_VALUE, "")
        if not value.strip():
            return None
        if kind == "str":
            return _clean(value)
        if kind == "s":
            index = _whole(value.strip())
            if index >= len(self._book.texts):
                raise _damaged("a cell refers to a text that does not exist")
            return self._book.texts[index]
        if kind == "b":
            return _BOOLEAN_REFUSED
        if kind == "e":
            return _Refusal("error_value", f"The cell holds the error {value.strip()}.")
        if kind == "d":
            return _DATE_REFUSED
        if kind != "n":
            raise _damaged("a cell has an unknown type")
        style = _whole(cell.get("s", "0"))
        if style >= len(self._book.number_formats):
            raise _damaged("a cell refers to a style that does not exist")
        number_format = self._book.number_formats[style]
        if _is_date(number_format):
            return _DATE_REFUSED
        if "%" in number_format:
            return _PERCENT_REFUSED
        return _number(value.strip())


def _is_on(flag: str | None) -> bool:
    return flag not in (None, "0", "false")


def _whole(text: str | None) -> int:
    if text is None or not _DIGITS.fullmatch(text):
        raise _damaged("a whole number is expected")
    return int(text)


def _next_position(stored: str | None, previous: int, limit: int) -> int:
    """The number a row (or a cell without a reference) has; positions only grow."""
    position = previous + 1 if stored is None else _whole(stored)
    if not previous < position <= limit:
        raise _damaged("a row or a cell is out of its place")
    return position


def _position(reference: str) -> tuple[int, int]:
    match = _CELL_REFERENCE.fullmatch(reference)
    if match is None:
        raise _damaged("a cell reference is malformed")
    row, column = int(match[2]), column_index_from_string(match[1])
    if row > _EXCEL_MAX_ROW or column > _EXCEL_MAX_COLUMN:
        raise _damaged("a cell reference is outside the sheet")
    return row, column


def _merge(reference: str) -> _Merge:
    first, _, last = reference.partition(":")
    top, left = _position(first)
    bottom, right = _position(last or first)
    if bottom < top or right < left:
        raise _damaged("a merge ends before it starts")
    return _Merge(reference, top, left, bottom, right)


def _inline_text(element: Element | None) -> str:
    """Plain text, or the runs of partly formatted text; phonetic hints are left out."""
    if element is None:
        return ""
    texts = []
    for child in element:
        if child.tag == _TEXT:
            texts.append(child.text or "")
        elif child.tag == _TEXT_RUN:
            texts.append(child.findtext(_TEXT, ""))
    return "".join(texts)


def _clean(text: str) -> str | _Refusal | None:
    text = _ESCAPE.sub(lambda match: chr(int(match[1], 16)), text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) > _EXCEL_MAX_TEXT:
        return _TOO_LONG_REFUSED
    if _UNUSABLE_CHARACTER.search(text):
        return _CHARACTER_REFUSED
    # With nothing to see in it, its author takes the cell for empty.
    return text if without_invisible(text) else None


def without_invisible(text: str) -> str:
    """What its author sees: no invisible characters, and no spaces around the rest."""
    return "".join(
        character
        for character in text
        if character not in _BLANK_CHARACTERS and unicodedata.category(character) != "Cf"
    ).strip()


@lru_cache
def _is_date(number_format: str) -> bool:
    """In any section: openpyxl's own check looks only at the first one."""
    sections = _FORMAT_LITERALS.sub("", number_format).split(";")
    return any(is_date_format(section) for section in sections)


def _number(text: str) -> Decimal:
    """The number Excel shows, never through a float: 19.989999999999998 is 19.99."""
    if not _NUMBER.fullmatch(text):
        raise _damaged("a number is malformed")
    if _WHOLE_NUMBER.fullmatch(text):
        number = Decimal(text)
    else:
        number = _SHOWN_DIGITS.create_decimal(text).normalize(_SHOWN_DIGITS)
    if number.adjusted() > _EXCEL_MAX_EXPONENT:
        raise _damaged("a number is too large")
    if number == 0:
        return Decimal(0)
    # 1.5E+3 -> 1500, so that the number also prints the way it is meant.
    return number.quantize(Decimal(1), context=_ALL_DIGITS) if number == int(number) else number


# --- layout and errors -------------------------------------------------------------------


@dataclass
class _SheetErrors:
    sheet: str
    _found: list[tuple[int, int, WorkbookError]] = field(default_factory=list)

    def add(
        self, code: str, message: str, row: int | None = None, column: int | None = None
    ) -> None:
        letter = None if column is None else get_column_letter(column)
        error = WorkbookError(code, message, self.sheet, row, letter)
        self._found.append((row or 0, column or 0, error))

    def in_reading_order(self) -> list[WorkbookError]:
        return [error for _, _, error in sorted(self._found, key=lambda found: found[:2])]


def _read_sheets(
    archive: zipfile.ZipFile, book: _Book, specs: Sequence[SheetSpec]
) -> WorkbookContents:
    specs_by_name = {spec.name: spec for spec in specs}
    sheets: dict[str, tuple[WorkbookRow, ...]] = {}
    errors: list[WorkbookError] = []
    for sheet in book.sheets:
        if sheet.name == INSTRUCTIONS_SHEET:
            continue
        sheet_errors = _SheetErrors(sheet.name)
        with _library_calls():
            source = archive.open(sheet.part)
        with source:
            reader = _SheetReader(source, book)
            spec = specs_by_name.get(sheet.name)
            if spec is None:
                _check_unknown_sheet(reader, sheet, sheet_errors)
            else:
                rows = _read_expected_sheet(reader, sheet, spec, sheet_errors)
                if rows is not None:
                    sheets[sheet.name] = rows
        errors += sheet_errors.in_reading_order()
    found = {sheet.name for sheet in book.sheets}
    errors += [
        WorkbookError("missing_sheet", "This sheet is missing.", spec.name)
        for spec in specs
        if spec.name not in found
    ]
    return WorkbookContents(sheets, tuple(errors))


def _check_unknown_sheet(reader: _SheetReader, sheet: _SheetPart, errors: _SheetErrors) -> None:
    """An empty extra sheet is harmless; the first filled cell settles it."""
    if next(reader.cells(), None) is None:
        return
    if sheet.hidden:
        errors.add("hidden_sheet", f"This sheet is hidden but holds data. {_UNHIDE}")
    else:
        errors.add("unknown_sheet", "This sheet is not part of the template.")


def _read_expected_sheet(
    reader: _SheetReader, sheet: _SheetPart, spec: SheetSpec, errors: _SheetErrors
) -> tuple[WorkbookRow, ...] | None:
    """
    The rows of the sheet, or None when it is over a limit or has no marker.

    A CODES_IN_COLUMN_A sheet is the same table turned on its side, so both
    layouts are read as lines: line 1 holds the codes, line 2 the explanation,
    data starts in line 3. A line is a row, or there a column.
    """
    sideways = spec.layout is SheetLayout.CODES_IN_COLUMN_A
    # Line -> place in the line -> the cell.
    lines: dict[int, dict[int, _FilledCell]] = {}
    explanation: list[_FilledCell] = []
    marked = sideways
    for cell in reader.cells():
        line, place = (cell.column, cell.row) if sideways else (cell.row, cell.column)
        if line == _EXPLANATION_LINE:
            if place == 1 and isinstance(cell.content, str):
                marked = marked or without_invisible(cell.content).startswith(EXPLANATION_MARKER)
            if cell.row <= LAST_ROW and cell.column <= MAX_COLUMNS:
                explanation.append(cell)
            continue
        if line > _EXPLANATION_LINE and not marked:
            break
        if cell.row > LAST_ROW:
            errors.add(
                "too_many_rows",
                f"There is data below row {LAST_ROW}. "
                f"A sheet can have at most {MAX_DATA_ROWS:,} data rows.",
                cell.row,
            )
            return None
        if cell.column > MAX_COLUMNS:
            errors.add(
                "too_many_columns",
                f"There is data to the right of column {get_column_letter(MAX_COLUMNS)}. "
                f"A sheet can have at most {MAX_COLUMNS} columns.",
                cell.row,
                cell.column,
            )
            return None
        lines.setdefault(line, {})[place] = cell
    if not marked:
        errors.add(
            "missing_marker",
            f"Cell A2 must start with {EXPLANATION_MARKER}, which marks the explanation row. "
            "That row was probably deleted or overwritten. "
            "Put rows 1 and 2 of the template back above the first data row.",
            _EXPLANATION_LINE,
            1,
        )
        return None

    header = lines.pop(1, {})
    data_lines = sorted(lines)
    data_cells = [lines[line][place] for line in data_lines for place in sorted(lines[line])]
    covered = _check_merges(
        reader.merges, sideways, [*header.values(), *explanation, *data_cells], errors
    )
    for cell in (*header.values(), *data_cells):
        if isinstance(cell.content, _Refusal) and (cell.row, cell.column) not in covered:
            errors.add(cell.content.code, cell.content.message, cell.row, cell.column)
    places = _check_codes(header, spec, sideways, covered, errors)
    _check_places(data_cells, header, sideways, covered, errors)
    _check_hidden(reader, sheet, data_cells, errors)

    if sideways:
        data_lines = [FIRST_DATA_LINE]
    return tuple(
        {
            code: _cell(lines.get(line, {}).get(place), line, place, sideways, covered)
            for code, place in places.items()
        }
        for line in data_lines
    )


def _cell(
    found: _FilledCell | None,
    line: int,
    place: int,
    sideways: bool,
    covered: Set[tuple[int, int]],
) -> WorkbookCell:
    row, column = (place, line) if sideways else (line, place)
    content = None if found is None else found.content
    if isinstance(content, _Refusal) or (row, column) in covered:
        return WorkbookCell(None, row, get_column_letter(column), refused=True)
    return WorkbookCell(content, row, get_column_letter(column))


def _check_codes(
    header: dict[int, _FilledCell],
    spec: SheetSpec,
    sideways: bool,
    covered: Set[tuple[int, int]],
    errors: _SheetErrors,
) -> dict[str, int]:
    """The place of every known code; the first one counts when a code is repeated."""
    kind = "field" if sideways else "column"
    found: dict[str, _FilledCell] = {}
    places: dict[str, int] = {}
    for place, cell in sorted(header.items()):
        if isinstance(cell.content, _Refusal) or (cell.row, cell.column) in covered:
            continue
        code = str(cell.content)
        if code not in spec.codes:
            errors.add(
                "unknown_code", f'The {kind} code "{code}" is not known.', cell.row, cell.column
            )
        elif code in found:
            first = f"{get_column_letter(found[code].column)}{found[code].row}"
            errors.add(
                "duplicate_code",
                f'The code "{code}" is already used in cell {first}.',
                cell.row,
                cell.column,
            )
        else:
            found[code] = cell
            places[code] = place
    if any((column if sideways else row) == 1 for row, column in covered):
        # A code that seems to be missing may have been where the merge is now.
        return places
    for code in spec.codes:
        if code not in places:
            row, column = (None, 1) if sideways else (1, None)
            errors.add("missing_code", f'The {kind} "{code}" is missing.', row, column)
    return places


def _check_places(
    data_cells: list[_FilledCell],
    header: dict[int, _FilledCell],
    sideways: bool,
    covered: Set[tuple[int, int]],
    errors: _SheetErrors,
) -> None:
    """Data that no code names would be lost silently; one error per column or line."""
    reported: set[int] = set()
    for cell in data_cells:
        code_cell = (cell.row, 1) if sideways else (1, cell.column)
        if (cell.row, cell.column) in covered or code_cell in covered:
            continue
        if sideways and cell.column > FIRST_DATA_LINE:
            errors.add(
                "value_outside_column_c", "Only column C may hold values.", cell.row, cell.column
            )
            continue
        place = cell.row if sideways else cell.column
        if place in header or place in reported:
            continue
        reported.add(place)
        message = (
            "This row has data but no code in column A."
            if sideways
            else "This column has data but no code in row 1."
        )
        errors.add("data_without_code", message, cell.row, cell.column)


def _check_hidden(
    reader: _SheetReader, sheet: _SheetPart, data_cells: list[_FilledCell], errors: _SheetErrors
) -> None:
    if sheet.hidden and data_cells:
        errors.add("hidden_sheet", f"This sheet is hidden but holds data. {_UNHIDE}")
    for row in {cell.row for cell in data_cells} & reader.hidden_rows:
        errors.add("hidden_row", f"This row is hidden but holds data. {_UNHIDE}", row)
    for column in {cell.column for cell in data_cells}:
        if any(first <= column <= last for first, last in reader.hidden_columns):
            errors.add(
                "hidden_column", f"This column is hidden but holds data. {_UNHIDE}", None, column
            )


def _check_merges(
    merges: list[_Merge], sideways: bool, filled_cells: list[_FilledCell], errors: _SheetErrors
) -> Set[tuple[int, int]]:
    """
    Reports every merge that holds something, and returns the cells (row,
    column) it covers: all but its first one, which shows the value. When the
    first one is empty, that one too. A merge of explanations only is harmless.

    A file can hold hundreds of thousands of merges, so each is answered from
    a table of running totals (filled cells above and to the left of a point)
    and not by going through the cells. The covered cells are found the same
    way: a merge only marks its corners, and the totals of the marks say how
    many merges a cell is in.
    """
    if not merges:
        return frozenset()
    filled = {(cell.row, cell.column) for cell in filled_cells}
    first_cells: set[tuple[int, int]] = set()
    marks: defaultdict[tuple[int, int], int] = defaultdict(int)
    totals = [[0] * (MAX_COLUMNS + 1)]
    for row in range(1, LAST_ROW + 1):
        in_row = accumulate((row, column) in filled for column in range(MAX_COLUMNS + 1))
        totals.append([above + here for above, here in zip(totals[-1], in_row, strict=True)])
    for merge in merges:
        lines = (merge.left, merge.right) if sideways else (merge.top, merge.bottom)
        if lines == (_EXPLANATION_LINE, _EXPLANATION_LINE):
            continue
        top, left = min(merge.top - 1, LAST_ROW), min(merge.left - 1, MAX_COLUMNS)
        bottom, right = min(merge.bottom, LAST_ROW), min(merge.right, MAX_COLUMNS)
        count = (
            totals[bottom][right] - totals[top][right] - totals[bottom][left] + totals[top][left]
        )
        if count:
            errors.add(
                "merged_cells",
                f"The cells {merge.reference} are merged. Unmerge them.",
                merge.top,
                merge.left,
            )
            first_cells.add((merge.top, merge.left))
            marks[top + 1, left + 1] += 1
            marks[top + 1, right + 1] -= 1
            marks[bottom + 1, left + 1] -= 1
            marks[bottom + 1, right + 1] += 1
    if not marks:
        return frozenset()
    covered: set[tuple[int, int]] = set()
    depths = [0] * (MAX_COLUMNS + 1)
    for row in range(1, LAST_ROW + 1):
        steps = accumulate(marks.get((row, column), 0) for column in range(MAX_COLUMNS + 1))
        depths = [above + here for above, here in zip(depths, steps, strict=True)]
        covered.update((row, column) for column, depth in enumerate(depths) if depth)
    return covered - (first_cells & filled)
