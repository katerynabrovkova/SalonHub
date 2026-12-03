// @vitest-environment jsdom
import { renderHook } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

import uk from "../../../messages/uk.json";

// vitest.setup.ts replaces this hook with a fixed Ukrainian translator for
// component tests; this file tests the real one, through next-intl's provider.
vi.unmock("@/lib/i18n/reviewCount");

import { useReviewCount } from "./reviewCount";

function reviewCountIn(locale: string): (count: number) => string {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <NextIntlClientProvider locale={locale} messages={uk}>
      {children}
    </NextIntlClientProvider>
  );
  return renderHook(() => useReviewCount(), { wrapper }).result.current;
}

// docs/DECISIONS.md § "Stage 17 sub-step order", 17.6-pre: Ukrainian plural
// forms for review counts, shared by SpecialistCard and the assistant card.
// Since Stage 18 step 10 the words live in messages/uk.json (§ Localization
// (content), "Platform texts in translation files").
describe("useReviewCount", () => {
  it.each([
    [1, "1 відгук"],
    [2, "2 відгуки"],
    [4, "4 відгуки"],
    [5, "5 відгуків"],
    [11, "11 відгуків"],
    [12, "12 відгуків"],
    [21, "21 відгук"],
    [22, "22 відгуки"],
    [25, "25 відгуків"],
    [111, "111 відгуків"],
  ])("test_count_uses_the_ukrainian_plural_(%i)", (count, text) => {
    expect(reviewCountIn("uk")(count)).toBe(text);
  });
});
