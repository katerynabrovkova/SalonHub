"""
Stage 19, block F, sub-step F8b: the create_salon_template command, which
writes the import workbook for a new salon (docs/DECISIONS.md § Salon
onboarding, "Template"). No database: a query fails these tests.

The files are read back with openpyxl and with the import's own reader and
parsers. What an explanation has to say about a limit, a default or a value is
written out here, so changing one in the code fails a test and the Russian text
gets a second look.
"""

import re
import zipfile
from collections.abc import Callable
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command
from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import Rule
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from tenants.salon_import.content_sheets import CONTENT_CODES, CONTENT_SHEET_SPECS, parse_content
from tenants.salon_import.salon_sheet import SALON_CODES, SALON_SHEET_SPEC, parse_salon_sheet
from tenants.salon_import.tables import TABLE_CODES, TABLE_SHEET_SPECS, parse_tables
from tenants.salon_import.workbook import WorkbookError, read_workbook

ITEM_CODES = {**TABLE_CODES, **CONTENT_CODES}
SHEETS = ["Salon", *ITEM_CODES]
LAST_ROW = 2002
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

type Make = Callable[..., Path]


# --- helpers ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def make(tmp_path_factory: pytest.TempPathFactory) -> Make:
    """The file for the languages, the main one first; each file is made once."""
    made: dict[tuple[str, ...], Path] = {}

    def file(*languages: str) -> Path:
        if languages not in made:
            path = tmp_path_factory.mktemp("template") / "salon.xlsx"
            _run(*languages, output=path)
            made[languages] = path
        return made[languages]

    return file


@pytest.fixture
def book(make: Make) -> Workbook:
    return load_workbook(make("ka", "ru", "en"))


def _run(*languages: str, output: Path | str, main: str | None = None) -> str:
    out = StringIO()
    call_command(
        "create_salon_template",
        languages=list(languages),
        main_language=main or languages[0],
        output=str(output),
        stdout=out,
    )
    return out.getvalue()


def _codes(sheet: str) -> list:
    return list(SALON_CODES if sheet == "Salon" else ITEM_CODES[sheet])


def _places(ws: Worksheet) -> dict[str, int]:
    """Code -> its row on the Salon sheet, its column on the others."""
    line = ws["A"] if ws.title == "Salon" else ws[1]
    return {cell.value: index for index, cell in enumerate(line, 1) if cell.value}


def _explanations(book: Workbook, sheet: str) -> dict[str, str]:
    ws = book[sheet]
    return {
        code: str(ws.cell(place, 2).value if sheet == "Salon" else ws.cell(2, place).value)
        for code, place in _places(ws).items()
    }


def _input(ws: Worksheet, code: str, row: int = 3) -> str:
    """The address of the cell where the value of ``code`` goes."""
    place = _places(ws)[code]
    return f"C{place}" if ws.title == "Salon" else f"{get_column_letter(place)}{row}"


def _hidden(ws: Worksheet) -> set[str]:
    return {
        code
        for code, place in _places(ws).items()
        if (
            ws.row_dimensions[place].hidden
            if ws.title == "Salon"
            else ws.column_dimensions[get_column_letter(place)].hidden
        )
    }


def _green_rules(ws: Worksheet, address: str) -> list[Rule]:
    return [
        rule
        for formatting in ws.conditional_formatting
        if address in formatting
        for rule in formatting.rules
    ]


def _parse(path: Path) -> tuple[tuple, list[WorkbookError], list[WorkbookError]]:
    """The three parsed parts, every error and every warning."""
    contents = read_workbook(path, (SALON_SHEET_SPEC, *TABLE_SHEET_SPECS, *CONTENT_SHEET_SPECS))
    salon = parse_salon_sheet(contents)
    tables = parse_tables(contents, salon)
    content = parse_content(contents, salon, tables)
    parts = (salon, tables, content)
    return (
        parts,
        [*contents.errors, *(error for part in parts for error in part.errors)],
        [warning for part in parts for warning in part.warnings],
    )


# --- the import reads the file ---------------------------------------------------------


def test_empty_template_lacks_only_the_salon_s_own_data(make: Make) -> None:
    path = make("ka", "ru", "en")
    salon = load_workbook(path)["Salon"]

    _, errors, warnings = _parse(path)

    required = [("Salon", _input(salon, code)) for code in ("name", "slug", "contact_email")]
    required += [("OpeningHours", f"B{row}") for row in range(3, 10)]
    assert sorted((e.sheet, f"{e.column}{e.row}") for e in errors if e.code == "required") == (
        sorted(required)
    )
    assert [e.sheet for e in errors if e.code == "empty_sheet"] == [
        "Categories",
        "Services",
        "Specialists",
        "WorkingHours",
    ]
    assert {e.code for e in errors} == {"required", "empty_sheet"}
    assert warnings == []


