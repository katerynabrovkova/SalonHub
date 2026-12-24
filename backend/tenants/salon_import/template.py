"""
The workbook a new salon's data is typed into (docs/DECISIONS.md § Salon
onboarding, "Template"), written so that the import's reader takes it as it is.
No database access.

Everything the import knows comes from it: the sheets, the codes and whether
they are required, the defaults and the allowed values from the code lists, the
limits from the constants of the models and validators. Here is only what the
import has no opinion about: the order of the Salon fields, colours, widths.
The texts are in template_texts.py.
"""

import io
import json
import re
import zipfile
from collections.abc import Iterable, Sequence
from decimal import Decimal
from itertools import groupby

from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.styles.styleable import StyleableObject
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.worksheet import Worksheet

from catalog.models import SERVICE_DESCRIPTION_MAX_LENGTH
from core.i18n import SUPPORTED_LANGUAGES, enabled_languages_error, main_language_error
from core.photos import MAX_SOURCE_BYTES
from core.validators import (
    IMPORT_KEY_MAX_LENGTH,
    PERCENT_MAX,
    PERCENT_MIN,
    SERVICE_DURATION_MIN_MINUTES,
    SERVICE_DURATION_MULTIPLE_MINUTES,
)
from gallery.services import HOME_WORKS_LIMIT
from specialists.models import SPECIALIST_ROLE_MAX_LENGTH
from tenants.look import PALETTES_FILE
from tenants.models import (
    ASSISTANT_STARTER_MAX_LENGTH,
    ASSISTANT_STARTERS_MAX_ITEMS,
    FAQ_ITEMS_MAX_ACTIVE,
    LATITUDE_LIMIT,
    LONGITUDE_LIMIT,
    SALON_ABOUT_MAX_LENGTH,
    SALON_ADDRESS_MAX_LENGTH,
    SALON_HOME_HEADLINE_MAX_LENGTH,
    SALON_HOW_TO_FIND_US_MAX_LENGTH,
    FAQItem,
    Salon,
)
from tenants.salon_import.cells import PHOTO_EXTENSIONS, model_field
from tenants.salon_import.content_sheets import CONTENT_CODES
from tenants.salon_import.item_sheets import TableCode
from tenants.salon_import.salon_sheet import (
    MAX_ADVANCE_DAYS_LIMIT,
    SALON_CODES,
    SHEET_NAME,
    SalonCode,
)
from tenants.salon_import.tables import SERVICE_MAX_MINUTES, TABLE_CODES
from tenants.salon_import.template_texts import EXAMPLES, RUSSIAN, TemplateTexts
from tenants.salon_import.workbook import (
    EXPLANATION_MARKER,
    FIRST_DATA_LINE,
    INSTRUCTIONS_SHEET,
    LAST_ROW,
)

type Code = SalonCode | TableCode

# The pilot salons are in Georgia; the cells can be changed.
_TIMEZONE = "Asia/Tbilisi"
_CURRENCY = "GEL"

# Section -> its Salon fields, in the order of the sheet.
_SECTIONS = {
    "main": ("name", "slug", "contact_email"),
    "booking": (
        "deposit_percentage",
        "min_lead_time_hours",
        "max_advance_days",
        "slot_granularity_minutes",
    ),
    "texts": ("about", "home_headline"),
    "contacts": ("phone", "whatsapp", "viber", "telegram", "instagram", "facebook"),
    "address": ("address", "how_to_find_us"),
    "photos": ("cover", "logo"),
    "look": ("palette", "button_shape"),
    "blocks": ("show_reviews", "show_gallery", "show_team"),
    "filled": ("main_language", "enabled_languages", "timezone", "currency"),
    "rare": (
        "latitude",
        "longitude",
        "cover_focus_x",
        "cover_focus_y",
        "heading_font",
        "headline_placement",
        "empty_block_display",
        "specialist_wording",
    ),
}
# Fields that matter only when this language is enabled.
_ONLY_WITH = {"specialist_wording": "uk"}

# A cell with a key -> the sheet whose keys its list shows.
_KEY_LISTS = {
    ("Services", "category"): "Categories",
    ("WorkingHours", "specialist"): "Specialists",
    ("Gallery", "service"): "Services",
    ("Gallery", "specialist"): "Specialists",
}

