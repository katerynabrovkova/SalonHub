"""
Stage 19, block F, sub-step F5: the safe workbook reader (docs/DECISIONS.md
§ Salon onboarding, "Format", "Cell values", "Untrusted file"). No database.

Every workbook is generated here with openpyxl; no stored fixture files. What
openpyxl cannot write (an entity bomb, a broken part, a number the way Excel
stores it) is patched into the finished file.

The limits and the error texts are written out here, not read from the
reader, so a changed constant or text fails a test. Errors are compared as
whole lists, so an extra error fails a test too.
"""

import builtins
import datetime as dt
import importlib
import io
import logging
import random
import re
import signal
import struct
import sys
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import IO, Any

import openpyxl
import pytest
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

from tenants.salon_import.workbook import (
    SheetLayout,
    SheetSpec,
    WorkbookContents,
    WorkbookError,
    read_workbook,
)

MIB = 1024 * 1024
SHEET_XML = "xl/worksheets/sheet1.xml"
STRINGS_XML = "xl/sharedStrings.xml"
WORKBOOK_XML = "xl/workbook.xml"
RELATIONS_XML = "xl/_rels/workbook.xml.rels"
STYLES_XML = "xl/styles.xml"
TYPES_XML = "[Content_Types].xml"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"

THINGS = SheetSpec("Things", ("key", "name", "price"))
OTHER = SheetSpec("Other", ("key", "note"))
CARD = SheetSpec("Card", ("title", "phone", "city"), SheetLayout.CODES_IN_COLUMN_A)

DAMAGED = "The file is damaged and cannot be read. Open it in Excel and save it again."
NOT_XLSX = (
    "This is not an .xlsx workbook. In Excel, save it as "
    '"Excel Workbook (.xlsx)", without a password.'
)
MACROS = 'Workbooks with macros are not accepted. In Excel, save it as "Excel Workbook (.xlsx)".'
UNSAFE_XML = "The file contains XML entities, which are not accepted."
FORMULA = "The cell holds a formula. Replace it with its value."
BOOLEAN = "The cell holds TRUE or FALSE. Format the cell as text and type the value again."
DATE_OR_TIME = "The cell holds a date or time. Format the cell as text and type the value again."
PERCENT = "The cell holds a percentage. Format the cell as text and type the number without %."
NO_MARKER = (
    "Cell A2 must start with #, which marks the explanation row. That row was probably deleted or "
    "overwritten. Put rows 1 and 2 of the template back above the first data row."
)


# --- helpers ---------------------------------------------------------------------------


def _things(*rows: tuple[object, ...]) -> Workbook:
    """A workbook with the Things sheet: codes, an explanation row, then ``rows`` from row 3."""
    book = Workbook()
    sheet = book.active
    assert isinstance(sheet, Worksheet)
    sheet.title = "Things"
    sheet.append(("key", "name", "price"))
    sheet.append(("# What it is called inside", "Shown to clients", "In lari"))
    for row in rows:
        sheet.append(row)
    return book


def _card(*lines: tuple[object, ...]) -> Workbook:
    book = Workbook()
    sheet = book.active
    assert isinstance(sheet, Worksheet)
    sheet.title = "Card"
    for line in lines:
        sheet.append(line)
    return book


def _save(book: Workbook, tmp_path: Path) -> Path:
    path = tmp_path / "salon.xlsx"
    book.save(path)
    return path


def _patch(path: Path, member: str, change: Callable[[bytes], bytes]) -> None:
    """Rewrite one part of the finished file; fails if ``change`` changed nothing."""
    with zipfile.ZipFile(path) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    changed = change(parts[member])
    assert changed != parts[member]
    parts[member] = changed
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)


def _add_part(path: Path, size: int, compression: int) -> None:
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("xl/media/padding.bin", bytes(size), compression)


def _unpacked_size(path: Path) -> int:
    with zipfile.ZipFile(path) as archive:
        return sum(info.file_size for info in archive.infolist())


def _error(
    code: str,
    message: str,
    sheet: str | None = None,
    row: int | None = None,
    column: str | None = None,
) -> WorkbookError:
    return WorkbookError(code=code, message=message, sheet=sheet, row=row, column=column)


def _values(contents: WorkbookContents, sheet: str = "Things") -> list[dict[str, object]]:
    """The values by code, row by row; [] when the sheet was not read."""
    return [
        {code: cell.value for code, cell in row.items()} for row in contents.sheets.get(sheet, ())
    ]


def _assert_file_refused(contents: WorkbookContents, code: str, message: str) -> None:
    assert contents.errors == (_error(code, message),)
    assert contents.sheets == {}


@contextmanager
def _time_limit(seconds: int) -> Iterator[None]:
    """Fails instead of hanging. Generous: a cell-by-cell walk would take hours."""

    def _stop(*args: object) -> None:
        pytest.fail(f"reading took more than {seconds} s")

    previous = signal.signal(signal.SIGALRM, _stop)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


# --- file safety -----------------------------------------------------------------------


def test_missing_file(tmp_path: Path) -> None:
    contents = read_workbook(tmp_path / "salon.xlsx", [THINGS])

    _assert_file_refused(contents, "file_not_found", "The file does not exist or cannot be opened.")


def test_file_that_is_not_a_zip(tmp_path: Path) -> None:
    path = tmp_path / "salon.xlsx"
    path.write_text("key;name;price\nmanicure;Manicure;50\n")

    _assert_file_refused(read_workbook(path, [THINGS]), "not_xlsx", NOT_XLSX)


@pytest.mark.parametrize(
    "content_type",
    [
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.template.main+xml",
    ],
    ids=["word_document", "excel_template"],
)
def test_other_office_format_named_xlsx(tmp_path: Path, content_type: str) -> None:
    path = _save(_things(("a", "A", 1)), tmp_path)
    _patch(path, TYPES_XML, lambda xml: xml.replace(XLSX_TYPE.encode(), content_type.encode()))

    _assert_file_refused(read_workbook(path, [THINGS]), "not_xlsx", NOT_XLSX)


def test_macro_enabled_workbook_named_xlsx(tmp_path: Path) -> None:
    path = _save(_things(("a", "A", 1)), tmp_path)
    macro_type = b"application/vnd.ms-excel.sheet.macroEnabled.main+xml"
    _patch(path, TYPES_XML, lambda xml: xml.replace(XLSX_TYPE.encode(), macro_type))

    _assert_file_refused(read_workbook(path, [THINGS]), "macros_not_accepted", MACROS)


def test_file_size_limit_is_checked_before_the_file_is_opened_as_a_zip(tmp_path: Path) -> None:
    path = tmp_path / "salon.xlsx"
    path.write_bytes(bytes(5 * MIB + 1))

    _assert_file_refused(
        read_workbook(path, [THINGS]), "file_too_large", "The file is larger than 5 MB."
    )