def test_filled_template_gives_exactly_the_entered_values(make: Make, tmp_path: Path) -> None:
    book = load_workbook(make("ka", "en"))

    def fill(sheet: str, row: int, **values: str) -> None:
        for code, value in values.items():
            book[sheet][_input(book[sheet], code, row)] = value

    fill(
        "Salon",
        0,
        name="Magnolia",
        name_ka="მაგნოლია",
        slug="salon-magnolia",
        contact_email="salon@example.com",
        deposit_percentage="12.5",
        slot_granularity_minutes="30",
        phone="+995 555 12 34 56",
        address_ka="ბათუმი",
        address_en="Batumi",
        cover="cover.jpg",
        palette="olive-linen",
        show_gallery="no",
    )
    for row in range(3, 10):
        fill("OpeningHours", row, hours="off" if row == 9 else "10:00-20:00")
    fill("Categories", 3, key="nails", name_ka="ფრჩხილები", name_en="Nails")
    fill("Specialists", 3, key="nino", name_ka="ნინო", name_en="Nino")
    fill("Specialists", 3, role_ka="ოსტატი", role_en="Artist", photo="nino.jpg")
    fill("Specialists", 4, key="mariam", name_ka="მარიამი", name_en="Mariam")
    fill("Specialists", 4, role_ka="ოსტატი", role_en="Artist")
    fill("Services", 3, key="gel", category="nails", name_ka="გელი", name_en="Gel")
    fill("Services", 3, duration_minutes="90", price="45.50", specialists="nino, mariam")
    for row, key in ((3, "nino"), (4, "mariam")):
        fill("WorkingHours", row, specialist=key)
        fill("WorkingHours", row, **dict.fromkeys(DAYS[:6], "10:00-13:00, 14:00-19:00"))
        fill("WorkingHours", row, sunday="off")
    fill("Gallery", 3, key="red", service="gel", specialist="nino", photo="red.jpg")
    fill("FAQ", 3, question="Do you have parking?", answer="Yes.")
    fill("Starters", 3, text_ka="სად ხართ?", text_en="Where are you?")
    path = tmp_path / "filled.xlsx"
    book.save(path)

    (salon, tables, content), errors, warnings = _parse(path)

    assert (errors, warnings) == ([], [])
    expected = {
        "name": {"ka": "მაგნოლია", "en": "Magnolia"},
        "slug": "salon-magnolia",
        "contact_email": "salon@example.com",
        "main_language": "ka",
        "enabled_languages": ["ka", "en"],
        "timezone": "Asia/Tbilisi",
        "currency": "GEL",
        "slot_granularity_minutes": 30,
        "phone": "+995555123456",
        "address": {"ka": "ბათუმი", "en": "Batumi"},
        "palette": "olive-linen",
        "show_gallery": False,
        "show_team": True,
        "about": {},
    }
    assert {field: salon.values[field] for field in expected} == expected
    # The two decimal places of the column.
    assert str(salon.values["deposit_percentage"]) == "12.50"
    assert salon.photos == {"cover": "cover.jpg", "logo": ""}
    assert [str(tables.opening_hours[day]) for day in range(7)] == ["10:00-20:00"] * 6 + ["None"]
    assert [row.values["name"] for row in tables.categories] == [{"ka": "ფრჩხილები", "en": "Nails"}]
    (service,) = tables.services
    assert service.values["category"] == "nails"
    assert service.values["specialists"] == ("nino", "mariam")
    assert (service.values["duration_minutes"], str(service.values["price"])) == (90, "45.50")
    assert [row.photos for row in tables.specialists] == [{"photo": "nino.jpg"}, {"photo": ""}]
    assert [week.specialist for week in tables.working_hours] == ["nino", "mariam"]
    assert [len(tables.working_hours[1].days[day]) for day in range(7)] == [2] * 6 + [0]
    assert [row.values["service"] for row in content.gallery] == ["gel"]
    assert [row.values["answer"] for row in content.faq] == ["Yes."]
    assert content.starters == ({"ka": "სად ხართ?", "en": "Where are you?"},)


