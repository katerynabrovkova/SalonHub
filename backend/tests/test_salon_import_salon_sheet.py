"""
Stage 19, block F, sub-step F6: the Salon sheet and the contact normalisers
(docs/DECISIONS.md § Salon onboarding, § Salon look, § Localization). No
database.

One test goes through a real .xlsx file; the others build the reader's result
directly. The codes, limits and error texts are written out here, not read
from the code, so a changed one fails a test. Errors are compared as whole
tuples, so an extra error fails a test too.
"""

from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from tenants.models import Salon
from tenants.salon_import.salon_sheet import (
    FIELDS_FROM_OTHER_SHEETS,
    FIELDS_NEVER_IMPORTED,
    SALON_CODES,
    SALON_SHEET_SPEC,
    SalonSheet,
    parse_salon_sheet,
)
from tenants.salon_import.workbook import (
    WorkbookCell,
    WorkbookContents,
    WorkbookError,
    read_workbook,
)

LANGUAGES = ("en", "uk", "ka", "ru")
YES_NO = ("yes", "no")
FONTS = (
    "yeseva-one",
    "playfair-display",
    "cormorant-garamond",
    "prata",
    "lora",
    "forum",
    "montserrat",
    "raleway",
)
PALETTES = ("bordo-cream", "mocha-powder", "chocolate-vanilla", "olive-linen", "wine-ivory")


def _texts(field: str) -> list[tuple[str, bool, object, tuple[str, ...]]]:
    return [(f"{field}_{language}", False, None, ()) for language in LANGUAGES]


# Code, required, default, allowed values: the whole sheet, in its order.
TABLE: list[tuple[str, bool, object, tuple[str, ...]]] = [
    ("slug", True, None, ()),
    ("main_language", True, None, LANGUAGES),
    ("enabled_languages", True, None, ()),
    ("name", True, None, ()),
    *_texts("name"),
    ("timezone", True, None, ()),
    ("currency", True, None, ()),
    ("contact_email", True, None, ()),
    ("deposit_percentage", False, Decimal(20), ()),
    ("min_lead_time_hours", False, 3, ()),
    ("max_advance_days", False, 60, ()),
    ("slot_granularity_minutes", False, 15, ("5", "10", "15", "20", "30", "60")),
    *_texts("about"),
    ("phone", False, "", ()),
    ("whatsapp", False, "", ()),
    ("viber", False, "", ()),
    ("telegram", False, "", ()),
    ("instagram", False, "", ()),
    ("facebook", False, "", ()),
    *_texts("address"),
    *_texts("how_to_find_us"),
    ("latitude", False, None, ()),
    ("longitude", False, None, ()),
    ("cover", False, "", ()),
    ("cover_focus_x", False, 50, ()),
    ("cover_focus_y", False, 50, ()),
    ("logo", False, "", ()),
    ("palette", False, "bordo-cream", PALETTES),
    ("button_shape", False, "round", ("round", "soft")),
    ("heading_font", False, "yeseva-one", FONTS),
    ("show_reviews", False, True, YES_NO),
    ("show_gallery", False, True, YES_NO),
    ("show_team", False, True, YES_NO),
    ("headline_placement", False, "card", ("card", "cover")),
    ("empty_block_display", False, "hidden", ("hidden", "caption")),
    ("specialist_wording", False, "feminine", ("feminine", "general")),
    *_texts("home_headline"),
]
CODES = [code for code, *_ in TABLE]
# The line of each code when the sheet is in the template's order.
ROW = {code: row for row, code in enumerate(CODES, start=1)}

MINIMAL: dict[str, object] = {
    "slug": "bella",
    "main_language": "ka",
    "enabled_languages": "ka",
    "name": "Bella",
    "timezone": "Asia/Tbilisi",
    "currency": "GEL",
    "contact_email": "owner@example.com",
}
MINIMAL_VALUES: dict[str, object] = {
    "slug": "bella",
    "main_language": "ka",
    "enabled_languages": ["ka"],
    "name": {"ka": "Bella"},
    "timezone": "Asia/Tbilisi",
    "currency": "GEL",
    "contact_email": "owner@example.com",
    "deposit_percentage": Decimal(20),
    "min_lead_time_hours": 3,
    "max_advance_days": 60,
    "slot_granularity_minutes": 15,
    "about": {},
    "phone": "",
    "whatsapp": "",
    "viber": "",
    "telegram": "",
    "instagram": "",
    "facebook": "",
    "address": {},
    "how_to_find_us": {},
    "latitude": None,
    "longitude": None,
    "cover_focus_x": 50,
    "cover_focus_y": 50,
    "palette": "bordo-cream",
    "button_shape": "round",
    "heading_font": "yeseva-one",
    "show_reviews": True,
    "show_gallery": True,
    "show_team": True,
    "headline_placement": "card",
    "empty_block_display": "hidden",
    "specialist_wording": "feminine",
    "home_headline": {},
}

