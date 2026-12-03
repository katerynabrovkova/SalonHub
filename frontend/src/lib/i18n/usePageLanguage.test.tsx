// @vitest-environment jsdom
import { renderHook } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

// vitest.setup.ts fixes this hook to "uk" for component tests; this file
// tests the real one, through next-intl's provider.
vi.unmock("@/lib/i18n/usePageLanguage");

import { usePageLanguage } from "./usePageLanguage";

function languageUnder(locale: string): string {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <NextIntlClientProvider locale={locale} messages={{}}>
      {children}
    </NextIntlClientProvider>
  );
  return renderHook(() => usePageLanguage(), { wrapper }).result.current;
}

// docs/DECISIONS.md § Frontend › "Site language": at render time the page
// language is next-intl's locale (the `[locale]` segment on the client, the
// proxy's header on the server), never getSiteLanguage(), which throws during
// a server render.
describe("usePageLanguage", () => {
  it.each(["en", "uk", "ka", "ru"])("test_returns_the_providers_language_(%s)", (locale) => {
    expect(languageUnder(locale)).toBe(locale);
  });

  it("test_a_locale_that_is_not_a_platform_language_falls_back_to_the_guard", () => {
    expect(languageUnder("fr")).toBe("uk");
  });
});