def test_file_of_exactly_5_mb_is_read(tmp_path: Path) -> None:
    path = _save(_things(("a", "A", 1)), tmp_path)
    before = path.stat().st_size
    _add_part(path, 0, zipfile.ZIP_STORED)
    overhead = path.stat().st_size - before
    path = _save(_things(("a", "A", 1)), tmp_path)
    _add_part(path, 5 * MIB - before - overhead, zipfile.ZIP_STORED)
    assert path.stat().st_size == 5 * MIB

    contents = read_workbook(path, [THINGS])

    assert contents.errors == ()
    assert _values(contents) == [{"key": "a", "name": "A", "price": Decimal(1)}]


def test_unpacked_size_limit_is_checked_before_any_part_is_parsed(tmp_path: Path) -> None:
    """The content types part is broken too: parsing it first would say "damaged"."""
    path = _save(_things(("a", "A", 1)), tmp_path)
    _patch(path, TYPES_XML, lambda xml: xml[:-20])
    _add_part(path, 20 * MIB + 1 - _unpacked_size(path), zipfile.ZIP_DEFLATED)
    assert _unpacked_size(path) == 20 * MIB + 1
    assert path.stat().st_size < MIB

    _assert_file_refused(
        read_workbook(path, [THINGS]),
        "unpacked_too_large",
        "The file is larger than 20 MB when unpacked. "
        "Remove pictures and the formatting of unused rows.",
    )


def test_part_that_unpacks_to_more_than_it_declares(tmp_path: Path) -> None:
    """The size check trusts the zip directory, so a part that lies there must not be read."""
    path = _save(_things(("a", "A", 1)), tmp_path)
    _patch(path, SHEET_XML, lambda xml: xml + b" " * (30 * MIB))
    data = bytearray(path.read_bytes())
    # The last mention of the name is its entry in the central directory; the
    # unpacked size is 22 bytes before the name.
    size_at = data.rindex(SHEET_XML.encode()) - 22
    assert struct.unpack_from("<I", data, size_at)[0] > 30 * MIB
    struct.pack_into("<I", data, size_at, 1000)
    path.write_bytes(data)

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


@pytest.mark.parametrize("member", [SHEET_XML, WORKBOOK_XML], ids=["streamed", "whole"])
def test_xml_entity_bomb(tmp_path: Path, member: str) -> None:
    """
    300 KB of text out of a few hundred bytes. Small on purpose: Python's own
    XML parser stops only far bigger bombs, so without defusedxml this one is
    expanded and read. openpyxl parses streamed parts (sheets) and whole parts
    with two different functions, hence two cases.
    """
    path = _save(_things(("a", "BOMB", 1)), tmp_path)
    levels = "".join(
        f'<!ENTITY e{level} "{f"&e{level - 1};" * 10}">' for level in range(1, 6)
    ).encode()
    doctype = b'<!DOCTYPE x [<!ENTITY e0 "lol">' + levels + b"]>"
    target = b"BOMB" if member == SHEET_XML else b"</workbook>"
    expanded = b"&e5;" if member == SHEET_XML else b"&e5;</workbook>"

    def _plant(xml: bytes) -> bytes:
        start = xml.index(b"?>") + 2 if xml.startswith(b"<?xml") else 0
        return xml[:start] + doctype + xml[start:].replace(target, expanded)

    _patch(path, member, _plant)

    _assert_file_refused(read_workbook(path, [THINGS]), "unsafe_xml", UNSAFE_XML)


def test_file_cut_short(tmp_path: Path) -> None:
    path = _save(_things(("a", "A", 1)), tmp_path)
    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


def test_broken_part_inside_a_good_zip(tmp_path: Path) -> None:
    """The first sheet is fine: a file that breaks half-way returns no sheets at all."""
    book = _things(("a", "A", 1))
    other = book.create_sheet("Other")
    for row in (("key", "note"), ("#",)):
        other.append(row)
    path = _save(book, tmp_path)
    _patch(path, "xl/worksheets/sheet2.xml", lambda xml: xml[:-20])

    _assert_file_refused(read_workbook(path, [THINGS, OTHER]), "file_damaged", DAMAGED)


def test_part_the_reader_does_not_need_is_checked_too(tmp_path: Path) -> None:
    """A picture that unpacks to 30 MB but declares 1,000 bytes: the total cannot be trusted."""
    path = _save(_things(("a", "A", 1)), tmp_path)
    _add_part(path, 30 * MIB, zipfile.ZIP_DEFLATED)
    data = bytearray(path.read_bytes())
    size_at = data.rindex(b"xl/media/padding.bin") - 22
    assert struct.unpack_from("<I", data, size_at)[0] == 30 * MIB
    struct.pack_into("<I", data, size_at, 1000)
    path.write_bytes(data)

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


# --- unexpected failures -----------------------------------------------------------------


@pytest.mark.parametrize("library", ["zipfile", "openpyxl"])
def test_unexpected_library_exception_is_a_damaged_file_and_is_logged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    library: str,
) -> None:
    path = _save(_things(("a", "A", 1)), tmp_path)

    def _fail(*args: object, **kwargs: object) -> None:
        raise LookupError("unexpected failure")

    if library == "zipfile":
        monkeypatch.setattr(zipfile.ZipFile, "_RealGetContents", _fail)
    else:
        monkeypatch.setattr("openpyxl.reader.excel.ExcelReader.read", _fail)

    with caplog.at_level(logging.WARNING, logger="tenants.salon_import.workbook"):
        contents = read_workbook(path, [THINGS])

    _assert_file_refused(contents, "file_damaged", DAMAGED)
    [record] = caplog.records
    assert record.levelno == logging.WARNING
    assert "LookupError: unexpected failure" in caplog.text


def test_bug_in_our_own_code_is_not_reported_as_a_damaged_file(tmp_path: Path) -> None:
    """A spec without codes is our mistake, not the file's: the exception must surface."""
    path = _save(_things(("a", "A", 1)), tmp_path)
    broken = SheetSpec("Things", None)  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        read_workbook(path, [broken])


def test_reader_cannot_be_imported_without_defusedxml(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("defusedxml", "defusedxml.common", "defusedxml.ElementTree"):
        monkeypatch.setitem(sys.modules, name, None)
    monkeypatch.delitem(sys.modules, "tenants.salon_import.workbook")

    with pytest.raises(ImportError, match="defusedxml"):
        importlib.import_module("tenants.salon_import.workbook")


@pytest.mark.parametrize(("flag", "value"), [("DEFUSEDXML", False), ("LXML", True)])
def test_reader_refuses_to_work_when_openpyxl_does_not_use_defusedxml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: str, value: bool
) -> None:
    """An environment variable can turn it off, and an installed lxml takes its place."""
    path = _save(_things(("a", "A", 1)), tmp_path)
    monkeypatch.setattr(openpyxl, flag, value)

    with pytest.raises(RuntimeError, match="defusedxml"):
        read_workbook(path, [THINGS])


