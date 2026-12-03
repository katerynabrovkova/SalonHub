"""
The price format (docs/DECISIONS.md § Localization (content), "Price
format", agreed 30.11.2026, rule details 03.12.2026): the short symbol
(₾ ₴ $ €), whole amounts without decimals, and the separators and the
symbol's position of the language. One rule for the emails and the
assistant here and for the frontend's `formatPrice`, kept in step by the
same cases: /shared/formatting/price_cases.json, read by both suites. A
missing file fails; it is never skipped.
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from core import formatting
from core.i18n import SUPPORTED_LANGUAGES

SHARED_CASES = Path("/shared/formatting/price_cases.json")
CURRENCIES = ("GEL", "UAH", "USD", "EUR")
NBSP = " "


def _cases() -> list[dict[str, str]]:
    return json.loads(SHARED_CASES.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize(
    "case",
    _cases(),
    ids=lambda case: f"{case['language']}-{case['currency']}-{case['amount']}",
)
def test_shared_case(case):
    assert (
        formatting.format_price(Decimal(case["amount"]), case["currency"], case["language"])
        == case["expected"]
    )


def test_the_shared_cases_cover_every_language_and_currency():
    covered = {(case["language"], case["currency"]) for case in _cases()}

    assert covered == {(lang, currency) for lang in SUPPORTED_LANGUAGES for currency in CURRENCIES}


@pytest.mark.parametrize(
    ("lang", "expected"),
    [("en", f"JPY{NBSP}1,234"), ("uk", f"1{NBSP}234{NBSP}JPY")],
)
def test_an_unknown_currency_shows_its_iso_code(lang, expected):
    assert formatting.format_price(Decimal("1234.00"), "JPY", lang) == expected


def test_an_unsupported_language_raises():
    with pytest.raises(KeyError):
        formatting.format_price(Decimal("64.00"), "GEL", "fr")


def test_a_negative_amount_raises():
    with pytest.raises(ValueError):
        formatting.format_price(Decimal("-64.00"), "GEL", "uk")
