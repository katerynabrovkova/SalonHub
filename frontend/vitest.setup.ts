import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import "@testing-library/jest-dom/vitest";

// docs/DECISIONS.md § Frontend › "Navigation": components take Link,
// useRouter (through useNavigatingRouter) and usePathname from
// @/i18n/navigation, which adds the page's language prefix and needs
// next-intl's provider. In component tests it is a passthrough to next/link
// and to whatever next/navigation mock the test file sets up, so those tests
// keep asserting the unprefixed hrefs the code passes. The prefixing itself is
// tested against the real module in src/i18n/navigation.test.tsx, which
// unmocks it.
vi.mock("@/i18n/navigation", async () => {
  const navigation = await import("next/navigation");
  const link = await import("next/link");
  return {
    Link: link.default,
    useRouter: () => navigation.useRouter(),
    usePathname: () => navigation.usePathname(),
    redirect: (...args: Parameters<typeof navigation.redirect>) => navigation.redirect(...args),
    getPathname: ({ href }: { href: string }) => href,
  };
});

// docs/DECISIONS.md § Frontend › "Site language": components read the page
// language with usePageLanguage() and the review-count words with
// useReviewCount(), both through next-intl's provider. Component tests have no
// provider, so the page language is "uk" by default (a vi.fn: a test sets
// another with `vi.mocked(usePageLanguage).mockReturnValue(...)`) and the
// review count uses the real Ukrainian messages through next-intl's own
// translator. The hooks themselves are tested against the real modules in
// their own test files, which unmock them.
vi.mock("@/lib/i18n/usePageLanguage", () => ({
  usePageLanguage: vi.fn(() => "uk"),
}));
vi.mock("@/lib/i18n/reviewCount", async () => {
  const { createTranslator } = await import("next-intl");
  const { default: messages } = await import("./messages/uk.json");
  const t = createTranslator({ locale: "uk", messages, namespace: "format" });
  return {
    useReviewCount: () => (count: number) => t("reviewCount", { count }),
  };
});

// vitest.config.mts doesn't set `test.globals: true`, so RTL's automatic
// afterEach(cleanup) (which only registers when it finds a global `afterEach`)
// never fires between tests. Register it explicitly instead — without this,
// component test files stack up unmounted DOM across tests in the same file.
afterEach(cleanup);

// jsdom 30 doesn't implement HTMLDialogElement.prototype.showModal/close at
// all (not a "not implemented" warning — the methods are simply undefined,
// so calling them throws a TypeError). Stub them here, test-environment
// only, so components using the real showModal()/close() API (for genuine
// modal semantics in the browser) don't crash under jsdom. Guarded by the
// typeof check because this file also runs for the plain-TypeScript logic
// tests that use vitest's default "node" environment, where
// HTMLDialogElement doesn't exist as a global at all. Never imported by
// production code.
if (typeof HTMLDialogElement !== "undefined") {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.removeAttribute("open");
  };
}
