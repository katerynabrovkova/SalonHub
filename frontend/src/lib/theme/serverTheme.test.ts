import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/headers", () => ({ cookies: vi.fn() }));

import { cookies } from "next/headers";

// docs/DECISIONS.md § Frontend › "Design system": the root layout reads the
// `site_theme` cookie through this server helper (the proxy does not touch
// the theme). Only `light` and `dark` are a choice; anything else, or no
// cookie, is none, and the device setting applies.
//
// The module is loaded inside each test, so a missing module fails each test
// on its own.

const loadServerTheme = () => import("./serverTheme");

/** The request's cookies: only `site_theme`, with `value` (none if undefined). */
function requestCookies(value: string | undefined): void {
  vi.mocked(cookies).mockResolvedValue({
    get: (name: string) =>
      name === "site_theme" && value !== undefined ? { name, value } : undefined,
  } as unknown as Awaited<ReturnType<typeof cookies>>);
}

beforeEach(() => {
  vi.mocked(cookies).mockReset();
});

describe("getServerTheme", () => {
  it.each(["light", "dark"])("test_reads_the_site_theme_cookie_(%s)", async (value) => {
    requestCookies(value);
    const { getServerTheme } = await loadServerTheme();

    await expect(getServerTheme()).resolves.toBe(value);
  });

  it("test_an_invalid_value_is_no_choice", async () => {
    requestCookies("auto");
    const { getServerTheme } = await loadServerTheme();

    await expect(getServerTheme()).resolves.toBeNull();
  });

  it("test_no_cookie_is_no_choice", async () => {
    requestCookies(undefined);
    const { getServerTheme } = await loadServerTheme();

    await expect(getServerTheme()).resolves.toBeNull();
  });
});
