"""
Stage 19, block F, sub-step F7a: the OpeningHours, Categories, Services,
Specialists and WorkingHours sheets and the references between them
(docs/DECISIONS.md § Salon onboarding, § Scheduling, § Localization). No
database.

A few tests go through a real .xlsx file; the others build the reader's result
directly. The codes, limits and error texts are written out here, not read from
the code, so a changed one fails a test. Errors are compared as whole tuples,
so an extra error fails a test too.
"""

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from catalog.models import Service, ServiceCategory
from specialists.models import Specialist, SpecialistService, WorkingHours
from tenants.models import OpeningHours
from tenants.salon_import.salon_sheet import SALON_SHEET_SPEC, SalonSheet, parse_salon_sheet
from tenants.salon_import.tables import (
    FIELDS_NEVER_IMPORTED,
    FIELDS_SET_BY_CODE,
    TABLE_CODES,
    TABLE_SHEET_SPECS,
    Interval,
    SalonTables,
    SpecialistWeek,
    TableRow,
    parse_tables,
)
from tenants.salon_import.workbook import (
    WorkbookCell,
    WorkbookContents,
    WorkbookError,
    read_workbook,
)

LANGUAGES = ("en", "uk", "ka", "ru")
YES_NO = ("yes", "no")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

type Column = tuple[str, bool, object, tuple[str, ...], str | None]


def _texts(field: str, *, required: bool) -> list[Column]:
    return [(f"{field}_{language}", required, None, (), language) for language in LANGUAGES]


# Code, required, default, allowed values, language: every sheet, in its order.
# A required text is required in the enabled languages.
TABLES: dict[str, list[Column]] = {
    "OpeningHours": [
        ("weekday", True, None, DAYS, None),
        ("hours", True, None, (), None),
    ],
    "Categories": [
        ("key", True, None, (), None),
        *_texts("name", required=True),
        ("active", False, True, YES_NO, None),
    ],
    "Services": [
        ("key", True, None, (), None),
        ("category", True, None, (), None),
        *_texts("name", required=True),
        *_texts("description", required=False),
        ("duration_minutes", True, None, (), None),
        ("buffer_minutes", False, 0, (), None),
        ("price", True, None, (), None),
        ("specialists", True, None, (), None),
        ("active", False, True, YES_NO, None),
    ],
    "Specialists": [
        ("key", True, None, (), None),
        *_texts("name", required=True),
        *_texts("role", required=True),
        *_texts("bio", required=False),
        ("photo", False, "", (), None),
        ("photo_focus_x", False, 50, (), None),
        ("photo_focus_y", False, 50, (), None),
        ("active", False, True, YES_NO, None),
    ],
    "WorkingHours": [
        ("specialist", True, None, (), None),
        *((day, True, None, (), None) for day in DAYS),
    ],
}
CODES = {sheet: [code for code, *_ in columns] for sheet, columns in TABLES.items()}

type Row = dict[str, object]

WEEK: list[Row] = [{"weekday": day, "hours": "9:00-18:00"} for day in DAYS]
CATEGORY: Row = {"key": "nails", "name_ka": "ფრჩხილები"}
SERVICE: Row = {
    "key": "manicure",
    "category": "nails",
    "name_ka": "მანიკური",
    "duration_minutes": "60",
    "price": "50",
    "specialists": "anna",
}
SPECIALIST: Row = {"key": "anna", "name_ka": "ანა", "role_ka": "სტილისტი"}
SHIFTS: Row = {"specialist": "anna"} | dict.fromkeys(DAYS, "9:00-18:00")

MINIMAL: dict[str, list[Row]] = {
    "OpeningHours": WEEK,
    "Categories": [CATEGORY],
    "Services": [SERVICE],
    "Specialists": [SPECIALIST],
    "WorkingHours": [SHIFTS],
}

NINE_TO_SIX = Interval(dt.time(9), dt.time(18))
CATEGORY_VALUES: dict[str, object] = {
    "import_key": "nails",
    "name": {"ka": "ფრჩხილები"},
    "ordering": 0,
    "is_active": True,
}
SERVICE_VALUES: dict[str, object] = {
    "import_key": "manicure",
    "category": "nails",
    "name": {"ka": "მანიკური"},
    "description": {},
    "duration_minutes": 60,
    "buffer_minutes": 0,
    "price": Decimal(50),
    "specialists": ("anna",),
    "ordering": 0,
    "is_active": True,
}
SPECIALIST_VALUES: dict[str, object] = {
    "import_key": "anna",
    "name": {"ka": "ანა"},
    "role": {"ka": "სტილისტი"},
    "bio": {},
    "photo_focus_x": 50,
    "photo_focus_y": 50,
    "is_active": True,
}

EMPTY = "This field is required."
KEY = "Enter 1-50 lowercase letters (a-z), digits or single hyphens between them."
WEEKDAYS_LIST = f"Allowed values: {', '.join(DAYS)}."
YES_NO_LIST = "Allowed values: yes, no."
NOT_ENABLED = "This language is not in enabled_languages. Enable it, or empty this cell."
MISSING_TEXT = "This text is filled in for another language, so it is needed here too."
DURATION = "The duration must be at least 5 minutes and a multiple of 5."
WHOLE = "Enter a whole number, 0 or more."
PRICE = (
    "Enter a number from 0 to 99999999.99 with a decimal point and at most 2 decimal places, "
    "for example 45.50."
)
FOCUS = "Enter a whole number from 0 to 100, without %."
PHOTO_PATH = "Enter only the file name, without a folder. The photo lies next to the workbook."
PHOTO_TYPE = "The photo must be a .jpg, .jpeg, .png or .webp file."
OPENING_HOURS = "Enter the hours as 9:00-18:00, or off."
WORKING_HOURS = (
    "Enter the hours as 9:00-18:00, several intervals as 9:00-13:00, 14:00-18:00, or off."
)
ONE_INTERVAL = (
    "Enter one interval, from opening to closing. Breaks belong in the WorkingHours sheet."
)
NO_LINE = "This specialist has no line in the WorkingHours sheet."
INACTIVE_CATEGORY = 'The category "{}" is not active. Enter no here, or make the category active.'
NOBODY = (
    'No active specialist performs the service "{}". Enter no here, or add an active specialist.'
)
TOO_LONG = "The duration and the buffer together can be at most 24 hours (1440 minutes)."
ALL_OFF = "This specialist is active but has every day off, so clients cannot book a time."
NO_SERVICES = (
    "This specialist is active but no active service lists them, so clients cannot book a time."
)
SAME_NAME = (
    "The active specialist in row {} has exactly the same name, so clients cannot tell them apart "
    "on the site and in emails. Add a surname or an initial."
)
CLOSED = "The salon is closed on every day of the week."
NO_PHOTO = (
    "The focus points have no effect without a photo. "
    "Enter its file name here, or empty the focus points."
)
HIDDEN_IN_REFERENCE = (
    'The cell holds an invisible character. Without it, this is the key "{}" of the {} sheet. '
    "Empty the cell and type its text again."
)
HIDDEN_IN_KEY = "The key holds an invisible character. Empty the cell and type the key again."
HIDDEN_IN_PHOTO = (
    "The file name holds an invisible character. Empty the cell and type the name again."
)

# A cell the reader has already refused.
REFUSED = object()


# --- helpers ---------------------------------------------------------------------------


def _contents(sheets: dict[str, list[Row]]) -> WorkbookContents:
    """What the reader returns for ``sheets``, data from row 3 on."""
    read = {}
    for sheet, rows in sheets.items():
        lines = []
        for number, row in enumerate(rows, start=3):
            assert set(row) <= set(CODES[sheet])
            line = {}
            for position, code in enumerate(CODES[sheet], start=1):
                value = row.get(code)
                refused = value is REFUSED
                assert refused or value is None or isinstance(value, str | Decimal)
                line[code] = WorkbookCell(
                    None if refused else value,  # type: ignore[arg-type]
                    number,
                    get_column_letter(position),
                    refused,
                )
            lines.append(line)
        read[sheet] = tuple(lines)
    return WorkbookContents(read, ())


def _salon(*languages: str) -> SalonSheet:
    """The parsed Salon sheet; without ``languages`` its enabled_languages was wrong."""
    return SalonSheet({"enabled_languages": list(languages)} if languages else {}, {}, ())


def _parse(*languages: str, **sheets: list[Row]) -> SalonTables:
    """The minimal valid workbook with whole ``sheets`` replaced; Georgian only by default."""
    return parse_tables(_contents(MINIMAL | sheets), _salon(*(languages or ("ka",))))


def _error(code: str, message: str, sheet: str, row: int | None, on: str) -> WorkbookError:
    """An error on the cell of the column ``on``."""
    column = get_column_letter(CODES[sheet].index(on) + 1)
    return WorkbookError(code=code, message=message, sheet=sheet, row=row, column=column)


def _typed(values: dict[str, object]) -> dict[str, tuple[type, object]]:
    """With the types, since 1 == True and 50 == Decimal(50)."""
    return {field: (type(value), value) for field, value in values.items()}


def _assert_values(rows: tuple[TableRow, ...], *expected: dict[str, object]) -> None:
    assert [_typed(row.values) for row in rows] == [_typed(values) for values in expected]


def _without(values: dict[str, object], *fields: str) -> dict[str, object]:
    assert set(fields) <= set(values)
    return {field: value for field, value in values.items() if field not in fields}