EMPTY = "This field is required."
LANGUAGE_LIST = "Allowed values: en, uk, ka, ru."
LANGUAGES_LIST = "Allowed values: en, uk, ka, ru, separated by commas."
NOT_ENABLED = "This language is not in enabled_languages. Enable it, or empty this cell."
MISSING_TEXT = "This text is filled in for another language, so it is needed here too."
NO_COUNTRY_CODE = "Enter the number in international format, starting with + and the country code."
INVALID_NUMBER = "This is not a valid phone number."
NOT_TELEGRAM = (
    "This is not a Telegram username (5-32 letters, digits or _, starting with a letter, not "
    "ending with _). Enter the name, or a link like https://t.me/name."
)
NOT_INSTAGRAM = (
    "This is not an Instagram username (1-30 letters, digits, . or _, no dot at the start or end "
    "and no two dots together). Enter the name, or a link like https://www.instagram.com/name."
)
NOT_FACEBOOK = (
    "This is not a Facebook page username or numeric id (5-50 letters, digits or dots). "
    "Enter the name, or a link like https://www.facebook.com/name."
)
NOT_BOTH = "Enter both latitude and longitude, or leave both empty."
DEPOSIT = "Enter a number from 0 to 100 with at most 2 decimal places, without %."
WHOLE = "Enter a whole number, 0 or more."
MAX_DAYS = "Enter a whole number from 0 to 365."
SLOT_STEP = "The slot step must be 5, 10, 15, 20, 30 or 60 minutes."
FOCUS = "Enter a whole number from 0 to 100, without %."
LATITUDE = "Enter a number from -90 to 90 with a decimal point, for example 41.641519."
LONGITUDE = "Enter a number from -180 to 180 with a decimal point, for example 41.637127."
TIMEZONE = "Unknown time zone. Enter an area and a city, for example Asia/Tbilisi."
CURRENCY = "Enter a three-letter currency code in capital letters, for example GEL."
EMAIL = "Enter a valid email address."
SLUG = (
    "Enter 1-50 lowercase letters (a-z), digits or hyphens, with no hyphen at the start or end. "
    '"www" is reserved.'
)
PHOTO_PATH = "Enter only the file name, without a folder. The photo lies next to the workbook."
PHOTO_TYPE = "The photo must be a .jpg, .jpeg, .png or .webp file."

# A cell the reader has already refused.
REFUSED = object()


# --- helpers ---------------------------------------------------------------------------


def _contents(cells: dict[str, object], codes: list[str]) -> WorkbookContents:
    """What the reader returns for a Salon sheet with ``codes``, one per line."""
    row = {}
    for position, code in enumerate(codes, start=1):
        value = cells.get(code)
        refused = value is REFUSED
        assert refused or value is None or isinstance(value, str | Decimal)
        row[code] = WorkbookCell(None if refused else value, position, "C", refused)  # type: ignore[arg-type]
    return WorkbookContents({"Salon": (row,)}, ())


def _parse(**cells: object) -> SalonSheet:
    """The minimal valid sheet with ``cells`` changed; None empties one."""
    assert set(cells) <= set(CODES)
    return parse_salon_sheet(_contents(MINIMAL | cells, CODES))


def _error(code: str, message: str, on: str) -> WorkbookError:
    """An error on the value cell of the code ``on``."""
    return WorkbookError(code=code, message=message, sheet="Salon", row=ROW[on], column="C")


def _typed(values: dict[str, object]) -> dict[str, tuple[type, object]]:
    """With the types, since 1 == True and 20 == Decimal(20)."""
    return {field: (type(value), value) for field, value in values.items()}


def _assert_parsed(sheet: SalonSheet, **changed: object) -> None:
    """No error, and exactly the minimal sheet's values with ``changed``."""
    assert sheet.errors == ()
    assert _typed(sheet.values) == _typed(MINIMAL_VALUES | changed)


def _assert_refused(sheet: SalonSheet, *errors: WorkbookError, without: set[str]) -> None:
    """Exactly ``errors``; the fields ``without`` have no value, all others do."""
    assert sheet.errors == errors
    assert (
        set(sheet.values) | set(sheet.photos) == (set(MINIMAL_VALUES) | {"cover", "logo"}) - without
    )


# --- the whole sheet -------------------------------------------------------------------


