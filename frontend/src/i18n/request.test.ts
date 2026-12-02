import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/i18n/serverSiteLanguage", () => ({
  getServerSiteLanguage: async () => "ka",
}));

import { requestConfig } from "./request";

// docs/DECISIONS.md § Frontend › "Site language": next-intl's locale is the
// site language the proxy accepted. No messages until pages move into
// translation files (Stage 20). The default export is next-intl's wrapper
// around this function, which only runs in the react-server build.
describe("requestConfig", () => {
  it("test_the_locale_is_the_server_site_language_with_no_messages", async () => {
    await expect(requestConfig()).resolves.toEqual({ locale: "ka", messages: {} });
  });
});