def _save(tmp_path: Path, sheets: dict[str, list[Row]], salon: Row | None = None) -> Path:
    """A real workbook, with the explanation row the template has."""
    book = Workbook()
    book.remove(book.worksheets[0])
    if salon is not None:
        page = book.create_sheet("Salon")
        for code in SALON_SHEET_SPEC.codes:
            page.append((code, "What it is", salon.get(code)))
    for sheet, rows in sheets.items():
        page = book.create_sheet(sheet)
        page.append(CODES[sheet])
        page.append(["# What it is"] * len(CODES[sheet]))
        for row in rows:
            page.append([row.get(code) for code in CODES[sheet]])
    book.save(tmp_path / "salon.xlsx")
    return tmp_path / "salon.xlsx"


# --- the whole workbook ----------------------------------------------------------------


def test_full_workbook_from_a_real_file(tmp_path: Path) -> None:
    path = _save(
        tmp_path,
        {
            "OpeningHours": [
                *({"weekday": day, "hours": "9:00-20:00"} for day in DAYS[:5]),
                {"weekday": "saturday", "hours": "10:30 – 16:00"},
                {"weekday": "sunday", "hours": "off"},
            ],
            "Categories": [
                {"key": "nails", "name_ka": "ფრჩხილები", "name_en": "Nails", "active": "yes"},
                {"key": "hair", "name_ka": "თმა", "name_en": "Hair", "active": "no"},
            ],
            "Services": [
                {
                    "key": "haircut",
                    "category": "hair",
                    "name_ka": "შეჭრა",
                    "name_en": "Haircut",
                    "duration_minutes": 45,
                    "price": 0,
                    "specialists": "maria",
                    "active": "no",
                },
                {
                    "key": "manicure",
                    "category": "nails",
                    "name_ka": "მანიკური",
                    "name_en": "Manicure",
                    "description_ka": "გელით",
                    "description_en": "With gel",
                    "duration_minutes": "90",
                    "buffer_minutes": 15,
                    "price": 49.9,
                    "specialists": "maria, anna",
                },
            ],
            "Specialists": [
                {
                    "key": "anna",
                    "name_ka": "ანა",
                    "name_en": "Anna",
                    "role_ka": "ნეილის ოსტატი",
                    "role_en": "Nail artist",
                    "bio_ka": "ათი წელი",
                    "bio_en": "Ten years",
                    "photo": "anna.jpg",
                    "photo_focus_x": 40,
                    "photo_focus_y": "20",
                },
                {
                    "key": "maria",
                    "name_ka": "მარია",
                    "name_en": "Maria",
                    "role_ka": "სტილისტი",
                    "role_en": "Stylist",
                    "active": "no",
                },
            ],
            "WorkingHours": [
                {"specialist": "maria"} | dict.fromkeys(DAYS, "off"),
                {"specialist": "anna", "monday": "9:00-13:00, 14:00-18:00"}
                | dict.fromkeys(DAYS[1:6], "10:30-16:00")
                | {"sunday": "off"},
            ],
        },
    )

    contents = read_workbook(path, TABLE_SHEET_SPECS)
    tables = parse_tables(contents, _salon("ka", "en"))

    assert contents.errors == ()
    assert tables.errors == ()
    assert tables.opening_hours == {
        **dict.fromkeys(range(5), Interval(dt.time(9), dt.time(20))),
        5: Interval(dt.time(10, 30), dt.time(16)),
        6: None,
    }
    _assert_values(
        tables.categories,
        {
            "import_key": "nails",
            "name": {"ka": "ფრჩხილები", "en": "Nails"},
            "ordering": 0,
            "is_active": True,
        },
        {
            "import_key": "hair",
            "name": {"ka": "თმა", "en": "Hair"},
            "ordering": 1,
            "is_active": False,
        },
    )
    _assert_values(
        tables.services,
        {
            "import_key": "haircut",
            "category": "hair",
            "name": {"ka": "შეჭრა", "en": "Haircut"},
            "description": {},
            "duration_minutes": 45,
            "buffer_minutes": 0,
            "price": Decimal(0),
            "specialists": ("maria",),
            "ordering": 0,
            "is_active": False,
        },
        {
            "import_key": "manicure",
            "category": "nails",
            "name": {"ka": "მანიკური", "en": "Manicure"},
            "description": {"ka": "გელით", "en": "With gel"},
            "duration_minutes": 90,
            "buffer_minutes": 15,
            "price": Decimal("49.9"),
            "specialists": ("maria", "anna"),
            "ordering": 1,
            "is_active": True,
        },
    )
    _assert_values(
        tables.specialists,
        {
            "import_key": "anna",
            "name": {"ka": "ანა", "en": "Anna"},
            "role": {"ka": "ნეილის ოსტატი", "en": "Nail artist"},
            "bio": {"ka": "ათი წელი", "en": "Ten years"},
            "photo_focus_x": 40,
            "photo_focus_y": 20,
            "is_active": True,
        },
        {
            "import_key": "maria",
            "name": {"ka": "მარია", "en": "Maria"},
            "role": {"ka": "სტილისტი", "en": "Stylist"},
            "bio": {},
            "photo_focus_x": 50,
            "photo_focus_y": 50,
            "is_active": False,
        },
    )
    assert [row.photos for row in tables.specialists] == [{"photo": "anna.jpg"}, {"photo": ""}]
    split_shift = (
        Interval(dt.time(9), dt.time(13)),
        Interval(dt.time(14), dt.time(18)),
    )
    assert tables.working_hours == (
        SpecialistWeek(3, "maria", dict.fromkeys(range(7), ())),
        SpecialistWeek(
            4,
            "anna",
            {
                0: split_shift,
                **dict.fromkeys(range(1, 6), (Interval(dt.time(10, 30), dt.time(16)),)),
                6: (),
            },
        ),
    )


def test_minimal_workbook_gives_the_defaults() -> None:
    tables = _parse()

    assert tables.errors == ()
    assert tables.opening_hours == dict.fromkeys(range(7), NINE_TO_SIX)
    _assert_values(tables.categories, CATEGORY_VALUES)
    _assert_values(tables.services, SERVICE_VALUES)
    _assert_values(tables.specialists, SPECIALIST_VALUES)
    assert [row.photos for row in tables.specialists] == [{"photo": ""}]
    assert tables.working_hours == (
        SpecialistWeek(3, "anna", dict.fromkeys(range(7), (NINE_TO_SIX,))),
    )


def test_code_tables() -> None:
    tables = {
        sheet: [
            (code.code, code.required, code.default, code.allowed, code.language) for code in codes
        ]
        for sheet, codes in TABLE_CODES.items()
    }

    assert tables == TABLES
    # The order of the sheets, and 0 and 1 apart from False and True.
    assert repr(tables) == repr(TABLES)


def test_every_model_field_is_accounted_for() -> None:
    """A new field of these models fails here until a column fills it, the code
    sets it, or it is listed as never imported."""
    models = (OpeningHours, ServiceCategory, Service, Specialist, SpecialistService, WorkingHours)
    fields = {
        f"{model.__name__}.{field.name}"
        for model in models
        for field in model._meta.get_fields()
        if not field.auto_created or field.concrete
    }
    filled = {name for codes in TABLE_CODES.values() for code in codes for name in code.fields}

    assert FIELDS_SET_BY_CODE == {
        *(f"{model.__name__}.salon" for model in models),
        "ServiceCategory.ordering",
        "Service.ordering",
    }
    assert FIELDS_NEVER_IMPORTED == {
        *(
            f"{model.__name__}.{field}"
            for model in models
            for field in ("id", "created_at", "updated_at")
        ),
        "Specialist.photo_source_sha256",
    }
    # Sorted lists, not a union: a field in two of the groups fails too.
    assert sorted([*filled, *FIELDS_SET_BY_CODE, *FIELDS_NEVER_IMPORTED]) == sorted(fields)


def test_errors_come_in_workbook_order(tmp_path: Path) -> None:
    """The sheets and columns may stand in any order, so the file decides, not the template."""
    book = Workbook()
    book.remove(book.worksheets[0])
    sheets: dict[str, list[Row]] = MINIMAL | {
        "Categories": [CATEGORY | {"key": "Nails", "active": "TRUE"}, CATEGORY | {"key": None}],
        "Services": [SERVICE | {"category": "Nails", "price": "-1", "key": None}],
        "OpeningHours": WEEK[:6],
    }
    for sheet in reversed(sheets):
        page = book.create_sheet(sheet)
        codes = list(reversed(CODES[sheet]))
        page.append(codes)
        page.append(["# What it is"] * len(codes))
        for row in sheets[sheet]:
            page.append([row.get(code) for code in codes])
    book.save(tmp_path / "salon.xlsx")

    tables = parse_tables(read_workbook(tmp_path / "salon.xlsx", TABLE_SHEET_SPECS), _salon("ka"))

    assert [(error.sheet, error.row, error.column, error.code) for error in tables.errors] == [
        ("Services", 3, "C", "invalid_number"),
        ("Services", 3, "O", "required"),
        ("Categories", 3, "A", "not_allowed"),
        ("Categories", 3, "F", "invalid_key"),
        ("Categories", 4, "C", "duplicate_name"),
        ("Categories", 4, "F", "required"),
        ("OpeningHours", None, None, "missing_weekday"),
    ]