def test_full_sheet_from_a_real_workbook(tmp_path: Path) -> None:
    cells: dict[str, object] = {
        "slug": "bella-batumi",
        "main_language": "ka",
        "enabled_languages": "ka, en",
        "name_ka": "ბელა",
        "name_en": "Bella",
        "timezone": "Asia/Tbilisi",
        "currency": "GEL",
        "contact_email": "owner@example.com",
        "deposit_percentage": "12.5",
        "min_lead_time_hours": 2,
        "max_advance_days": "90",
        "slot_granularity_minutes": 30,
        "about_ka": "სილამაზის სალონი",
        "about_en": "A beauty salon",
        "phone": "+995 555 12 34 56",
        "whatsapp": "+995555123457",
        "viber": "+995555123458",
        "telegram": "bella_batumi",
        "instagram": "@bella.batumi",
        "facebook": "https://www.facebook.com/bella.batumi",
        "address_ka": "რუსთაველის 1",
        "address_en": "1 Rustaveli Ave",
        "how_to_find_us_ka": "ეზოდან",
        "how_to_find_us_en": "From the yard",
        "latitude": "41.641519",
        "longitude": 41.637127,
        "cover": "cover.jpg",
        "cover_focus_x": 30,
        "cover_focus_y": "70",
        "logo": "logo.png",
        "palette": "olive-linen",
        "button_shape": "soft",
        "heading_font": "lora",
        "show_reviews": "no",
        "show_gallery": "yes",
        "show_team": "no",
        "headline_placement": "cover",
        "empty_block_display": "caption",
        "specialist_wording": "general",
        "home_headline_ka": "შენი დრო",
        "home_headline_en": "Your time",
    }
    book = Workbook()
    page = book.active
    assert isinstance(page, Worksheet)
    page.title = "Salon"
    for code in CODES:
        page.append((code, "What it is", cells.get(code)))
    book.save(tmp_path / "salon.xlsx")

    contents = read_workbook(tmp_path / "salon.xlsx", [SALON_SHEET_SPEC])
    sheet = parse_salon_sheet(contents)

    assert contents.errors == ()
    assert sheet.errors == ()
    assert _typed(sheet.values) == _typed(
        {
            "slug": "bella-batumi",
            "main_language": "ka",
            "enabled_languages": ["ka", "en"],
            "name": {"ka": "ბელა", "en": "Bella"},
            "timezone": "Asia/Tbilisi",
            "currency": "GEL",
            "contact_email": "owner@example.com",
            "deposit_percentage": Decimal("12.5"),
            "min_lead_time_hours": 2,
            "max_advance_days": 90,
            "slot_granularity_minutes": 30,
            "about": {"ka": "სილამაზის სალონი", "en": "A beauty salon"},
            "phone": "+995555123456",
            "whatsapp": "+995555123457",
            "viber": "+995555123458",
            "telegram": "bella_batumi",
            "instagram": "bella.batumi",
            "facebook": "bella.batumi",
            "address": {"ka": "რუსთაველის 1", "en": "1 Rustaveli Ave"},
            "how_to_find_us": {"ka": "ეზოდან", "en": "From the yard"},
            "latitude": Decimal("41.641519"),
            "longitude": Decimal("41.637127"),
            "cover_focus_x": 30,
            "cover_focus_y": 70,
            "palette": "olive-linen",
            "button_shape": "soft",
            "heading_font": "lora",
            "show_reviews": False,
            "show_gallery": True,
            "show_team": False,
            "headline_placement": "cover",
            "empty_block_display": "caption",
            "specialist_wording": "general",
            "home_headline": {"ka": "შენი დრო", "en": "Your time"},
        }
    )
    assert sheet.photos == {"cover": "cover.jpg", "logo": "logo.png"}


def test_minimal_sheet_gives_the_defaults() -> None:
    sheet = _parse()

    _assert_parsed(sheet)
    assert sheet.photos == {"cover": "", "logo": ""}


def test_code_table() -> None:
    table = [(code.code, code.required, code.default, code.allowed) for code in SALON_CODES]

    assert table == TABLE
    assert [type(default) for _, _, default, _ in table] == [type(row[2]) for row in TABLE]


def test_every_salon_field_is_accounted_for() -> None:
    """A new Salon field fails here until it gets a code or is listed as never imported."""
    fields = {field.name for field in Salon._meta.get_fields() if field.concrete}
    filled = {code.field for code in SALON_CODES}

    assert filled <= fields
    assert FIELDS_NEVER_IMPORTED == {
        "id",
        "created_at",
        "updated_at",
        "is_active",
        "assistant_enabled",
        "cover_source_sha256",
        "logo_source_sha256",
    }
    assert FIELDS_FROM_OTHER_SHEETS == {"assistant_starters"}
    # Sorted lists, not a union: a field in two of the groups fails too.
    assert sorted([*filled, *FIELDS_NEVER_IMPORTED, *FIELDS_FROM_OTHER_SHEETS]) == sorted(fields)


