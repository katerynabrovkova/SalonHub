import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/headers", () => ({ headers: vi.fn() }));

import { headers } from "next/headers";

import { SITE_LANGUAGE_HEADER as PROXY_SITE_LANGUAGE_HEADER } from "@/proxy";

import { SUPPORTED_LANGUAGES } from "./languages";
import { SITE_LANGUAGE_HEADER } from "./siteLanguageHeader";
import { getServerSiteLanguage } from "./serverSiteLanguage";

// docs/DECISIONS.md § Frontend › "Site language": on the server the site
// language is the address prefix the proxy accepted, passed in its
// x-site-language request header. The proxy sets it on every page, so the
// `uk` fallback is only a guard.

function requestHeaders(values: Record<string, string>): void {
  vi.mocked(headers).mockResolvedValue(
    new Headers(values) as unknown as Awaited<ReturnType<typeof headers>>,
  );
}

beforeEach(() => {
  vi.mocked(headers).mockReset();
});

describe("getServerSiteLanguage", () => {
  it.each(SUPPORTED_LANGUAGES)("test_reads_the_proxy_header_(%s)", async (language) => {
    requestHeaders({ [SITE_LANGUAGE_HEADER]: language });

    await expect(getServerSiteLanguage()).resolves.toBe(language);
  });

  it.each<{ name: string; values: Record<string, string> }>([
    { name: "missing", values: {} },
    { name: "unsupported", values: { [SITE_LANGUAGE_HEADER]: "de" } },
    { name: "upper_case", values: { [SITE_LANGUAGE_HEADER]: "EN" } },
  ])("test_a_header_without_a_platform_language_gives_uk_($name)", async ({ values }) => {
    requestHeaders(values);

    await expect(getServerSiteLanguage()).resolves.toBe("uk");
  });

  it("test_the_proxy_sets_the_header_this_reads", () => {
    expect(PROXY_SITE_LANGUAGE_HEADER).toBe(SITE_LANGUAGE_HEADER);
    expect(SITE_LANGUAGE_HEADER).toBe("x-site-language");
  });
});