def test_row_order_becomes_ordering() -> None:
    """Counted over the filled rows, so a gap changes nothing. An inactive row and
    a row with an error keep their place."""
    names = ("ა", "ბ", "გ", "დ")
    keys = ("zeta", "Beta", "alpha", "beta")
    actives = (None, None, "no", None)
    rows: list[Row] = [
        {"key": key, "name_ka": name, "active": active}
        for key, name, active in zip(keys, names, actives, strict=True)
    ]
    rows.insert(1, {})

    tables = _parse(
        Categories=[*rows, CATEGORY],
        Services=[
            SERVICE | {"key": key, "name_ka": name}
            for key, name in zip(("b", "a"), names[:2], strict=True)
        ],
    )

    assert [(row.row, row.values["ordering"]) for row in tables.categories] == [
        (3, 0),
        (5, 1),
        (6, 2),
        (7, 3),
        (8, 4),
    ]
    assert [(row.values["import_key"], row.values["ordering"]) for row in tables.services] == [
        ("b", 0),
        ("a", 1),
    ]
    assert tables.errors == (_error("invalid_key", KEY, "Categories", 5, "key"),)


def test_what_the_reader_reported_is_not_reported_again() -> None:
    """A refused cell, a missing column and a missing sheet give no value and no
    error, also where another sheet refers to them."""
    contents = _contents(
        MINIMAL
        | {
            "Services": [
                SERVICE | {"price": REFUSED, "buffer_minutes": REFUSED, "specialists": REFUSED}
            ],
            "Specialists": [SPECIALIST | {"name_ka": REFUSED, "photo": REFUSED}],
            "WorkingHours": [SHIFTS | {"monday": REFUSED}],
        }
    )
    del contents.sheets["Categories"]
    for row in contents.sheets["Specialists"]:
        del row["active"]
    for row in contents.sheets["OpeningHours"]:
        del row["weekday"]

    tables = parse_tables(contents, _salon("ka"))

    assert tables.errors == ()
    assert tables.categories == ()
    assert tables.opening_hours == {}
    _assert_values(
        tables.services,
        _without(SERVICE_VALUES, "category", "price", "buffer_minutes", "specialists"),
    )
    _assert_values(tables.specialists, _without(SPECIALIST_VALUES, "name", "is_active"))
    assert [row.photos for row in tables.specialists] == [{}]
    assert tables.working_hours == (
        SpecialistWeek(3, "anna", dict.fromkeys(range(1, 7), (NINE_TO_SIX,))),
    )


# --- invisible characters --------------------------------------------------------------

# A zero-width space, a direction mark, a byte order mark, a soft hyphen, a
# word joiner; then a no-break space, a Hangul filler and an empty Braille cell.
INVISIBLE = "\u200b\u200e\ufeff\u00ad\u2060 \u00a0\u3164\u2800"


def test_text_of_invisible_characters_counts_as_empty_in_the_salon_sheet(tmp_path: Path) -> None:
    salon: Row = {
        "slug": "bella",
        "main_language": "ka",
        "enabled_languages": "ka",
        "name": INVISIBLE,
        "timezone": "Asia/Tbilisi",
        "currency": "GEL",
        "contact_email": "owner@example.com",
        "about_ka": INVISIBLE,
        "phone": "\u200b",
        "palette": INVISIBLE,
    }

    contents = read_workbook(_save(tmp_path, {}, salon), [SALON_SHEET_SPEC])
    sheet = parse_salon_sheet(contents)

    assert contents.errors == ()
    row = SALON_SHEET_SPEC.codes.index("name") + 1
    assert sheet.errors == (WorkbookError("required", EMPTY, "Salon", row, "C"),)
    assert (sheet.values["about"], sheet.values["phone"]) == ({}, "")
    assert sheet.values["palette"] == "bordo-cream"


def test_text_of_invisible_characters_counts_as_empty_in_the_tables(tmp_path: Path) -> None:
    """A row that holds nothing else is no row at all."""
    path = _save(
        tmp_path,
        MINIMAL
        | {
            "Categories": [{"key": INVISIBLE, "name_ka": "\u200b"}, CATEGORY],
            "Services": [SERVICE | {"name_ka": INVISIBLE, "description_ka": "\u200b"}],
            "WorkingHours": [SHIFTS | {"sunday": "\u200b"}],
        },
    )

    contents = read_workbook(path, TABLE_SHEET_SPECS)
    tables = parse_tables(contents, _salon("ka"))

    assert contents.errors == ()
    assert tables.errors == (
        _error("required", EMPTY, "Services", 3, "name_ka"),
        _error("required", EMPTY, "WorkingHours", 3, "sunday"),
    )
    _assert_values(tables.categories, CATEGORY_VALUES)
    _assert_values(tables.services, _without(SERVICE_VALUES, "name"))


def test_invisible_character_inside_an_ordinary_text_is_kept(tmp_path: Path) -> None:
    """Some scripts and emoji need them, so the text is stored as typed."""
    name = "\u200bნეილ\u200dარტი\u00ad 👩\u200d🎨\ufeff"
    path = _save(tmp_path, MINIMAL | {"Categories": [CATEGORY | {"name_ka": name}]})

    tables = parse_tables(read_workbook(path, TABLE_SHEET_SPECS), _salon("ka"))

    assert tables.errors == ()
    _assert_values(tables.categories, CATEGORY_VALUES | {"name": {"ka": name}})


def test_rare_invisible_characters_count_as_empty_too(tmp_path: Path) -> None:
    """The Mongolian variation selectors, and the first and last of the
    supplementary ones."""
    rare = "\u180b\u180c\u180d\u180f\U000e0100\U000e01ef"
    path = _save(tmp_path, MINIMAL | {"Services": [SERVICE | {"name_ka": rare}]})

    tables = parse_tables(read_workbook(path, TABLE_SHEET_SPECS), _salon("ka"))

    assert tables.errors == (_error("required", EMPTY, "Services", 3, "name_ka"),)


# --- keys ------------------------------------------------------------------------------


def test_empty_keys() -> None:
    tables = _parse(
        Categories=[CATEGORY | {"key": None}],
        Services=[SERVICE | {"key": None}],
        Specialists=[SPECIALIST | {"key": None}],
    )

    assert tables.errors == tuple(
        _error("required", EMPTY, sheet, 3, "key")
        for sheet in ("Categories", "Services", "Specialists")
    )
    _assert_values(tables.categories, _without(CATEGORY_VALUES, "import_key"))


def test_key_format() -> None:
    """The longest key, and one typed as a number, are fine."""
    good: list[object] = ["a" * 50, "nail-art-2", Decimal(7)]
    bad: list[object] = ["Nails", "nail_art", "nail--art", "-nails", "a" * 51, "nail\nart", "ნ"]
    rows: list[Row] = [
        {"key": key, "name_ka": f"სახელი {number}"}
        for number, key in enumerate([*good, *bad, "nails"])
    ]

    tables = _parse(Categories=rows)

    assert tables.errors == tuple(
        _error("invalid_key", KEY, "Categories", row, "key") for row in range(6, 13)
    )
    keys = [row.values.get("import_key") for row in tables.categories]
    assert keys == ["a" * 50, "nail-art-2", "7", *[None] * 7, "nails"]


def test_repeated_keys_name_both_rows() -> None:
    """The first row keeps the key, so the rows that refer to it are fine."""
    tables = _parse(
        Categories=[CATEGORY, CATEGORY | {"name_ka": "თმა"}, CATEGORY | {"name_ka": "წარბი"}],
        Services=[SERVICE, SERVICE | {"name_ka": "პედიკური"}],
        Specialists=[SPECIALIST, SPECIALIST | {"name_ka": "მარია"}],
    )

    message = "This key is already used in row 3."
    assert tables.errors == (
        _error("duplicate_key", message, "Categories", 4, "key"),
        _error("duplicate_key", message, "Categories", 5, "key"),
        _error("duplicate_key", message, "Services", 4, "key"),
        _error("duplicate_key", message, "Specialists", 4, "key"),
    )
    assert [row.values.get("import_key") for row in tables.categories] == ["nails", None, None]


def test_same_key_in_different_sheets() -> None:
    tables = _parse(
        Categories=[CATEGORY | {"key": "lashes"}],
        Services=[SERVICE | {"key": "lashes", "category": "lashes", "specialists": "lashes"}],
        Specialists=[SPECIALIST | {"key": "lashes"}],
        WorkingHours=[SHIFTS | {"specialist": "lashes"}],
    )

    assert tables.errors == ()
    _assert_values(
        tables.services,
        SERVICE_VALUES | {"import_key": "lashes", "category": "lashes", "specialists": ("lashes",)},
    )


# --- references ------------------------------------------------------------------------


def test_references_to_unknown_keys() -> None:
    """Each unknown key of a list is named. A key differs in letter case too, and
    a key of another sheet is unknown."""
    tables = _parse(
        Services=[SERVICE | {"category": "hair", "specialists": "Anna, anna, nails"}],
        WorkingHours=[SHIFTS, SHIFTS | {"specialist": "maria"}],
    )

    assert tables.errors == (
        _error("unknown_key", 'The Categories sheet has no key "hair".', "Services", 3, "category"),
        _error(
            "unknown_key",
            'The Specialists sheet has no key "Anna". Separate several keys with commas.',
            "Services",
            3,
            "specialists",
        ),
        _error(
            "unknown_key",
            'The Specialists sheet has no key "nails". Separate several keys with commas.',
            "Services",
            3,
            "specialists",
        ),
        _error(
            "unknown_key",
            'The Specialists sheet has no key "maria".',
            "WorkingHours",
            4,
            "specialist",
        ),
    )
    _assert_values(tables.services, _without(SERVICE_VALUES, "category", "specialists"))
    assert [week.specialist for week in tables.working_hours] == ["anna", None]