@pytest.mark.parametrize("damage", ["none", "sheet", "zip"])
def test_file_is_always_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    path = _save(_things(("a", "A", 1)), tmp_path)
    if damage == "sheet":
        _patch(path, SHEET_XML, lambda xml: xml[:-20])
    elif damage == "zip":
        path.write_bytes(path.read_bytes()[:1000])
    opened: list[IO[Any]] = []
    real_open = io.open

    def _recording_open(file: Any, *args: Any, **kwargs: Any) -> IO[Any]:
        handle = real_open(file, *args, **kwargs)
        if str(file) == str(path):
            opened.append(handle)
        return handle

    # pathlib and zipfile use io.open, a plain open() uses the builtin.
    monkeypatch.setattr(io, "open", _recording_open)
    monkeypatch.setattr(builtins, "open", _recording_open)

    contents = read_workbook(path, [THINGS])

    assert [error.code for error in contents.errors] == (
        [] if damage == "none" else ["file_damaged"]
    )
    assert opened
    assert all(handle.closed for handle in opened)


# --- limits on rows and columns ----------------------------------------------------------


def test_2000_rows_are_read(tmp_path: Path) -> None:
    path = _save(_things(*((f"k{n}", "A", n) for n in range(1, 2001))), tmp_path)

    contents = read_workbook(path, [THINGS])

    assert contents.errors == ()
    rows = contents.sheets.get("Things", ())
    assert len(rows) == 2000
    assert (rows[-1]["price"].value, rows[-1]["price"].row) == (Decimal(2000), 2002)


def test_more_than_2000_rows_is_one_error_and_other_sheets_are_still_checked(
    tmp_path: Path,
) -> None:
    book = _things(*((f"k{n}", True, n) for n in range(1, 2003)))
    other = book.create_sheet("Other")
    for row in (("key", "note"), ("#",), ("a", True)):
        other.append(row)

    contents = read_workbook(_save(book, tmp_path), [THINGS, OTHER])

    assert contents.errors == (
        _error(
            "too_many_rows",
            "There is data below row 2002. A sheet can have at most 2,000 data rows.",
            "Things",
            2003,
        ),
        _error("boolean", BOOLEAN, "Other", 3, "B"),
    )


def test_column_limit(tmp_path: Path) -> None:
    """Column 100 (CV) is read, a value in column 101 (CW) is one error for the sheet."""
    codes = tuple(f"c{n}" for n in range(1, 101))
    book = Workbook()
    book.remove(book["Sheet"])
    for name, extra in (("Wide", ()), ("Wider", ("x",))):
        sheet = book.create_sheet(name)
        for row in (codes, ("#",), ("v",) * 100 + extra, ("v",) * 100 + extra):
            sheet.append(row)

    contents = read_workbook(
        _save(book, tmp_path), [SheetSpec("Wide", codes), SheetSpec("Wider", codes)]
    )

    assert contents.errors == (
        _error(
            "too_many_columns",
            "There is data to the right of column CV. A sheet can have at most 100 columns.",
            "Wider",
            3,
            "CW",
        ),
    )
    assert _values(contents, "Wide") == [dict.fromkeys(codes, "v")] * 2


def test_formatted_empty_cells_do_not_count_and_do_not_slow_reading(tmp_path: Path) -> None:
    """
    Styled empty cells in 20,000 rows, one in the very last cell Excel has,
    and an empty merge over whole columns: 17 billion cells for a reader that
    walks the used range or the merge.
    """
    book = _things(("a", "A", 1))
    sheet = book["Things"]
    bold = Font(bold=True)
    for row in range(4, 20_004):
        sheet.cell(row, 1).font = bold
    sheet["XFD1048576"].font = bold
    path = _save(book, tmp_path)
    _patch(
        path,
        SHEET_XML,
        lambda xml: xml.replace(
            b"</sheetData>",
            b'</sheetData><mergeCells count="1"><mergeCell ref="E3:XFD1048576"/></mergeCells>',
        ),
    )

    with _time_limit(20):
        contents = read_workbook(path, [THINGS])

    assert contents.errors == ()
    assert _values(contents) == [{"key": "a", "name": "A", "price": Decimal(1)}]


# --- layout ------------------------------------------------------------------------------


def test_table_sheet_is_read_by_code_with_positions(tmp_path: Path) -> None:
    """
    Codes in any order; row 2 is ignored whatever it holds after the marker in
    A2, an empty cell keeps its position.
    """
    book = _things()
    sheet = book["Things"]
    sheet["A1"], sheet["B1"], sheet["C1"] = "price", " key ", "name"
    sheet["A2"], sheet["B2"], sheet["C2"], sheet["D2"] = "\u200b #1", "=1+1", True, "a note"
    sheet.append((50, "manicure", None))

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    assert contents.errors == ()
    cells = [
        {code: (cell.value, cell.row, cell.column, cell.refused) for code, cell in row.items()}
        for row in contents.sheets.get("Things", ())
    ]
    assert cells == [
        {
            "price": (Decimal(50), 3, "A", False),
            "key": ("manicure", 3, "B", False),
            "name": (None, 3, "C", False),
        }
    ]


def _merge(path: Path, *references: str) -> None:
    """Merges cells but keeps the values Excel would hide, as some programs do."""
    merges = "".join(f'<mergeCell ref="{reference}"/>' for reference in references)
    _patch(
        path,
        SHEET_XML,
        lambda xml: xml.replace(
            b"</sheetData>", f"</sheetData><mergeCells>{merges}</mergeCells>".encode()
        ),
    )


@pytest.mark.parametrize(
    "row_2",
    [
        ("manicure", "Manicure", 50),
        ("What it is", "Name", "Price"),
        ("Gel #1", "Gel", 50),
        (None, "#"),
        ("#N/A",),
        (),
    ],
    ids=["deleted", "without_marker", "marker_inside", "marker_in_b2", "error_value", "empty"],
)
def test_missing_marker_is_the_only_error_of_the_sheet(
    tmp_path: Path, row_2: tuple[object, ...]
) -> None:
    """The first data row may stand in row 2, so nothing of the sheet is trusted.
    The other sheets are still read."""
    book = _things()
    sheet = book["Things"]
    sheet["B1"] = "nmae"
    for column, value in enumerate((*row_2, None, None, None)[:3], start=1):
        sheet.cell(2, column).value = value
    # Each of these would be an error too.
    sheet.append(("a", True, 1, "no code"))
    sheet.append(("b", "B", 2))
    sheet.row_dimensions[4].hidden = True
    sheet.merge_cells("A4:B4")
    sheet["CW5"] = "too far"
    sheet["A2003"] = "too low"
    other = book.create_sheet("Other")
    for row in (("key", "note"), ("#",), ("a", True)):
        other.append(row)

    contents = read_workbook(_save(book, tmp_path), [THINGS, OTHER])

    assert contents.errors == (
        _error("missing_marker", NO_MARKER, "Things", 2, "A"),
        _error("boolean", BOOLEAN, "Other", 3, "B"),
    )
    assert set(contents.sheets) == {"Other"}


