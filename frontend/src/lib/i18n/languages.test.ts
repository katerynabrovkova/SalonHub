import { describe, expect, it } from "vitest";

import { isSupportedLanguage, SUPPORTED_LANGUAGES } from "./languages";

describe("languages", () => {
  it("test_the_list_mirrors_the_backend_supported_languages", () => {
    // backend/core/i18n.py: SUPPORTED_LANGUAGES = ["en", "uk", "ka", "ru"]
    expect(SUPPORTED_LANGUAGES).toEqual(["en", "uk", "ka", "ru"]);
  });

  it.each(["", "EN", "en-US", "de", "uk/"])("test_rejects_anything_else_(%s)", (value) => {
    expect(isSupportedLanguage(value)).toBe(false);
  });
});