def test_reference_with_an_invisible_character() -> None:
    """The text says so only when the key exists without it, whatever the character is."""
    tables = _parse(
        Services=[
            SERVICE | {"category": "\u200bnails", "specialists": "an\u00adna, maria\ufe0f"},
            SERVICE | {"key": "gel", "name_ka": "გელი", "category": "hair\u200b"},
        ],
        WorkingHours=[SHIFTS, SHIFTS | {"specialist": "anna \u200e"}],
    )

    assert tables.errors == (
        _error(
            "unknown_key",
            HIDDEN_IN_REFERENCE.format("nails", "Categories"),
            "Services",
            3,
            "category",
        ),
        _error(
            "unknown_key",
            HIDDEN_IN_REFERENCE.format("anna", "Specialists"),
            "Services",
            3,
            "specialists",
        ),
        _error(
            "unknown_key",
            'The Specialists sheet has no key "maria\ufe0f". Separate several keys with commas.',
            "Services",
            3,
            "specialists",
        ),
        _error(
            "unknown_key",
            'The Categories sheet has no key "hair\u200b".',
            "Services",
            4,
            "category",
        ),
        _error(
            "unknown_key",
            HIDDEN_IN_REFERENCE.format("anna", "Specialists"),
            "WorkingHours",
            4,
            "specialist",
        ),
    )


def test_key_or_photo_name_with_an_invisible_character() -> None:
    """The text says so only when nothing else is wrong. One error, also when the
    references hold the same character."""
    tables = _parse(
        Categories=[
            CATEGORY | {"key": "nails\u200b"},
            CATEGORY | {"key": "Hair\u200b", "name_ka": "თმა"},
        ],
        Services=[SERVICE | {"category": "nails\u200b"}],
        Specialists=[
            SPECIALIST | {"photo": "anna.jpg\u200e"},
            SPECIALIST | {"key": "maria", "active": "no", "photo": "maria.gif\u200e"},
        ],
        WorkingHours=[SHIFTS, SHIFTS | {"specialist": "maria"}],
    )

    assert tables.errors == (
        _error("invalid_key", HIDDEN_IN_KEY, "Categories", 3, "key"),
        _error("invalid_key", KEY, "Categories", 4, "key"),
        _error("invalid_photo", HIDDEN_IN_PHOTO, "Specialists", 3, "photo"),
        _error("invalid_photo", PHOTO_TYPE, "Specialists", 4, "photo"),
    )


@pytest.mark.parametrize("specialists", [None, " , "], ids=["empty", "only_a_comma"])
def test_empty_references(specialists: str | None) -> None:
    tables = _parse(
        Services=[SERVICE | {"category": None, "specialists": specialists}],
        WorkingHours=[SHIFTS, SHIFTS | {"specialist": None}],
    )

    assert tables.errors == (
        _error("required", EMPTY, "Services", 3, "category"),
        _error("required", EMPTY, "Services", 3, "specialists"),
        _error("required", EMPTY, "WorkingHours", 4, "specialist"),
    )


def test_specialists_of_a_service_keep_their_order() -> None:
    """Spaces and an extra comma do not matter."""
    maria = SPECIALIST | {"key": "maria"}

    tables = _parse(
        Services=[SERVICE | {"specialists": "maria ,anna,"}],
        Specialists=[SPECIALIST, maria],
        WorkingHours=[SHIFTS, SHIFTS | {"specialist": "maria"}],
    )

    assert tables.errors == ()
    _assert_values(tables.services, SERVICE_VALUES | {"specialists": ("maria", "anna")})


def test_specialist_listed_twice_for_one_service() -> None:
    """One error, however often she is repeated."""
    tables = _parse(Services=[SERVICE | {"specialists": "anna, anna, anna"}])

    assert tables.errors == (
        _error(
            "listed_twice", 'The specialist "anna" is listed twice.', "Services", 3, "specialists"
        ),
    )
    _assert_values(tables.services, _without(SERVICE_VALUES, "specialists"))


@pytest.mark.parametrize(
    ("key", "code", "message"),
    [("Bad_Key", "invalid_key", KEY), (None, "required", EMPTY), (REFUSED, None, "")],
    ids=["invalid", "empty", "refused"],
)
def test_wrong_key_causes_no_errors_in_the_rows_that_refer_to_it(
    key: object, code: str | None, message: str
) -> None:
    """One mistake, one error: the other sheets name the row as its owner meant it."""
    reference = key if isinstance(key, str) else "meant-key"

    tables = _parse(
        Categories=[CATEGORY | {"key": key}],
        Services=[SERVICE | {"category": reference, "specialists": reference}],
        Specialists=[SPECIALIST | {"key": key}],
        WorkingHours=[SHIFTS | {"specialist": reference}],
    )

    assert tables.errors == (
        ()
        if code is None
        else (
            _error(code, message, "Categories", 3, "key"),
            _error(code, message, "Specialists", 3, "key"),
        )
    )
    _assert_values(tables.services, _without(SERVICE_VALUES, "category", "specialists"))
    assert [week.specialist for week in tables.working_hours] == [None]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (
            {"Specialists": [SPECIALIST | {"key": "Anna"}]},
            ("Specialists", 3, "invalid_key"),
        ),
        (
            # An invisible character behind the key.
            {"Categories": [CATEGORY | {"key": "nails\u200b"}]},
            ("Categories", 3, "invalid_key"),
        ),
        (
            {
                "Specialists": [SPECIALIST, SPECIALIST],
                "Services": [
                    SERVICE,
                    SERVICE | {"key": "gel", "name_ka": "გელი", "specialists": "anna, maria"},
                ],
                "WorkingHours": [SHIFTS, SHIFTS | {"specialist": "maria"}],
            },
            ("Specialists", 4, "duplicate_key"),
        ),
        (
            {
                "Categories": [CATEGORY, CATEGORY | {"name_ka": "თმა"}],
                "Services": [
                    SERVICE | {"key": key, "name_ka": key, "category": "hair"}
                    for key in ("cut", "dye")
                ],
            },
            ("Categories", 4, "duplicate_key"),
        ),
    ],
    ids=["capital", "invisible_character", "copied_specialist", "copied_category"],
)
def test_wrong_key_while_the_other_rows_use_the_right_one(
    changes: dict[str, list[Row]], expected: tuple[str, int, str]
) -> None:
    """The key the others name is missing only because of this one mistake."""
    tables = _parse(**changes)

    assert [(error.sheet, error.row, error.code) for error in tables.errors] == [expected]


# --- names and texts -------------------------------------------------------------------


def test_required_texts_in_every_enabled_language() -> None:
    """Every empty cell is named. A refused cell does hold a text."""
    tables = _parse(
        "ka",
        "en",
        Categories=[CATEGORY],
        Services=[SERVICE | {"name_ka": None}],
        Specialists=[SPECIALIST | {"name_en": REFUSED, "role_ka": None, "role_en": "Stylist"}],
    )

    assert tables.errors == (
        _error("required", EMPTY, "Categories", 3, "name_en"),
        _error("required", EMPTY, "Services", 3, "name_en"),
        _error("required", EMPTY, "Services", 3, "name_ka"),
        _error("required", EMPTY, "Specialists", 3, "role_ka"),
    )
    _assert_values(tables.categories, _without(CATEGORY_VALUES, "name"))
    _assert_values(tables.specialists, _without(SPECIALIST_VALUES, "name", "role"))


def test_optional_texts_in_all_enabled_languages_or_none() -> None:
    names: Row = {"name_en": "Name", "name_ru": "Имя", "role_en": "Stylist", "role_ru": "Стилист"}
    service_names = {code: text for code, text in names.items() if code.startswith("name")}

    tables = _parse(
        "ka",
        "en",
        "ru",
        Categories=[CATEGORY | service_names],
        Services=[SERVICE | service_names | {"description_en": "With gel"}],
        Specialists=[SPECIALIST | names | {"bio_ka": "ათი წელი", "bio_ru": REFUSED}],
    )

    assert tables.errors == (
        _error("missing_text", MISSING_TEXT, "Services", 3, "description_ka"),
        _error("missing_text", MISSING_TEXT, "Services", 3, "description_ru"),
        _error("missing_text", MISSING_TEXT, "Specialists", 3, "bio_en"),
    )
    assert "description" not in tables.services[0].values
    assert "bio" not in tables.specialists[0].values


def test_texts_in_a_language_that_is_not_enabled() -> None:
    """Not compared with each other either: the cells have to be emptied anyway."""
    tables = _parse(
        Categories=[
            CATEGORY | {"name_ru": "Ногти"},
            CATEGORY | {"key": "hair", "name_ka": "თმა", "name_ru": "Ногти"},
        ],
        Specialists=[SPECIALIST | {"role_en": "Stylist"}],
    )

    assert tables.errors == (
        _error("language_not_enabled", NOT_ENABLED, "Categories", 3, "name_ru"),
        _error("language_not_enabled", NOT_ENABLED, "Categories", 4, "name_ru"),
        _error("language_not_enabled", NOT_ENABLED, "Specialists", 3, "role_en"),
    )
    _assert_values(tables.specialists, _without(SPECIALIST_VALUES, "role"))