def test_missing_marker_in_a_sheet_without_data(tmp_path: Path) -> None:
    """Only the codes, or nothing at all: still one error."""
    book = Workbook()
    book.remove(book["Sheet"])
    book.create_sheet("Things").append(THINGS.codes)
    book.create_sheet("Other")

    contents = read_workbook(_save(book, tmp_path), [THINGS, OTHER])

    assert contents == WorkbookContents(
        {},
        tuple(_error("missing_marker", NO_MARKER, name, 2, "A") for name in ("Things", "Other")),
    )


def test_wrong_column_codes(tmp_path: Path) -> None:
    """Missing, unknown and duplicate codes, and a column with data but no code."""
    book = _things()
    sheet = book["Things"]
    for column, code in enumerate(("key", "nmae", "price", "key"), start=1):
        sheet.cell(1, column, code)
    sheet.append(("a", "A", 1, "b", "lost"))
    sheet.append(("c", "C", 2, "d", "lost too"))

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    assert contents.errors == (
        _error("missing_code", 'The column "name" is missing.', "Things", 1),
        _error("unknown_code", 'The column code "nmae" is not known.', "Things", 1, "B"),
        _error("duplicate_code", 'The code "key" is already used in cell A1.', "Things", 1, "D"),
        _error("data_without_code", "This column has data but no code in row 1.", "Things", 3, "E"),
    )
    assert _values(contents) == [
        {"key": "a", "price": Decimal(1)},
        {"key": "c", "price": Decimal(2)},
    ]


def test_one_field_per_line_sheet(tmp_path: Path) -> None:
    """Column B is ignored whatever it holds, a blank line is skipped, an empty value is kept."""
    book = _card(
        ("title", "The salon's name", " Bella "),
        (),
        ("city", "=1+1", None),
        ("phone", True, "+995 555 12 34 56"),
    )

    contents = read_workbook(_save(book, tmp_path), [CARD])

    assert contents.errors == ()
    cells = [
        {code: (cell.value, cell.row, cell.column) for code, cell in row.items()}
        for row in contents.sheets.get("Card", ())
    ]
    assert cells == [
        {
            "title": ("Bella", 1, "C"),
            "city": (None, 3, "C"),
            "phone": ("+995 555 12 34 56", 4, "C"),
        }
    ]


def test_wrong_lines_in_a_one_field_per_line_sheet(tmp_path: Path) -> None:
    book = _card(
        ("title", None, True),
        ("tilte", None, "Bella"),
        ("title", None, "Bella"),
        (None, None, "lost"),
        ("city", None, "Batumi", "Tbilisi"),
    )

    contents = read_workbook(_save(book, tmp_path), [CARD])

    assert contents.errors == (
        _error("missing_code", 'The field "phone" is missing.', "Card", None, "A"),
        _error("boolean", BOOLEAN, "Card", 1, "C"),
        _error("unknown_code", 'The field code "tilte" is not known.', "Card", 2, "A"),
        _error("duplicate_code", 'The code "title" is already used in cell A1.', "Card", 3, "A"),
        _error("data_without_code", "This row has data but no code in column A.", "Card", 4, "C"),
        _error("value_outside_column_c", "Only column C may hold values.", "Card", 5, "D"),
    )
    assert _values(contents, "Card") == [{"title": None, "city": "Batumi"}]


def test_missing_and_unknown_sheets(tmp_path: Path) -> None:
    """An unknown sheet matters only when it holds something: Excel adds empty ones."""
    book = _things(("a", "A", 1))
    book.create_sheet("Sheet2")
    book.create_sheet("Othr").append(("key", "note"))

    contents = read_workbook(_save(book, tmp_path), [THINGS, OTHER])

    assert contents.errors == (
        _error("unknown_sheet", "This sheet is not part of the template.", "Othr"),
        _error("missing_sheet", "This sheet is missing.", "Other"),
    )


@pytest.mark.parametrize("state", ["visible", "hidden"])
def test_instructions_sheet_is_skipped_whatever_it_holds(tmp_path: Path, state: str) -> None:
    """The template's own page. The sheets after it are read as usual."""
    book = _things(("a", "A", True))
    page = book.create_sheet("Instructions", 0)
    for row in (("key", "key"), ("Read me", "=1+1"), (dt.date(2026, 5, 4), True)):
        page.append(row)
    page["A3000"] = "below the last row"
    page["ZZ1"] = "beyond the last column"
    page.merge_cells("A5:C6")
    page.row_dimensions[2].hidden = True
    page.sheet_state = state
    book.active = 1

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    assert contents.errors == (_error("boolean", BOOLEAN, "Things", 3, "C"),)
    assert set(contents.sheets) == {"Things"}


@pytest.mark.parametrize("name", ["instructions", "Instruction", "Instructions (2)"])
def test_only_the_exact_name_makes_an_instructions_sheet(tmp_path: Path, name: str) -> None:
    book = _things(("a", "A", 1))
    book.create_sheet(name).append(("Read me",))

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    message = "This sheet is not part of the template."
    assert contents.errors == (_error("unknown_sheet", message, name),)


# --- refused cells -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "number_format", "code", "message"),
    [
        ("=1+1", "General", "formula", FORMULA),
        ("#N/A", "General", "error_value", "The cell holds the error #N/A."),
        (dt.datetime(2026, 5, 4), "dd.mm.yyyy", "date_or_time", DATE_OR_TIME),
        (dt.time(9, 30), "h:mm", "date_or_time", DATE_OR_TIME),
        (True, "General", "boolean", BOOLEAN),
        (0.3, "0%", "percent", PERCENT),
    ],
    ids=["formula", "error", "date", "time", "boolean", "percent"],
)
def test_refused_cell(
    tmp_path: Path, value: object, number_format: str, code: str, message: str
) -> None:
    """The cell is named and marked as refused; the rest of its row is still read."""
    book = _things(("a", "A", 1))
    cell = book["Things"]["B3"]
    cell.value = value
    cell.number_format = number_format

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    assert contents.errors == (_error(code, message, "Things", 3, "B"),)
    assert _values(contents) == [{"key": "a", "name": None, "price": Decimal(1)}]
    assert [row["name"].refused for row in contents.sheets["Things"]] == [True]


