import { NextRequest, type NextResponse } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/tenants/getSalonSite", () => ({
  getSalonSite: vi.fn(),
}));

import type { SiteLanguages } from "@/lib/i18n/localeRoute";
import { getSalonSite } from "@/lib/tenants/getSalonSite";

import { config, proxy, SITE_LANGUAGE_HEADER } from "./proxy";

// A client-sent copy, which the proxy must delete on every host (private to
// proxy.ts: nothing in the app reads it).
const SALON_SLUG_HEADER = "x-salon-slug";

// docs/DECISIONS.md § "Stage 17 sub-step order", 17.3a: the salon is always
// resolved by the server from the host, never chosen by a client-sent
// x-salon-slug header. docs/DECISIONS.md § Frontend › "Site language": the
// proxy decides the language redirects and passes the page language in its
// own request header. Hosts use the dev `localhost` suffix, which
// resolveSlugFromHost treats the same regardless of PLATFORM_DOMAIN.

const SALON_HOST = "bella-demo.localhost:3000";
const APEX_HOST = "localhost:3000";

function request(
  host: string,
  pathAndQuery: string,
  headers: Record<string, string> = {},
): NextRequest {
  return new NextRequest(`http://${host}${pathAndQuery}`, { headers: { host, ...headers } });
}

/**
 * The request headers the app receives after the proxy ran. Mirrors how
 * Next.js applies a proxy response (next/dist/server/lib/router-utils/
 * resolve-routes.js, the `x-middleware-override-headers` branch): without
 * that header the incoming request goes through unchanged; with it, only the
 * listed headers are kept, each taking its `x-middleware-request-<name>`
 * value.
 */
function forwardedRequestHeaders(req: NextRequest, response: NextResponse): Headers {
  const override = response.headers.get("x-middleware-override-headers");
  if (override === null) {
    return new Headers(req.headers);
  }
  const forwarded = new Headers();
  for (const name of override.split(",").map((key) => key.trim())) {
    const value = response.headers.get(`x-middleware-request-${name}`);
    if (name !== "" && value !== null) {
      forwarded.set(name, value);
    }
  }
  return forwarded;
}

/** The redirect target as path + query + hash, whatever form Next gives it. */
function redirectTarget(req: NextRequest, response: NextResponse): string {
  const location = response.headers.get("location");
  expect(location).not.toBeNull();
  const url = new URL(location as string, req.url);
  return `${url.pathname}${url.search}${url.hash}`;
}

/** The salon lookup's answer: its languages (null when invalid) and the look
 * fields as the salon info returned them, which the proxy checks. */
function site(languages: SiteLanguages | null, look: Record<string, unknown> = {}) {
  return { languages, look };
}

beforeEach(() => {
  vi.mocked(getSalonSite).mockReset();
  vi.mocked(getSalonSite).mockResolvedValue(site({ main: "uk", enabled: ["uk"] }));
});

describe("proxy: salon header", () => {
  it.each([
    { name: "apex", host: APEX_HOST },
    { name: "www", host: "www.localhost:3000" },
    { name: "unrecognised_host", host: "example.org" },
  ])(
    "test_client_sent_salon_header_is_removed_without_a_resolved_salon_($name)",
    async ({ host }) => {
      const req = request(host, "/en/services", { [SALON_SLUG_HEADER]: "bella-demo" });

      const forwarded = forwardedRequestHeaders(req, await proxy(req));

      expect(forwarded.get(SALON_SLUG_HEADER)).toBeNull();
      // Only the spoofed header is dropped; the rest of the request is kept.
      expect(forwarded.get("host")).toBe(host);
    },
  );

  // docs/DECISIONS.md § Frontend › "Routing and hosts" (decided 11.12.2026):
  // server code reads the salon from Host, so the proxy no longer sets the
  // header and deletes a client copy on every host.
  it("test_client_sent_salon_header_is_removed_on_a_salon_host_too", async () => {
    const req = request(SALON_HOST, "/uk/services", { [SALON_SLUG_HEADER]: "other-salon" });

    const forwarded = forwardedRequestHeaders(req, await proxy(req));

    expect(forwarded.get(SALON_SLUG_HEADER)).toBeNull();
    expect(forwarded.get("host")).toBe(SALON_HOST);
  });
});

