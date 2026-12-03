/**
 * Formats an appointment time for display in the salon's own wall time
 * (docs/DECISIONS.md § "Appointment times in the salon's time zone", point
 * 2) in the page language: "15 лип. 2026 р., 12:15", "15 Jul 2026, 12:15 PM"
 * (§ Localization (content), "Date and time format"). `iso` carries the
 * salon's offset (e.g. "2026-07-15T12:15:00+03:00"), so the calendar date and
 * the wall-clock time to show are already in the string itself: both are
 * read from its characters, never from `new Date(iso)`'s local getters, which
 * would give the browser's zone instead of the salon's. Same approach as
 * formatSlotForSummary.
 *
 * The wall date is built as a UTC instant and formatted with
 * `timeZone: "UTC"`, which makes `Intl` print exactly those fields whatever
 * the browser's zone (`dateStyle: "medium"`); the time is formatClock's.
 */
import type { Language } from "@/lib/i18n/languages";

import { formatClock, intlDateLocale } from "./formatClock";

export function formatSalonDateTime(iso: string, language: Language): string {
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);

  const date = new Intl.DateTimeFormat(intlDateLocale(language), {
    dateStyle: "medium",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));

  return `${date}, ${formatClock(iso.slice(11, 16), language)}`;
}