def test_merged_cells(tmp_path: Path) -> None:
    """
    Refused where they hold data. B4 keeps a value that Excel hides under the
    merge, so a reader that looks only at the first cell loses it silently.
    A merged explanation and an empty merge are harmless.
    """
    book = _things(("a", "A", 1), (None, "hidden by the merge", 2))
    path = _save(book, tmp_path)
    merges = b"".join(b'<mergeCell ref="%s"/>' % ref for ref in (b"A2:C2", b"A4:B4", b"A6:C7"))
    _patch(
        path,
        SHEET_XML,
        lambda xml: xml.replace(
            b"</sheetData>", b'</sheetData><mergeCells count="3">' + merges + b"</mergeCells>"
        ),
    )

    contents = read_workbook(path, [THINGS])

    assert contents.errors == (
        _error("merged_cells", "The cells A4:B4 are merged. Unmerge them.", "Things", 4, "A"),
    )


def test_cells_under_a_merge_are_refused_not_empty(tmp_path: Path) -> None:
    """
    So nobody reports them as empty. The first cell of a merge keeps its value,
    but when it is empty (row 7) it is refused too: the value is hidden. What is
    hidden under a merge gives no error of its own, and the cells of an empty
    merge (row 6) are just empty.
    """
    path = _save(
        _things(
            ("a", "A", None),
            ("b", "B", 1),
            (None, True, 2),
            ("d", None, None),
            (None, "hidden", 3),
        ),
        tmp_path,
    )
    _merge(path, "B3:C3", "A4:B5", "B6:C6", "A7:B7")

    contents = read_workbook(path, [THINGS])

    assert contents.errors == (
        _error("merged_cells", "The cells B3:C3 are merged. Unmerge them.", "Things", 3, "B"),
        _error("merged_cells", "The cells A4:B5 are merged. Unmerge them.", "Things", 4, "A"),
        _error("merged_cells", "The cells A7:B7 are merged. Unmerge them.", "Things", 7, "A"),
    )
    assert _values(contents) == [
        {"key": "a", "name": "A", "price": None},
        {"key": "b", "name": None, "price": Decimal(1)},
        {"key": None, "name": None, "price": Decimal(2)},
        {"key": "d", "name": None, "price": None},
        {"key": None, "name": None, "price": Decimal(3)},
    ]
    refused = [
        "".join(code[0] for code, cell in row.items() if cell.refused)
        for row in contents.sheets["Things"]
    ]
    assert refused == ["p", "n", "kn", "", "kn"]


def test_merged_codes_are_one_error(tmp_path: Path) -> None:
    """The code under the merge is not reported as missing, nor its data as nameless.
    It is not used either, though the file still holds it."""
    path = _save(_things(("a", "A", 1)), tmp_path)
    _merge(path, "A1:B1")

    contents = read_workbook(path, [THINGS])

    assert contents.errors == (
        _error("merged_cells", "The cells A1:B1 are merged. Unmerge them.", "Things", 1, "A"),
    )
    assert _values(contents) == [{"key": "a", "price": Decimal(1)}]


def test_merge_in_the_data_does_not_hide_a_missing_code(tmp_path: Path) -> None:
    book = _things(("a", None, 1))
    book["Things"]["B1"] = None
    path = _save(book, tmp_path)
    _merge(path, "A3:B3")

    contents = read_workbook(path, [THINGS])

    assert contents.errors == (
        _error("missing_code", 'The column "name" is missing.', "Things", 1),
        _error("merged_cells", "The cells A3:B3 are merged. Unmerge them.", "Things", 3, "A"),
    )


def test_explanation_merged_with_a_value(tmp_path: Path) -> None:
    """What is typed into such a cell lands in the explanation and would be lost silently."""
    things = _things(("a", "A", 1))
    things["Things"].merge_cells("C2:C3")
    card = things.create_sheet("Card")
    for line in (("title", "Name", None), ("phone", "Number", "+995"), ("city", "City", "Batumi")):
        card.append(line)
    card.merge_cells("B1:C1")
    # Only explanations: harmless.
    card.merge_cells("B2:B3")

    contents = read_workbook(_save(things, tmp_path), [THINGS, CARD])

    assert contents.errors == (
        _error("merged_cells", "The cells C2:C3 are merged. Unmerge them.", "Things", 2, "C"),
        _error("merged_cells", "The cells B1:C1 are merged. Unmerge them.", "Card", 1, "B"),
    )
    assert [row["price"].refused for row in contents.sheets["Things"]] == [True]
    assert [row["title"].refused for row in contents.sheets["Card"]] == [True]


def test_hidden_rows_and_columns(tmp_path: Path) -> None:
    """Refused only where they hold data; B..C is one hidden block with data in C only."""
    book = _things(("a", None, 1), ("b", None, 2))
    sheet = book["Things"]
    for row in (2, 4, 6):
        sheet.row_dimensions[row].hidden = True
    sheet.column_dimensions.group("B", "C", hidden=True)

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    assert contents.errors == (
        _error(
            "hidden_column",
            "This column is hidden but holds data. Unhide it, or delete it if it is not needed.",
            "Things",
            None,
            "C",
        ),
        _error(
            "hidden_row",
            "This row is hidden but holds data. Unhide it, or delete it if it is not needed.",
            "Things",
            4,
        ),
    )


def test_hidden_sheets(tmp_path: Path) -> None:
    """Expected or not, a hidden sheet with data is refused; "veryHidden" is not in Excel's menu."""
    book = _things(("a", "A", 1))
    book["Things"].sheet_state = "hidden"
    book.create_sheet("Empty").sheet_state = "hidden"
    lists = book.create_sheet("Lists")
    lists.append(("x",))
    lists.sheet_state = "veryHidden"
    other = book.create_sheet("Other")
    for row in (("key", "note"), ("#",)):
        other.append(row)
    book.active = 3

    contents = read_workbook(_save(book, tmp_path), [THINGS, OTHER])

    message = "This sheet is hidden but holds data. Unhide it, or delete it if it is not needed."
    assert contents.errors == (
        _error("hidden_sheet", message, "Things"),
        _error("hidden_sheet", message, "Lists"),
    )


# --- values ------------------------------------------------------------------------------


def test_text_is_trimmed(tmp_path: Path) -> None:
    """Spaces of every kind at the ends, not inside; a cell of spaces only is empty."""
    book = _things(("\u00a0 a\u00a0b \u202f\n", " \u00a0 ", "two\nlines"))

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    assert contents.errors == ()
    assert _values(contents) == [{"key": "a\u00a0b", "name": None, "price": "two\nlines"}]