// docs/DECISIONS.md § Frontend › "Routing and hosts" (decided 11.12.2026):
// the platform domain has one source, NEXT_PUBLIC_PLATFORM_DOMAIN (default
// salonhub.com); a server-only PLATFORM_DOMAIN is not read.
describe("proxy: platform domain", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("test_a_server_only_platform_domain_is_not_used", async () => {
    vi.stubEnv("NEXT_PUBLIC_PLATFORM_DOMAIN", undefined);
    vi.stubEnv("PLATFORM_DOMAIN", "example.test");
    // The domain is read when the module loads: load a fresh copy.
    vi.resetModules();
    const { proxy: freshProxy } = await import("./proxy");
    const freshGetSalonSite = vi.mocked((await import("@/lib/tenants/getSalonSite")).getSalonSite);
    freshGetSalonSite.mockResolvedValue(site({ main: "uk", enabled: ["uk"] }));

    await freshProxy(request("bella.example.test", "/uk/services"));
    expect(freshGetSalonSite).not.toHaveBeenCalled();

    await freshProxy(request("bella.salonhub.com", "/uk/services"));
    expect(freshGetSalonSite.mock.calls[0]?.[0]).toBe("bella");
  });
});

describe("proxy: serving a page", () => {
  it("test_an_enabled_prefix_passes_the_language_to_the_app", async () => {
    const req = request(SALON_HOST, "/uk/services");

    const response = await proxy(req);

    expect(response.headers.get("location")).toBeNull();
    expect(forwardedRequestHeaders(req, response).get(SITE_LANGUAGE_HEADER)).toBe("uk");
  });

  it("test_a_client_sent_language_header_never_reaches_the_app", async () => {
    const req = request(SALON_HOST, "/uk/services", { [SITE_LANGUAGE_HEADER]: "ka" });

    const forwarded = forwardedRequestHeaders(req, await proxy(req));

    expect(forwarded.get(SITE_LANGUAGE_HEADER)).toBe("uk");
  });
});

describe("proxy: redirects", () => {
  it("test_an_address_without_a_prefix_redirects_temporarily_keeping_the_query", async () => {
    const req = request(SALON_HOST, "/appointments/5/manage?q=1", { "accept-language": "en" });

    const response = await proxy(req);

    expect(response.status).toBe(307);
    expect(redirectTarget(req, response)).toBe("/uk/appointments/5/manage?q=1");
  });

  it("test_a_redirect_is_never_cached_and_varies_by_browser_language", async () => {
    const response = await proxy(request(SALON_HOST, "/services"));

    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(response.headers.get("vary")).toContain("Accept-Language");
  });

  it("test_a_redirect_location_has_no_fragment_so_the_email_token_survives", async () => {
    const req = request(SALON_HOST, "/booking/pay");

    const response = await proxy(req);

    expect(response.headers.get("location")).not.toContain("#");
    expect(redirectTarget(req, response)).toBe("/uk/booking/pay");
  });

  it("test_a_prefix_the_salon_has_not_enabled_goes_to_the_main_language", async () => {
    const req = request(SALON_HOST, "/en/other?x=1");

    const response = await proxy(req);

    expect(response.status).toBe(307);
    expect(redirectTarget(req, response)).toBe("/uk/other?x=1");
  });

  it("test_no_prefix_goes_to_the_browser_language_the_salon_enabled", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(site({ main: "ka", enabled: ["ka", "en"] }));
    const req = request(SALON_HOST, "/services", { "accept-language": "ru-RU,ru;q=0.9,en;q=0.8" });

    expect(redirectTarget(req, await proxy(req))).toBe("/en/services");
  });
});