def test_languages_are_filled_in(make: Make) -> None:
    ws = load_workbook(make("en", "uk"))["Salon"]

    assert ws[_input(ws, "main_language")].value == "en"
    assert ws[_input(ws, "enabled_languages")].value == "en, uk"


def test_main_language_need_not_come_first(tmp_path: Path) -> None:
    path = tmp_path / "salon.xlsx"

    _run("ka", "ru", main="ru", output=path)

    ws = load_workbook(path)["Salon"]
    assert ws[_input(ws, "main_language")].value == "ru"
    assert ws[_input(ws, "enabled_languages")].value == "ka, ru"
    places = _places(ws)
    assert places["about_ru"] < places["about_ka"]


# --- the explanations --------------------------------------------------------------------


@pytest.mark.parametrize("sheet", SHEETS)
def test_every_code_has_one_place_and_an_explanation(book: Workbook, sheet: str) -> None:
    ws = book[sheet]
    line = [cell.value for cell in (ws["A"] if sheet == "Salon" else ws[1]) if cell.value]
    assert sorted(line) == sorted(code.code for code in _codes(sheet))

    for code, text in _explanations(book, sheet).items():
        label, _, explanation = text.partition("\n")
        assert re.search("[а-яё]|WhatsApp|Viber|Telegram|Instagram|Facebook", label), code
        assert re.search("[а-яё]", explanation), code


@pytest.mark.parametrize("sheet", SHEETS)
def test_explanations_name_the_default_and_every_allowed_value(book: Workbook, sheet: str) -> None:
    texts = _explanations(book, sheet)
    for code in _codes(sheet):
        text = texts[code.code]
        for value in code.allowed:
            assert re.search(rf"(?<![\w-]){value}(?![\w-])", text), (code.code, value)
        if code.default not in (None, ""):
            # By its text: 0 == False.
            default = {"True": "yes", "False": "no"}.get(str(code.default), str(code.default))
            assert text.endswith(f"Если пусто: {default}."), code.code
        else:
            assert "Если пусто:" not in text, code.code


# What the code says today, written out: a changed limit or default fails here.
FACTS = [
    ("Salon", "deposit_percentage", ["от 0 до 100", "Если пусто: 20."]),
    ("Salon", "min_lead_time_hours", ["Если пусто: 3."]),
    ("Salon", "max_advance_days", ["Не больше 365", "Если пусто: 60."]),
    ("Salon", "slot_granularity_minutes", ["5, 10, 15, 20, 30, 60", "Если пусто: 15."]),
    ("Salon", "slug", ["до 50 знаков"]),
    ("Salon", "about_ka", ["До 2000 знаков"]),
    ("Salon", "home_headline_ka", ["До 60 знаков"]),
    ("Salon", "address_ka", ["До 255 знаков"]),
    ("Salon", "how_to_find_us_ka", ["До 200 знаков"]),
    ("Salon", "latitude", ["от -90 до 90"]),
    ("Salon", "longitude", ["от -180 до 180"]),
    ("Salon", "cover_focus_x", ["От 0", "до 100", "Если пусто: 50."]),
    ("Salon", "cover", [".jpg, .jpeg, .png, .webp"]),
    ("Salon", "palette", ["Если пусто: bordo-cream."]),
    ("Salon", "button_shape", ["Если пусто: round."]),
    ("Salon", "heading_font", ["Если пусто: yeseva-one."]),
    ("Salon", "headline_placement", ["Если пусто: card."]),
    ("Salon", "empty_block_display", ["Если пусто: hidden."]),
    ("Salon", "specialist_wording", ["Если пусто: feminine."]),
    ("Salon", "show_team", ["Если пусто: yes."]),
    ("Categories", "key", ["до 50 знаков"]),
    ("Services", "description_ka", ["До 600 знаков"]),
    ("Services", "duration_minutes", ["от 5 до 1440", "делится на 5"]),
    ("Services", "buffer_minutes", ["Если пусто: 0."]),
    ("Services", "active", ["Если пусто: yes."]),
    ("Specialists", "role_ka", ["До 60 знаков"]),
    ("Gallery", "show_on_home", ["не больше чем у 6 работ", "Если пусто: no."]),
    ("FAQ", "question", ["До 200 знаков", "не больше 50 вопросов"]),
    ("FAQ", "answer", ["До 1000 знаков"]),
    ("Starters", "text_ka", ["До 60 знаков", "не больше 3 вопросов"]),
]


