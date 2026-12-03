/**
 * A backend amount in the page language's price format (docs/DECISIONS.md §
 * Localization (content), "Price format"): "64 ₾", "24,50 ₾", "1 234 ₾"
 * (uk, ka, ru) / "₾64", "₾24.50", "₾1,234" (en). The short symbol for GEL,
 * UAH, USD and EUR; any other currency shows its ISO code ("1 234 JPY" /
 * "JPY 1,234"). Whole amounts without decimals, otherwise two; groups of three
 * digits always. U+00A0 separates groups and the symbol, so a price never
 * breaks across lines.
 *
 * Written by hand, not with Intl.NumberFormat: ICU gives Russian "ლ" for the
 * lari and leaves Georgian four-digit amounts ungrouped, and an ICU update
 * could change a price silently. The backend's `core.formatting.format_price`
 * follows the same tables; both are checked against
 * shared/formatting/price_cases.json. The frontend never computes money: the
 * amount is the backend's decimal string, read as text, never as a float.
 */
import type { Language } from "@/lib/i18n/languages";

const NBSP = " ";

interface PriceStyle {
  group: string;
  decimal: string;
  symbolFirst: boolean;
}

const PRICE_STYLES: Record<Language, PriceStyle> = {
  en: { group: ",", decimal: ".", symbolFirst: true },
  uk: { group: NBSP, decimal: ",", symbolFirst: false },
  ka: { group: NBSP, decimal: ",", symbolFirst: false },
  ru: { group: NBSP, decimal: ",", symbolFirst: false },
};

const CURRENCY_SYMBOLS: Record<string, string> = { GEL: "₾", UAH: "₴", USD: "$", EUR: "€" };

/** A backend DecimalField string: digits, optionally up to two decimals. */
const AMOUNT = /^(\d+)(?:\.(\d{1,2}))?$/;

export function formatPrice(price: string, currencyCode: string, language: Language): string {
  const style = PRICE_STYLES[language];
  const match = AMOUNT.exec(price);
  if (style === undefined || match === null) {
    throw new Error(`Cannot format ${JSON.stringify(price)} as a price in ${language}.`);
  }
  const whole = match[1].replace(/^0+(?=\d)/, "");
  const cents = (match[2] ?? "").padEnd(2, "0");

  const groups: string[] = [];
  for (let end = whole.length; end > 0; end -= 3) {
    groups.unshift(whole.slice(Math.max(0, end - 3), end));
  }
  let number = groups.join(style.group);
  if (cents !== "00") {
    number = `${number}${style.decimal}${cents}`;
  }

  const symbol = CURRENCY_SYMBOLS[currencyCode];
  if (symbol === undefined) {
    return style.symbolFirst
      ? `${currencyCode}${NBSP}${number}`
      : `${number}${NBSP}${currencyCode}`;
  }
  return style.symbolFirst ? `${symbol}${number}` : `${number}${NBSP}${symbol}`;
}
