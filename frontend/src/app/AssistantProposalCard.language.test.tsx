// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ProposalCard } from "@/lib/assistant/proposalCard";
import { usePageLanguage } from "@/lib/i18n/usePageLanguage";

import AssistantProposalCard from "./AssistantProposalCard";

// docs/DECISIONS.md § Frontend › "Site language" and § Localization
// (content), "Price format" / "Date and time format": the card's prices,
// dates and times follow the page language. vitest.setup.ts fixes the page
// language to "uk"; each test here sets its own. Testing Library turns the
// U+00A0 of prices and times into a plain space (CLAUDE.md), hence the \s.

function card(slots: string[]): ProposalCard {
  return {
    service: { id: 3, name: "Manicure", duration_minutes: 60 },
    specialist: "any",
    price: "1234.00",
    deposit: "247.00",
    due_at_visit: "987.00",
    currency: "GEL",
    slots,
  };
}

afterEach(() => {
  vi.mocked(usePageLanguage).mockReturnValue("uk");
});

describe("AssistantProposalCard in the page language", () => {
  it("test_georgian_date_line_is_never_capitalised", () => {
    vi.mocked(usePageLanguage).mockReturnValue("ka");

    render(
      <AssistantProposalCard
        card={card(["2026-11-14T09:00:00+04:00", "2026-11-14T14:30:00+04:00"])}
      />,
    );

    // "Შაბ" (Mtavruli, U+1CA8) would be an uppercased Georgian letter.
    expect(screen.getByText("შაბ, 14 ნოემბერი")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "14:30" })).toBeInTheDocument();
  });

  it("test_georgian_chips_on_different_days_keep_the_weekday_lowercase", () => {
    vi.mocked(usePageLanguage).mockReturnValue("ka");

    render(
      <AssistantProposalCard
        card={card(["2026-11-14T09:00:00+04:00", "2026-11-16T14:30:00+04:00"])}
      />,
    );

    expect(screen.getByRole("link", { name: "შაბ 09:00" })).toBeInTheDocument();
  });

  it("test_ukrainian_weekday_is_capitalised", () => {
    render(
      <AssistantProposalCard
        card={card(["2026-11-14T09:00:00+04:00", "2026-11-14T14:30:00+04:00"])}
      />,
    );

    expect(screen.getByText("Сб, 14 листопада")).toBeInTheDocument();
  });

  it("test_english_shows_12_hour_times_and_english_prices", () => {
    vi.mocked(usePageLanguage).mockReturnValue("en");

    render(
      <AssistantProposalCard
        card={card(["2026-11-14T09:00:00+04:00", "2026-11-14T14:30:00+04:00"])}
      />,
    );

    expect(screen.getByText("Sat, 14 November")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^9:00\sAM$/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^2:30\sPM$/ })).toBeInTheDocument();
    expect(screen.getByText("Вартість ₾1,234")).toBeInTheDocument();
  });

  it("test_one_slot_button_in_english", () => {
    vi.mocked(usePageLanguage).mockReturnValue("en");

    render(<AssistantProposalCard card={card(["2026-11-14T14:30:00+04:00"])} />);

    expect(
      screen.getByRole("link", { name: /^Записатися на 14 November, 2:30\sPM$/ }),
    ).toBeInTheDocument();
  });

  it("test_georgian_prices_group_four_digits", () => {
    vi.mocked(usePageLanguage).mockReturnValue("ka");

    render(<AssistantProposalCard card={card([])} />);

    expect(screen.getByText(/^Вартість 1\s234\s₾$/)).toBeInTheDocument();
  });
});
