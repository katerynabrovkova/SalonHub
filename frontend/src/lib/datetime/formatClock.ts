/**
 * Wall-clock times and Intl date locales in the page language
 * (docs/DECISIONS.md § Localization (content), "Date and time format",
 * changed 03.12.2026): English shows 12-hour times with AM/PM ("9:05 AM",
 * "2:30 PM"), Ukrainian, Russian and Georgian 24-hour ("09:05", "14:30").
 * Built by hand, not with Intl: en-GB writes "am"/"pm", en-US puts a
 * narrow no-break space before them. A non-breaking space keeps "PM" with
 * its digits. The same rule as the backend's `core.formatting.format_clock`.
 */
import type { Language } from "@/lib/i18n/languages";

/** `hhmm` is a 24-hour "HH:MM", as cut from a salon-local ISO string. */
export function formatClock(hhmm: string, language: Language): string {
  if (language !== "en") {
    return hhmm;
  }
  const [hour, minute] = hhmm.split(":");
  const hours = Number(hour);
  return `${hours % 12 || 12}:${minute} ${hours < 12 ? "AM" : "PM"}`;
}

/**
 * The Intl locale for month and weekday names: English dates are written in
 * the British day-month order ("14 November"), the same as the emails.
 */
export function intlDateLocale(language: Language): string {
  return language === "en" ? "en-GB" : language;
}