@pytest.mark.parametrize(("sheet", "code", "facts"), FACTS)
def test_explanation_matches_the_code(
    book: Workbook, sheet: str, code: str, facts: list[str]
) -> None:
    text = _explanations(book, sheet)[code]
    assert [fact for fact in facts if fact not in text] == []


@pytest.mark.parametrize(
    ("sheet", "code", "unit"),
    [
        ("Salon", "min_lead_time_hours", "(в часах)"),
        ("Salon", "max_advance_days", "(в днях)"),
        ("Salon", "slot_granularity_minutes", "(в минутах)"),
        ("Services", "duration_minutes", "(в минутах)"),
        ("Services", "buffer_minutes", "(в минутах)"),
    ],
)
def test_heading_names_the_unit(book: Workbook, sheet: str, code: str, unit: str) -> None:
    assert unit in _explanations(book, sheet)[code].partition("\n")[0]


@pytest.mark.parametrize("sheet", SHEETS)
def test_only_required_headings_have_a_star(book: Workbook, sheet: str) -> None:
    starred = {
        code
        for code, text in _explanations(book, sheet).items()
        if text.partition("\n")[0].endswith(" *")
    }
    assert starred == {code.code for code in _codes(sheet) if code.required}


def test_key_columns_explain_the_format_and_references_name_their_sheet(book: Workbook) -> None:
    for sheet in ("Categories", "Services", "Specialists", "Gallery"):
        assert "маленькие латинские буквы, цифры и дефис" in _explanations(book, sheet)["key"]
    assert "nino-nails" in _explanations(book, "Specialists")["key"]
    services = _explanations(book, "Services")
    assert "Ключ с листа Categories" in services["category"]
    assert "Ключи с листа Specialists через запятую" in services["specialists"]
    assert "Ключ с листа Specialists" in _explanations(book, "WorkingHours")["specialist"]
    assert "Ключ с листа Services" in _explanations(book, "Gallery")["service"]
    assert "Ключ с листа Specialists" in _explanations(book, "Gallery")["specialist"]


def test_no_text_has_a_long_dash_or_speaks_to_an_owner(book: Workbook) -> None:
    texts = [str(cell.value) for ws in book for row in ws.iter_rows() for cell in row if cell.value]
    for ws in book:
        for rule in ws.data_validations.dataValidation:
            texts += [rule.prompt or "", rule.promptTitle or "", rule.error or ""]
    assert len(texts) > 200
    found = [
        text
        for text in texts
        if re.search("[–—▼]|СПИСОК|пришлите|переведём|скажите нам|{|}|None", text)
    ]
    assert found == []


# --- lists, formats, protection --------------------------------------------------------


@pytest.mark.parametrize("sheet", SHEETS)
def test_dropdowns_offer_exactly_the_allowed_values(book: Workbook, sheet: str) -> None:
    ws = book[sheet]
    lists = {
        str(rule.sqref): rule for rule in ws.data_validations.dataValidation if rule.type == "list"
    }
    for code in _codes(sheet):
        if not code.allowed or code.code == "weekday":
            continue
        first = _input(ws, code.code)
        where = first if sheet == "Salon" else f"{first}:{first.rstrip('0123456789')}{LAST_ROW}"
        rule = lists.pop(where)
        assert rule.formula1 == f'"{",".join(code.allowed)}"', code.code
        assert rule.showErrorMessage and rule.showInputMessage, code.code
        assert all(value in rule.prompt for value in code.allowed), code.code
        # Excel cuts nothing: it calls a file with a longer message broken.
        assert len(rule.prompt) <= 255 and len(rule.promptTitle) <= 32
    # What is left are the keys of another sheet.
    assert {where.partition(":")[0] for where in lists} == {
        _input(ws, code) for on, code in KEY_LISTS if on == sheet
    }


KEY_LISTS = {
    ("Services", "category"): "Categories",
    ("WorkingHours", "specialist"): "Specialists",
    ("Gallery", "service"): "Services",
    ("Gallery", "specialist"): "Specialists",
}


@pytest.mark.parametrize(("place", "target"), KEY_LISTS.items())
def test_reference_lists_show_the_keys_of_the_other_sheet(
    book: Workbook, place: tuple[str, str], target: str
) -> None:
    sheet, code = place
    first = _input(book[sheet], code)
    (rule,) = [r for r in book[sheet].data_validations.dataValidation if first in r.sqref]
    assert _places(book[target])["key"] == 1
    assert str(rule.sqref) == f"{first}:{first[0]}{LAST_ROW}"

    # As many cells below the explanation as there are keys, at least one.
    keys = f"{target}!$A$3:$A${LAST_ROW}"
    assert rule.formula1 == f"OFFSET({target}!$A$2,1,0,MAX(1,COUNTA({keys})),1)"
    # The list helps; a key after a gap may still be typed.
    assert not rule.showErrorMessage


