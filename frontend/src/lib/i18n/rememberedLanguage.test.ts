// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  clearPendingLanguageChoice,
  hasPendingLanguageChoice,
  markLanguageChoicePending,
  readRememberedLanguage,
  rememberLanguage,
  secureAttribute,
} from "./rememberedLanguage";

// docs/DECISIONS.md § Frontend › "Site language": the manual choice in the
// switcher is kept in our own host-only `site_language` cookie (a year, for
// later visits on this device); a choice made while logged out also writes
// the session-only `site_language_pending` marker, which the next login
// reads (§ Identity).

const YEAR_SECONDS = 365 * 24 * 60 * 60;

function clearCookies() {
  document.cookie = "site_language=; max-age=0; path=/";
  document.cookie = "site_language_pending=; max-age=0; path=/";
}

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
  clearCookies();
});

describe("site_language", () => {
  it("test_remember_writes_a_host_only_year_long_lax_cookie_for_the_whole_site", () => {
    const writes = cookieWrites(() => rememberLanguage("en"));

    expect(writes).toHaveLength(1);
    const parts = attributes(writes[0]);
    expect(parts[0]).toBe("site_language=en");
    expect(parts).toContain("path=/");
    expect(parts).toContain(`max-age=${YEAR_SECONDS}`);
    expect(parts).toContain("samesite=lax");
    expect(parts.some((part) => part.startsWith("domain="))).toBe(false);
    // jsdom serves http, so no Secure (production https gets it).
    expect(parts).not.toContain("secure");
  });

  it.each([
    { protocol: "https:", expected: "; Secure" },
    { protocol: "http:", expected: "" },
  ])("test_secure_only_on_https_($protocol)", ({ protocol, expected }) => {
    expect(secureAttribute(protocol)).toBe(expected);
  });

  it("test_read_returns_the_remembered_language", () => {
    document.cookie = "site_language=ka; path=/";

    expect(readRememberedLanguage()).toBe("ka");
  });

  it("test_read_gives_null_without_the_cookie", () => {
    expect(readRememberedLanguage()).toBeNull();
  });

  it.each([
    { name: "unknown_code", value: "xx" },
    { name: "empty", value: "" },
    { name: "upper_case", value: "EN" },
    { name: "region", value: "en-US" },
  ])("test_read_gives_null_for_an_invalid_value_($name)", ({ value }) => {
    document.cookie = `site_language=${value}; path=/`;

    expect(readRememberedLanguage()).toBeNull();
  });
});

describe("site_language_pending", () => {
  it("test_mark_writes_a_session_only_host_only_lax_cookie", () => {
    const writes = cookieWrites(() => markLanguageChoicePending());

    expect(writes).toHaveLength(1);
    const parts = attributes(writes[0]);
    expect(parts[0]).toBe("site_language_pending=1");
    expect(parts).toContain("path=/");
    expect(parts).toContain("samesite=lax");
    expect(parts.some((part) => part.startsWith("max-age="))).toBe(false);
    expect(parts.some((part) => part.startsWith("expires="))).toBe(false);
    expect(parts.some((part) => part.startsWith("domain="))).toBe(false);
  });

  it("test_has_pending_is_true_after_marking", () => {
    markLanguageChoicePending();

    expect(hasPendingLanguageChoice()).toBe(true);
  });

  it("test_has_pending_is_false_without_the_marker", () => {
    document.cookie = "site_language=en; path=/";

    expect(hasPendingLanguageChoice()).toBe(false);
  });

  it("test_clear_removes_the_marker_and_keeps_the_remembered_language", () => {
    document.cookie = "site_language=en; path=/";
    markLanguageChoicePending();

    clearPendingLanguageChoice();

    expect(hasPendingLanguageChoice()).toBe(false);
    expect(readRememberedLanguage()).toBe("en");
  });
});