# What the explanations say about the rules.
_FACTS: dict[str, object] = {
    "about_max": SALON_ABOUT_MAX_LENGTH,
    "address_max": SALON_ADDRESS_MAX_LENGTH,
    "advance_days_max": MAX_ADVANCE_DAYS_LIMIT,
    "answer_max": model_field(FAQItem, "answer").max_length,
    "description_max": SERVICE_DESCRIPTION_MAX_LENGTH,
    "duration_max": SERVICE_MAX_MINUTES,
    "duration_min": SERVICE_DURATION_MIN_MINUTES,
    "duration_multiple": SERVICE_DURATION_MULTIPLE_MINUTES,
    "faq_rows": FAQ_ITEMS_MAX_ACTIVE,
    "home_headline_max": SALON_HOME_HEADLINE_MAX_LENGTH,
    "home_works": HOME_WORKS_LIMIT,
    "how_to_find_us_max": SALON_HOW_TO_FIND_US_MAX_LENGTH,
    "key_max": IMPORT_KEY_MAX_LENGTH,
    "latitude_limit": LATITUDE_LIMIT,
    "longitude_limit": LONGITUDE_LIMIT,
    "percent_max": PERCENT_MAX,
    "percent_min": PERCENT_MIN,
    "photo_mb": MAX_SOURCE_BYTES // (1024 * 1024),
    "photo_types": ", ".join(PHOTO_EXTENSIONS),
    "question_max": model_field(FAQItem, "question").max_length,
    "role_max": SPECIALIST_ROLE_MAX_LENGTH,
    "slug_max": model_field(Salon, "slug").max_length,
    "starter_max": ASSISTANT_STARTER_MAX_LENGTH,
    "starter_rows": ASSISTANT_STARTERS_MAX_ITEMS,
}

_FONT = "Arial"
_EMPTY_REQUIRED = "DDF0D6"
_GREY = "EFEFEF"
_HEADINGS = {"required": "CFE3C8", "optional": "E9EEF2", "rare": "DEDEDE"}
_LINE = Side(style="thin", color="C4C9CE")
_BORDER = Border(left=_LINE, right=_LINE, top=_LINE, bottom=_LINE)
_LIST_LINE = Side(style="medium", color="B0BECA")
_LIST_BORDER = Border(left=_LIST_LINE, right=_LIST_LINE, top=_LIST_LINE, bottom=_LIST_LINE)
_TOP = Alignment(wrap_text=True, vertical="top")

_SALON_WIDTHS = {"A": 27, "B": 72, "C": 56}
_WIDTH = 27
_WIDTHS = {
    "answer": 64,
    "bio": 38,
    "description": 38,
    "hours": 50,
    "key": 34,
    "monday": 34,
    "question": 56,
    "text": 42,
    "weekday": 26,
}


def build_template(languages: Sequence[str], main_language: str) -> bytes:
    """The .xlsx file. ValueError when the import would refuse the languages."""
    problem = enabled_languages_error(languages) or main_language_error(main_language, languages)
    if problem is not None:
        raise ValueError(problem)
    return _Template(RUSSIAN, languages, main_language).build()


