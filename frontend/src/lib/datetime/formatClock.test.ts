import { describe, expect, it } from "vitest";

import { formatClock } from "./formatClock";

// docs/DECISIONS.md § Localization (content), "Date and time format"
// (changed 03.12.2026): English shows 12-hour times with AM/PM, Ukrainian,
// Russian and Georgian 24-hour. A non-breaking space keeps "PM" with its
// digits. The same rule as the backend's `core.formatting.format_clock`.
const NBSP = " ";

describe("formatClock", () => {
  it.each([
    ["00:30", `12:30${NBSP}AM`],
    ["09:05", `9:05${NBSP}AM`],
    ["11:59", `11:59${NBSP}AM`],
    ["12:00", `12:00${NBSP}PM`],
    ["14:30", `2:30${NBSP}PM`],
    ["23:45", `11:45${NBSP}PM`],
  ])("test_english_uses_the_12_hour_clock_(%s)", (hhmm, expected) => {
    expect(formatClock(hhmm, "en")).toBe(expected);
  });

  it.each(["uk", "ka", "ru"] as const)("test_24_hour_clock_(%s)", (language) => {
    expect(formatClock("00:30", language)).toBe("00:30");
    expect(formatClock("09:05", language)).toBe("09:05");
    expect(formatClock("14:30", language)).toBe("14:30");
  });
});
