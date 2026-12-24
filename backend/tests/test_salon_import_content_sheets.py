"""
Stage 19, block F, sub-step F7b: the Gallery, FAQ and Starters sheets and the
references from Gallery to Services and Specialists (docs/DECISIONS.md § Salon
onboarding; § Salon look, "Gallery of works"; § AI assistant: backend, "Salon
data for the assistant"). No database.

What the shared cell rules accept is proved by the F7a tests; here only that
each column uses the right one. The codes, limits and error texts are written
out, not read from the code, so a changed one fails a test. Errors are compared
as whole tuples, so an extra error fails a test too.
"""

from pathlib import Path

import pytest
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from gallery.models import GalleryItem
from tenants.models import FAQItem, Salon
from tenants.salon_import.content_sheets import (
    CONTENT_CODES,
    CONTENT_SHEET_SPECS,
    FIELDS_NEVER_IMPORTED,
    FIELDS_SET_BY_CODE,
    SalonContent,
    parse_content,
)
from tenants.salon_import.salon_sheet import FIELDS_FROM_OTHER_SHEETS, SalonSheet
from tenants.salon_import.tables import TABLE_CODES, TABLE_SHEET_SPECS, TableRow, parse_tables
from tenants.salon_import.workbook import (
    WorkbookCell,
    WorkbookContents,
    WorkbookError,
    read_workbook,
)

LANGUAGES = ("en", "uk", "ka", "ru")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

type Column = tuple[str, bool, object, tuple[str, ...], str | None]
type Row = dict[str, object]

# Code, required, default, allowed values, language: every sheet, in its order.
SHEETS: dict[str, list[Column]] = {
    "Gallery": [
        ("key", True, None, (), None),
        ("service", True, None, (), None),
        ("specialist", False, None, (), None),
        ("photo", True, None, (), None),
        ("photo_focus_x", False, 50, (), None),
        ("photo_focus_y", False, 50, (), None),
        ("before_photo", False, "", (), None),
        ("before_photo_focus_x", False, 50, (), None),
        ("before_photo_focus_y", False, 50, (), None),
        ("show_on_home", False, False, ("yes", "no"), None),
    ],
    "FAQ": [
        ("question", True, None, (), None),
        ("answer", True, None, (), None),
    ],
    # Required in the enabled languages.
    "Starters": [(f"text_{language}", True, None, (), language) for language in LANGUAGES],
}
CODES = {sheet: [code.code for code in codes] for sheet, codes in TABLE_CODES.items()} | {
    sheet: [code for code, *_ in columns] for sheet, columns in SHEETS.items()
}

SERVICE: Row = {
    "key": "manicure",
    "category": "nails",
    "name_ka": "მანიკური",
    "name_en": "Manicure",
    "duration_minutes": "60",
    "price": "50",
    "specialists": "anna, maria",
}
# Only anna performs this one.
LASHES = SERVICE | {
    "key": "lashes",
    "name_ka": "წამწამი",
    "name_en": "Lashes",
    "specialists": "anna",
}
ANNA: Row = {
    "key": "anna",
    "name_ka": "ანა",
    "name_en": "Anna",
    "role_ka": "სტილისტი",
    "role_en": "Stylist",
}
MARIA = ANNA | {"key": "maria", "name_ka": "მარია", "name_en": "Maria"}
SHIFTS: Row = dict.fromkeys(DAYS, "9:00-18:00")

WORK: Row = {"key": "red-gel", "service": "manicure", "photo": "red.jpg"}
QUESTION: Row = {"question": "Can I pay by card?", "answer": "Yes."}

# Valid for "ka", and for "ka" with "en".
CATALOGUE: dict[str, list[Row]] = {
    "OpeningHours": [{"weekday": day, "hours": "9:00-18:00"} for day in DAYS],
    "Categories": [{"key": "nails", "name_ka": "ფრჩხილები", "name_en": "Nails"}],
    "Services": [SERVICE, LASHES],
    "Specialists": [ANNA, MARIA],
    "WorkingHours": [{"specialist": key} | SHIFTS for key in ("anna", "maria")],
}
EMPTY_SHEETS: dict[str, list[Row]] = {"Gallery": [], "FAQ": [], "Starters": []}

WORK_VALUES: dict[str, object] = {
    "import_key": "red-gel",
    "service": "manicure",
    "specialist": None,
    "photo_focus_x": 50,
    "photo_focus_y": 50,
    "before_photo_focus_x": 50,
    "before_photo_focus_y": 50,
    "show_on_home": False,
}