def test_wrong_enabled_languages_cause_no_errors_here() -> None:
    """Nothing is said about missing texts; what is wrong in any language still is."""
    contents = _contents(
        MINIMAL
        | {
            "Categories": [CATEGORY, CATEGORY | {"key": "hair"}, {"key": "brows"}],
            "Services": [SERVICE | {"description_en": "With gel", "description_ka": "ა" * 601}],
        }
    )

    tables = parse_tables(contents, _salon())

    assert tables.errors == (
        _error("duplicate_name", "This name is already used in row 3.", "Categories", 4, "name_ka"),
        _error(
            "too_long",
            "The text has 601 characters; at most 600 are allowed.",
            "Services",
            3,
            "description_ka",
        ),
    )
    _assert_values(tables.specialists, _without(SPECIALIST_VALUES, "name", "role"))
    assert [row.values.get("import_key") for row in tables.categories] == ["nails", "hair", "brows"]


def test_repeated_names_name_both_rows() -> None:
    """In any one language; an inactive row counts, as in the database."""
    tables = _parse(
        "ka",
        "en",
        Categories=[
            CATEGORY | {"name_en": "Nails", "active": "no"},
            {"key": "hair", "name_ka": "თმა", "name_en": "Hair"},
            {"key": "nail-art", "name_ka": "ნეილარტი", "name_en": "Nails"},
        ],
        Services=[
            SERVICE | {"name_en": "Manicure", "active": "no"},
            SERVICE | {"key": "gel", "name_en": "Gel manicure", "active": "no"},
        ],
        Specialists=[SPECIALIST | {"name_en": "Anna", "role_en": "Stylist"}],
    )

    message = "This name is already used in row 3."
    assert tables.errors == (
        _error("duplicate_name", message, "Categories", 5, "name_en"),
        _error("duplicate_name", message, "Services", 4, "name_ka"),
    )
    assert ["name" in row.values for row in tables.categories] == [True, True, False]


def test_names_that_the_database_keeps_apart() -> None:
    """It compares the exact text, each language on its own, and a category with
    categories only. Two specialists may share a name."""
    names = [
        ("Nails", "Nail"),
        ("nails", "Nails"),
        ("Caf\u00e9", "Cafe one"),
        ("Cafe\u0301", "Cafe two"),
    ]
    tables = _parse(
        "ka",
        "en",
        Categories=[
            {"key": f"key-{number}" if number else "nails", "name_ka": ka, "name_en": en}
            for number, (ka, en) in enumerate(names)
        ],
        Services=[SERVICE | {"name_ka": "Nails", "name_en": "Nails"}],
        Specialists=[
            SPECIALIST | {"key": key, "name_en": "Anna", "role_en": "Stylist"}
            for key in ("anna", "anna-2")
        ],
        WorkingHours=[SHIFTS, SHIFTS | {"specialist": "anna-2"}],
    )

    assert tables.errors == ()
    assert [row.values["name"] for row in tables.categories] == [
        {"ka": ka, "en": en} for ka, en in names
    ]


def _team(*names: tuple[str | None, str | None, object]) -> dict[str, list[Row]]:
    """Specialists given by their Georgian name, English name and "active", all listed
    in the service."""
    keys = [f"key-{number}" for number in range(len(names))]
    return {
        "Categories": [CATEGORY | {"name_en": "Nails"}],
        "Services": [SERVICE | {"name_en": "Manicure", "specialists": ", ".join(keys)}],
        "Specialists": [
            SPECIALIST
            | {"key": key, "name_ka": ka, "name_en": en, "role_en": "Stylist", "active": active}
            for key, (ka, en, active) in zip(keys, names, strict=True)
        ],
        "WorkingHours": [SHIFTS | {"specialist": key} for key in keys],
    }


def test_active_specialists_with_the_same_name_are_a_warning() -> None:
    """One per row, on its first such name. The exact text in one language counts, and
    only active specialists do."""
    team = _team(
        ("ანა", "Anna", "no"),
        ("ანა", "Anna", None),
        ("ანა", "Anna", "yes"),
        ("ანა", "Ann", None),
        # Another letter case, and the same text in another language.
        ("ანი", "anna", None),
        ("Anna", "Annie", None),
        ("მარია", "Ann", None),
        ("ანა", "Anna", "no"),
    )

    tables = _parse("ka", "en", **team)

    assert tables.errors == ()
    assert tables.warnings == (
        _error("same_name", SAME_NAME.format(4), "Specialists", 5, "name_en"),
        _error("same_name", SAME_NAME.format(4), "Specialists", 6, "name_ka"),
        _error("same_name", SAME_NAME.format(6), "Specialists", 9, "name_en"),
    )
    assert [row.values["name"] for row in tables.specialists[1:3]] == [
        {"ka": "ანა", "en": "Anna"}
    ] * 2


def test_no_warning_about_a_name_while_the_row_has_an_error() -> None:
    """In its key, "active" or name: a copied row is not finished yet."""
    team = _team(("ანა", "Anna", None), ("ანა", "Anna", None))
    first, second = team["Specialists"]
    changes: list[Row] = [
        {"key": "key-0"},
        {"key": None},
        {"active": "off"},
        {"name_en": None},
        {"name_en": REFUSED},
    ]

    parsed = [
        _parse("ka", "en", **team | {"Specialists": [first, second | change]}) for change in changes
    ]
    languages_wrong = parse_tables(_contents(MINIMAL | team), _salon())

    assert [([error.code for error in tables.errors], tables.warnings) for tables in parsed] == [
        (["duplicate_key"], ()),
        (["required"], ()),
        (["not_allowed"], ()),
        (["required"], ()),
        ([], ()),
    ]
    assert (languages_wrong.errors, languages_wrong.warnings) == ((), ())


def test_text_limits_are_in_characters() -> None:
    """Each Georgian letter takes three bytes."""
    longest = _parse(
        Services=[SERVICE | {"description_ka": "ა" * 600}],
        Specialists=[SPECIALIST | {"role_ka": "ბ" * 60}],
    )
    too_long = _parse(
        Services=[SERVICE | {"description_ka": "ა" * 601}],
        Specialists=[SPECIALIST | {"role_ka": "ბ" * 61}],
    )

    assert longest.errors == ()
    _assert_values(longest.services, SERVICE_VALUES | {"description": {"ka": "ა" * 600}})
    _assert_values(longest.specialists, SPECIALIST_VALUES | {"role": {"ka": "ბ" * 60}})
    assert [(error.code, error.message, error.sheet) for error in too_long.errors] == [
        ("too_long", "The text has 601 characters; at most 600 are allowed.", "Services"),
        ("too_long", "The text has 61 characters; at most 60 are allowed.", "Specialists"),
    ]


# --- active ----------------------------------------------------------------------------


def test_active_takes_yes_or_no() -> None:
    tables = _parse(
        Categories=[CATEGORY | {"active": "true"}],
        Services=[SERVICE | {"active": Decimal(1)}],
        Specialists=[SPECIALIST | {"active": "off"}],
    )

    assert tables.errors == tuple(
        _error("not_allowed", YES_NO_LIST, sheet, 3, "active")
        for sheet in ("Categories", "Services", "Specialists")
    )
    _assert_values(tables.categories, _without(CATEGORY_VALUES, "is_active"))


def test_inactive_rows_are_checked_like_any_other() -> None:
    """An inactive specialist needs a line in WorkingHours too."""
    tables = _parse(
        Categories=[CATEGORY, {"key": "hair", "active": "no"}],
        Services=[SERVICE | {"active": "no", "price": None, "specialists": "ana"}],
        Specialists=[
            SPECIALIST,
            SPECIALIST | {"key": "maria", "role_ka": None, "active": "no"},
        ],
    )

    assert tables.errors == (
        _error("required", EMPTY, "Categories", 4, "name_ka"),
        _error("required", EMPTY, "Services", 3, "price"),
        _error(
            "unknown_key",
            'The Specialists sheet has no key "ana". Separate several keys with commas.',
            "Services",
            3,
            "specialists",
        ),
        _error("missing_working_hours", NO_LINE, "Specialists", 4, "key"),
        _error("required", EMPTY, "Specialists", 4, "role_ka"),
    )


def test_active_service_in_an_inactive_category() -> None:
    """The site could not show it; an inactive service may stay there."""
    hair = {"key": "hair", "name_ka": "თმა", "active": "no"}
    cut = SERVICE | {"key": "cut", "name_ka": "შეჭრა", "category": "hair"}
    dye = SERVICE | {"key": "dye", "name_ka": "შეღებვა", "category": "hair", "active": "no"}

    tables = _parse(Categories=[CATEGORY, hair], Services=[SERVICE, cut, dye])

    assert tables.errors == (
        _error("inactive_category", INACTIVE_CATEGORY.format("hair"), "Services", 4, "active"),
    )
    assert [row.values.get("is_active") for row in tables.services] == [True, None, False]