class _Template:
    def __init__(self, texts: TemplateTexts, languages: Sequence[str], main: str) -> None:
        self._texts = texts
        self._languages = languages
        self._main = main
        # The main language first, those the salon does not use last.
        self._order = [main, *(code for code in languages if code != main)]
        self._order += [code for code in SUPPORTED_LANGUAGES if code not in languages]
        self._sheets = {
            sheet: _in_order(codes, self._order)
            for sheet, codes in {**TABLE_CODES, **CONTENT_CODES}.items()
        }

    def build(self) -> bytes:
        book = Workbook()
        book.remove(book.worksheets[0])
        self._write_instructions(book.create_sheet(INSTRUCTIONS_SHEET))
        self._write_salon(book.create_sheet(SHEET_NAME))
        for sheet in self._sheets:
            self._write_table(book.create_sheet(sheet))
        out = io.BytesIO()
        book.save(out)
        return _without_number_marks(out.getvalue())

    # --- the sheets ----------------------------------------------------------------------

    def _write_salon(self, ws: Worksheet) -> None:
        _set_up(ws)
        for letter, width in _SALON_WIDTHS.items():
            ws.column_dimensions[letter].width = width
        filled = {
            "main_language": self._main,
            "enabled_languages": ", ".join(self._languages),
            "timezone": _TIMEZONE,
            "currency": _CURRENCY,
        }
        fields = {
            field: list(codes)
            for field, codes in groupby(
                _in_order(SALON_CODES, self._order), key=lambda code: code.field
            )
        }
        row = 0
        for section, names in _SECTIONS.items():
            row += 1
            # Text only in column B: the reader takes it for an explanation.
            heading = ws.cell(row, 2, f"\n{self._texts.sections[section]}")
            heading.font = Font(name=_FONT, size=11, bold=True)
            heading.alignment = Alignment(wrap_text=True)
            for code in (code for name in names for code in fields[name]):
                row += 1
                rare = section in ("filled", "rare")
                kind = "rare" if rare else "required" if code.required else "optional"
                top, note, value = (ws.cell(row, column) for column in (1, 2, 3))
                top.value = code.code
                note.value = self._explanation(ws.title, code)
                _style_heading(top, kind)
                _style_heading(note, None)
                _style_input(value, rare=rare, is_list=bool(code.allowed))
                value.value = filled.get(code.code)
                if code.allowed:
                    self._add_list(ws, value.coordinate, code.allowed)
                if self._is_unused(code):
                    ws.row_dimensions[row].hidden = True
                elif code.required:
                    _turn_green(ws, value.coordinate, _is_empty(value.coordinate))

    def _write_table(self, ws: Worksheet) -> None:
        _set_up(ws)
        ws.freeze_panes = f"A{FIRST_DATA_LINE}"
        codes = self._sheets[ws.title]
        # Its rows are known: one per weekday, already named.
        weekdays = codes[0].allowed if codes[0].code == "weekday" else ()
        last_row = FIRST_DATA_LINE + len(weekdays) - 1 if weekdays else LAST_ROW
        started = f"COUNTA($A{FIRST_DATA_LINE}:${get_column_letter(len(codes))}{FIRST_DATA_LINE})>0"
        for column, code in enumerate(codes, 1):
            letter = get_column_letter(column)
            rare = "_focus_" in code.code
            kind = "rare" if rare else "required" if code.required else "optional"
            top, note = ws.cell(1, column, code.code), ws.cell(2, column)
            note.value = self._explanation(
                ws.title, code, prefix=f"{EXPLANATION_MARKER} " if column == 1 else ""
            )
            _style_heading(top, kind)
            _style_heading(note, kind)

            dimension = ws.column_dimensions[letter]
            dimension.width = _WIDTHS.get(_base(code), _WIDTH)
            target = _KEY_LISTS.get((ws.title, code.code))
            is_list = bool(target or code.allowed) and code.code != "weekday"
            if weekdays:
                for row, day in enumerate(weekdays, FIRST_DATA_LINE):
                    cell = ws.cell(row, column, day if code.code == "weekday" else None)
                    _style_input(cell, rare=code.code == "weekday", is_list=is_list)
                    cell.protection = Protection(locked=code.code == "weekday")
            else:
                # The whole column, so that a new row and row 2000 have it too.
                _style_input(dimension, rare=rare, is_list=is_list)

            first = f"{letter}{FIRST_DATA_LINE}"
            where = f"{first}:{letter}{last_row}"
            if target:
                self._add_key_list(ws, where, target)
            elif is_list:
                self._add_list(ws, where, code.allowed)
            if self._is_unused(code):
                dimension.hidden = True
            elif code.required and code.code != "weekday":
                _turn_green(ws, where, f"AND({_is_empty(first)},{started})")
        if not weekdays:
            # Excel deletes a row of a protected sheet only when all its cells
            # are unlocked, the empty ones on the right included.
            rest = ws.column_dimensions[get_column_letter(len(codes) + 1)]
            rest.min, rest.max = len(codes) + 1, 16_384
            rest.protection = Protection(locked=False)

    def _write_instructions(self, ws: Worksheet) -> None:
        _set_up(ws)
        for letter, width in {"A": 5, "B": 26, "C": 17, "D": 17, "E": 17, "F": 17, "G": 17}.items():
            ws.column_dimensions[letter].width = width
        names = self._texts.languages
        facts = _FACTS | {
            "main_language": names[self._main],
            "site_languages": ", ".join(names[code] for code in self._languages),
        }
        row = 0
        for kind, text in self._texts.instructions:
            row += 1
            if kind == "palettes":
                self._write_palettes(ws, row)
                continue
            cell = ws.cell(row, 2, text.format(**facts))
            cell.font = Font(name=_FONT, size=10)
            mark = ws.cell(row, 1)
            if kind == "title":
                cell.font = Font(name=_FONT, size=16, bold=True)
            elif kind == "head":
                # A line above it, instead of an empty row.
                cell.value = f"\n{cell.value}"
                cell.font = Font(name=_FONT, size=12, bold=True)
                cell.alignment = Alignment(wrap_text=True)
            elif kind == "item":
                mark.value = "•"
                mark.alignment = Alignment(horizontal="right")
            elif kind != "text":
                mark.border = _BORDER
                colours = {"required": _EMPTY_REQUIRED, "rare": _GREY}
                if kind in colours:
                    mark.fill = _fill(colours[kind])

    def _write_palettes(self, ws: Worksheet, row: int) -> None:
        """Every palette as the site shows it in the light theme."""
        for column, head in enumerate(self._texts.palette_heads, 2):
            cell = ws.cell(row, column, head)
            cell.font = Font(name=_FONT, size=9, color="595959")
            cell.alignment = Alignment(horizontal="left" if column == 2 else "center")
        palettes = json.loads(PALETTES_FILE.read_text(encoding="utf-8"))["palettes"]
        for name, themes in palettes.items():
            row += 1
            colours = {role: colour.lstrip("#") for role, colour in themes["light"].items()}
            cell = ws.cell(row, 2, _rich(name, self._texts.meanings[name]))
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            pairs = (
                ("bg", "ink"),
                ("card", "ink"),
                ("ink", "bg"),
                ("muted", "bg"),
                ("accent", "on-accent"),
            )
            samples = zip(pairs, self._texts.palette_samples, strict=True)
            for column, ((back, front), text) in enumerate(samples, 3):
                cell = ws.cell(row, column, text)
                cell.fill = _fill(colours[back])
                cell.font = Font(name=_FONT, size=10, color=colours[front])
                cell.alignment = Alignment(horizontal="center", vertical="center")
                cell.border = _BORDER

    # --- parts of a sheet ----------------------------------------------------------------

    def _is_unused(self, code: Code) -> bool:
        language = code.language or _ONLY_WITH.get(code.code)
        return language is not None and language not in self._languages

    def _explanation(self, sheet: str, code: Code, prefix: str = "") -> CellRichText:
        texts = self._texts
        base = _base(code)
        name = f"{base}_*" if code.language else code.code
        own = texts.fields[sheet]
        label, text = own[name] if name in own else texts.fields["*"][name]
        facts = _FACTS
        if code.language:
            facts = _FACTS | {"language": texts.languages[code.language]}
            if "{example}" in text:
                facts["example"] = EXAMPLES[sheet, base][code.language]
                if code.language != self._main:
                    text = texts.other_language
        parts = [text.format(**facts), self._values(code.allowed)]
        if code.default not in (None, ""):
            parts.append(texts.if_empty.format(default=_shown(code.default)))
        star = " *" if code.required else ""
        return _rich(
            f"{prefix}{label.format(**facts)}{star}", "\n".join(part for part in parts if part)
        )

    def _values(self, allowed: Sequence[str]) -> str:
        """The allowed values, each with its meaning."""
        meanings = self._texts.meanings
        if not any(value in meanings for value in allowed):
            return self._texts.any_of.format(values=", ".join(allowed)) if allowed else ""
        lines = [f"{value}: {meanings[value]}" for value in allowed]
        return "\n".join(lines) if len(lines) > 2 else f"{', '.join(lines)}."

    def _add_list(self, ws: Worksheet, where: str, values: Sequence[str]) -> None:
        # Typed into the rule itself: the template has no hidden sheets.
        self._add_rule(
            ws,
            where,
            f'"{",".join(values)}"',
            self._texts.list_prompt.format(values=", ".join(values)),
            strict=True,
        )

    def _add_key_list(self, ws: Worksheet, where: str, sheet: str) -> None:
        """Only as long as there are keys: in a list with empty entries Excel
        starts at the first of those. A key after a gap can still be typed."""
        codes = [code.code for code in self._sheets[sheet]]
        column = f"${get_column_letter(codes.index('key') + 1)}$"
        # Counted from the explanation row, which cannot be deleted.
        above = f"{sheet}!{column}{FIRST_DATA_LINE - 1}"
        keys = f"{sheet}!{column}{FIRST_DATA_LINE}:{column}{LAST_ROW}"
        self._add_rule(
            ws,
            where,
            f"OFFSET({above},1,0,MAX(1,COUNTA({keys})),1)",
            self._texts.keys_prompt.format(sheet=sheet),
            strict=False,
        )

    def _add_rule(
        self, ws: Worksheet, where: str, formula: str, prompt: str, *, strict: bool
    ) -> None:
        """``strict``: Excel refuses any other value."""
        rule = DataValidation(type="list", formula1=formula, allow_blank=True)
        rule.showErrorMessage = strict
        rule.error = self._texts.list_error if strict else None
        rule.showInputMessage = True
        rule.promptTitle, rule.prompt = self._texts.list_title, prompt
        rule.add(where)
        ws.add_data_validation(rule)


