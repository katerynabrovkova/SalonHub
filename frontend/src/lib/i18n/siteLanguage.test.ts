// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import { SUPPORTED_LANGUAGES } from "./languages";
import { getSiteLanguage } from "./siteLanguage";

// docs/DECISIONS.md § Frontend › "Site language": in the browser the site
// language is the language prefix of the page address. The proxy redirects
// every page to an address with one, so the `uk` fallback is only a guard.

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("getSiteLanguage", () => {
  it.each(SUPPORTED_LANGUAGES)("test_reads_the_language_from_the_address_(%s)", (language) => {
    window.history.replaceState(null, "", `/${language}/booking/pay`);

    expect(getSiteLanguage()).toBe(language);
  });

  it("test_reads_the_language_root", () => {
    window.history.replaceState(null, "", "/ka");

    expect(getSiteLanguage()).toBe("ka");
  });

  it.each(["/", "/services", "/EN/services", "/de/services", "/en-US/services"])(
    "test_an_address_without_a_platform_prefix_gives_uk_(%s)",
    (path) => {
      window.history.replaceState(null, "", path);

      expect(getSiteLanguage()).toBe("uk");
    },
  );

  it("test_throws_outside_the_browser", () => {
    vi.stubGlobal("window", undefined);

    expect(() => getSiteLanguage()).toThrow(/getServerSiteLanguage/);
  });
});