def test_active_service_that_no_active_specialist_performs() -> None:
    """One active specialist is enough, and an inactive service needs none."""
    services = [
        SERVICE | {"key": key, "name_ka": key, "specialists": specialists, "active": active}
        for key, specialists, active in (
            ("lashes", "maria, nino", None),
            ("brows", "maria, anna", "yes"),
            ("facial", "maria", "no"),
        )
    ]
    specialists = [
        SPECIALIST,
        *(SPECIALIST | {"key": key, "active": "no"} for key in ("maria", "nino")),
    ]

    tables = _parse(
        Services=services,
        Specialists=specialists,
        WorkingHours=[SHIFTS | {"specialist": key} for key in ("anna", "maria", "nino")],
    )

    assert tables.errors == (
        _error("no_active_specialist", NOBODY.format("lashes"), "Services", 3, "active"),
    )
    assert [row.values.get("is_active") for row in tables.services] == [None, True, False]


def test_inactive_service_may_have_no_specialists() -> None:
    services = [
        SERVICE | {"key": key, "name_ka": key, "specialists": typed, "active": "no"}
        for key, typed in (("lashes", None), ("brows", " , "))
    ]

    tables = _parse(Services=services)

    assert tables.errors == ()
    assert [row.values["specialists"] for row in tables.services] == [(), ()]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (
            {"Categories": [CATEGORY | {"active": "off"}]},
            [("Categories", 3, "not_allowed")],
        ),
        (
            {"Specialists": [SPECIALIST | {"active": "off"}]},
            [("Specialists", 3, "not_allowed")],
        ),
        (
            {
                "Categories": [CATEGORY | {"key": "Nails", "active": "no"}],
                "Specialists": [SPECIALIST | {"key": "Anna", "active": "no"}],
                "Services": [SERVICE | {"category": "Nails", "specialists": "Anna"}],
                "WorkingHours": [SHIFTS | {"specialist": "Anna"}],
            },
            [("Categories", 3, "invalid_key"), ("Specialists", 3, "invalid_key")],
        ),
        (
            {
                "Categories": [CATEGORY | {"active": "no"}, CATEGORY | {"name_ka": "თმა"}],
                "Specialists": [SPECIALIST | {"active": "no"}, SPECIALIST],
            },
            [("Categories", 4, "duplicate_key"), ("Specialists", 4, "duplicate_key")],
        ),
        (
            {
                "Specialists": [SPECIALIST | {"active": "no"}],
                "Services": [SERVICE | {"specialists": "anna, maria"}],
            },
            [("Services", 3, "unknown_key")],
        ),
        (
            {
                "Specialists": [SPECIALIST | {"active": "no"}],
                "Services": [SERVICE | {"specialists": "anna, anna"}],
            },
            [("Services", 3, "listed_twice")],
        ),
        (
            {
                "Categories": [CATEGORY | {"active": "no"}],
                "Services": [SERVICE | {"active": "off", "specialists": None}],
            },
            [("Services", 3, "not_allowed")],
        ),
        (
            {
                "Categories": [CATEGORY | {"active": "no"}],
                "Specialists": [SPECIALIST | {"active": "no"}],
                "Services": [SERVICE | {"key": "Manicure"}],
            },
            [("Services", 3, "invalid_key")],
        ),
    ],
    ids=[
        "category_active",
        "specialist_active",
        "wrong_keys",
        "repeated_keys",
        "unknown_specialist",
        "listed_twice",
        "own_active",
        "own_key",
    ],
)
def test_only_the_original_mistake_is_reported(
    changes: dict[str, list[Row]], expected: list[tuple[str, int, str]]
) -> None:
    """Whether the service can be active is not said while a cell it depends on is wrong."""
    tables = _parse(**changes)

    assert [(error.sheet, error.row, error.code) for error in tables.errors] == expected


def test_yes_no_off_and_weekdays_in_any_letter_case() -> None:
    """Phones write the first letter as a capital."""
    tables = _parse(
        OpeningHours=[
            *({"weekday": day.capitalize(), "hours": "9:00-18:00"} for day in DAYS[:5]),
            {"weekday": "SATURDAY", "hours": "Off"},
            {"weekday": "sunday", "hours": "OFF"},
        ],
        Categories=[CATEGORY | {"active": "Yes"}],
        Services=[SERVICE | {"active": "YES"}],
        Specialists=[SPECIALIST, SPECIALIST | {"key": "maria", "active": "No"}],
        WorkingHours=[
            SHIFTS | {"saturday": "off", "sunday": "Off"},
            SHIFTS | {"specialist": "maria"},
        ],
    )

    assert tables.errors == ()
    assert tables.opening_hours == dict.fromkeys(range(5), NINE_TO_SIX) | {5: None, 6: None}
    _assert_values(tables.categories, CATEGORY_VALUES)
    assert [row.values["is_active"] for row in tables.specialists] == [True, False]
    assert tables.working_hours[0].days[6] == ()


def test_salon_switches_in_any_letter_case(tmp_path: Path) -> None:
    """Only the switches: a language code and a look value stay exact."""
    salon: Row = {
        "slug": "bella",
        "main_language": "Ka",
        "enabled_languages": "ka",
        "name": "Bella",
        "timezone": "Asia/Tbilisi",
        "currency": "GEL",
        "contact_email": "owner@example.com",
        "show_reviews": "No",
        "show_gallery": "Yes",
        "show_team": "NO",
        "button_shape": "Soft",
    }

    sheet = parse_salon_sheet(read_workbook(_save(tmp_path, {}, salon), [SALON_SHEET_SPEC]))

    rows = [SALON_SHEET_SPEC.codes.index(code) + 1 for code in ("main_language", "button_shape")]
    assert [(error.code, error.row) for error in sheet.errors] == [
        ("not_allowed", row) for row in rows
    ]
    switches = ("show_reviews", "show_gallery", "show_team")
    assert [sheet.values.get(name) for name in switches] == [False, True, False]


# --- empty sheets ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sheet", "item"),
    [("Categories", "category"), ("Services", "service"), ("Specialists", "specialist")],
)
def test_sheet_without_rows(sheet: str, item: str) -> None:
    """One error: nothing is said about the rows that refer to it."""
    tables = _parse(**{sheet: []})

    message = f"This sheet has no rows. Enter at least one {item}."
    assert tables.errors == (WorkbookError("empty_sheet", message, sheet),)


def test_working_hours_without_rows() -> None:
    """One error, not one for each specialist."""
    tables = _parse(
        Specialists=[SPECIALIST, SPECIALIST | {"key": "maria"}],
        WorkingHours=[],
    )

    message = "This sheet has no rows. Enter one line for each specialist."
    assert tables.errors == (WorkbookError("empty_sheet", message, "WorkingHours"),)


def test_salon_closed_on_every_day_is_a_warning() -> None:
    """About the sheet. One open day is enough; not while a day has an error or two lines."""
    closed: list[Row] = [{"weekday": day, "hours": "off"} for day in DAYS]
    # Nobody active, so no working hours are outside the opening hours.
    nobody: dict[str, list[Row]] = {
        "Services": [SERVICE | {"active": "no"}],
        "Specialists": [SPECIALIST | {"active": "no"}],
    }

    tables = _parse(OpeningHours=closed, **nobody)
    one_open_day = _parse(OpeningHours=[*closed[:6], WEEK[6]], **nobody)
    uncertain = [
        _parse(OpeningHours=[*closed[:6], {"weekday": "sunday", "hours": "9-18"}], **nobody),
        _parse(OpeningHours=[*closed, WEEK[0]], **nobody),
        _parse(OpeningHours=closed[:6], **nobody),
    ]

    assert tables.errors == ()
    assert tables.warnings == (WorkbookError("closed_every_day", CLOSED, "OpeningHours"),)
    assert (one_open_day.errors, one_open_day.warnings) == ((), ())
    assert [([error.code for error in parsed.errors], parsed.warnings) for parsed in uncertain] == [
        (["invalid_hours"], ()),
        (["duplicate_weekday"], ()),
        (["missing_weekday"], ()),
    ]


def test_rows_without_any_known_column_are_not_reported_again() -> None:
    """The reader has named the wrong codes, so these rows hold something unknown."""
    contents = _contents(MINIMAL)
    for rows in contents.sheets.values():
        for row in rows:
            row.clear()
    # The same with one sheet that can be read, and refers to the others.
    services = _contents(MINIMAL).sheets["Services"]
    readable = WorkbookContents(contents.sheets | {"Services": services}, ())

    tables = parse_tables(readable, _salon("ka"))

    assert parse_tables(contents, _salon("ka")).errors == ()
    assert tables.errors == ()
    _assert_values(tables.services, _without(SERVICE_VALUES, "category", "specialists"))


# --- numbers and photos ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("duration", "buffer", "price"),
    [("5", "0", "0"), ("65.0", "7", "99999999.99"), (Decimal(480), Decimal(15), Decimal("45.5"))],
    ids=["lowest", "highest_price", "typed_as_numbers"],
)
def test_service_numbers(duration: object, buffer: object, price: object) -> None:
    """The buffer has no 5-minute rule, as in the model."""
    row = SERVICE | {"duration_minutes": duration, "buffer_minutes": buffer, "price": price}

    tables = _parse(Services=[row])

    assert tables.errors == ()
    numbers: dict[str, object] = {
        "duration_minutes": int(Decimal(str(duration))),
        "buffer_minutes": int(Decimal(str(buffer))),
        "price": Decimal(str(price)),
    }
    _assert_values(tables.services, SERVICE_VALUES | numbers)