# --- helpers -----------------------------------------------------------------------------


def _base(code: Code) -> str:
    """ "name" for "name_ka"."""
    return code.code.removesuffix(f"_{code.language}") if code.language else code.code


def _in_order[C: (SalonCode, TableCode)](codes: Iterable[C], languages: Sequence[str]) -> list[C]:
    """The language codes of one field in the order of ``languages``."""
    result: list[C] = []
    for _, group in groupby(codes, key=lambda code: (_base(code), code.language is not None)):
        result += sorted(
            group, key=lambda code: languages.index(code.language) if code.language else 0
        )
    return result


def _shown(default: object) -> str:
    """A default as it would be typed into the cell."""
    if isinstance(default, bool):
        return "yes" if default else "no"
    return format(default, "f") if isinstance(default, Decimal) else str(default)


def _rich(label: str, text: str) -> CellRichText:
    return CellRichText(
        TextBlock(InlineFont(rFont=_FONT, sz=10, b=True), f"{label}\n"),
        TextBlock(InlineFont(rFont=_FONT, sz=9), text),
    )


def _fill(colour: str) -> PatternFill:
    return PatternFill("solid", start_color=colour, end_color=colour)


def _set_up(ws: Worksheet) -> None:
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = "9"  # A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    # Against accidents only, so there is no password. False means allowed.
    ws.protection.sheet = True
    ws.protection.formatCells = False
    ws.protection.formatColumns = ws.protection.formatRows = False
    ws.protection.insertRows = ws.protection.deleteRows = False