describe("proxy: the remembered choice", () => {
  beforeEach(() => {
    vi.mocked(getSalonSite).mockResolvedValue(site({ main: "ka", enabled: ["ka", "en"] }));
  });

  it("test_no_prefix_goes_to_the_remembered_language_the_salon_enabled", async () => {
    const req = request(SALON_HOST, "/services?x=1", {
      "accept-language": "ka",
      cookie: "site_language=en",
    });

    expect(redirectTarget(req, await proxy(req))).toBe("/en/services?x=1");
  });

  it("test_a_remembered_language_the_salon_has_not_enabled_is_ignored", async () => {
    const req = request(SALON_HOST, "/services", {
      "accept-language": "en",
      cookie: "site_language=ru",
    });

    const response = await proxy(req);

    expect(response.status).toBe(307);
    expect(redirectTarget(req, response)).toBe("/en/services");
  });

  it("test_a_garbage_remembered_value_is_ignored", async () => {
    const req = request(SALON_HOST, "/services", { cookie: "site_language=%E2%9C%93<script>" });

    const response = await proxy(req);

    expect(response.status).toBe(307);
    expect(redirectTarget(req, response)).toBe("/ka/services");
  });

  it("test_a_redirect_varies_by_cookie", async () => {
    const response = await proxy(request(SALON_HOST, "/services"));

    expect(response.headers.get("vary")).toContain("Cookie");
  });

  it.each([
    { name: "redirect", path: "/services" },
    { name: "served_page", path: "/ka/services" },
  ])("test_the_proxy_never_sets_a_cookie_($name)", async ({ path }) => {
    const response = await proxy(
      request(SALON_HOST, path, { "accept-language": "en", cookie: "site_language=en" }),
    );

    expect(response.headers.get("set-cookie")).toBeNull();
  });
});

describe("proxy: where the languages come from", () => {
  it.each([
    { name: "prefix", path: "/ka/services", accept: "en", lang: "ka" },
    { name: "browser_language", path: "/services", accept: "ru-RU,en;q=0.5", lang: "ru" },
    { name: "fallback_uk", path: "/services", accept: "de-DE", lang: "uk" },
    { name: "no_header", path: "/services", accept: null, lang: "uk" },
  ])("test_the_languages_request_carries_a_language_($name)", async ({ path, accept, lang }) => {
    const headers: Record<string, string> = accept === null ? {} : { "accept-language": accept };

    await proxy(request(SALON_HOST, path, headers));

    expect(getSalonSite).toHaveBeenCalledWith("bella-demo", lang);
  });

  it("test_the_apex_never_fetches_and_falls_back_to_english", async () => {
    const req = request(APEX_HOST, "/", { "accept-language": "de" });

    const response = await proxy(req);

    expect(getSalonSite).not.toHaveBeenCalled();
    expect(redirectTarget(req, response)).toBe("/en");
  });

  it("test_the_apex_serves_any_platform_language", async () => {
    const req = request(APEX_HOST, "/ka");

    expect(forwardedRequestHeaders(req, await proxy(req)).get(SITE_LANGUAGE_HEADER)).toBe("ka");
  });

  it("test_when_the_languages_are_unavailable_a_platform_prefix_is_served", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(null);
    const req = request(SALON_HOST, "/ru/services");

    const response = await proxy(req);

    expect(response.headers.get("location")).toBeNull();
    expect(forwardedRequestHeaders(req, response).get(SITE_LANGUAGE_HEADER)).toBe("ru");
    // Still served for the salon: server code reads it from Host
    // (docs/DECISIONS.md § Frontend › "Routing and hosts").
    expect(forwardedRequestHeaders(req, response).get("host")).toBe(SALON_HOST);
  });

  it.each([
    { name: "browser_platform_language", accept: "ru", target: "/ru/services" },
    { name: "otherwise_uk", accept: "de", target: "/uk/services" },
  ])(
    "test_when_the_languages_are_unavailable_no_prefix_goes_to_the_browser_language_or_uk_($name)",
    async ({ accept, target }) => {
      vi.mocked(getSalonSite).mockResolvedValue(null);
      const req = request(SALON_HOST, "/services", { "accept-language": accept });

      expect(redirectTarget(req, await proxy(req))).toBe(target);
    },
  );
});