def test_second_row_starts_with_the_marker_and_only_there(book: Workbook) -> None:
    assert [book[sheet]["A2"].value[:2] for sheet in ITEM_CODES] == ["# "] * len(ITEM_CODES)
    salon = [cell.value for cell in book["Salon"]["B"] if cell.value]
    assert not any(text.startswith("#") for text in salon)


def test_input_cells_are_text_and_unlocked_and_the_rest_is_locked(book: Workbook) -> None:
    salon = book["Salon"]
    for row in _places(salon).values():
        assert salon.cell(row, 3).number_format == "@"
        assert not salon.cell(row, 3).protection.locked
        assert salon.cell(row, 1).protection.locked and salon.cell(row, 2).protection.locked
    for sheet in ITEM_CODES:
        ws = book[sheet]
        for code, place in _places(ws).items():
            assert ws.cell(1, place).protection.locked and ws.cell(2, place).protection.locked
            if sheet == "OpeningHours":
                cells = [ws.cell(row, place) for row in range(3, 10)]
            else:
                cells = [ws.column_dimensions[get_column_letter(place)]]
            for cell in cells:
                assert cell.number_format == "@"
                assert cell.protection.locked == (code == "weekday")


def test_sheets_are_protected_but_rows_can_be_added_and_deleted(book: Workbook) -> None:
    for ws in book:
        assert ws.protection.sheet, ws.title
        assert ws.protection.password is None
    for sheet in ITEM_CODES:
        # False: not forbidden.
        assert not book[sheet].protection.insertRows
        assert not book[sheet].protection.deleteRows


def test_the_columns_on_the_right_are_unlocked(book: Workbook) -> None:
    """Excel deletes a row of a protected sheet only if all its cells are unlocked."""
    for sheet in ITEM_CODES:
        if sheet == "OpeningHours":
            continue
        ws = book[sheet]
        rest = ws.column_dimensions[get_column_letter(len(_places(ws)) + 1)]
        assert (rest.min, rest.max) == (len(_places(ws)) + 1, 16_384)
        assert not rest.protection.locked


def test_numbers_typed_as_text_get_no_mark(make: Make) -> None:
    with zipfile.ZipFile(make("ka", "ru", "en")) as archive:
        sheets = [name for name in archive.namelist() if name.startswith("xl/worksheets/sheet")]
        assert len(sheets) == len(SHEETS) + 1
        for name in sheets:
            assert archive.read(name).count(b'numberStoredAsText="1"') == 1, name


def test_sheets_are_visible_and_in_order(book: Workbook) -> None:
    assert book.sheetnames == ["Instructions", *SHEETS]
    assert {ws.sheet_state for ws in book} == {"visible"}
    assert [book[sheet].freeze_panes for sheet in ITEM_CODES] == ["A3"] * len(ITEM_CODES)


# --- languages -------------------------------------------------------------------------


@pytest.mark.parametrize("sheet", SHEETS)
@pytest.mark.parametrize("languages", [("ka", "ru", "en"), ("uk",)])
def test_only_unused_languages_are_hidden(
    make: Make, languages: tuple[str, ...], sheet: str
) -> None:
    ws = load_workbook(make(*languages))[sheet]
    hidden = {code.code for code in _codes(sheet) if code.language not in (None, *languages)}
    if sheet == "Salon" and "uk" not in languages:
        # Only Ukrainian has two words for a specialist.
        hidden.add("specialist_wording")

    assert _hidden(ws) == hidden


def test_name_per_language_follows_the_name(book: Workbook) -> None:
    ws = book["Salon"]
    places = _places(ws)
    assert [places[f"name_{language}"] - places["name"] for language in ("ka", "ru", "en")] == [
        1,
        2,
        3,
    ]
    for language in ("ka", "ru", "en"):
        text = _explanations(book, "Salon")[f"name_{language}"]
        assert "только если на этом языке название другое" in text


# --- colours ---------------------------------------------------------------------------