def test_errors_come_in_the_order_of_the_sheet() -> None:
    """The codes may stand in any order, so the rows decide, not the code table."""
    codes = list(reversed(CODES))
    cells = MINIMAL | {"slug": None, "phone": "555", "palette": "pink", "logo": "logo.gif"}

    sheet = parse_salon_sheet(_contents(cells, codes))

    assert [(error.code, error.row) for error in sheet.errors] == [
        ("not_allowed", codes.index("palette") + 1),
        ("invalid_photo", codes.index("logo") + 1),
        ("invalid_contact", codes.index("phone") + 1),
        ("required", codes.index("slug") + 1),
    ]


# --- required fields and refused cells -------------------------------------------------


def test_empty_required_fields() -> None:
    sheet = _parse(**dict.fromkeys(MINIMAL))

    _assert_refused(
        sheet,
        *(_error("required", EMPTY, on=code) for code in MINIMAL),
        without=set(MINIMAL),
    )


def test_headline_on_the_cover_needs_neither_a_headline_nor_a_cover() -> None:
    sheet = _parse(headline_placement="cover")

    _assert_parsed(sheet, headline_placement="cover")
    assert sheet.photos["cover"] == ""


def test_refused_cells_are_not_reported_again() -> None:
    """A refused optional cell gets no default either: what it holds is unknown."""
    sheet = _parse(currency=REFUSED, palette=REFUSED, latitude=REFUSED, longitude="41.6")

    _assert_refused(sheet, without={"currency", "palette", "latitude"})


def test_codes_and_sheets_missing_from_the_file_are_not_reported_again() -> None:
    codes = [code for code in CODES if code not in ("currency", "palette", "about_ka")]
    missing_sheet = WorkbookError("missing_sheet", "This sheet is missing.", "Salon")

    sheet = parse_salon_sheet(_contents(MINIMAL, codes))

    _assert_refused(sheet, without={"currency", "palette", "about"})
    assert parse_salon_sheet(WorkbookContents({}, (missing_sheet,))) == SalonSheet({}, {}, ())


# --- languages -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("enabled", "message"),
    [
        ("ka, ge", f"Unsupported language code: 'ge'. {LANGUAGES_LIST}"),
        ("ka, en, ka", f"Each language can be enabled only once. {LANGUAGES_LIST}"),
        (",", f"At least one language must be enabled. {LANGUAGES_LIST}"),
    ],
    ids=["unknown", "repeated", "only_a_comma"],
)
def test_invalid_enabled_languages(enabled: str, message: str) -> None:
    """One error: without a valid list nothing is said about the texts or the main language."""
    sheet = _parse(enabled_languages=enabled, main_language="uk", about_en="A salon")

    _assert_refused(
        sheet,
        _error("invalid_languages", message, on="enabled_languages"),
        without={"enabled_languages", "name", "about"},
    )


@pytest.mark.parametrize(
    ("main", "code", "message"),
    [
        ("ge", "not_allowed", LANGUAGE_LIST),
        (
            "uk",
            "main_language_not_enabled",
            "The main language must be one of the enabled languages.",
        ),
    ],
    ids=["unknown", "not_enabled"],
)
def test_invalid_main_language(main: str, code: str, message: str) -> None:
    """The enabled list alone is enough to check the texts, so their errors are not held back."""
    sheet = _parse(enabled_languages="ka,en", main_language=main, about_ka="სალონი")

    _assert_refused(
        sheet,
        _error(code, message, on="main_language"),
        _error("missing_text", MISSING_TEXT, on="about_en"),
        without={"main_language", "about"},
    )


def test_text_in_a_language_that_is_not_enabled() -> None:
    sheet = _parse(address_ka="რუსთაველის 1", address_ru="Руставели 1")

    _assert_refused(
        sheet,
        _error("language_not_enabled", NOT_ENABLED, on="address_ru"),
        without={"address"},
    )


def test_text_missing_in_enabled_languages() -> None:
    """Every empty cell is named, for the salon name too. A refused cell does hold a text."""
    sheet = _parse(
        enabled_languages="ka, en, ru",
        name=None,
        name_en="Bella",
        about_ka=REFUSED,
        about_en="A beauty salon",
    )

    _assert_refused(
        sheet,
        _error("missing_text", MISSING_TEXT, on="name_ka"),
        _error("missing_text", MISSING_TEXT, on="name_ru"),
        _error("missing_text", MISSING_TEXT, on="about_ru"),
        without={"name", "about"},
    )


