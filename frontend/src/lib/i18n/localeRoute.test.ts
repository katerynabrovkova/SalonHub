import { describe, expect, it } from "vitest";

import { SUPPORTED_LANGUAGES } from "./languages";
import {
  APEX_LANGUAGES,
  decideLocaleRoute,
  LANGUAGES_WHEN_UNAVAILABLE,
  pickBrowserLanguage,
  type SiteLanguages,
} from "./localeRoute";

// docs/DECISIONS.md § Frontend › "Site language": the prefix always wins; a
// prefix the salon has not enabled goes to the same page in the main
// language; no prefix goes to the browser language if enabled, otherwise the
// main language.

const UK_ONLY: SiteLanguages = { main: "uk", enabled: ["uk"] };
const KA_MAIN_WITH_EN: SiteLanguages = { main: "ka", enabled: ["ka", "en"] };

describe("decideLocaleRoute", () => {
  it.each([
    { path: "/uk", languages: UK_ONLY, language: "uk" },
    { path: "/uk/services", languages: UK_ONLY, language: "uk" },
    { path: "/en/booking/pay", languages: KA_MAIN_WITH_EN, language: "en" },
    { path: "/ka/", languages: KA_MAIN_WITH_EN, language: "ka" },
  ])("test_an_enabled_prefix_is_served_in_that_language_($path)", ({ path, languages, language }) => {
    expect(decideLocaleRoute(path, "?a=1", "ru", languages, null)).toEqual({ kind: "serve", language });
  });

  it.each([
    { path: "/en/other", location: "/uk/other?x=1" },
    { path: "/ru/appointments/5/manage", location: "/uk/appointments/5/manage?x=1" },
    { path: "/en", location: "/uk?x=1" },
    { path: "/en/", location: "/uk/?x=1" },
  ])(
    "test_a_prefix_the_salon_has_not_enabled_goes_to_the_same_page_in_the_main_language_($path)",
    ({ path, location }) => {
      expect(decideLocaleRoute(path, "?x=1", "en", UK_ONLY, null)).toEqual({ kind: "redirect", location });
    },
  );

  it("test_a_not_enabled_prefix_ignores_the_browser_language", () => {
    expect(decideLocaleRoute("/ru/services", "", "en", KA_MAIN_WITH_EN, null)).toEqual({
      kind: "redirect",
      location: "/ka/services",
    });
  });

  it("test_no_prefix_goes_to_the_browser_language_when_the_salon_enabled_it", () => {
    expect(
      decideLocaleRoute("/appointments/5/manage", "", "en-US,en;q=0.9", KA_MAIN_WITH_EN, null),
    ).toEqual({ kind: "redirect", location: "/en/appointments/5/manage" });
  });

  it("test_no_prefix_goes_to_the_main_language_when_the_browser_language_is_not_enabled", () => {
    expect(decideLocaleRoute("/booking/pay", "", "ru-RU,ru", KA_MAIN_WITH_EN, null)).toEqual({
      kind: "redirect",
      location: "/ka/booking/pay",
    });
  });

  it("test_no_prefix_without_an_accept_language_header_goes_to_the_main_language", () => {
    expect(decideLocaleRoute("/services", "", null, KA_MAIN_WITH_EN, null)).toEqual({
      kind: "redirect",
      location: "/ka/services",
    });
  });

  it("test_the_root_gets_only_the_language", () => {
    expect(decideLocaleRoute("/", "", null, UK_ONLY, null)).toEqual({ kind: "redirect", location: "/uk" });
  });

  it("test_the_query_is_kept", () => {
    expect(
      decideLocaleRoute("/booking", "?entry=service&service=3&step=2", null, UK_ONLY, null),
    ).toEqual({ kind: "redirect", location: "/uk/booking?entry=service&service=3&step=2" });
  });

  it.each([
    { name: "upper_case", path: "/EN/services", location: "/uk/EN/services" },
    { name: "region", path: "/en-US/services", location: "/uk/en-US/services" },
    { name: "unknown_code", path: "/de/services", location: "/uk/de/services" },
  ])(
    "test_only_an_exact_lowercase_platform_code_counts_as_a_prefix_($name)",
    ({ path, location }) => {
      expect(decideLocaleRoute(path, "", null, UK_ONLY, null)).toEqual({ kind: "redirect", location });
    },
  );

  it("test_a_redirect_location_never_carries_a_fragment", () => {
    // The fragment is never sent to the server, so it can't be in the input;
    // the location must not add one either, or the browser would replace the
    // email link's #token with it.
    for (const path of ["/", "/en/x", "/appointments/5/manage", "/booking/pay"]) {
      const route = decideLocaleRoute(path, "?a=1", "en", UK_ONLY, null);
      expect(route.kind).toBe("redirect");
      if (route.kind === "redirect") {
        expect(route.location).not.toContain("#");
      }
    }
  });

  it("test_the_apex_uses_every_platform_language_with_english_as_the_fallback", () => {
    expect(APEX_LANGUAGES.enabled).toEqual(SUPPORTED_LANGUAGES);
    expect(decideLocaleRoute("/", "", "de-DE,de", APEX_LANGUAGES, null)).toEqual({
      kind: "redirect",
      location: "/en",
    });
    expect(decideLocaleRoute("/", "", "ka", APEX_LANGUAGES, null)).toEqual({
      kind: "redirect",
      location: "/ka",
    });
  });

  it("test_when_the_languages_are_unavailable_any_platform_prefix_is_served", () => {
    for (const language of SUPPORTED_LANGUAGES) {
      expect(
        decideLocaleRoute(`/${language}/services`, "", null, LANGUAGES_WHEN_UNAVAILABLE, null),
      ).toEqual({ kind: "serve", language });
    }
  });

  it("test_when_the_languages_are_unavailable_no_prefix_goes_to_the_browser_language_otherwise_uk", () => {
    expect(decideLocaleRoute("/services", "", "ru", LANGUAGES_WHEN_UNAVAILABLE, null)).toEqual({
      kind: "redirect",
      location: "/ru/services",
    });
    expect(decideLocaleRoute("/services", "", "de", LANGUAGES_WHEN_UNAVAILABLE, null)).toEqual({
      kind: "redirect",
      location: "/uk/services",
    });
  });
});