// docs/DECISIONS.md § Frontend › "Design system": the salon's look travels in
// three request headers, taken from the same salon request as the languages.
// Only allowlisted values are forwarded; client-sent copies are always
// deleted; a failed lookup and the apex forward none (the layout renders the
// defaults). Header names are the recorded contract, written out here.
const LOOK_HEADERS = [
  { name: "palette", header: "x-salon-palette", clientValue: "wine-ivory" },
  { name: "button_shape", header: "x-salon-button-shape", clientValue: "soft" },
  { name: "heading_font", header: "x-salon-heading-font", clientValue: "lora" },
];
const CLIENT_LOOK = Object.fromEntries(
  LOOK_HEADERS.map(({ header, clientValue }) => [header, clientValue]),
);
const SALON_LOOK = { palette: "olive-linen", buttonShape: "round", headingFont: "prata" };

describe("proxy: the salon look", () => {
  it("test_a_salon_page_gets_the_salon_look", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(
      site({ main: "uk", enabled: ["uk"] }, SALON_LOOK),
    );
    const req = request(SALON_HOST, "/uk/services");

    const forwarded = forwardedRequestHeaders(req, await proxy(req));

    expect(forwarded.get("x-salon-palette")).toBe("olive-linen");
    expect(forwarded.get("x-salon-button-shape")).toBe("round");
    expect(forwarded.get("x-salon-heading-font")).toBe("prata");
  });

  it.each(LOOK_HEADERS)(
    "test_a_client_sent_look_header_is_dropped_when_the_salon_has_no_look_($name)",
    async ({ header, clientValue }) => {
      const req = request(SALON_HOST, "/uk/services", { [header]: clientValue });

      const forwarded = forwardedRequestHeaders(req, await proxy(req));

      expect(forwarded.get(header)).toBeNull();
      expect(forwarded.get(SITE_LANGUAGE_HEADER)).toBe("uk");
    },
  );

  it.each(LOOK_HEADERS)(
    "test_a_client_sent_look_header_is_dropped_on_the_apex_($name)",
    async ({ header, clientValue }) => {
      const req = request(APEX_HOST, "/en", { [header]: clientValue });

      const forwarded = forwardedRequestHeaders(req, await proxy(req));

      expect(forwarded.get(header)).toBeNull();
      expect(forwarded.get(SITE_LANGUAGE_HEADER)).toBe("en");
    },
  );

  it("test_the_salon_look_replaces_client_sent_copies", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(
      site({ main: "uk", enabled: ["uk"] }, SALON_LOOK),
    );
    const req = request(SALON_HOST, "/uk/services", CLIENT_LOOK);

    const forwarded = forwardedRequestHeaders(req, await proxy(req));

    expect(forwarded.get("x-salon-palette")).toBe("olive-linen");
    expect(forwarded.get("x-salon-button-shape")).toBe("round");
    expect(forwarded.get("x-salon-heading-font")).toBe("prata");
  });

  it("test_a_look_value_off_the_allowlist_is_not_forwarded", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(
      site(
        { main: "uk", enabled: ["uk"] },
        { palette: "red", buttonShape: "soft", headingFont: "Lora" },
      ),
    );
    const req = request(SALON_HOST, "/uk/services");

    const forwarded = forwardedRequestHeaders(req, await proxy(req));

    expect(forwarded.get("x-salon-palette")).toBeNull();
    expect(forwarded.get("x-salon-button-shape")).toBe("soft");
    expect(forwarded.get("x-salon-heading-font")).toBeNull();
  });

  it("test_when_the_salon_is_unavailable_no_look_header_is_forwarded", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(null);
    const req = request(SALON_HOST, "/uk/services", CLIENT_LOOK);

    const response = await proxy(req);

    expect(response.headers.get("location")).toBeNull();
    const forwarded = forwardedRequestHeaders(req, response);
    for (const { header } of LOOK_HEADERS) {
      expect(forwarded.get(header)).toBeNull();
    }
  });

  // The lookup answered but its languages are invalid: the look is still
  // forwarded, and the languages fall back as when the salon is unavailable
  // (docs/DECISIONS.md § Frontend › "Site language").
  it("test_invalid_languages_keep_the_salon_look", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(site(null, SALON_LOOK));
    const req = request(SALON_HOST, "/ru/services");

    const response = await proxy(req);

    expect(response.headers.get("location")).toBeNull();
    const forwarded = forwardedRequestHeaders(req, response);
    expect(forwarded.get(SITE_LANGUAGE_HEADER)).toBe("ru");
    expect(forwarded.get("x-salon-palette")).toBe("olive-linen");
    expect(forwarded.get("x-salon-button-shape")).toBe("round");
    expect(forwarded.get("x-salon-heading-font")).toBe("prata");
  });

  it("test_invalid_languages_fall_back_to_the_browser_language_or_uk", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(site(null, SALON_LOOK));
    const req = request(SALON_HOST, "/services", { "accept-language": "de" });

    expect(redirectTarget(req, await proxy(req))).toBe("/uk/services");
  });

  // Guard: the look needs no request of its own (docs/DECISIONS.md § Frontend
  // › "Site language": one backend request per page view).
  it("test_the_look_needs_no_request_of_its_own", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(
      site({ main: "uk", enabled: ["uk"] }, SALON_LOOK),
    );
    vi.stubGlobal("fetch", vi.fn());
    try {
      await proxy(request(SALON_HOST, "/uk/services"));

      expect(getSalonSite).toHaveBeenCalledTimes(1);
      expect(fetch).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

// docs/DECISIONS.md § Frontend › "Design system", Verification: the token
// showcase frames carry their look in query parameters, applied client-side;
// the proxy, its header stripping and the root layout do not change. So a
// query parameter, even one named like a look header, never becomes an
// x-salon-* request header: on the apex none is forwarded, on a salon host
// only the salon's own look.
const FRAME_QUERY =
  "?view=colours&theme=dark&palette=wine-ivory&button-shape=soft&heading-font=lora" +
  "&x-salon-palette=mocha-powder&x-salon-button-shape=soft&x-salon-heading-font=forum";

const salonHeaders = (headers: Headers): [string, string][] =>
  [...headers].filter(([name]) => name.startsWith("x-salon-"));

describe("proxy: the token showcase frame", () => {
  it.each(["en", "ka"])(
    "test_frame_query_parameters_never_set_a_salon_header_on_the_apex_(%s)",
    async (language) => {
      const req = request(APEX_HOST, `/${language}/dev/tokens/frame${FRAME_QUERY}`);

      const response = await proxy(req);

      expect(response.headers.get("location")).toBeNull();
      const forwarded = forwardedRequestHeaders(req, response);
      expect(salonHeaders(forwarded)).toEqual([]);
      expect(forwarded.get(SITE_LANGUAGE_HEADER)).toBe(language);
    },
  );

  it("test_frame_query_parameters_never_replace_the_salon_look", async () => {
    vi.mocked(getSalonSite).mockResolvedValue(site({ main: "uk", enabled: ["uk"] }, SALON_LOOK));
    const req = request(SALON_HOST, `/uk/dev/tokens/frame${FRAME_QUERY}`);

    const forwarded = forwardedRequestHeaders(req, await proxy(req));

    expect(salonHeaders(forwarded).sort()).toEqual([
      ["x-salon-button-shape", "round"],
      ["x-salon-heading-font", "prata"],
      ["x-salon-palette", "olive-linen"],
    ]);
  });

  it("test_frame_query_parameters_set_no_salon_header_when_the_salon_has_no_look", async () => {
    const req = request(SALON_HOST, `/uk/dev/tokens/frame${FRAME_QUERY}`);

    const forwarded = forwardedRequestHeaders(req, await proxy(req));

    expect(salonHeaders(forwarded)).toEqual([]);
  });
});

describe("proxy: matcher", () => {
  // The matcher is a single regular expression group; Next matches it
  // against the whole pathname.
  const matches = (pathname: string) =>
    config.matcher.some((pattern) => new RegExp(`^${pattern}$`).test(pathname));

  it.each([
    "/_next/static/chunks/app.js",
    "/_next/image",
    "/_next/webpack-hmr",
    "/_next/data/build/page.json",
    "/favicon.ico",
    "/robots.txt",
    "/logo.png",
  ])("test_internals_and_files_skip_the_proxy_(%s)", (pathname) => {
    expect(matches(pathname)).toBe(false);
  });

  it.each(["/", "/services", "/uk", "/uk/appointments/5/manage", "/booking/pay"])(
    "test_pages_go_through_the_proxy_(%s)",
    (pathname) => {
      expect(matches(pathname)).toBe(true);
    },
  );
});