def _style_heading(cell: StyleableObject, kind: str | None) -> None:
    cell.font = Font(name=_FONT, size=9, color="404040")
    cell.border = _BORDER
    cell.alignment = _TOP
    if kind is not None:
        cell.fill = _fill(_HEADINGS[kind])


def _style_input(cell: StyleableObject, *, rare: bool, is_list: bool) -> None:
    """A cell or a whole column."""
    # Text: Excel would change phone numbers, times and decimals.
    cell.number_format = "@"
    cell.font = Font(name=_FONT, size=10)
    cell.border = _LIST_BORDER if is_list else _BORDER
    cell.alignment = _TOP
    cell.protection = Protection(locked=False)
    if rare:
        cell.fill = _fill(_GREY)


def _is_empty(address: str) -> str:
    return f"LEN(TRIM({address}))=0"


def _turn_green(ws: Worksheet, where: str, formula: str) -> None:
    ws.conditional_formatting.add(where, FormulaRule([formula], fill=_fill(_EMPTY_REQUIRED)))


def _without_number_marks(data: bytes) -> bytes:
    """Without Excel's green corner on every price and hour ("number stored as
    text"), which openpyxl cannot switch off."""
    area = f"A1:{get_column_letter(100)}{LAST_ROW}"
    tag = f'<ignoredErrors><ignoredError sqref="{area}" numberStoredAsText="1"/></ignoredErrors>'
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as old,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new,
    ):
        for part in old.infolist():
            content = old.read(part)
            if part.filename.startswith("xl/worksheets/sheet"):
                content = re.sub(rb"(<pageSetup[^>]*/>)", rb"\1" + tag.encode(), content)
            new.writestr(part, content)
    return out.getvalue()
