import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getSalonLanguages, SALON_LANGUAGES_TIMEOUT_MS } from "./getSalonLanguages";

// docs/DECISIONS.md § Frontend › "Site language": the proxy fetches the
// salon's languages per page view with no cache; a failure must never throw,
// so the page still loads, and logs the slug and the reason only.
// docs/DECISIONS.md § Frontend › "Design system": the same request gives the
// salon's look (palette, button shape, heading font), parsed independently of
// the languages; the proxy checks its values against the allowlists. A failed
// request gives null, and the page gets the default look.

const API_BASE = "http://backend:8000";

function jsonResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response;
}

let warn: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  process.env.INTERNAL_API_URL = API_BASE;
  vi.stubGlobal("fetch", vi.fn());
  warn = vi.spyOn(console, "warn").mockImplementation(() => {});
});

afterEach(() => {
  warn.mockRestore();
});

describe("getSalonLanguages", () => {
  it("test_returns_the_main_and_enabled_languages", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({ name: "Bella", main_language: "ka", enabled_languages: ["ka", "en"] }),
    );

    const result = await getSalonLanguages("bella-demo", "en");

    expect(result?.languages).toEqual({ main: "ka", enabled: ["ka", "en"] });
    expect(warn).not.toHaveBeenCalled();
  });

  it("test_returns_the_look_fields_from_the_same_response", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({
        main_language: "uk",
        enabled_languages: ["uk"],
        palette: "olive-linen",
        button_shape: "soft",
        heading_font: "lora",
      }),
    );

    const result = await getSalonLanguages("bella-demo", "uk");

    expect(result?.look).toEqual({
      palette: "olive-linen",
      buttonShape: "soft",
      headingFont: "lora",
    });
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("test_a_body_without_look_fields_gives_an_empty_look", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({ main_language: "uk", enabled_languages: ["uk"] }),
    );

    await expect(getSalonLanguages("bella-demo", "uk")).resolves.toEqual({
      languages: { main: "uk", enabled: ["uk"] },
      look: {},
    });
  });

  it("test_invalid_languages_keep_a_valid_look", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({ main_language: "de", enabled_languages: ["de"], palette: "wine-ivory" }),
    );

    await expect(getSalonLanguages("bella-demo", "uk")).resolves.toEqual({
      languages: null,
      look: { palette: "wine-ivory" },
    });
    expect(warn).toHaveBeenCalledWith(
      "Salon languages unavailable: slug=bella-demo reason=invalid languages",
    );
  });

  it("test_requests_the_salon_info_with_the_given_language_uncached", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({ main_language: "uk", enabled_languages: ["uk"] }),
    );

    await getSalonLanguages("bella-demo", "ru");

    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe(`${API_BASE}/api/v1/salons/bella-demo/?lang=ru`);
    expect(init).toMatchObject({ cache: "no-store" });
  });

  it("test_the_request_is_aborted_after_the_timeout", async () => {
    const timeout = vi.spyOn(AbortSignal, "timeout");
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse({ main_language: "uk", enabled_languages: ["uk"] }),
    );

    await getSalonLanguages("bella-demo", "uk");

    expect(timeout).toHaveBeenCalledWith(SALON_LANGUAGES_TIMEOUT_MS);
    const [, init] = vi.mocked(fetch).mock.calls[0];
    expect(init?.signal).toBe(timeout.mock.results[0].value);
    timeout.mockRestore();
  });

  it("test_the_timeout_is_two_seconds", () => {
    // docs/DECISIONS.md § Frontend › "Site language" (decided 02.12.2026).
    expect(SALON_LANGUAGES_TIMEOUT_MS).toBe(2000);
  });

  it.each([
    { name: "unknown_salon", status: 404, reason: "status 404" },
    { name: "server_error", status: 500, reason: "status 500" },
  ])("test_a_non_2xx_answer_gives_null_($name)", async ({ status, reason }) => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({}, status));

    await expect(getSalonLanguages("bella-demo", "uk")).resolves.toBeNull();
    expect(warn).toHaveBeenCalledWith(`Salon languages unavailable: slug=bella-demo reason=${reason}`);
  });

  it.each([
    { name: "network", error: new TypeError("fetch failed"), reason: "TypeError" },
    {
      name: "timeout",
      error: new DOMException("The operation was aborted due to timeout", "TimeoutError"),
      reason: "TimeoutError",
    },
  ])("test_a_failed_request_gives_null_and_never_throws_($name)", async ({ error, reason }) => {
    vi.mocked(fetch).mockRejectedValueOnce(error);

    await expect(getSalonLanguages("bella-demo", "uk")).resolves.toBeNull();
    expect(warn).toHaveBeenCalledWith(`Salon languages unavailable: slug=bella-demo reason=${reason}`);
  });

  it("test_a_body_that_is_not_json_gives_null", async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => {
        throw new SyntaxError("Unexpected token <");
      },
    } as unknown as Response);

    await expect(getSalonLanguages("bella-demo", "uk")).resolves.toBeNull();
    expect(warn).toHaveBeenCalledWith(
      "Salon languages unavailable: slug=bella-demo reason=invalid body (SyntaxError)",
    );
  });

  it("test_a_body_that_is_not_an_object_gives_null", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse(null));

    await expect(getSalonLanguages("bella-demo", "uk")).resolves.toBeNull();
    expect(warn).toHaveBeenCalledWith(
      "Salon languages unavailable: slug=bella-demo reason=invalid languages",
    );
  });

  it.each([
    { name: "fields_missing", body: { name: "Bella" } },
    { name: "unsupported_main", body: { main_language: "de", enabled_languages: ["de"] } },
    { name: "empty_enabled", body: { main_language: "uk", enabled_languages: [] } },
    { name: "enabled_not_a_list", body: { main_language: "uk", enabled_languages: "uk" } },
    { name: "unsupported_enabled", body: { main_language: "uk", enabled_languages: ["uk", "de"] } },
    { name: "main_not_enabled", body: { main_language: "ka", enabled_languages: ["uk"] } },
  ])("test_invalid_languages_give_no_languages_($name)", async ({ body }) => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse(body));

    await expect(getSalonLanguages("bella-demo", "uk")).resolves.toEqual({
      languages: null,
      look: {},
    });
    expect(warn).toHaveBeenCalledWith(
      "Salon languages unavailable: slug=bella-demo reason=invalid languages",
    );
  });

  it("test_the_warning_carries_only_the_slug_and_the_reason", async () => {
    vi.mocked(fetch).mockRejectedValueOnce(
      new TypeError("fetch failed: http://backend:8000/api/v1/salons/bella-demo/?lang=uk"),
    );

    await getSalonLanguages("bella-demo", "uk");

    expect(warn).toHaveBeenCalledTimes(1);
    expect(warn.mock.calls[0]).toHaveLength(1);
    expect(String(warn.mock.calls[0][0])).not.toContain("http");
  });
});
