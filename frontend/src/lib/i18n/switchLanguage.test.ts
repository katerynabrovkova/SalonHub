// @vitest-environment jsdom
// @vitest-environment-options {"url": "http://bella-demo.localhost:3000/"}
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/client", () => ({
  apiRequest: vi.fn(),
}));

vi.mock("./hardNavigate", () => ({
  replaceLocation: vi.fn(),
}));

import { apiRequest } from "@/lib/api/client";
import { ApiError, RenewalUnsureError } from "@/lib/api/errors";

import { replaceLocation } from "./hardNavigate";
import { SWITCH_SAVE_WAIT_MS, switchLanguage } from "./switchLanguage";

// docs/DECISIONS.md § Frontend › "Site language": the switch stores the
// choice, saves it to the account when a session may exist (never blocking
// the switch), otherwise marks it pending for the next login, and loads the
// same page (path, query and # part) in the chosen language.

const mockedApiRequest = vi.mocked(apiRequest);
const mockedReplaceLocation = vi.mocked(replaceLocation);

function cookieValue(name: string): string | null {
  for (const part of document.cookie.split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) {
      return rest.join("=");
    }
  }
  return null;
}

function setSessionHint() {
  document.cookie = "session_hint=1; path=/";
}

beforeEach(() => {
  mockedApiRequest.mockReset();
  mockedReplaceLocation.mockReset();
  mockedApiRequest.mockResolvedValue({ language: "en" });
  window.history.replaceState(null, "", "/uk/services?category=2#reviews");
});

afterEach(() => {
  vi.useRealTimers();
  for (const name of ["site_language", "site_language_pending", "session_hint"]) {
    document.cookie = `${name}=; max-age=0; path=/`;
  }
});

describe("switchLanguage", () => {
  it("test_goes_to_the_same_page_in_the_chosen_language_keeping_query_and_hash", async () => {
    await switchLanguage("en");

    expect(mockedReplaceLocation).toHaveBeenCalledExactlyOnceWith("/en/services?category=2#reviews");
  });

  it("test_the_home_page_goes_to_the_bare_language_prefix", async () => {
    window.history.replaceState(null, "", "/uk");

    await switchLanguage("ka");

    expect(mockedReplaceLocation).toHaveBeenCalledExactlyOnceWith("/ka");
  });

  it("test_the_choice_is_stored_before_the_page_is_left", async () => {
    let storedAtNavigation: string | null = null;
    mockedReplaceLocation.mockImplementation(() => {
      storedAtNavigation = cookieValue("site_language");
    });

    await switchLanguage("en");

    expect(storedAtNavigation).toBe("en");
  });

  it("test_with_a_session_the_choice_is_saved_to_the_account_before_the_page_is_left", async () => {
    setSessionHint();

    await switchLanguage("en");

    expect(mockedApiRequest).toHaveBeenCalledExactlyOnceWith("bella-demo", "/auth/me/language/", {
      method: "PATCH",
      body: JSON.stringify({ language: "en" }),
    });
    expect(mockedApiRequest.mock.invocationCallOrder[0]).toBeLessThan(
      mockedReplaceLocation.mock.invocationCallOrder[0],
    );
  });

  it("test_with_a_session_no_pending_marker_is_written", async () => {
    setSessionHint();

    await switchLanguage("en");

    expect(cookieValue("site_language_pending")).toBeNull();
  });

  it("test_without_a_session_nothing_is_sent_and_the_choice_is_marked_pending", async () => {
    await switchLanguage("en");

    expect(mockedApiRequest).not.toHaveBeenCalled();
    expect(cookieValue("site_language_pending")).toBe("1");
    expect(mockedReplaceLocation).toHaveBeenCalledOnce();
  });

  it.each([
    { name: "server_error", error: new ApiError(500, "server_error", "Boom.") },
    { name: "network_error", error: new TypeError("Failed to fetch") },
    { name: "renewal_unsure", error: new RenewalUnsureError() },
  ])("test_a_failed_save_never_blocks_the_switch_($name)", async ({ error }) => {
    setSessionHint();
    mockedApiRequest.mockRejectedValue(error);

    await switchLanguage("en");

    expect(mockedReplaceLocation).toHaveBeenCalledExactlyOnceWith("/en/services?category=2#reviews");
    expect(cookieValue("site_language")).toBe("en");
  });

  it("test_a_session_that_turns_out_lost_marks_the_choice_pending", async () => {
    setSessionHint();
    mockedApiRequest.mockRejectedValue(
      new ApiError(401, "not_authenticated", "Not authenticated."),
    );

    await switchLanguage("en");

    expect(cookieValue("site_language_pending")).toBe("1");
    expect(mockedReplaceLocation).toHaveBeenCalledOnce();
  });

  it("test_a_save_that_hangs_is_waited_for_only_a_short_time", async () => {
    vi.useFakeTimers();
    setSessionHint();
    mockedApiRequest.mockReturnValue(new Promise(() => {}));

    const switching = switchLanguage("en");
    await vi.advanceTimersByTimeAsync(SWITCH_SAVE_WAIT_MS - 1);
    expect(mockedReplaceLocation).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(1);
    await switching;

    expect(SWITCH_SAVE_WAIT_MS).toBe(2000);
    expect(mockedReplaceLocation).toHaveBeenCalledOnce();
  });

  it("test_choosing_the_current_language_stores_it_without_reloading", async () => {
    setSessionHint();

    await switchLanguage("uk");

    expect(cookieValue("site_language")).toBe("uk");
    expect(mockedApiRequest).toHaveBeenCalledOnce();
    expect(mockedReplaceLocation).not.toHaveBeenCalled();
  });
});
