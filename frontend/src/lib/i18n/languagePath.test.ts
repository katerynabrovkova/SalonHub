import { describe, expect, it } from "vitest";

import { pathWithoutLanguage } from "./languagePath";

// docs/DECISIONS.md § Frontend › "Navigation": code passes and stores
// addresses without the language prefix; the navigation helpers add the
// current one.
describe("pathWithoutLanguage", () => {
  it.each([
    { path: "/uk/client/profile", expected: "/client/profile" },
    { path: "/ru/booking/pay", expected: "/booking/pay" },
    { path: "/ka", expected: "/" },
    { path: "/en/", expected: "/" },
    { path: "/services", expected: "/services" },
    { path: "/EN/services", expected: "/EN/services" },
    { path: "/", expected: "/" },
  ])("test_strips_only_a_platform_language_prefix_($path)", ({ path, expected }) => {
    expect(pathWithoutLanguage(path)).toBe(expected);
  });
});
