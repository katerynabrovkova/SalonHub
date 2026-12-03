import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { SUPPORTED_LANGUAGES, type Language } from "@/lib/i18n/languages";

import { formatPrice } from "./formatPrice";

// docs/DECISIONS.md § Localization (content), "Price format": one rule for
// the frontend and the backend's `core.formatting.format_price`, kept in step
// by the same cases. /shared is a read-only mount of the repository's
// shared/ folder in both containers; a missing file fails, never skips.
const SHARED_CASES = "/shared/formatting/price_cases.json";
const CURRENCIES = ["GEL", "UAH", "USD", "EUR"];
const NBSP = " ";

interface PriceCase {
  amount: string;
  currency: string;
  language: Language;
  expected: string;
}

const CASES: PriceCase[] = JSON.parse(readFileSync(SHARED_CASES, "utf-8")).cases;

describe("formatPrice", () => {
  it.each(CASES)(
    "test_shared_case_($language $currency $amount)",
    ({ amount, currency, language, expected }) => {
      expect(formatPrice(amount, currency, language)).toBe(expected);
    },
  );

  it("test_the_shared_cases_cover_every_language_and_currency", () => {
    const covered = new Set(CASES.map((c) => `${c.language}-${c.currency}`));
    const expected = new Set(
      SUPPORTED_LANGUAGES.flatMap((language) =>
        CURRENCIES.map((currency) => `${language}-${currency}`),
      ),
    );
    expect(covered).toEqual(expected);
  });

  it.each([
    { language: "en" as const, expected: `JPY${NBSP}1,234` },
    { language: "uk" as const, expected: `1${NBSP}234${NBSP}JPY` },
  ])("test_an_unknown_currency_shows_its_iso_code_($language)", ({ language, expected }) => {
    expect(formatPrice("1234.00", "JPY", language)).toBe(expected);
  });

  it.each(["abc", "-64.00", "64.505", ""])(
    "test_a_value_that_is_not_a_backend_amount_throws_(%s)",
    (value) => {
      expect(() => formatPrice(value, "GEL", "uk")).toThrow();
    },
  );
});