@pytest.mark.parametrize(
    ("duration", "buffer", "price"),
    [
        ("0", "-1", "-0.01"),
        ("62", Decimal("7.5"), "45.505"),
        # Whole numbers that the database columns cannot hold.
        ("2147483650", "2147483648", "100000000"),
        ("60 min", "1e1", "45,50"),
    ],
    ids=["too_low", "not_exact", "too_high", "not_a_number"],
)
def test_invalid_service_numbers(duration: object, buffer: object, price: object) -> None:
    row = SERVICE | {"duration_minutes": duration, "buffer_minutes": buffer, "price": price}

    tables = _parse(Services=[row])

    assert tables.errors == (
        _error("invalid_number", DURATION, "Services", 3, "duration_minutes"),
        _error("invalid_number", WHOLE, "Services", 3, "buffer_minutes"),
        _error("invalid_number", PRICE, "Services", 3, "price"),
    )
    _assert_values(
        tables.services, _without(SERVICE_VALUES, "duration_minutes", "buffer_minutes", "price")
    )


def test_service_takes_at_most_24_hours() -> None:
    """With its buffer. The larger of the two is the one to correct."""
    typed = (("1435", "5"), ("1440", None), ("1435", "6"), ("6000", None), ("60", "6000"))

    tables = _parse(
        Services=[
            SERVICE
            | {"key": f"s{number}", "name_ka": f"{number}"}
            | {"duration_minutes": duration, "buffer_minutes": buffer}
            for number, (duration, buffer) in enumerate(typed)
        ]
    )

    assert tables.errors == (
        _error("service_too_long", TOO_LONG, "Services", 5, "duration_minutes"),
        _error("service_too_long", TOO_LONG, "Services", 6, "duration_minutes"),
        _error("service_too_long", TOO_LONG, "Services", 7, "buffer_minutes"),
    )
    assert [row.values.get("duration_minutes") for row in tables.services] == [
        1435,
        1440,
        None,
        None,
        60,
    ]


def test_empty_duration_and_price() -> None:
    """Neither has a default to fall back on."""
    tables = _parse(Services=[SERVICE | {"duration_minutes": None, "price": None}])

    assert tables.errors == (
        _error("required", EMPTY, "Services", 3, "duration_minutes"),
        _error("required", EMPTY, "Services", 3, "price"),
    )


def test_focus_without_a_specialist_photo_is_a_warning() -> None:
    """One, on the photo cell. None while the photo or a focus point has an error."""
    x, y = "photo_focus_x", "photo_focus_y"
    rows: list[Row] = [
        {x: "20", y: "30"},
        {y: "50"},
        {},
        {x: "20", "photo": "anna.jpg"},
        {x: "20", "photo": "anna.gif"},
        {x: "20", "photo": REFUSED},
        {x: "20", y: "low"},
    ]
    keys = [f"anna-{number}" for number in range(len(rows))]

    tables = _parse(
        Services=[SERVICE | {"specialists": ", ".join(keys)}],
        Specialists=[
            SPECIALIST | {"key": key, "name_ka": key} | row
            for key, row in zip(keys, rows, strict=True)
        ],
        WorkingHours=[SHIFTS | {"specialist": key} for key in keys],
    )

    assert tables.warnings == tuple(
        _error("focus_without_photo", NO_PHOTO, "Specialists", row, "photo") for row in (3, 4)
    )
    assert [(error.row, error.code) for error in tables.errors] == [
        (7, "invalid_photo"),
        (9, "invalid_number"),
    ]


def test_invalid_specialist_photo_and_focus() -> None:
    row = SPECIALIST | {"photo": "team/anna.jpg", "photo_focus_x": "101", "photo_focus_y": "-1"}

    tables = _parse(Specialists=[row])

    assert tables.errors == (
        _error("invalid_photo", PHOTO_PATH, "Specialists", 3, "photo"),
        _error("invalid_number", FOCUS, "Specialists", 3, "photo_focus_x"),
        _error("invalid_number", FOCUS, "Specialists", 3, "photo_focus_y"),
    )
    assert tables.specialists[0].photos == {}


# --- opening hours ---------------------------------------------------------------------


def test_missing_weekdays_are_one_error() -> None:
    """About the sheet, not one of its cells; an empty sheet lacks all seven."""
    tables = _parse(OpeningHours=[WEEK[2], *WEEK[4:]])
    nothing = _parse(OpeningHours=[])

    message = "There is no line for: {}. Enter off for a closed day."
    assert tables.errors == (
        WorkbookError(
            "missing_weekday", message.format("monday, tuesday, thursday"), "OpeningHours"
        ),
    )
    assert tables.opening_hours == dict.fromkeys((2, 4, 5, 6), NINE_TO_SIX)
    assert nothing.errors == (
        WorkbookError("missing_weekday", message.format(", ".join(DAYS)), "OpeningHours"),
    )


def test_repeated_weekday_names_both_rows() -> None:
    """The first line counts."""
    tables = _parse(OpeningHours=[*WEEK, {"weekday": "tuesday", "hours": "off"}])

    message = "This weekday is already in row 4."
    assert tables.errors == (_error("duplicate_weekday", message, "OpeningHours", 10, "weekday"),)
    assert tables.opening_hours == dict.fromkeys(range(7), NINE_TO_SIX)


@pytest.mark.parametrize(
    ("weekday", "code", "message"),
    [("fri", "not_allowed", WEEKDAYS_LIST), (None, "required", EMPTY), (REFUSED, None, "")],
    ids=["unknown", "empty", "refused"],
)
def test_wrong_weekday_is_not_reported_as_missing_too(
    weekday: object, code: str | None, message: str
) -> None:
    tables = _parse(OpeningHours=[*WEEK[:4], WEEK[4] | {"weekday": weekday}, *WEEK[5:]])

    assert tables.errors == (
        () if code is None else (_error(code, message, "OpeningHours", 7, "weekday"),)
    )
    assert tables.opening_hours == dict.fromkeys((0, 1, 2, 3, 5, 6), NINE_TO_SIX)


def test_wrong_opening_hours() -> None:
    """An empty day is not a day off, and there is no closing past midnight."""
    typed = (None, "18:00-9:00", "9:00-9:00", "22:00-2:00", "9:00-13:00, 14:00-18:00", "no", "off")
    week: list[Row] = [
        {"weekday": day, "hours": hours} for day, hours in zip(DAYS, typed, strict=True)
    ]

    tables = _parse(OpeningHours=week, WorkingHours=[SHIFTS | {"sunday": "off"}])

    order = "In {} the end is not later than the start. Hours past midnight are not supported."
    expected = [
        ("required", EMPTY),
        ("reversed_hours", order.format("18:00-09:00")),
        ("reversed_hours", order.format("09:00-09:00")),
        ("reversed_hours", order.format("22:00-02:00")),
        ("several_intervals", ONE_INTERVAL),
        ("invalid_hours", OPENING_HOURS),
    ]
    assert tables.errors == tuple(
        _error(code, message, "OpeningHours", row, "hours")
        for row, (code, message) in enumerate(expected, start=3)
    )
    assert tables.opening_hours == {6: None}


# --- working hours ---------------------------------------------------------------------


def test_several_intervals_come_in_time_order() -> None:
    """With a gap of one minute they are still two."""
    line = SHIFTS | {"monday": "18:00-20:00, 9:00-12:59,13:00-17:00", "tuesday": "off"}

    tables = _parse(
        OpeningHours=[WEEK[0] | {"hours": "9:00-20:00"}, *WEEK[1:]], WorkingHours=[line]
    )

    assert tables.errors == ()
    monday = (
        Interval(dt.time(9), dt.time(12, 59)),
        Interval(dt.time(13), dt.time(17)),
        Interval(dt.time(18), dt.time(20)),
    )
    days = {0: monday, 1: ()} | dict.fromkeys(range(2, 7), (NINE_TO_SIX,))
    assert tables.working_hours == (SpecialistWeek(3, "anna", days),)


def test_wrong_working_hours() -> None:
    """One error per day."""
    typed = (
        None,
        "9:00-13:00, 18:00-14:00",
        "12:00-18:00, 9:00-13:00",
        "9:00-18:00, 12:00-13:00",
        "13:00-18:00, 9:00-13:00",
        "off, 9:00-18:00",
        "9:00-18:00",
    )

    tables = _parse(WorkingHours=[{"specialist": "anna"} | dict(zip(DAYS, typed, strict=True))])

    expected = [
        ("required", EMPTY),
        (
            "reversed_hours",
            "In 18:00-14:00 the end is not later than the start. "
            "Hours past midnight are not supported.",
        ),
        ("overlapping_hours", "The intervals 09:00-13:00 and 12:00-18:00 overlap."),
        ("overlapping_hours", "The intervals 09:00-18:00 and 12:00-13:00 overlap."),
        (
            "touching_hours",
            "The interval 13:00-18:00 starts when 09:00-13:00 ends. Enter them as one interval.",
        ),
        ("invalid_hours", WORKING_HOURS),
    ]
    assert tables.errors == tuple(
        _error(code, message, "WorkingHours", 3, day)
        for day, (code, message) in zip(DAYS, expected, strict=False)
    )
    assert tables.working_hours == (SpecialistWeek(3, "anna", {6: (NINE_TO_SIX,)}),)


