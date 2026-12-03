import { beforeEach, describe, expect, it, vi } from "vitest";

const siteLanguage = vi.hoisted(() => ({ value: "uk" }));

vi.mock("@/lib/i18n/serverSiteLanguage", () => ({
  getServerSiteLanguage: async () => siteLanguage.value,
}));

import uk from "../../messages/uk.json";

import { requestConfig } from "./request";

// docs/DECISIONS.md § Frontend › "Site language": next-intl's locale is the
// site language the proxy accepted. The messages are that language's
// translation file; until the translation step at the end of Stage 20 only
// Ukrainian has one, and every other language gets the Ukrainian messages
// (§ Localization (content), "Platform texts in translation files"). The
// default export is next-intl's wrapper around this function, which only
// runs in the react-server build.
describe("requestConfig", () => {
  beforeEach(() => {
    siteLanguage.value = "uk";
  });

  it("test_the_locale_is_the_server_site_language_with_its_messages", async () => {
    await expect(requestConfig()).resolves.toEqual({ locale: "uk", messages: uk });
  });

  it.each(["en", "ka", "ru"])(
    "test_a_language_without_messages_gets_the_ukrainian_ones_(%s)",
    async (language) => {
      siteLanguage.value = language;
      await expect(requestConfig()).resolves.toEqual({ locale: language, messages: uk });
    },
  );
});