def test_one_salon_name_for_all_enabled_languages() -> None:
    sheet = _parse(enabled_languages="en, ka, ru", name="Bella")

    _assert_parsed(
        sheet,
        enabled_languages=["en", "ka", "ru"],
        name={"en": "Bella", "ka": "Bella", "ru": "Bella"},
    )


def test_one_salon_name_and_a_name_per_language() -> None:
    """The name of a language replaces the common one there only."""
    some = _parse(enabled_languages="en, ka, ru", name="Bella", name_ka="ბელა")
    every = _parse(name="Bella", name_ka="ბელა")

    _assert_parsed(
        some,
        enabled_languages=["en", "ka", "ru"],
        name={"en": "Bella", "ka": "ბელა", "ru": "Bella"},
    )
    _assert_parsed(every, name={"ka": "ბელა"})


def test_salon_name_in_a_language_that_is_not_enabled() -> None:
    """An error beside the common name too: enabled_languages may lack that language."""
    sheet = _parse(name="Bella", name_ru="Белла")

    _assert_refused(
        sheet, _error("language_not_enabled", NOT_ENABLED, on="name_ru"), without={"name"}
    )


@pytest.mark.parametrize(
    "cells",
    [
        {"name": REFUSED},
        {"name": REFUSED, "name_ka": "ბელა"},
        {"name": "Bella", "name_ka": REFUSED},
        {"name": None, "name_ka": REFUSED, "name_en": "Bella"},
    ],
    ids=["common", "common_beside_another", "one_language", "without_a_common_name"],
)
def test_refused_salon_name_is_not_reported_again(cells: dict[str, object]) -> None:
    """A refused cell is not empty: it neither lacks a name nor takes the common one."""
    sheet = _parse(enabled_languages="ka, en", **cells)

    _assert_refused(sheet, without={"name"})


def test_salon_names_while_the_languages_are_wrong() -> None:
    sheet = _parse(enabled_languages="ge", name="Bella", name_ka="ბელა")

    assert [error.code for error in sheet.errors] == ["invalid_languages"]
    assert "name" not in sheet.values


def test_longest_texts_in_georgian() -> None:
    """The limit is in characters: each of these letters takes three bytes."""
    sheet = _parse(
        about_ka="ა" * 2000,
        address_ka="ბ" * 255,
        how_to_find_us_ka="გ" * 200,
        home_headline_ka="დ" * 60,
    )

    _assert_parsed(
        sheet,
        about={"ka": "ა" * 2000},
        address={"ka": "ბ" * 255},
        how_to_find_us={"ka": "გ" * 200},
        home_headline={"ka": "დ" * 60},
    )


def test_too_long_texts_in_georgian() -> None:
    limits = {"about": 2000, "address": 255, "how_to_find_us": 200, "home_headline": 60}

    sheet = _parse(**{f"{field}_ka": "ა" * (limit + 1) for field, limit in limits.items()})

    _assert_refused(
        sheet,
        *(
            _error(
                "too_long",
                f"The text has {limit + 1} characters; at most {limit} are allowed.",
                on=f"{field}_ka",
            )
            for field, limit in limits.items()
        ),
        without=set(limits),
    )


# --- contacts --------------------------------------------------------------------------


def test_phone_numbers_in_common_spellings() -> None:
    """The last one has what a copied number brings along: invisible direction
    marks, no-break spaces and no-break hyphens."""
    sheet = _parse(
        phone="+995 (555) 12-34-56",
        whatsapp="+995.555.123.457",
        viber="\u202a+995\u00a0555\u2011123\u2011458\u202c",
    )

    _assert_parsed(sheet, phone="+995555123456", whatsapp="+995555123457", viber="+995555123458")


def test_invalid_phone_numbers() -> None:
    """Text without a "+", the same typed as a number, and a number that cannot exist."""
    sheet = _parse(phone="995 555 12 34 56", whatsapp=Decimal(995555123456), viber="+995 123")

    _assert_refused(
        sheet,
        _error("invalid_contact", NO_COUNTRY_CODE, on="phone"),
        _error("invalid_contact", NO_COUNTRY_CODE, on="whatsapp"),
        _error("invalid_contact", INVALID_NUMBER, on="viber"),
        without={"phone", "whatsapp", "viber"},
    )


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        (("Bella_Spa", "bella.ge", "Bella.Spa"), ("Bella_Spa", "bella.ge", "Bella.Spa")),
        (("@Bella_Spa", "@bella_spa", "@Bella.Spa"), ("Bella_Spa", "bella_spa", "Bella.Spa")),
        (
            (
                "https://t.me/Bella_Spa",
                "https://www.instagram.com/bella_spa/?igsh=MzRlODBi",
                "https://www.facebook.com/profile.php?id=100064512345678",
            ),
            ("Bella_Spa", "bella_spa", "100064512345678"),
        ),
        (
            ("telegram.me/Bella_Spa", "Instagram.com/bella_spa", "m.facebook.com/Bella.Spa/"),
            ("Bella_Spa", "bella_spa", "Bella.Spa"),
        ),
    ],
    ids=["name", "at_name", "full_link", "link_without_https"],
)
def test_account_names(typed: tuple[str, str, str], stored: tuple[str, str, str]) -> None:
    names = ("telegram", "instagram", "facebook")

    sheet = _parse(**dict(zip(names, typed, strict=True)))

    _assert_parsed(sheet, **dict(zip(names, stored, strict=True)))