@pytest.mark.parametrize(
    "stored",
    ["one_x000D_\ntwo", "one_x000D_two", "one&#13;\ntwo", "one\ntwo"],
    ids=["escaped_windows", "escaped_alone", "raw_windows", "ordinary"],
)
def test_line_break_inside_a_cell_becomes_an_ordinary_one(tmp_path: Path, stored: str) -> None:
    """Excel can store the CR of a pasted Windows line break as the text "_x000D_"."""
    path = _save(_things(("a", "PLACEHOLDER", 1)), tmp_path)
    _patch(path, SHEET_XML, lambda xml: xml.replace(b"PLACEHOLDER", stored.encode()))

    contents = read_workbook(path, [THINGS])

    assert contents.errors == ()
    assert _values(contents) == [{"key": "a", "name": "one\ntwo", "price": Decimal(1)}]


def test_text_in_excels_shared_string_table(tmp_path: Path) -> None:
    """
    Excel keeps texts in a separate part, openpyxl writes them into the cells:
    without this test no other one reads a text the way Excel stores it. The
    text is partly bold, so Excel splits it into runs.
    """
    path = _save(_things(("a", "PLACEHOLDER", 1)), tmp_path)
    namespace = b"http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    _patch(
        path,
        SHEET_XML,
        lambda xml: xml.replace(
            b'<c r="B3" t="inlineStr"><is><t>PLACEHOLDER</t></is></c>',
            b'<c r="B3" t="s"><v>0</v></c>',
        ),
    )
    _patch(
        path,
        TYPES_XML,
        lambda xml: xml.replace(
            b"</Types>",
            b'<Override PartName="/xl/sharedStrings.xml" ContentType="application/'
            b'vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>',
        ),
    )
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr(
            STRINGS_XML,
            b'<sst xmlns="%s"><si><r><rPr><b/></rPr><t xml:space="preserve"> Gel </t></r>'
            b"<r><t>polish</t></r></si></sst>" % namespace,
        )

    contents = read_workbook(path, [THINGS])

    assert contents.errors == ()
    assert _values(contents) == [{"key": "a", "name": "Gel polish", "price": Decimal(1)}]


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        ("45", "45"),
        ("19.989999999999998", "19.99"),
        ("0.30000000000000004", "0.3"),
        ("1.5E3", "1500"),
        ("-41.6509502", "-41.6509502"),
    ],
    ids=["whole", "decimal_as_excel_stores_it", "pasted_result", "exponent", "coordinate"],
)
def test_number_keeps_the_value_excel_shows(tmp_path: Path, stored: str, expected: str) -> None:
    """Excel writes 19.99 as 19.989999999999998: 17 digits, of which it shows 15."""
    path = _save(_things(("a", "A", 777)), tmp_path)
    _patch(path, SHEET_XML, lambda xml: xml.replace(b"<v>777</v>", f"<v>{stored}</v>".encode()))

    contents = read_workbook(path, [THINGS])

    assert contents.errors == ()
    values = [row["price"] for row in _values(contents)]
    assert values == [Decimal(expected)]
    assert isinstance(values[0], Decimal)


def test_text_that_looks_like_something_else_stays_text(tmp_path: Path) -> None:
    texts = ("+995555123456", "0555123456", "19.90", "30%", "09:30", "TRUE", "=1+1")
    book = _things()
    sheet = book["Things"]
    for row, text in enumerate(texts, start=3):
        cell = sheet.cell(row, 1, text)
        cell.number_format = "@"
        # openpyxl takes "=1+1" for a formula; Excel keeps it as text in a text cell.
        cell.data_type = "s"

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    assert contents.errors == ()
    assert tuple(row["key"] for row in _values(contents)) == texts


# --- the whole file ----------------------------------------------------------------------


def test_empty_rows_are_skipped_and_row_numbers_match_excel(tmp_path: Path) -> None:
    """Row 4 is missing from the file, row 5 has only spaces, row 6 only formatting."""
    book = _things(("a", "A", 1))
    sheet = book["Things"]
    sheet["B5"] = "  "
    sheet["B6"].font = Font(bold=True)
    sheet["A7"], sheet["B7"] = "b", True

    contents = read_workbook(_save(book, tmp_path), [THINGS])

    assert contents.errors == (_error("boolean", BOOLEAN, "Things", 7, "B"),)
    assert [row["key"].row for row in contents.sheets.get("Things", ())] == [3, 7]


def test_all_errors_are_reported_together_in_reading_order(tmp_path: Path) -> None:
    """
    Sheets in workbook order (not in the order of the specs), then rows, then
    columns: Z before AA, row 9 before row 10.
    """
    codes = tuple(f"c{n}" for n in range(1, 28))
    book = Workbook()
    wide = book.active
    assert isinstance(wide, Worksheet)
    wide.title = "Wide"
    wide.append(codes)
    wide.append(("#",))
    for cell in ("AA9", "Z9", "B10", "A10"):
        wide[cell] = True
    other = book.create_sheet("Other")
    for row in (("key", "note"), ("#",), ("a", "=1+1")):
        other.append(row)

    contents = read_workbook(_save(book, tmp_path), [OTHER, SheetSpec("Wide", codes)])

    assert [(error.sheet, error.row, error.column) for error in contents.errors] == [
        ("Wide", 9, "Z"),
        ("Wide", 9, "AA"),
        ("Wide", 10, "A"),
        ("Wide", 10, "B"),
        ("Other", 3, "B"),
    ]


# --- found by the review ------------------------------------------------------------------


def _store_texts_as_excel_does(path: Path, *texts: str) -> None:
    """Name and price of row 3 (NAME and NOTE in the sheet) become shared texts 0 and 1."""
    for index, placeholder in enumerate((b"NAME", b"NOTE")):
        inline = b't="inlineStr"><is><t>%s</t></is></c>' % placeholder
        shared = b't="s"><v>%d</v></c>' % min(index, len(texts) - 1)
        _patch(path, SHEET_XML, lambda xml, old=inline, new=shared: xml.replace(old, new))
    _patch(
        path,
        TYPES_XML,
        lambda xml: xml.replace(
            b"</Types>",
            b'<Override PartName="/xl/sharedStrings.xml" ContentType="application/'
            b'vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>',
        ),
    )
    items = "".join(f"<si><t>{text}</t></si>" for text in texts)
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr(
            STRINGS_XML,
            f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">{items}</sst>',
        )


def test_long_malformed_number_does_not_slow_reading(tmp_path: Path) -> None:
    """A pattern that tries every split of the digits needs about 10 minutes for this one."""
    path = _save(_things(("a", "A", 777)), tmp_path)
    _patch(path, SHEET_XML, lambda xml: xml.replace(b"777", b"1" * 200_000 + b"x"))

    with _time_limit(20):
        contents = read_workbook(path, [THINGS])

    _assert_file_refused(contents, "file_damaged", DAMAGED)


