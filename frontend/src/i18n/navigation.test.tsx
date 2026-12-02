// @vitest-environment jsdom
import { render, renderHook, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

// The real module, not the passthrough every other test gets from
// vitest.setup.ts.
vi.unmock("@/i18n/navigation");

const nextPush = vi.fn();
const nextReplace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: nextPush,
    replace: nextReplace,
    prefetch: vi.fn(),
    back: vi.fn(),
    forward: vi.fn(),
    refresh: vi.fn(),
  }),
  usePathname: () => "/ka/specialists/3",
  useParams: () => ({ locale: "ka" }),
  redirect: vi.fn(),
  permanentRedirect: vi.fn(),
}));

import { SUPPORTED_LANGUAGES } from "@/lib/i18n/languages";

import { Link, usePathname, useRouter } from "./navigation";
import { routing } from "./routing";

// docs/DECISIONS.md § Frontend › "Navigation": internal links and router
// navigations keep the page's language, so a click never goes through the
// proxy's redirect (which could switch to the browser language).

function inKa({ children }: { children: ReactNode }) {
  return <NextIntlClientProvider locale="ka">{children}</NextIntlClientProvider>;
}

beforeEach(() => {
  nextPush.mockReset();
  nextReplace.mockReset();
});

describe("@/i18n/navigation", () => {
  it("test_link_adds_the_page_language_and_keeps_the_query", () => {
    render(<Link href="/services?category=8">services</Link>, { wrapper: inKa });

    expect(screen.getByText("services").getAttribute("href")).toBe("/ka/services?category=8");
  });

  it("test_router_push_adds_the_page_language_and_keeps_the_hash", () => {
    // The guest pay page is reached with the appointment id in the hash.
    const { result } = renderHook(() => useRouter(), { wrapper: inKa });

    result.current.push("/booking/pay#appointment_id=5");

    expect(nextPush.mock.calls[0][0]).toBe("/ka/booking/pay#appointment_id=5");
  });

  it("test_router_replace_adds_the_page_language", () => {
    const { result } = renderHook(() => useRouter(), { wrapper: inKa });

    result.current.replace("/login");

    expect(nextReplace.mock.calls[0][0]).toBe("/ka/login");
  });

  it("test_pathname_has_no_language_prefix", () => {
    const { result } = renderHook(() => usePathname(), { wrapper: inKa });

    expect(result.current).toBe("/specialists/3");
  });

  it("test_routing_uses_every_platform_language_always_prefixed_and_sets_no_cookie", () => {
    expect(routing.locales).toEqual(SUPPORTED_LANGUAGES);
    expect(routing.localePrefix).toBe("always");
    expect(routing.localeCookie).toBe(false);
  });
});