def test_facebook_id_typed_as_a_number() -> None:
    _assert_parsed(_parse(facebook=Decimal(100064512345678)), facebook="100064512345678")


@pytest.mark.parametrize(
    ("telegram", "instagram", "facebook"),
    [
        (
            "https://instagram.com/bella_spa",
            "https://www.instagram.com.example.com/bella_spa",
            "https://facebook.com@example.com/bella.spa",
        ),
        (
            "https://t.me/share?url=bella",
            "https://www.instagram.com/p/C1a2b3c4d5e/",
            "https://www.facebook.com/groups/bella.spa",
        ),
        ("https://t.me/+AbCdEfGh1234", "instagram.com/explore", "facebook.com/profile.php"),
        ("t.me", "www.instagram.com", "facebook.com"),
        ("bell", "bella..spa", "bella-spa"),
        ("https://[bella_spa", "https://[bella_spa", "https://[bella_spa"),
    ],
    ids=["another_site", "not_a_profile", "service_page", "no_name", "not_a_name", "broken_link"],
)
def test_invalid_accounts(telegram: str, instagram: str, facebook: str) -> None:
    sheet = _parse(telegram=telegram, instagram=instagram, facebook=facebook)

    _assert_refused(
        sheet,
        _error("invalid_contact", NOT_TELEGRAM, on="telegram"),
        _error("invalid_contact", NOT_INSTAGRAM, on="instagram"),
        _error("invalid_contact", NOT_FACEBOOK, on="facebook"),
        without={"telegram", "instagram", "facebook"},
    )


@pytest.mark.parametrize(
    "typed",
    ["Bella_Spa", "@Bella_Spa", "https://www.instagram.com/Bella_Spa/"],
    ids=["name", "at_name", "link"],
)
def test_instagram_name_in_capitals(typed: str) -> None:
    _assert_parsed(_parse(instagram=typed), instagram="bella_spa")


@pytest.mark.parametrize(
    ("telegram", "instagram", "facebook"),
    [
        # A link parser drops the line break and joins the two halves.
        (
            "https://t.me/bella\nspa",
            "https://www.instagram.com/bella\nspa",
            "https://www.facebook.com/bella\nspa",
        ),
        ("instagram.com", "facebook.com", "instagram.com"),
        ("share", "explore", "profile.php"),
        # Credentials; the Kelvin sign, whose lowercase is a plain "k"; an id
        # that is a name.
        (
            "https://bella@t.me/bella_spa",
            "\u212aate_spa",
            "https://www.facebook.com/profile.php?id=bella.spa",
        ),
        ("@telegram.me", "@instagram.com", "@facebook.com"),
        # Only Facebook has profile.php, and an Instagram name may be all digits.
        (
            "https://t.me/boost?c=123456",
            "https://www.instagram.com/profile.php?id=12345",
            "https://www.facebook.com/photo/?fbid=122100000000000001&set=a.1221",
        ),
    ],
    ids=[
        "line_break",
        "bare_other_site",
        "bare_service_page",
        "disguised",
        "at_bare_site",
        "not_a_profile_either",
    ],
)
def test_accounts_that_would_link_elsewhere(telegram: str, instagram: str, facebook: str) -> None:
    test_invalid_accounts(telegram, instagram, facebook)


def test_long_account_id_typed_as_a_number() -> None:
    """Excel keeps 15 digits, so a longer number already names another account.
    The same id as text is whole."""
    message = (
        "Excel changes the last digits of a number this long. Format the cell as text and type "
        "the account again."
    )

    _assert_parsed(_parse(facebook="1000645123456789"), facebook="1000645123456789")
    _assert_refused(
        _parse(facebook=Decimal(1000645123456789), instagram=Decimal(1000645123456789)),
        _error("invalid_contact", message, on="instagram"),
        _error("invalid_contact", message, on="facebook"),
        without={"instagram", "facebook"},
    )


