"""
Human-facing datetime formatting (docs/DECISIONS.md § Step (d) decisions,
guest-token delivery). The first human-facing datetime text in the
codebase — every other salon.timezone conversion (scheduling/views.py,
booking/services.py) only ever produces machine formats (isoformat(),
.date()). English by default; Ukrainian tables added in Stage 11.5,
selected via the ``lang`` argument.

TEMPORARY until the translation step at the end of Stage 20
(docs/DECISIONS.md § Localization (content)): `ka` and `ru` are supported
languages but have no tables yet, so any language without a table renders
in English (``_table_lang``). That step adds their tables and removes this
guard.
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from zoneinfo import ZoneInfo

# Full names for the booking emails (docs/DECISIONS.md "Notifications":
# BOOKING_CONFIRMED and APPOINTMENT_REMINDER use the full weekday and the
# month in the genitive). Ukrainian weekdays come in two cases: nominative
# for "Коли: субота, ...", genitive after "до" in the refund-deadline
# sentence ("до 14:00 п'ятниці, 13 листопада").
_WEEKDAYS_FULL = {
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "uk": ("понеділок", "вівторок", "середа", "четвер", "п'ятниця", "субота", "неділя"),
}
_WEEKDAYS_UK_GENITIVE = (
    "понеділка",
    "вівторка",
    "середи",
    "четверга",
    "п'ятниці",
    "суботи",
    "неділі",
)
_MONTHS_FULL = {
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
    # Genitive, as after a day number: "14 листопада".
    "uk": (
        "січня",
        "лютого",
        "березня",
        "квітня",
        "травня",
        "червня",
        "липня",
        "серпня",
        "вересня",
        "жовтня",
        "листопада",
        "грудня",
    ),
}
_DURATION_UNITS = {"en": ("h", "min"), "uk": ("год", "хв")}

_WEEKDAY_ABBREVIATIONS = {
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "uk": ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"),
}
_MONTH_ABBREVIATIONS = {
    "en": (
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    ),
    "uk": (
        "січ.",
        "лют.",
        "бер.",
        "квіт.",
        "трав.",
        "черв.",
        "лип.",
        "серп.",
        "вер.",
        "жовт.",
        "лист.",
        "груд.",
    ),
}


_NBSP = " "


def format_clock(value: dt.time, lang: str | None) -> str:
    """
    A wall-clock time in the language's format (docs/DECISIONS.md §
    Localization (content), "Date and time format", changed 03.12.2026):
    English 12-hour with AM/PM ("9:05 AM", "2:30 PM", "12:30 AM"), every
    other language 24-hour ("09:05", "14:30"). A non-breaking space keeps
    "PM" with its digits. Built by hand, never strftime's %p (locale-bound).
    The same rule as the frontend's `formatClock`.
    """
    if lang == "en":
        hour = value.hour % 12 or 12
        suffix = "AM" if value.hour < 12 else "PM"
        return f"{hour}:{value.minute:02d}{_NBSP}{suffix}"
    return f"{value.hour:02d}:{value.minute:02d}"


def format_datetime_for_salon(
    when: dt.datetime, salon_timezone: str, lang: str | None = None
) -> str:
    """
    Converts `when` into the salon's local timezone and renders it like
    "Sat, 26 Sep 2026, 2:00 PM" / "Сб, 26 вер. 2026, 14:00" — abbreviated
    weekday, day, abbreviated month, full year, comma, the time in the
    table language's clock format (format_clock).

    ``lang`` selects the weekday/month table: "uk" renders Ukrainian
    abbreviations ("Сб, 26 вер. 2026, 14:00"); None, "en", or any code with
    no table (an unsupported one, or `ka`/`ru` until the translation step at
    the end of Stage 20) all render English. The component order is identical across languages
    (docs/DECISIONS.md § "Date formatting in localized emails").

    Deliberately does not use strftime's %a/%b: those pull weekday/month
    names from the server's system locale, so the same code would silently
    emit non-English names on a non-English-locale server. The weekday and
    month names are instead looked up from the fixed tables above, keyed by
    the converted datetime's .weekday()/.month, so the result is
    locale-proof by construction.
    """
    table_lang = _table_lang(lang)
    local = when.astimezone(ZoneInfo(salon_timezone))
    weekday = _WEEKDAY_ABBREVIATIONS[table_lang][local.weekday()]
    month = _MONTH_ABBREVIATIONS[table_lang][local.month - 1]
    time = format_clock(local.time(), table_lang)
    return f"{weekday}, {local.day:02d} {month} {local.year}, {time}"


def _table_lang(lang: str | None) -> str:
    # Keyed by the tables, not by SUPPORTED_LANGUAGES: a supported language
    # with no table yet renders in English instead of raising KeyError.
    # TEMPORARY until the translation step at the end of Stage 20 adds the
    # ka and ru tables (module docstring). Every table has the same keys.
    return lang if lang is not None and lang in _MONTHS_FULL else "en"


def format_time_for_salon(when: dt.datetime, salon_timezone: str, lang: str | None = None) -> str:
    """The time in the salon's time zone, in the table language's clock
    format: "14:00" / "2:00 PM" (format_clock)."""
    local = when.astimezone(ZoneInfo(salon_timezone))
    return format_clock(local.time(), _table_lang(lang))


def format_full_datetime_for_salon(
    when: dt.datetime, salon_timezone: str, lang: str | None = None
) -> str:
    """
    "субота, 14 листопада 2026, 14:00" / "Saturday, 14 November 2026,
    2:00 PM" in the salon's time zone: full weekday, the day without a
    leading zero, the full month (genitive in Ukrainian), the year, the time
    (docs/DECISIONS.md "Notifications", decided 10.11.2026; the clock format
    per language, format_clock). Same fixed tables and English fallback for
    a language without a table as format_datetime_for_salon, never strftime.
    """
    table_lang = _table_lang(lang)
    local = when.astimezone(ZoneInfo(salon_timezone))
    weekday = _WEEKDAYS_FULL[table_lang][local.weekday()]
    month = _MONTHS_FULL[table_lang][local.month - 1]
    time = format_time_for_salon(when, salon_timezone, table_lang)
    return f"{weekday}, {local.day} {month} {local.year}, {time}"


def format_deadline_for_salon(
    when: dt.datetime, salon_timezone: str, lang: str | None = None
) -> str:
    """
    The time and date that follow "до" / "until" in the refund-deadline
    sentence: "14:00 п'ятниці, 13 листопада" (weekday in the genitive) /
    "2:00 PM on Friday, 13 November". No year: the deadline is at most a few
    weeks ahead of the email.
    """
    table_lang = _table_lang(lang)
    local = when.astimezone(ZoneInfo(salon_timezone))
    time = format_time_for_salon(when, salon_timezone, table_lang)
    month = _MONTHS_FULL[table_lang][local.month - 1]
    if table_lang == "uk":
        return f"{time} {_WEEKDAYS_UK_GENITIVE[local.weekday()]}, {local.day} {month}"
    return f"{time} on {_WEEKDAYS_FULL['en'][local.weekday()]}, {local.day} {month}"


def format_duration(minutes: int, lang: str | None = None) -> str:
    """90 → "1 год 30 хв" / "1 h 30 min"; whole hours and minutes-only
    durations leave out the zero part ("1 год", "45 хв")."""
    hour_unit, minute_unit = _DURATION_UNITS[_table_lang(lang)]
    hours, rest = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} {hour_unit}")
    if rest or not hours:
        parts.append(f"{rest} {minute_unit}")
    return " ".join(parts)


@dataclass(frozen=True)
class _PriceStyle:
    group: str
    decimal: str
    symbol_first: bool


# docs/DECISIONS.md § Localization (content), "Price format" (30.11.2026,
# rule details 03.12.2026). Written by hand, not taken from CLDR: CLDR gives
# Russian "ლ" for the lari and leaves Georgian four-digit amounts ungrouped,
# and Babel has no narrow symbols at all. The frontend's `formatPrice`
# follows the same tables; both are checked against
# shared/formatting/price_cases.json. Keyed by every SUPPORTED_LANGUAGES code
# (the shared cases' coverage test fails for a language without a row).
_PRICE_STYLES = {
    "en": _PriceStyle(group=",", decimal=".", symbol_first=True),
    "uk": _PriceStyle(group=_NBSP, decimal=",", symbol_first=False),
    "ka": _PriceStyle(group=_NBSP, decimal=",", symbol_first=False),
    "ru": _PriceStyle(group=_NBSP, decimal=",", symbol_first=False),
}
_CURRENCY_SYMBOLS = {"GEL": "₾", "UAH": "₴", "USD": "$", "EUR": "€"}


def format_price(amount: Decimal, currency: str, lang: str) -> str:
    """
    A money amount in the language's price format: "64 ₾", "24,50 ₾",
    "1 234 ₾" (uk, ka, ru) / "₾64", "₾24.50", "₾1,234" (en). The short
    symbol for GEL, UAH, USD and EUR; any other currency shows its ISO code
    ("1 234 JPY" / "JPY 1,234"). Whole amounts without decimals, otherwise
    two; groups of three digits always. U+00A0 separates groups and the
    symbol, so a price never breaks across lines. Formats an amount the
    backend already computed (two decimal places); never rounds it. An
    unsupported language raises KeyError, a negative amount ValueError.
    """
    style = _PRICE_STYLES[lang]
    if amount < 0:
        raise ValueError("A price is never negative.")
    whole, cents = f"{amount.quantize(Decimal('0.01')):f}".split(".")
    groups: list[str] = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    number = style.group.join(groups)
    if cents != "00":
        number = f"{number}{style.decimal}{cents}"
    symbol = _CURRENCY_SYMBOLS.get(currency)
    if symbol is None:
        return f"{currency}{_NBSP}{number}" if style.symbol_first else f"{number}{_NBSP}{currency}"
    return f"{symbol}{number}" if style.symbol_first else f"{number}{_NBSP}{symbol}"