@pytest.mark.parametrize(
    ("member", "old", "new"),
    [
        (RELATIONS_XML, b"/xl/worksheets/sheet2.xml", b"/xl/worksheets/sheet1.xml"),
        (RELATIONS_XML, b"/xl/worksheets/sheet2.xml", b"worksheets/../worksheets/sheet1.xml"),
        (WORKBOOK_XML, b'r:id="rId2"', b'r:id="rId1"'),
        (
            WORKBOOK_XML,
            b"</sheets>",
            b'<x:sheet xmlns:x="u" xmlns:r="http://schemas.openxmlformats.org/officeDocument/'
            b'2006/relationships" name="Third" sheetId="3" r:id="rId1"/></sheets>',
        ),
        (WORKBOOK_XML, b"</sheets>", b'<q name="Third" sheetId="3" r:id="rId1"/></sheets>'),
        (RELATIONS_XML, b"/xl/worksheets/sheet2.xml", b"/xl/worksheets/sheet9.xml"),
    ],
    ids=[
        "same_target",
        "same_target_spelled_differently",
        "same_relation",
        "other_namespace",
        "other_element_name",
        "missing_part",
    ],
)
def test_every_sheet_needs_a_part_of_its_own(
    tmp_path: Path, member: str, old: bytes, new: bytes
) -> None:
    """Thousands of sheets on one big part would be parsed thousands of times."""
    book = _things(("a", "A", 1))
    book.create_sheet("Empty")
    path = _save(book, tmp_path)
    _patch(path, member, lambda xml: xml.replace(old, new))

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


@pytest.mark.parametrize("kind", ["sheet", "template"])
def test_two_workbook_parts(tmp_path: Path, kind: str) -> None:
    """The checks would look at one of them and openpyxl would open the other."""
    path = _save(_things(("a", "A", 1)), tmp_path)
    second = XLSX_TYPE.replace("sheet.main", f"{kind}.main").encode()
    _patch(
        path,
        TYPES_XML,
        lambda xml: xml.replace(
            b"</Types>",
            b'<Override PartName="/xl/workbook2.xml" ContentType="%s"/></Types>' % second,
        ),
    )
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("xl/workbook2.xml", archive.read(WORKBOOK_XML))
        archive.writestr("xl/_rels/workbook2.xml.rels", archive.read(RELATIONS_XML))

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


def test_number_format_longer_than_excel_allows(tmp_path: Path) -> None:
    """255 characters are read; openpyxl's date check slows down with the square of the length."""
    book = _things(("a", "A", 1))
    book["Things"]["C3"].number_format = "0" * 255
    path = _save(book, tmp_path)
    assert _values(read_workbook(path, [THINGS])) == [{"key": "a", "name": "A", "price": 1}]
    _patch(path, STYLES_XML, lambda xml: xml.replace(b"0" * 255, b"[" * 256))

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


def test_text_longer_than_excel_allows(tmp_path: Path) -> None:
    path = _save(_things(("a", "NAME", "NOTE")), tmp_path)
    _store_texts_as_excel_does(path, "x" * 32_767, "x" * 32_768)

    contents = read_workbook(path, [THINGS])

    message = "The cell holds more than 32,767 characters. Shorten the text."
    assert contents.errors == (_error("text_too_long", message, "Things", 3, "C"),)
    assert _values(contents) == [{"key": "a", "name": "x" * 32_767, "price": None}]


def test_shared_text_is_trimmed_once_not_in_every_cell(tmp_path: Path) -> None:
    """Otherwise 200,000 cells could each keep their own copy of one huge text."""
    path = _save(_things(("a", "NAME", "NOTE")), tmp_path)
    _store_texts_as_excel_does(path, " a long text ")

    contents = read_workbook(path, [THINGS])

    [row] = contents.sheets["Things"]
    assert row["name"].value == "a long text"
    assert row["name"].value is row["price"].value


@pytest.mark.parametrize("storage", ["shared", "inline"])
def test_escapes_are_decoded_once(tmp_path: Path, storage: str) -> None:
    """
    Someone typed "_x000D_" itself: Excel stores it with its first underscore
    escaped. "box005F_1" only resembles an escape and stays as it is.
    """
    stored = ("_x005F_x000D_", "box005F_1 _x0041_ one_x000D_\ntwo")
    path = _save(_things(("a", "NAME", "NOTE")), tmp_path)
    if storage == "shared":
        _store_texts_as_excel_does(path, *stored)
    else:
        for placeholder, text in zip((b"NAME", b"NOTE"), stored, strict=True):
            _patch(
                path,
                SHEET_XML,
                lambda xml, old=placeholder, new=text: xml.replace(old, new.encode()),
            )

    contents = read_workbook(path, [THINGS])

    assert contents.errors == ()
    assert _values(contents) == [
        {"key": "a", "name": "_x000D_", "price": "box005F_1 A one\ntwo"},
    ]


@pytest.mark.parametrize("escape", ["_x000B_", "_x0000_", "_xD83D_"])
def test_character_that_cannot_be_shown(tmp_path: Path, escape: str) -> None:
    """A vertical tab from pasted text, and two characters PostgreSQL cannot store."""
    path = _save(_things(("a", f"one{escape}two", 1)), tmp_path)

    contents = read_workbook(path, [THINGS])

    message = "The cell holds a character that cannot be shown. Type the text again."
    assert contents.errors == (_error("unusable_character", message, "Things", 3, "B"),)
    assert _values(contents) == [{"key": "a", "name": None, "price": Decimal(1)}]


@pytest.mark.parametrize(
    ("format_id", "format_code", "code", "message"),
    [
        (30, None, "date_or_time", DATE_OR_TIME),
        (57, None, "date_or_time", DATE_OR_TIME),
        (71, None, "date_or_time", DATE_OR_TIME),
        (68, None, "percent", PERCENT),
        (164, "[=0]&quot;-&quot;;dd.mm.yyyy", "date_or_time", DATE_OR_TIME),
    ],
    ids=["east_asian", "east_asian_later", "thai", "thai_percent", "date_in_second_section"],
)
def test_date_and_percent_formats_openpyxl_does_not_know(
    tmp_path: Path, format_id: int, format_code: str | None, code: str, message: str
) -> None:
    """The first four are built into Excel, so the file holds only their number."""
    path = _save_with_number_format(tmp_path, format_id, format_code)

    contents = read_workbook(path, [THINGS])

    assert contents.errors == (_error(code, message, "Things", 3, "C"),)


def test_letters_in_quotes_do_not_make_a_number_a_date(tmp_path: Path) -> None:
    path = _save_with_number_format(tmp_path, 164, "0&quot; d;d&quot;;-0\\d;0_d")

    contents = read_workbook(path, [THINGS])

    assert contents.errors == ()
    assert _values(contents) == [{"key": "a", "name": "A", "price": Decimal(45000)}]