@pytest.mark.parametrize("site", ["fb.me", "fb.watch", "m.me", "messenger.com", "instagr.am"])
def test_short_domains_are_not_names(site: str) -> None:
    _assert_refused(
        _parse(instagram=site, facebook=site),
        _error("invalid_contact", NOT_INSTAGRAM, on="instagram"),
        _error("invalid_contact", NOT_FACEBOOK, on="facebook"),
        without={"instagram", "facebook"},
    )


@pytest.mark.parametrize("name", [".....", "photo.", "profile.php.", "facebook.com."])
def test_facebook_names_disguised_by_dots(name: str) -> None:
    _assert_refused(
        _parse(facebook=name),
        _error("invalid_contact", NOT_FACEBOOK, on="facebook"),
        without={"facebook"},
    )


@pytest.mark.parametrize("host", ["web.facebook.com", "ka-ge.facebook.com"])
def test_other_facebook_hosts(host: str) -> None:
    _assert_parsed(_parse(facebook=f"https://{host}/bella.spa"), facebook="bella.spa")


@pytest.mark.parametrize("host", ["ka-ge.facebook.com.example.com", "example-ka-ge.facebook.com"])
def test_hosts_that_only_look_like_a_facebook_language(host: str) -> None:
    _assert_refused(
        _parse(facebook=f"https://{host}/bella.spa"),
        _error("invalid_contact", NOT_FACEBOOK, on="facebook"),
        without={"facebook"},
    )


@pytest.mark.parametrize("line_break", ["\n", "\u2028"], ids=["line_feed", "line_separator"])
def test_phone_number_on_two_lines(line_break: str) -> None:
    """Joined, the two lines would be a valid number."""
    sheet = _parse(phone=f"+49 30 1234{line_break}5678")

    _assert_refused(
        sheet, _error("invalid_contact", NO_COUNTRY_CODE, on="phone"), without={"phone"}
    )


# --- numbers ---------------------------------------------------------------------------

NUMBER_CODES = (
    "deposit_percentage",
    "min_lead_time_hours",
    "max_advance_days",
    "slot_granularity_minutes",
    "latitude",
    "longitude",
    "cover_focus_x",
    "cover_focus_y",
)


@pytest.mark.parametrize(
    "typed",
    [
        ("0", "0", "0", "5", "-90", "-180", "0", "0"),
        tuple(map(Decimal, ("100", "1", "1", "60", "90", "180", "100", "100"))),
        ("99.99", "48.0", "365", "20", "41.641519", "+41.6", "33", "66.0"),
    ],
    ids=["lowest_as_text", "highest_as_numbers", "decimals_as_text"],
)
def test_numbers(typed: tuple[object, ...]) -> None:
    decimals = ("deposit_percentage", "latitude", "longitude")
    cells = dict(zip(NUMBER_CODES, typed, strict=True))

    sheet = _parse(**cells)

    _assert_parsed(
        sheet,
        **{
            code: Decimal(value) if code in decimals else int(Decimal(value))  # type: ignore[arg-type]
            for code, value in cells.items()
        },
    )


@pytest.mark.parametrize(
    "typed",
    [
        ("-1", "-1", "-1", "0", "-90.1", "-180.1", "-1", "-1"),
        # A whole number that the database column cannot hold.
        ("100.01", "2147483648", "2147483648", "45", "90.1", "180.1", "101", "101"),
        # The coordinates are out of range by less than the rounding.
        tuple(
            map(
                Decimal,
                ("9.999", "3.5", "60.5", "15.5", "90.0000001", "-180.0000001", "0.5", "9.5"),
            )
        ),
        ("20%", "3 h", "1_0", "15 min", "41,64", "41.6 E", "1e1", "٥٠"),
    ],
    ids=["too_low", "too_high", "not_exact", "not_a_number"],
)
def test_invalid_numbers(typed: tuple[object, ...]) -> None:
    sheet = _parse(**dict(zip(NUMBER_CODES, typed, strict=True)))

    messages = (DEPOSIT, WHOLE, MAX_DAYS, SLOT_STEP, LATITUDE, LONGITUDE, FOCUS, FOCUS)
    _assert_refused(
        sheet,
        *(
            _error("invalid_number", message, on=code)
            for code, message in zip(NUMBER_CODES, messages, strict=True)
        ),
        without=set(NUMBER_CODES),
    )


def test_booking_window_is_at_most_365_days() -> None:
    _assert_parsed(_parse(max_advance_days="365"), max_advance_days=365)
    _assert_refused(
        _parse(max_advance_days="366"),
        _error("invalid_number", MAX_DAYS, on="max_advance_days"),
        without={"max_advance_days"},
    )