@pytest.mark.parametrize("sheet", SHEETS)
@pytest.mark.parametrize("languages", [("ka", "ru", "en"), ("uk",)])
def test_an_empty_required_cell_turns_green(
    make: Make, languages: tuple[str, ...], sheet: str
) -> None:
    ws = load_workbook(make(*languages))[sheet]
    last_column = get_column_letter(len(_places(ws)))
    for code in _codes(sheet):
        if code.code == "weekday" or code.language not in (None, *languages):
            continue
        first = _input(ws, code.code)
        rules = _green_rules(ws, first)
        if not code.required:
            assert rules == [], code.code
            continue
        (rule,) = rules
        empty = f"LEN(TRIM({first}))=0"
        if sheet == "Salon":
            assert rule.formula == [empty]
        else:
            # Only in a row that has been started.
            assert rule.formula == [f"AND({empty},COUNTA($A3:${last_column}3)>0)"]
            last = 9 if sheet == "OpeningHours" else LAST_ROW
            assert _green_rules(ws, f"{first.rstrip('0123456789')}{last}") == [rule]
        green = rule.dxf.fill.bgColor.rgb
        red, green_part, blue = (int(green[i : i + 2], 16) for i in (2, 4, 6))
        assert green_part > red and green_part > blue and min(red, blue) > 190


def test_filled_and_optional_cells_are_white_and_rare_ones_grey(book: Workbook) -> None:
    salon = book["Salon"]

    def colour(code: str) -> str | None:
        fill = salon[_input(salon, code)].fill
        return fill.start_color.rgb[2:] if fill.fill_type else None

    assert {colour(code) for code in ("name", "slug", "name_ka", "phone", "palette")} == {None}
    (grey,) = {colour(code) for code in ("main_language", "currency", "latitude", "heading_font")}
    assert grey is not None and grey[:2] == grey[2:4] == grey[4:]


# --- the Instructions sheet ------------------------------------------------------------


def test_instructions_show_every_palette_in_its_colours(book: Workbook) -> None:
    ws = book["Instructions"]
    (palette,) = [code for code in SALON_CODES if code.code == "palette"]
    shown = [str(cell.value).partition("\n")[0] for cell in ws["B"] if cell.value]
    assert [text for text in shown if text in palette.allowed] == list(palette.allowed)
    row = next(cell.row for cell in ws["B"] if str(cell.value).startswith("bordo-cream"))
    # Background, card, text, small text, button: written out from palettes.json.
    assert [ws.cell(row, column).fill.start_color.rgb[2:] for column in range(3, 8)] == [
        "F4EDE3",
        "FBF7F1",
        "3B2A20",
        "75573F",
        "4A0F18",
    ]


def test_instructions_name_the_languages_and_the_photo_rules(book: Workbook) -> None:
    text = "\n".join(str(cell.value) for cell in book["Instructions"]["B"] if cell.value)
    assert "грузинский, русский, английский" in text
    assert ".jpg, .jpeg, .png, .webp" in text
    assert "до 15 МБ" in text


# --- the command -----------------------------------------------------------------------


def test_command_names_the_written_file(tmp_path: Path) -> None:
    path = tmp_path / "salon.xlsx"
    assert str(path) in _run("ka", output=path)
    assert path.exists()


@pytest.mark.parametrize(
    ("languages", "main", "message"),
    [
        (("ka", "de"), "ka", "Unsupported language code: 'de'"),
        (("ka", "ka"), "ka", "Each language can be enabled only once"),
        (("ka", "ru"), "en", "The main language must be one of the enabled languages"),
    ],
)
def test_wrong_languages_are_refused(
    tmp_path: Path, languages: tuple[str, ...], main: str, message: str
) -> None:
    path = tmp_path / "salon.xlsx"
    with pytest.raises(CommandError, match=message):
        _run(*languages, main=main, output=path)
    assert not path.exists()


def test_existing_file_is_not_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "salon.xlsx"
    path.write_bytes(b"filled in by hand")
    with pytest.raises(CommandError, match="already exists"):
        _run("ka", output=path)
    assert path.read_bytes() == b"filled in by hand"


@pytest.mark.parametrize(
    ("output", "message"),
    [
        ("missing/salon.xlsx", "Cannot write"),
        ("salon.xls", "must end in .xlsx"),
        # Inside the container this is one strange file name, not a Windows folder.
        (r"D:\salons\salon.xlsx", "inside the container"),
    ],
)
def test_unusable_output_path_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: str, message: str
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(CommandError, match=message):
        _run("ka", output=output)
    assert list(tmp_path.iterdir()) == []
