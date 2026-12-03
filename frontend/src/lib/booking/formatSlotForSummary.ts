/**
 * Formats a booking slot's ISO datetime for the step-4 summary (Stage 15
 * item 5, Cycle D) in the page language, e.g. "24 вересня, 14:30" /
 * "24 September, 2:30 PM" (docs/DECISIONS.md § Localization (content), "Date
 * and time format"). Pure string/`Date.UTC` arithmetic only, entirely
 * anchored to the ISO string's own characters -- never `new Date(iso)` read
 * back in the local timezone. `iso` already carries the salon's own UTC
 * offset (same shape as `available_times`), so both the calendar date and the
 * wall-clock time it should display are already sitting in the string itself
 * -- re-deriving either through `Date`'s local-timezone getters would risk
 * showing a different day/hour than what the customer actually picked.
 */
import { formatClock, intlDateLocale } from "@/lib/datetime/formatClock";
import type { Language } from "@/lib/i18n/languages";

export function formatSlotForSummary(iso: string, language: Language): string {
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);

  const dateText = new Intl.DateTimeFormat(intlDateLocale(language), {
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));

  return `${dateText}, ${formatClock(iso.slice(11, 16), language)}`;
}