// The remembered manual choice (the `site_language` cookie): for an address
// without a prefix it comes first when the salon has it enabled. It never
// overrides a prefix, and a value that is not an enabled platform code is
// skipped, never an error.
describe("decideLocaleRoute: the remembered choice", () => {
  it("test_no_prefix_goes_to_the_remembered_language_over_the_browser_language", () => {
    expect(decideLocaleRoute("/services", "?a=1", "ka", KA_MAIN_WITH_EN, "en")).toEqual({
      kind: "redirect",
      location: "/en/services?a=1",
    });
  });

  it("test_a_remembered_language_the_salon_has_not_enabled_falls_back_to_the_browser_language", () => {
    expect(decideLocaleRoute("/services", "", "en", KA_MAIN_WITH_EN, "ru")).toEqual({
      kind: "redirect",
      location: "/en/services",
    });
  });

  it("test_a_remembered_language_not_enabled_and_no_browser_match_goes_to_the_main_language", () => {
    expect(decideLocaleRoute("/services", "", "de", KA_MAIN_WITH_EN, "ru")).toEqual({
      kind: "redirect",
      location: "/ka/services",
    });
  });

  it.each([
    { name: "unknown_code", value: "xx" },
    { name: "empty", value: "" },
    { name: "upper_case", value: "EN" },
    { name: "region", value: "en-US" },
  ])("test_an_invalid_remembered_value_is_ignored_($name)", ({ value }) => {
    expect(decideLocaleRoute("/services", "", null, KA_MAIN_WITH_EN, value)).toEqual({
      kind: "redirect",
      location: "/ka/services",
    });
  });

  it("test_an_enabled_prefix_wins_over_the_remembered_language", () => {
    expect(decideLocaleRoute("/ka/services", "", null, KA_MAIN_WITH_EN, "en")).toEqual({
      kind: "serve",
      language: "ka",
    });
  });

  it("test_a_not_enabled_prefix_goes_to_the_main_language_not_the_remembered_one", () => {
    expect(decideLocaleRoute("/ru/services", "", null, KA_MAIN_WITH_EN, "en")).toEqual({
      kind: "redirect",
      location: "/ka/services",
    });
  });

  it("test_when_the_languages_are_unavailable_a_remembered_platform_language_is_used", () => {
    expect(decideLocaleRoute("/services", "", "ru", LANGUAGES_WHEN_UNAVAILABLE, "ka")).toEqual({
      kind: "redirect",
      location: "/ka/services",
    });
  });

  it("test_the_apex_uses_the_remembered_language", () => {
    expect(decideLocaleRoute("/", "", "de", APEX_LANGUAGES, "ru")).toEqual({
      kind: "redirect",
      location: "/ru",
    });
  });
});

describe("pickBrowserLanguage", () => {
  const ALL = SUPPORTED_LANGUAGES;

  it("test_follows_q_order_not_header_order", () => {
    expect(pickBrowserLanguage("en;q=0.5,ru;q=0.9", ALL)).toBe("ru");
  });

  it("test_equal_q_keeps_header_order", () => {
    expect(pickBrowserLanguage("ka,en", ALL)).toBe("ka");
  });

  it("test_skips_preferred_languages_that_are_not_enabled", () => {
    expect(pickBrowserLanguage("ru-RU,ru;q=0.9,en;q=0.8", ["uk", "en"])).toBe("en");
  });

  it("test_a_regional_tag_matches_its_base_language", () => {
    expect(pickBrowserLanguage("ru-RU", ["ru"])).toBe("ru");
  });

  it("test_compares_the_base_language_case_insensitively", () => {
    expect(pickBrowserLanguage("UK-ua", ["uk"])).toBe("uk");
  });

  it.each([
    { name: "q_zero", header: "en;q=0", expected: null },
    { name: "wildcard", header: "*", expected: null },
    { name: "invalid_q", header: "en;q=abc,ru;q=0.5", expected: "ru" },
    { name: "empty_q", header: "en;q=,ru", expected: "ru" },
    { name: "q_above_one", header: "en;q=2,ka;q=0.1", expected: "ka" },
    { name: "empty_header", header: "", expected: null },
    { name: "only_separators", header: " , ;", expected: null },
  ])("test_skips_unusable_entries_($name)", ({ header, expected }) => {
    expect(pickBrowserLanguage(header, ALL)).toBe(expected);
  });

  it("test_a_missing_header_gives_null", () => {
    expect(pickBrowserLanguage(null, ALL)).toBeNull();
  });
});