def test_second_line_for_a_specialist() -> None:
    tables = _parse(WorkingHours=[SHIFTS, SHIFTS | {"monday": "10:00-12:00"}])

    message = "This specialist already has a line in row 3."
    assert tables.errors == (
        _error("duplicate_specialist", message, "WorkingHours", 4, "specialist"),
    )
    assert [week.specialist for week in tables.working_hours] == ["anna", None]


def test_specialists_without_a_line() -> None:
    """Named in the Specialists sheet, each on her own row."""
    tables = _parse(
        Specialists=[SPECIALIST | {"key": key} for key in ("maria", "anna", "nino")],
    )

    assert tables.errors == (
        _error("missing_working_hours", NO_LINE, "Specialists", 3, "key"),
        _error("missing_working_hours", NO_LINE, "Specialists", 5, "key"),
    )


@pytest.mark.parametrize("typed", ["ana", None, REFUSED], ids=["unknown", "empty", "refused"])
def test_specialist_whose_line_is_misspelled_is_not_reported_as_missing(typed: object) -> None:
    """The line that names nobody may be hers, so only that line is an error."""
    tables = _parse(WorkingHours=[SHIFTS | {"specialist": typed}])

    assert [(error.sheet, error.code) for error in tables.errors] == {
        "ana": [("WorkingHours", "unknown_key")],
        None: [("WorkingHours", "required")],
        REFUSED: [],
    }[typed]
    assert tables.working_hours == (
        SpecialistWeek(3, None, dict.fromkeys(range(7), (NINE_TO_SIX,))),
    )


def test_active_specialist_with_every_day_off_is_a_warning() -> None:
    """She may be on a long leave. Not for an inactive one, nor for one with a working day."""
    off: Row = dict.fromkeys(DAYS, "off")
    keys = ("anna", "maria", "nino", "lali")

    tables = _parse(
        Services=[SERVICE | {"specialists": "anna, nino, lali"}],
        Specialists=[
            SPECIALIST | {"key": key, "name_ka": key, "active": active}
            for key, active in zip(keys, (None, "no", "yes", "yes"), strict=True)
        ],
        WorkingHours=[
            {"specialist": "lali"} | off,
            {"specialist": "maria"} | off,
            {"specialist": "nino"} | off | {"sunday": "9:00-18:00"},
            {"specialist": "anna"} | off,
        ],
    )

    assert tables.errors == ()
    assert tables.warnings == (
        _error("every_day_off", ALL_OFF, "WorkingHours", 3, "specialist"),
        _error("every_day_off", ALL_OFF, "WorkingHours", 6, "specialist"),
    )
    assert _parse().warnings == ()


def test_active_specialist_without_services_is_a_warning() -> None:
    """Not for an inactive one, nor while a row that may name her has an error."""
    team: dict[str, list[Row]] = {
        "Specialists": [
            SPECIALIST | {"key": key, "name_ka": key, "active": active}
            for key, active in (("anna", None), ("maria", None), ("nino", "no"))
        ],
        "WorkingHours": [SHIFTS | {"specialist": key} for key in ("anna", "maria", "nino")],
    }
    lashes = SERVICE | {"key": "lashes", "name_ka": "წამწამი"}
    copied = [*team["Specialists"][:2], *team["Specialists"][1:]]

    tables = _parse(**team)
    uncertain = [
        _parse(**team | {"Services": [SERVICE, lashes | {"specialists": "mary"}]}),
        _parse(**team | {"Services": [SERVICE, lashes | {"specialists": None}]}),
        _parse(**team | {"Services": []}),
        _parse(**team | {"Specialists": copied}),
    ]

    assert tables.errors == ()
    assert tables.warnings == (_error("no_services", NO_SERVICES, "Specialists", 4, "key"),)
    assert [([error.code for error in parsed.errors], parsed.warnings) for parsed in uncertain] == [
        (["unknown_key"], ()),
        (["required"], ()),
        (["empty_sheet"], ()),
        (["duplicate_key"], ()),
    ]


def test_active_specialist_whose_services_are_all_inactive_is_a_warning() -> None:
    """Not while a service that lists them may be active."""
    keys = ("anna", "maria", "nino")
    services = (("a", "anna, maria", "no"), ("b", "maria", "no"), ("c", "anna", None))

    tables = _parse(
        Services=[
            SERVICE | {"key": key, "name_ka": key, "specialists": specialists, "active": active}
            for key, specialists, active in (*services, ("d", "nino", "TRUE"))
        ],
        Specialists=[SPECIALIST | {"key": key, "name_ka": key} for key in keys],
        WorkingHours=[SHIFTS | {"specialist": key} for key in keys],
    )

    assert tables.errors == (_error("not_allowed", YES_NO_LIST, "Services", 6, "active"),)
    assert tables.warnings == (_error("no_services", NO_SERVICES, "Specialists", 4, "key"),)


def test_no_warning_while_the_line_or_the_specialist_has_an_error() -> None:
    off: Row = {"specialist": "anna"} | dict.fromkeys(DAYS, "off")
    changes: list[dict[str, list[Row]]] = [
        {"WorkingHours": [off | {"monday": "9-18"}]},
        {"WorkingHours": [off, SHIFTS]},
        {"WorkingHours": [off], "Specialists": [SPECIALIST | {"active": "off"}]},
        {"WorkingHours": [off], "Specialists": [SPECIALIST, SPECIALIST | {"active": "no"}]},
    ]

    parsed = [_parse(**change) for change in changes]

    assert [([error.code for error in tables.errors], tables.warnings) for tables in parsed] == [
        (["invalid_hours"], ()),
        (["duplicate_specialist"], ()),
        (["not_allowed"], ()),
        (["duplicate_key"], ()),
    ]


# --- how hours are written -------------------------------------------------------------


ACCEPTED_SPELLINGS = (
    "9:00-18:00",
    "09:00-18:00",
    "9:00 - 18:00",
    # No-break spaces and an en dash, then an em dash.
    "9:00\u00a0\u2013\u00a018:00",
    "9:00\u201418:00",
)

REFUSED_SPELLINGS = (
    "9-18",
    "9.00-18.00",
    "9:0-18:00",
    "9:00",
    "9:00-18:00-20:00",
    "9:00-24:00",
    "9:60-18:00",
    "9:00-18:00:00",
    "9:00 AM-6:00 PM",
    "9:00 to 18:00",
    "9:00--18:00",
    "9:00-\n18:00",
    "9:00-13:00 14:00-18:00",
    "9:00-13:00; 14:00-18:00",
    "9:00-18:00,",
    # Arabic digits, which int() would take.
    "\u0669:\u0660\u0660-\u0661\u0668:\u0660\u0660",
    "closed",
    "-",
    # 9:00 as Excel stores it, in a cell without a time format.
    Decimal("0.375"),
)


def _parse_hours(opening: object, working: object) -> SalonTables:
    return _parse(
        OpeningHours=[WEEK[0] | {"hours": opening}, *WEEK[1:]],
        WorkingHours=[SHIFTS | {"monday": working}],
    )


def test_accepted_spellings() -> None:
    parsed = {
        typed: _parse(
            OpeningHours=[
                WEEK[0] | {"hours": typed},
                WEEK[1] | {"hours": "0:00-23:59"},
                *WEEK[2:],
            ],
            WorkingHours=[SHIFTS | {"tuesday": f"0:00-0:07 ,{typed}, 18:05-23:59"}],
        )
        for typed in ACCEPTED_SPELLINGS
    }

    intervals = (
        Interval(dt.time(0), dt.time(0, 7)),
        NINE_TO_SIX,
        Interval(dt.time(18, 5), dt.time(23, 59)),
    )
    assert {
        typed: (tables.errors, tables.opening_hours.get(0), tables.working_hours[0].days.get(1))
        for typed, tables in parsed.items()
        if tables.working_hours
    } == dict.fromkeys(ACCEPTED_SPELLINGS, ((), NINE_TO_SIX, intervals))


def test_refused_spellings() -> None:
    """Never guessed, and the day has no value."""
    parsed = {typed: _parse_hours(typed, typed) for typed in REFUSED_SPELLINGS}

    errors = (
        _error("invalid_hours", OPENING_HOURS, "OpeningHours", 3, "hours"),
        _error("invalid_hours", WORKING_HOURS, "WorkingHours", 3, "monday"),
    )
    assert {typed: tables.errors for typed, tables in parsed.items()} == dict.fromkeys(
        REFUSED_SPELLINGS, errors
    )
    assert not any(
        0 in tables.opening_hours or 0 in tables.working_hours[0].days for tables in parsed.values()
    )


def test_time_that_excel_converted_is_reported_once(tmp_path: Path) -> None:
    """By the reader, which refuses the cell; the day is then just unknown."""
    path = _save(
        tmp_path,
        MINIMAL
        | {
            "OpeningHours": [WEEK[0] | {"hours": dt.time(9)}, *WEEK[1:]],
            "WorkingHours": [SHIFTS | {"sunday": dt.time(9)}],
        },
    )

    contents = read_workbook(path, TABLE_SHEET_SPECS)
    tables = parse_tables(contents, _salon("ka"))

    assert [(error.code, error.sheet, error.row, error.column) for error in contents.errors] == [
        ("date_or_time", "OpeningHours", 3, "B"),
        ("date_or_time", "WorkingHours", 3, "H"),
    ]
    assert tables.errors == ()
    assert set(tables.opening_hours) == set(range(1, 7))
    assert [set(week.days) for week in tables.working_hours] == [set(range(6))]