EMPTY = "This field is required."
KEY = "Enter 1-50 lowercase letters (a-z), digits or single hyphens between them."
FOCUS = "Enter a whole number from 0 to 100, without %."
PHOTO_PATH = "Enter only the file name, without a folder. The photo lies next to the workbook."
PHOTO_TYPE = "The photo must be a .jpg, .jpeg, .png or .webp file."
NOT_ENABLED = "This language is not in enabled_languages. Enable it, or empty this cell."
NO_BEFORE_PHOTO = (
    'The focus points have no effect without a "before" photo. '
    "Enter its file name here, or empty the focus points."
)
SAME_FILE = 'The main photo and the "before" photo of a work must be two different files.'
INACTIVE_ON_HOME = (
    'The service "{}" is not active, so on the home page this work has no booking button.'
)
NOT_PERFORMED = 'The Services sheet does not list the specialist "{}" for the service "{}".'
NOT_ENGLISH = (
    "This row has Cyrillic or Georgian letters. The assistant's FAQ is stored in English, "
    "so translate the row before the import."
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
                assert refused or value is None or isinstance(value, str)
                line[code] = WorkbookCell(
                    None if refused else value,  # type: ignore[arg-type]
                    number,
                    get_column_letter(position),
                    refused,
                )
            lines.append(line)
        read[sheet] = tuple(lines)
    return WorkbookContents(read, ())


def _parse_contents(contents: WorkbookContents, *languages: str) -> SalonContent:
    """Without ``languages`` the enabled_languages of the Salon sheet was wrong."""
    salon = SalonSheet({"enabled_languages": list(languages)} if languages else {}, {}, ())
    return parse_content(contents, salon, parse_tables(contents, salon))


def _parse(*languages: str, **sheets: list[Row]) -> SalonContent:
    """A valid catalogue without content, with whole ``sheets`` replaced; Georgian by default."""
    return _parse_contents(_contents(CATALOGUE | EMPTY_SHEETS | sheets), *(languages or ("ka",)))


def _error(code: str, message: str, sheet: str, row: int, on: str) -> WorkbookError:
    """An error on the cell of the column ``on``."""
    column = get_column_letter(CODES[sheet].index(on) + 1)
    return WorkbookError(code=code, message=message, sheet=sheet, row=row, column=column)


def _values(rows: tuple[TableRow, ...]) -> list[dict[str, tuple[type, object]]]:
    """With the types, since 0 == False."""
    return [_typed(row.values) for row in rows]


def _typed(values: dict[str, object]) -> dict[str, tuple[type, object]]:
    return {field: (type(value), value) for field, value in values.items()}


def _codes(content: SalonContent) -> list[str]:
    return [error.code for error in content.errors]


# --- the whole workbook ----------------------------------------------------------------


def test_full_workbook_from_a_real_file(tmp_path: Path) -> None:
    sheets: dict[str, list[Row]] = CATALOGUE | {
        "Gallery": [
            {
                "key": "red-gel",
                "service": "manicure",
                "specialist": "maria",
                "photo": "red.jpg",
                "photo_focus_x": 40,
                "photo_focus_y": "20",
                "before_photo": "red before.PNG",
                "before_photo_focus_x": "0",
                "before_photo_focus_y": 100,
                "show_on_home": "yes",
            },
            {"key": "long-lashes", "service": "lashes", "photo": "lashes.webp"},
        ],
        "FAQ": [
            {"question": "Can I pay by card?", "answer": "Yes.\nCash is fine too."},
            {"question": "Is there parking?", "answer": "Behind the house."},
        ],
        "Starters": [
            {"text_ka": "რა ღირს მანიკური?", "text_en": "How much is a manicure?"},
            {"text_ka": "სად ხართ?", "text_en": "Where are you?"},
        ],
    }
    book = Workbook()
    book.remove(book.worksheets[0])
    for sheet, rows in sheets.items():
        page = book.create_sheet(sheet)
        page.append(CODES[sheet])
        page.append(["# What it is"] * len(CODES[sheet]))
        for row in rows:
            page.append([row.get(code) for code in CODES[sheet]])
    book.save(tmp_path / "salon.xlsx")

    contents = read_workbook(tmp_path / "salon.xlsx", (*TABLE_SHEET_SPECS, *CONTENT_SHEET_SPECS))
    content = _parse_contents(contents, "ka", "en")

    assert contents.errors == ()
    assert (content.errors, content.warnings) == ((), ())
    assert _values(content.gallery) == [
        _typed(
            {
                "import_key": "red-gel",
                "service": "manicure",
                "specialist": "maria",
                "photo_focus_x": 40,
                "photo_focus_y": 20,
                "before_photo_focus_x": 0,
                "before_photo_focus_y": 100,
                "show_on_home": True,
            }
        ),
        _typed(WORK_VALUES | {"import_key": "long-lashes", "service": "lashes"}),
    ]
    assert [work.photos for work in content.gallery] == [
        {"photo": "red.jpg", "before_photo": "red before.PNG"},
        {"photo": "lashes.webp", "before_photo": ""},
    ]
    assert content.faq == (
        TableRow(
            3,
            {
                "question": "Can I pay by card?",
                "answer": "Yes.\nCash is fine too.",
                "ordering": 0,
            },
        ),
        TableRow(
            4, {"question": "Is there parking?", "answer": "Behind the house.", "ordering": 1}
        ),
    )
    assert content.starters == (
        {"ka": "რა ღირს მანიკური?", "en": "How much is a manicure?"},
        {"ka": "სად ხართ?", "en": "Where are you?"},
    )


def test_all_three_sheets_may_have_no_rows(tmp_path: Path) -> None:
    """The sheets themselves must be there: the reader reports a missing one."""
    book = Workbook()
    book.remove(book.worksheets[0])
    for sheet in SHEETS:
        page = book.create_sheet(sheet)
        page.append(CODES[sheet])
        page.append(["# What it is"] * len(CODES[sheet]))
    book.save(tmp_path / "salon.xlsx")
    contents = read_workbook(tmp_path / "salon.xlsx", CONTENT_SHEET_SPECS)

    assert contents == WorkbookContents(dict.fromkeys(SHEETS, ()), ())
    assert _parse() == SalonContent((), (), (), ())


def test_code_tables() -> None:
    sheets = {
        sheet: [
            (code.code, code.required, code.default, code.allowed, code.language) for code in codes
        ]
        for sheet, codes in CONTENT_CODES.items()
    }

    # The order of the sheets too, and 0 apart from False.
    assert repr(sheets) == repr(SHEETS)


def test_every_model_field_is_accounted_for() -> None:
    """A new field of these models fails here until a column fills it, the code
    sets it, or it is listed as never imported. The Salon sheet leaves the
    starters to another sheet (its own guard test); here that sheet fills them."""
    models = (GalleryItem, FAQItem)
    fields = {f"{model.__name__}.{field.name}" for model in models for field in model._meta.fields}
    filled = {name for codes in CONTENT_CODES.values() for code in codes for name in code.fields}
    from_salon = {f"{Salon.__name__}.{field}" for field in FIELDS_FROM_OTHER_SHEETS}

    assert {name for name in filled if name.startswith("Salon.")} == from_salon
    assert {name for code in CONTENT_CODES["Starters"] for name in code.fields} == from_salon
    assert FIELDS_SET_BY_CODE == {"GalleryItem.salon", "FAQItem.salon", "FAQItem.ordering"}
    assert FIELDS_NEVER_IMPORTED == {
        *(
            f"{model.__name__}.{field}"
            for model in models
            for field in ("id", "created_at", "updated_at")
        ),
        "GalleryItem.photo_source_sha256",
        "GalleryItem.before_photo_source_sha256",
        # Every question of the file is active.
        "FAQItem.is_active",
    }
    # Sorted lists, not a union: a field in two of the groups fails too.
    assert sorted([*(filled - from_salon), *FIELDS_SET_BY_CODE, *FIELDS_NEVER_IMPORTED]) == sorted(
        fields
    )


def test_what_the_reader_reported_is_not_reported_again() -> None:
    """A refused cell, a missing column and a missing sheet give no value and no error."""
    contents = _contents(
        CATALOGUE
        | {
            "Gallery": [
                WORK | {"service": REFUSED, "specialist": "maria", "photo": REFUSED},
                WORK
                | {"key": "blue", "specialist": REFUSED}
                | {"before_photo": REFUSED, "before_photo_focus_x": "20"},
            ],
            "Starters": [{"text_ka": REFUSED}],
        }
    )
    for row in contents.sheets["Gallery"]:
        del row["show_on_home"]

    content = _parse_contents(contents, "ka")

    assert content.errors == ()
    assert [set(WORK_VALUES) - set(work.values) for work in content.gallery] == [
        {"service", "show_on_home"},
        {"specialist", "show_on_home"},
    ]
    assert [work.photos for work in content.gallery] == [
        {"before_photo": ""},
        {"photo": "red.jpg"},
    ]
    assert (content.faq, content.starters) == ((), ())


def test_errors_and_warnings_come_in_workbook_order() -> None:
    """The file decides the order of the sheets and columns, not the template."""
    sheets: dict[str, list[Row]] = {
        "Starters": [{"text_en": "Hi"}],
        "FAQ": [QUESTION | {"answer": None}],
        "Gallery": [
            WORK | {"key": "Red", "service": "lashes", "specialist": "maria", "photo": None},
            WORK | {"service": "nails", "photo_focus_x": "50%"},
            WORK | {"key": "blue", "service": "lashes", "specialist": "maria", "photo": "blue.jpg"},
        ],
    }
    contents = _contents(sheets | CATALOGUE)

    content = _parse_contents(contents, "ka")

    assert [(error.sheet, error.row, error.column, error.code) for error in content.errors] == [
        ("Starters", 3, "A", "language_not_enabled"),
        ("Starters", 3, "C", "required"),
        ("FAQ", 3, "B", "required"),
        ("Gallery", 3, "A", "invalid_key"),
        ("Gallery", 3, "D", "required"),
        ("Gallery", 4, "B", "unknown_key"),
        ("Gallery", 4, "E", "invalid_number"),
    ]
    assert [warning.row for warning in content.warnings] == [3, 5]


# --- Gallery ---------------------------------------------------------------------------


def test_every_gallery_column_has_its_rule() -> None:
    content = _parse(
        Gallery=[
            {
                "key": "Red gel",
                "service": "pedicure",
                "specialist": "nino",
                "photo": "photos/red.jpg",
                "photo_focus_x": "101",
                "photo_focus_y": "-1",
                "before_photo": "red.gif",
                "before_photo_focus_x": "left",
                "before_photo_focus_y": "0.5",
                "show_on_home": "x",
            },
            {"show_on_home": "no"},
        ]
    )

    assert content.errors == (
        _error("invalid_key", KEY, "Gallery", 3, "key"),
        _error("unknown_key", 'The Services sheet has no key "pedicure".', "Gallery", 3, "service"),
        _error(
            "unknown_key", 'The Specialists sheet has no key "nino".', "Gallery", 3, "specialist"
        ),
        _error("invalid_photo", PHOTO_PATH, "Gallery", 3, "photo"),
        _error("invalid_number", FOCUS, "Gallery", 3, "photo_focus_x"),
        _error("invalid_number", FOCUS, "Gallery", 3, "photo_focus_y"),
        _error("invalid_photo", PHOTO_TYPE, "Gallery", 3, "before_photo"),
        _error("invalid_number", FOCUS, "Gallery", 3, "before_photo_focus_x"),
        _error("invalid_number", FOCUS, "Gallery", 3, "before_photo_focus_y"),
        _error("not_allowed", "Allowed values: yes, no.", "Gallery", 3, "show_on_home"),
        _error("required", EMPTY, "Gallery", 4, "key"),
        _error("required", EMPTY, "Gallery", 4, "service"),
        _error("required", EMPTY, "Gallery", 4, "photo"),
    )
    # The empty optional cells of row 4 give the defaults.
    assert _values(content.gallery) == [
        {},
        _typed(
            {
                field: value
                for field, value in WORK_VALUES.items()
                if field not in ("import_key", "service")
            }
        ),
    ]
    assert [work.photos for work in content.gallery] == [{}, {"before_photo": ""}]


def test_a_repeated_work_key_names_the_first_row() -> None:
    """A work may have the key of a service: keys are unique per sheet."""
    content = _parse(
        Gallery=[WORK | {"key": "manicure"}, WORK, WORK | {"photo": "blue.jpg"}, WORK],
    )

    message = "This key is already used in row 4."
    assert content.errors == (
        _error("duplicate_key", message, "Gallery", 5, "key"),
        _error("duplicate_key", message, "Gallery", 6, "key"),
    )


def test_focus_without_a_before_photo_is_a_warning() -> None:
    """One, on the photo cell. None while the photo or a focus point has an error."""
    x, y = "before_photo_focus_x", "before_photo_focus_y"
    rows: list[Row] = [
        {x: "20"},
        {x: "20", y: "30"},
        {y: "50"},
        {x: "20", "before_photo": "before.jpg"},
        {x: "20", "before_photo": "before.gif"},
        {x: "20", y: "low"},
    ]

    content = _parse(
        Gallery=[
            WORK | {"key": f"work-{number}", "photo": f"{number}.jpg"} | row
            for number, row in enumerate(rows)
        ]
    )

    assert content.warnings == tuple(
        _error("focus_without_photo", NO_BEFORE_PHOTO, "Gallery", row, "before_photo")
        for row in (3, 4, 5)
    )
    assert content.errors == (
        _error("invalid_photo", PHOTO_TYPE, "Gallery", 7, "before_photo"),
        _error("invalid_number", FOCUS, "Gallery", 8, y),
    )


def test_same_photo_in_two_works_is_a_warning() -> None:
    """Names the first row that uses the file, as main or "before" photo. The names
    are compared exactly, letter case included."""
    photos = [
        ("red.jpg", "bare.jpg"),
        ("blue.jpg", None),
        ("red.jpg", None),
        ("Red.jpg", "red.JPG"),
        ("green.jpg", "red.jpg"),
        ("bare.jpg", None),
        # A wrong name is no photo.
        ("red.gif", None),
        ("red.gif", None),
    ]

    content = _parse(
        Gallery=[
            WORK | {"key": f"work-{number}", "photo": photo, "before_photo": before}
            for number, (photo, before) in enumerate(photos)
        ]
    )

    message = "This photo is already used in row 3."
    assert content.warnings == (
        _error("repeated_photo", message, "Gallery", 5, "photo"),
        _error("repeated_photo", message, "Gallery", 7, "before_photo"),
        _error("repeated_photo", message, "Gallery", 8, "photo"),
    )
    assert [(error.row, error.code) for error in content.errors] == [
        (9, "invalid_photo"),
        (10, "invalid_photo"),
    ]


def test_same_file_as_main_and_before_photo_is_an_error() -> None:
    """One mistake, so no warning about the same file beside it."""
    content = _parse(
        Gallery=[
            WORK | {"before_photo": "red.jpg", "before_photo_focus_x": "20"},
            WORK | {"key": "blue", "photo": "blue.jpg", "before_photo": "Blue.jpg"},
        ]
    )

    assert content.errors == (_error("same_photo", SAME_FILE, "Gallery", 3, "before_photo"),)
    assert content.warnings == ()
    assert [work.photos for work in content.gallery] == [
        {"photo": "red.jpg"},
        {"photo": "blue.jpg", "before_photo": "Blue.jpg"},
    ]


def test_home_page_work_of_an_inactive_service_is_a_warning() -> None:
    """Not while it is not known whether the service is active."""
    rows: list[Row] = [
        WORK | {"key": f"work-{number}", "photo": f"{number}.jpg"} | row
        for number, row in enumerate(
            (
                {"service": "lashes", "show_on_home": "yes"},
                {"service": "lashes"},
                {"service": "manicure", "show_on_home": "yes"},
            )
        )
    ]
    off, unknown = LASHES | {"active": "no"}, LASHES | {"active": "TRUE"}

    content = _parse(Services=[SERVICE, off], Gallery=rows)
    uncertain = [
        _parse(Services=[SERVICE, unknown], Gallery=rows),
        _parse(Services=[SERVICE, off, LASHES], Gallery=rows),
    ]

    assert content.errors == ()
    assert content.warnings == (
        _error("inactive_on_home", INACTIVE_ON_HOME.format("lashes"), "Gallery", 3, "show_on_home"),
    )
    assert [(parsed.errors, parsed.warnings) for parsed in uncertain] == [((), ())] * 2


def test_show_on_home_in_any_letter_case() -> None:
    cells = ("yes", "Yes", "NO", None)

    content = _parse(
        Gallery=[
            WORK | {"key": f"work-{number}", "show_on_home": cell}
            for number, cell in enumerate(cells)
        ]
    )

    assert content.errors == ()
    assert [work.values["show_on_home"] for work in content.gallery] == [True, True, False, False]


def test_works_of_an_inactive_service_or_specialist_are_allowed() -> None:
    content = _parse(
        Services=[SERVICE, LASHES | {"active": "no"}],
        Specialists=[ANNA, MARIA | {"active": "no"}],
        Gallery=[
            WORK | {"service": "lashes", "specialist": "anna"},
            WORK | {"key": "b", "photo": "b.jpg", "service": "manicure", "specialist": "maria"},
        ],
    )

    assert (content.errors, content.warnings) == ((), ())
    assert [(work.values["service"], work.values["specialist"]) for work in content.gallery] == [
        ("lashes", "anna"),
        ("manicure", "maria"),
    ]


def test_at_most_six_works_on_the_home_page() -> None:
    """One error for the sheet; a row with another error counts too."""
    works: list[Row] = [
        WORK | {"key": f"work-{number}", "show_on_home": "yes"} for number in range(7)
    ]
    works.insert(2, WORK | {"show_on_home": "no"})

    six = _parse(Gallery=works[:7])
    seven = _parse(Gallery=[works[0] | {"photo": None}, *works[1:]])

    message = "At most 6 works can have yes in show_on_home. These rows have it: "
    assert (len(six.gallery), six.errors) == (7, ())
    assert seven.errors == (
        WorkbookError("too_many_on_home", message + "3, 4, 6, 7, 8, 9, 10.", "Gallery"),
        _error("required", EMPTY, "Gallery", 3, "photo"),
    )


def test_specialist_who_does_not_perform_the_service_is_a_warning() -> None:
    content = _parse(
        Gallery=[
            WORK | {"service": "lashes", "specialist": "maria"},
            WORK | {"key": "b", "photo": "b.jpg", "service": "lashes", "specialist": "anna"},
            WORK | {"key": "c", "photo": "c.jpg", "service": "lashes"},
        ]
    )

    assert content.errors == ()
    message = NOT_PERFORMED.format("maria", "lashes")
    assert content.warnings == (
        _error("service_not_performed", message, "Gallery", 3, "specialist"),
    )
    assert content.gallery[0].values["specialist"] == "maria"


def test_inactive_service_without_specialists_gives_no_warning() -> None:
    """Its specialists cell may be empty. One that lists others is still compared."""
    work = WORK | {"service": "lashes", "specialist": "maria"}

    empty, listed = (
        _parse(
            Services=[SERVICE, LASHES | {"active": "no", "specialists": specialists}],
            Gallery=[work],
        )
        for specialists in (None, "anna")
    )

    assert (empty.errors, empty.warnings) == ((), ())
    assert [item.values["specialist"] for item in empty.gallery] == ["maria"]
    assert [warning.code for warning in listed.warnings] == ["service_not_performed"]


def test_no_warning_while_a_reference_or_the_service_has_an_error() -> None:
    """Whether she performs it is known only when all of these are right."""
    work = WORK | {"service": "lashes", "specialist": "maria"}
    parsed = [
        _parse(Gallery=[work | {"service": "lash"}]),
        _parse(Gallery=[work | {"specialist": "mary"}]),
        # These errors belong to the Services and Specialists sheets.
        _parse(Gallery=[work], Services=[SERVICE, LASHES | {"specialists": "anna, mary"}]),
        _parse(Gallery=[work], Services=[SERVICE, LASHES, LASHES | {"specialists": "maria"}]),
        _parse(Gallery=[work], Specialists=[ANNA, MARIA, MARIA]),
    ]

    assert [(_codes(content), content.warnings) for content in parsed] == [
        (["unknown_key"], ()),
        (["unknown_key"], ()),
        ([], ()),
        ([], ()),
        ([], ()),
    ]
    assert [len(content.gallery) for content in parsed] == [1] * 5


@pytest.mark.parametrize(
    "catalogue",
    [
        {"Services": [SERVICE | {"key": "Manicure"}]},
        {"Services": [LASHES, LASHES]},
        {"Services": [SERVICE | {"key": None}]},
        {"Services": []},
        {"Specialists": [ANNA, MARIA | {"key": "maria\u200b"}]},
        {"Specialists": [ANNA, ANNA]},
        {"Specialists": [ANNA, MARIA | {"key": REFUSED}]},
    ],
    ids=[
        "wrong_service_key",
        "copied_service",
        "empty_service_key",
        "no_services",
        "invisible_character",
        "copied_specialist",
        "refused_specialist_key",
    ],
)
def test_a_mistake_in_another_sheet_is_not_reported_in_gallery(
    catalogue: dict[str, list[Row]],
) -> None:
    content = _parse(**catalogue, Gallery=[WORK | {"specialist": "maria", "photo": None}])

    assert content.errors == (_error("required", EMPTY, "Gallery", 3, "photo"),)
    assert content.warnings == ()


def _save_all(
    tmp_path: Path, *, without_marker: str = "", merged: tuple[str, str] = ("", "")
) -> Path:
    """A valid workbook with a work of maria. ``without_marker`` names the sheet whose
    explanation row was deleted, ``merged`` a sheet and the cells merged in it."""
    sheets = CATALOGUE | {
        "Gallery": [WORK | {"specialist": "maria"}, WORK | {"key": "blue", "photo": "blue.jpg"}],
        "FAQ": [QUESTION],
        "Starters": [{"text_ka": "სად ხართ?", "text_en": "Where are you?"}],
    }
    book = Workbook()
    book.remove(book.worksheets[0])
    for sheet, rows in sheets.items():
        page = book.create_sheet(sheet)
        page.append(CODES[sheet])
        page.append(["# What it is"] * len(CODES[sheet]))
        for row in rows:
            page.append([row.get(code) for code in CODES[sheet]])
        if sheet == without_marker:
            page.delete_rows(2)
        if sheet == merged[0]:
            page.merge_cells(merged[1])
    book.save(tmp_path / "salon.xlsx")
    return tmp_path / "salon.xlsx"


def _all_problems(path: Path) -> list[tuple[str, str | None, int | None, str | None]]:
    """Errors and warnings of the reader and of all item sheets together."""
    contents = read_workbook(path, (*TABLE_SHEET_SPECS, *CONTENT_SHEET_SPECS))
    salon = SalonSheet({"enabled_languages": ["ka", "en"]}, {}, ())
    tables = parse_tables(contents, salon)
    content = parse_content(contents, salon, tables)
    return [
        (problem.code, problem.sheet, problem.row, problem.column)
        for problem in (
            *contents.errors,
            *tables.errors,
            *tables.warnings,
            *content.errors,
            *content.warnings,
        )
    ]


@pytest.mark.parametrize("sheet", [*TABLE_CODES, *SHEETS])
def test_deleted_explanation_row_is_one_error(tmp_path: Path, sheet: str) -> None:
    """Neither this sheet nor one that refers to it reports anything else."""
    path = _save_all(tmp_path, without_marker=sheet)

    assert _all_problems(path) == [("missing_marker", sheet, 2, "A")]


@pytest.mark.parametrize(
    ("sheet", "cells"),
    [
        ("WorkingHours", "B3:F3"),
        ("Services", "B3:B4"),
        ("Specialists", "A3:A4"),
        ("Gallery", "A1:B1"),
        ("Gallery", "C3:D3"),
        ("FAQ", "A3:B3"),
    ],
)
def test_merged_cells_are_one_error(tmp_path: Path, sheet: str, cells: str) -> None:
    """The cells under the merge are not reported as empty, nor as unknown keys."""
    first = cells.split(":")[0]
    path = _save_all(tmp_path, merged=(sheet, cells))

    assert _all_problems(path) == [("merged_cells", sheet, int(first[1:]), first[0])]


def test_work_that_names_a_key_with_an_invisible_character() -> None:
    content = _parse(Gallery=[WORK | {"service": "mani\u200bcure", "specialist": "maria\u200e"}])

    message = (
        'The cell holds an invisible character. Without it, this is the key "{}" of the {} sheet. '
        "Empty the cell and type its text again."
    )
    assert content.errors == (
        _error("unknown_key", message.format("manicure", "Services"), "Gallery", 3, "service"),
        _error("unknown_key", message.format("maria", "Specialists"), "Gallery", 3, "specialist"),
    )


def test_a_missing_sheet_is_not_reported_in_gallery() -> None:
    """The reader has reported it."""
    contents = _contents(CATALOGUE | EMPTY_SHEETS | {"Gallery": [WORK | {"specialist": "maria"}]})
    del contents.sheets["Services"]
    del contents.sheets["Specialists"]

    content = _parse_contents(contents, "ka")

    assert (len(content.gallery), content.errors, content.warnings) == (1, (), ())


def test_gallery_keeps_the_order_of_the_rows() -> None:
    """The top row is shown first. The site sorts by time added, newest first, so
    creating reversed(gallery) one by one makes the top row the newest."""
    keys = ["zeta", "alpha", "mid"]
    rows: list[Row] = [WORK | {"key": key} for key in keys]
    rows.insert(1, {})

    gallery = _parse(Gallery=rows).gallery

    assert [(work.row, work.values["import_key"]) for work in gallery] == [
        (3, "zeta"),
        (5, "alpha"),
        (6, "mid"),
    ]
    created = [(added, work.values["import_key"]) for added, work in enumerate(reversed(gallery))]
    assert [key for _, key in sorted(created, reverse=True)] == keys
    # The model has no such field, so nothing else may carry an order.
    assert all("ordering" not in work.values for work in gallery)


# --- FAQ -------------------------------------------------------------------------------


def test_faq_needs_both_texts_within_their_limits() -> None:
    """In characters, not bytes."""
    content = _parse(
        FAQ=[
            {"question": "é" * 200, "answer": "é" * 1000},
            {"question": "a" * 201, "answer": "a" * 1001},
            {"question": "Is there parking?"},
            {},
            {"answer": "Yes."},
        ]
    )

    assert content.errors == (
        _error(
            "too_long",
            "The text has 201 characters; at most 200 are allowed.",
            "FAQ",
            4,
            "question",
        ),
        _error(
            "too_long",
            "The text has 1001 characters; at most 1000 are allowed.",
            "FAQ",
            4,
            "answer",
        ),
        _error("required", EMPTY, "FAQ", 5, "answer"),
        _error("required", EMPTY, "FAQ", 7, "question"),
    )
    # A gap changes nothing; a row with an error keeps its place.
    assert [(item.row, item.values["ordering"], len(item.values)) for item in content.faq] == [
        (3, 0, 3),
        (4, 1, 1),
        (5, 2, 2),
        (7, 3, 2),
    ]


@pytest.mark.parametrize("languages", [("ka",), ()], ids=["english_is_off", "languages_are_wrong"])
def test_faq_does_not_depend_on_the_languages_of_the_salon(languages: tuple[str, ...]) -> None:
    """One language, English: only the assistant reads it."""
    contents = _contents(CATALOGUE | EMPTY_SHEETS | {"FAQ": [QUESTION]})

    content = _parse_contents(contents, *languages)

    assert content.errors == ()
    assert content.faq == (TableRow(3, QUESTION | {"ordering": 0}),)


def test_faq_in_cyrillic_or_georgian_letters_is_a_warning() -> None:
    """One per row, on its first such cell; one letter is enough, also in a row with an
    error. Other letters and signs say nothing."""
    texts: list[tuple[object, object]] = [
        ("Можно оплатить картой?", "Да."),
        ("Чи є парковка?", "Yes."),
        ("Where are you?", "At 1 რუსთაველის Ave."),
        # Georgian capitals; a Cyrillic letter that looks like a Latin one.
        ("ᲡᲐᲓ ᲮᲐᲠᲗ?", "Batumi."),
        ("\u0421an I pay by card?", "Yes."),
        ("Где вы?", None),
        ("Do you speak français?", "Oui, 20 ₾ — 100 %."),
        (REFUSED, "Да."),
        (REFUSED, "Yes."),
    ]

    content = _parse(
        FAQ=[{"question": question, "answer": answer} for question, answer in texts],
    )

    rows = {3: "question", 4: "question", 5: "answer", 6: "question", 7: "question"}
    assert content.warnings == tuple(
        _error("not_in_english", NOT_ENGLISH, "FAQ", row, on)
        for row, on in (rows | {8: "question", 10: "answer"}).items()
    )
    assert content.errors == (_error("required", EMPTY, "FAQ", 8, "answer"),)
    # The text is kept as typed: SalonHub translates it in the workbook.
    assert content.faq[0].values["question"] == "Можно оплатить картой?"


def test_a_repeated_question_names_the_first_row() -> None:
    """Exactly equal questions only; two may have the same answer."""
    texts = (
        "Can I pay by card?",
        "Is there parking?",
        "Can I pay by card?",
        "Can I pay by Card?",
        "Can I pay by card",
        "Can I pay by card?",
        # Too long twice: each row has its own error already.
        "a" * 201,
        "a" * 201,
    )

    content = _parse(FAQ=[QUESTION | {"question": text} for text in texts])

    message = "This question is already used in row 3."
    assert content.errors[:2] == (
        _error("duplicate_question", message, "FAQ", 5, "question"),
        _error("duplicate_question", message, "FAQ", 8, "question"),
    )
    assert _codes(content)[2:] == ["too_long", "too_long"]
    assert ["question" in item.values for item in content.faq] == [
        *(True, True, False, True, True, False),
        *(False, False),
    ]


def test_at_most_50_questions() -> None:
    questions: list[Row] = [QUESTION | {"question": f"Question {number}?"} for number in range(51)]

    allowed = _parse(FAQ=questions[:50])
    refused = _parse(FAQ=questions)

    assert (len(allowed.faq), allowed.errors) == (50, ())
    message = "At most 50 questions are allowed; this sheet has 51."
    assert refused.errors == (WorkbookError("too_many_rows", message, "FAQ"),)


# --- Starters --------------------------------------------------------------------------


def test_starters_in_every_enabled_language() -> None:
    """At most 60 characters, not bytes. Only a row without an error gives a starter."""
    content = _parse(
        "ka",
        "en",
        Starters=[
            {"text_ka": "ა" * 61, "text_en": "Hi"},
            {"text_ka": "სად ხართ?"},
            {"text_ka": "ა" * 60, "text_en": "a" * 60},
        ],
    )
    not_enabled = _parse(
        Starters=[
            {"text_ka": "სად ხართ?", "text_ru": "Где вы?"},
        ]
    )

    assert content.errors == (
        _error(
            "too_long",
            "The text has 61 characters; at most 60 are allowed.",
            "Starters",
            3,
            "text_ka",
        ),
        _error("required", EMPTY, "Starters", 4, "text_en"),
    )
    assert content.starters == ({"ka": "ა" * 60, "en": "a" * 60},)
    assert not_enabled.errors == (
        _error("language_not_enabled", NOT_ENABLED, "Starters", 3, "text_ru"),
    )


def test_starters_while_the_languages_are_wrong() -> None:
    """Which texts are needed is not known; how long they may be is."""
    contents = _contents(
        CATALOGUE | EMPTY_SHEETS | {"Starters": [{"text_ka": "სად ხართ?"}, {"text_ru": "a" * 61}]}
    )

    content = _parse_contents(contents)

    assert _codes(content) == ["too_long"]
    assert content.starters == ()


def test_a_repeated_starter_names_the_first_row() -> None:
    """One error for the row, when the texts of all its languages are exactly equal."""
    first: Row = {"text_ka": "სად ხართ?", "text_en": "Where are you?"}
    too_long: Row = {"text_ka": "ა" * 61, "text_en": "Hi"}

    repeated = _parse("ka", "en", Starters=[first, first | {"text_en": "where are you?"}, first])
    twice_wrong = _parse("ka", "en", Starters=[too_long, too_long])

    message = "This starter is already used in row 3."
    assert repeated.errors == (WorkbookError("duplicate_starter", message, "Starters", 5),)
    assert repeated.starters == (
        {"ka": "სად ხართ?", "en": "Where are you?"},
        {"ka": "სად ხართ?", "en": "where are you?"},
    )
    # Each row has its own error already.
    assert _codes(twice_wrong) == ["too_long", "too_long"]


def test_at_most_three_starters() -> None:
    """An empty row is no starter."""
    starters: list[Row] = [{"text_ka": f"კითხვა {number}"} for number in range(4)]

    allowed = _parse(Starters=[starters[0], {}, *starters[1:3]])
    refused = _parse(Starters=starters)

    assert allowed.errors == ()
    assert allowed.starters == tuple({"ka": f"კითხვა {number}"} for number in range(3))
    message = "At most 3 starters are allowed; this sheet has 4."
    assert refused.errors == (WorkbookError("too_many_rows", message, "Starters"),)