def _save_with_number_format(tmp_path: Path, format_id: int, format_code: str | None) -> Path:
    """C3 holds 45000 in the given format; without a code the file does not define it."""
    book = _things(("a", "A", 45000))
    book["Things"]["C3"].number_format = "0.000"
    path = _save(book, tmp_path)
    old = b'<numFmt numFmtId="164" formatCode="0.000" />'
    new = b""
    if format_code is not None:
        new = f'<numFmt numFmtId="{format_id}" formatCode="{format_code}" />'.encode()
    _patch(path, STYLES_XML, lambda xml: xml.replace(old, new))
    if format_id != 164:
        _patch(
            path,
            STYLES_XML,
            lambda xml: xml.replace(b'numFmtId="164"', b'numFmtId="%d"' % format_id),
        )
    return path


def test_style_with_an_undefined_number_format(tmp_path: Path) -> None:
    """
    It could be a date or a percentage: nothing in the file says. openpyxl
    renumbers the formats, so C3 would pick up the format of C4.
    """
    book = _things(("a", "A", 1), ("b", "B", 2))
    book["Things"]["C3"].number_format = "0.000"
    book["Things"]["C4"].number_format = "0.0"
    path = _save(book, tmp_path)
    undefined = b'<numFmt numFmtId="164" formatCode="0.000" />'
    _patch(path, STYLES_XML, lambda xml: xml.replace(undefined, b""))

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b't="inlineStr"><is><t>LOST', b"><is><t>LOST"),
        (b"<is><t>LOST</t></is>", b"<v>LOST</v>"),
        (b'<row r="3">', b'<x:row xmlns:x="u" r="3">'),
        (b"</sheetData>", b'<c r="B9"><v>1</v></c></sheetData>'),
        (b"</sheetData>", b'</sheetData><c r="B9"><v>1</v></c>'),
    ],
    ids=[
        "inline_text_without_its_type",
        "inline_type_without_its_text",
        "row_in_another_namespace",
        "cell_outside_a_row",
        "cell_outside_the_data",
    ],
)
def test_data_in_an_unexpected_place_is_not_lost_silently(
    tmp_path: Path, old: bytes, new: bytes
) -> None:
    path = _save(_things(("a", "LOST", 1)), tmp_path)

    def _change(xml: bytes) -> bytes:
        xml = xml.replace(old, new)
        if b"<x:row" in xml:
            start = xml.index(b"<x:row")
            xml = xml[:start] + xml[start:].replace(b"</row>", b"</x:row>", 1)
        return xml

    _patch(path, SHEET_XML, _change)

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


@pytest.mark.parametrize("attribute", [b's="99"', b't="s"', b't="zz"'])
def test_cell_that_refers_to_something_missing(tmp_path: Path, attribute: bytes) -> None:
    """A style, a shared text and a cell type that do not exist."""
    path = _save(_things(("a", "A", 1)), tmp_path)
    _patch(path, SHEET_XML, lambda xml: xml.replace(b'r="C3" t="n"', b'r="C3" ' + attribute))

    _assert_file_refused(read_workbook(path, [THINGS]), "file_damaged", DAMAGED)


FUZZ_SEED = 20261224
FUZZ_VARIANTS = 400


def _fuzz_base(tmp_path: Path) -> bytes:
    book = _things(("a", "NAME", "NOTE"), (), ("b", "_x000D_", 19.99), ("c", None, 0.5))
    sheet = book["Things"]
    sheet["C4"], sheet["C4"].number_format = dt.date(2026, 5, 4), "dd.mm.yyyy"
    sheet["B7"], sheet["C7"] = "=1+1", True
    sheet.row_dimensions[8].hidden = True
    sheet.column_dimensions["E"].hidden = True
    sheet.merge_cells("A9:B9")
    card = book.create_sheet("Card")
    for line in (("title", None, "Bella"), ("phone", None, "+995"), ("city", None, 1)):
        card.append(line)
    path = _save(book, tmp_path)
    _store_texts_as_excel_does(path, " text ", "note")
    return path.read_bytes()


def _alter_bytes(data: bytes, rng: random.Random) -> bytes:
    """1 to 4 random edits: a byte overwritten, a few bytes deleted or repeated."""
    result = bytearray(data)
    for _ in range(rng.randint(1, 4)):
        position = rng.randrange(len(result))
        length = rng.randint(1, 30)
        operation = rng.random()
        if operation < 0.6:
            result[position] = rng.randrange(256)
        elif operation < 0.8:
            del result[position : position + length]
        else:
            result[position:position] = result[position : position + length]
    return bytes(result)


def _alter_part(data: bytes, rng: random.Random) -> bytes:
    """One XML part changed inside a good zip: a value replaced, or a tag removed or repeated."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    name = rng.choice([SHEET_XML] * 10 + list(parts))
    xml = parts[name]
    if rng.random() < 0.7:
        found = rng.choice(list(re.finditer(rb'(?<=")[^"<>]*(?=")|(?<=>)[^<>]+(?=<)', xml)))
        new = rng.choice(
            [
                b"",
                b"-1",
                b"0",
                b"7",
                b"99999999999",
                b"1e999",
                b"NaN",
                b"x",
                b"A1:B2",
                b"s",
                b"\xff",
            ]
        )
    else:
        found = rng.choice(list(re.finditer(rb"<[^<>]+>", xml)))
        new = rng.choice([b"", found[0] * 2, b"<x/>"])
    parts[name] = xml[: found.start()] + new + xml[found.end() :]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for part, content in parts.items():
            archive.writestr(part, content)
    return buffer.getvalue()


def test_fuzzed_workbooks_never_raise(tmp_path: Path) -> None:
    """
    A fixed seed and a few hundred altered variants of one small workbook.
    Each must be read or refused with an error in the result, nothing else.
    """
    rng = random.Random(FUZZ_SEED)
    base = _fuzz_base(tmp_path)
    path = tmp_path / "fuzzed.xlsx"
    escaped = []
    refused = 0
    for index in range(FUZZ_VARIANTS):
        # Damage to the zip itself is nearly always caught by its checksums.
        alter = _alter_part if index % 4 else _alter_bytes
        path.write_bytes(alter(base, rng))
        try:
            with _time_limit(20):
                contents = read_workbook(path, [THINGS, CARD])
        except Exception as exc:  # any exception at all is the failure
            escaped.append(f"variant {index}: {type(exc).__name__}: {exc}")
        else:
            refused += not contents.sheets

    assert escaped == []
    # Both ends are reached: the variants are neither all broken nor all harmless.
    assert 50 < refused < FUZZ_VARIANTS - 50
