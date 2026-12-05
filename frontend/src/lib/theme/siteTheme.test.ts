// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

// docs/DECISIONS.md § Frontend › "Design system": light or dark is the
// visitor's choice, kept in the `site_theme` cookie (`light` or `dark`; the
// same attributes as `site_language`: a year, Path=/, host-only,
// SameSite=Lax, Secure on https, not httpOnly). Any other value counts as no
// choice. The switch sets `data-theme` on <html> without a reload.
//
// The module is loaded inside each test, so a missing module fails each test
// on its own.

// jsdom always serves http and its `location` cannot be replaced, so the
// https case makes the shared `secureAttribute` answer as on https.
vi.mock("@/lib/i18n/rememberedLanguage", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/i18n/rememberedLanguage")>();
  return { ...actual, secureAttribute: vi.fn(actual.secureAttribute) };
});

import { secureAttribute } from "@/lib/i18n/rememberedLanguage";

const YEAR_SECONDS = 365 * 24 * 60 * 60;

// A variable specifier: in the jsdom environment Vite resolves a literal
// dynamic import while transforming this file, so a missing module would fail
// the whole file instead of each test.
const SITE_THEME_MODULE = "./siteTheme";
const loadSiteTheme = (): Promise<typeof import("./siteTheme")> =>
  import(/* @vite-ignore */ SITE_THEME_MODULE);

/** Every string written to `document.cookie` while `action` runs. */
function cookieWrites(action: () => void): string[] {
  const setter = vi.spyOn(document, "cookie", "set");
  try {
    action();
    return setter.mock.calls.map(([value]) => String(value));
  } finally {
    setter.mockRestore();
  }
}

function attributes(write: string): string[] {
  return write.split(";").map((part) => part.trim().toLowerCase());
}

afterEach(() => {
  document.cookie = "site_theme=; max-age=0; path=/";
  delete document.documentElement.dataset.theme;
});

describe("parseTheme", () => {
  it.each(["light", "dark"])("test_accepts_a_valid_value_(%s)", async (value) => {
    const { parseTheme } = await loadSiteTheme();

    expect(parseTheme(value)).toBe(value);
  });

  it.each<{ name: string; value: string | null }>([
    { name: "empty", value: "" },
    { name: "upper_case", value: "Dark" },
    { name: "unknown", value: "auto" },
    { name: "with_extra", value: "dark;x" },
    { name: "leading_space", value: " light" },
    { name: "missing", value: null },
  ])("test_anything_else_is_no_choice_($name)", async ({ value }) => {
    const { parseTheme } = await loadSiteTheme();

    expect(parseTheme(value)).toBeNull();
  });
});

describe("setTheme", () => {
  it("test_writes_a_host_only_year_long_lax_cookie_for_the_whole_site", async () => {
    const { setTheme } = await loadSiteTheme();

    const writes = cookieWrites(() => setTheme("dark"));

    expect(writes).toHaveLength(1);
    const parts = attributes(writes[0]);
    expect(parts[0]).toBe("site_theme=dark");
    expect(parts).toContain("path=/");
    expect(parts).toContain(`max-age=${YEAR_SECONDS}`);
    expect(parts).toContain("samesite=lax");
    expect(parts.some((part) => part.startsWith("domain="))).toBe(false);
    // jsdom serves http, so no Secure.
    expect(parts).not.toContain("secure");
  });

  it("test_the_cookie_is_secure_on_https", async () => {
    const { setTheme } = await loadSiteTheme();
    vi.mocked(secureAttribute).mockClear();
    vi.mocked(secureAttribute).mockReturnValueOnce("; Secure");

    const writes = cookieWrites(() => setTheme("light"));

    expect(secureAttribute).toHaveBeenCalledTimes(1);
    expect(secureAttribute).toHaveBeenCalledWith(window.location.protocol);
    expect(writes).toHaveLength(1);
    const parts = attributes(writes[0]);
    expect(parts[0]).toBe("site_theme=light");
    expect(parts).toContain("secure");
  });

  it("test_sets_data_theme_on_html", async () => {
    const { setTheme } = await loadSiteTheme();

    setTheme("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    setTheme("light");
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
