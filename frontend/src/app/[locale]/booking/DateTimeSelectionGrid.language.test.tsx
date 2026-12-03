// @vitest-environment jsdom
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

import { usePageLanguage } from "@/lib/i18n/usePageLanguage";

import DateTimeSelectionGrid from "./DateTimeSelectionGrid";

// docs/DECISIONS.md § Localization (content), "Date and time format": the
// time buttons show 12-hour times in English, 24-hour times otherwise.
// vitest.setup.ts fixes the page language to "uk".
const DAY = "2026-08-17";
const SLOTS = ["2026-08-17T09:00:00+03:00", "2026-08-17T14:30:00+03:00"];

function renderGrid() {
  render(
    <DateTimeSelectionGrid
      availabilityByDay={{ [DAY]: SLOTS }}
      dateFrom={DAY}
      minDateFrom={DAY}
      entry="service"
      service="5"
      specialist="any"
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: DAY }));
}

afterEach(() => {
  vi.mocked(usePageLanguage).mockReturnValue("uk");
});

describe("DateTimeSelectionGrid time buttons", () => {
  it("test_english_time_buttons_are_12_hour", () => {
    vi.mocked(usePageLanguage).mockReturnValue("en");
    renderGrid();

    // Testing Library turns the U+00A0 into a plain space (CLAUDE.md), hence \s.
    expect(screen.getByRole("button", { name: /^9:00\sAM$/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^2:30\sPM$/ })).toBeInTheDocument();
  });

  it("test_ukrainian_time_buttons_are_24_hour", () => {
    renderGrid();

    expect(screen.getByRole("button", { name: "09:00" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "14:30" })).toBeInTheDocument();
  });
});