def test_coordinates_are_rounded_to_6_decimals() -> None:
    """As text and as a number; a half goes away from zero, like the money rule."""
    sheet = _parse(latitude="41.64151933058741", longitude=Decimal("-41.6371265"))

    _assert_parsed(sheet, latitude=Decimal("41.641519"), longitude=Decimal("-41.637127"))


@pytest.mark.parametrize(
    ("filled", "empty"), [("latitude", "longitude"), ("longitude", "latitude")]
)
def test_only_one_coordinate(filled: str, empty: str) -> None:
    sheet = _parse(**{filled: "41.6"})

    _assert_refused(
        sheet,
        _error("missing_coordinate", NOT_BOTH, on=empty),
        without={"latitude", "longitude"},
    )


# --- fixed formats and lists -----------------------------------------------------------


@pytest.mark.parametrize(
    ("slug", "timezone", "currency", "email"),
    [
        ("Bella", "Tbilisi", "gel", "owner"),
        ("bella_spa", "UTC", "LARI", "owner@example"),
        ("bella-", "Asia/Batumi", "₾", "a@example.com, b@example.com"),
        ("www", "asia/tbilisi", "GE", "owner example.com"),
        ("b" * 51, "Etc/GMT-4", "GEL USD", "@example.com"),
    ],
    ids=["1", "2", "3", "4", "5"],
)
def test_invalid_formats(slug: str, timezone: str, currency: str, email: str) -> None:
    sheet = _parse(slug=slug, timezone=timezone, currency=currency, contact_email=email)

    _assert_refused(
        sheet,
        _error("invalid_value", SLUG, on="slug"),
        _error("invalid_value", TIMEZONE, on="timezone"),
        _error("invalid_value", CURRENCY, on="currency"),
        _error("invalid_value", EMAIL, on="contact_email"),
        without={"slug", "timezone", "currency", "contact_email"},
    )


def test_look_values_outside_their_lists() -> None:
    cells = {
        "palette": "pink",
        "button_shape": "square",
        "heading_font": "arial",
        "show_reviews": "TRUE",
        "show_gallery": "1",
        "show_team": "off",
        "headline_placement": "A",
        "empty_block_display": "Hidden",
        "specialist_wording": "masculine",
    }
    allowed = {code: values for code, _, _, values in TABLE}

    sheet = _parse(**cells)

    _assert_refused(
        sheet,
        *(
            _error("not_allowed", f"Allowed values: {', '.join(allowed[code])}.", on=code)
            for code in cells
        ),
        without=set(cells),
    )


# --- photo names -----------------------------------------------------------------------


def test_photo_names() -> None:
    sheet = _parse(cover="Обкладинка 1..2.JPG", logo="logo.webp")

    _assert_parsed(sheet)
    assert sheet.photos == {"cover": "Обкладинка 1..2.JPG", "logo": "logo.webp"}


@pytest.mark.parametrize(
    ("cover", "logo", "message"),
    [
        ("photos/cover.jpg", "/srv/logo.png", PHOTO_PATH),
        ("photos\\cover.jpg", "C:logo.png", PHOTO_PATH),
        ("..", "../logo.png", PHOTO_PATH),
        ("cover.heic", "logo.svg", PHOTO_TYPE),
        ("cover", ".png", PHOTO_TYPE),
    ],
    ids=["folder", "windows_path", "parent_folder", "other_type", "no_extension"],
)
def test_invalid_photo_names(cover: str, logo: str, message: str) -> None:
    sheet = _parse(cover=cover, logo=logo)

    _assert_refused(
        sheet,
        _error("invalid_photo", message, on="cover"),
        _error("invalid_photo", message, on="logo"),
        without={"cover", "logo"},
    )


def test_focus_without_a_cover_is_a_warning() -> None:
    """One, on the cover cell. None while the cover or a focus point has an error."""
    message = (
        "The focus points have no effect without a cover photo. "
        "Enter its file name here, or empty the focus points."
    )
    warned = [
        _parse(cover_focus_x="20", cover_focus_y="30"),
        _parse(cover_focus_y=Decimal(50)),
    ]
    silent = [
        _parse(),
        _parse(cover_focus_x="20", cover="cover.jpg"),
        _parse(cover_focus_x="20", cover="cover.gif"),
        _parse(cover_focus_x="20", cover=REFUSED),
        _parse(cover_focus_x="20", cover_focus_y="low"),
    ]

    warning = _error("focus_without_photo", message, on="cover")
    assert [(sheet.errors, sheet.warnings) for sheet in warned] == [((), (warning,))] * 2
    assert [([error.code for error in sheet.errors], sheet.warnings) for sheet in silent] == [
        ([], ()),
        ([], ()),
        (["invalid_photo"], ()),
        ([], ()),
        (["invalid_number"], ()),
    ]
