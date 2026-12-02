// @vitest-environment jsdom
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

// The hook wraps the language-aware router from @/i18n/navigation (which adds
// the page's language prefix; tested in src/i18n/navigation.test.tsx). Next's
// own router is mocked separately to prove the hook never uses it.
const pushMock = vi.fn();
const replaceMock = vi.fn();
vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
}));

const nextPushMock = vi.fn();
const nextReplaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: nextPushMock, replace: nextReplaceMock }),
}));

import { end, isPending } from "./pendingNavigation";
import { useNavigatingRouter } from "./useNavigatingRouter";

// 17.6c (docs/DECISIONS.md, "Stage 17 sub-step order"): push/replace call
// start() before the router when the target differs from the current URL.
// "Before" is checked by reading the real store from inside the router mock.
// docs/DECISIONS.md § Frontend › "Navigation": targets are passed without a
// language prefix, so they are compared with the current address without
// its prefix.

let pendingAtPush: boolean[];
let pendingAtReplace: boolean[];

beforeEach(() => {
  window.history.replaceState(null, "", "/booking?step=3");
  pendingAtPush = [];
  pendingAtReplace = [];
  pushMock.mockReset();
  replaceMock.mockReset();
  nextPushMock.mockReset();
  nextReplaceMock.mockReset();
  pushMock.mockImplementation(() => {
    pendingAtPush.push(isPending());
  });
  replaceMock.mockImplementation(() => {
    pendingAtReplace.push(isPending());
  });
});

afterEach(() => {
  end();
});

describe("useNavigatingRouter", () => {
  test("test_push_to_other_url_starts_before_router_push", () => {
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.push("/booking?step=4");

    expect(pushMock).toHaveBeenCalledTimes(1);
    expect(pushMock).toHaveBeenCalledWith("/booking?step=4");
    expect(pendingAtPush).toEqual([true]);
  });

  test("test_replace_to_other_url_starts_before_router_replace", () => {
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.replace("/login");

    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(replaceMock).toHaveBeenCalledWith("/login");
    expect(pendingAtReplace).toEqual([true]);
  });

  test("test_push_to_current_url_does_not_start", () => {
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.push("/booking?step=3");

    expect(pushMock).toHaveBeenCalledWith("/booking?step=3");
    expect(pendingAtPush).toEqual([false]);
    expect(isPending()).toBe(false);
  });

  test("test_replace_to_current_url_does_not_start", () => {
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.replace("/booking?step=3");

    expect(replaceMock).toHaveBeenCalledWith("/booking?step=3");
    expect(isPending()).toBe(false);
  });

  test("test_push_to_current_url_with_other_hash_does_not_start", () => {
    // A hash-only change does not change pathname or search params, so
    // NavigationProgress would never see it end; same rule as the click
    // classifier's hash-only links.
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.push("/booking?step=3#details");

    expect(pushMock).toHaveBeenCalledWith("/booking?step=3#details");
    expect(isPending()).toBe(false);
  });

  test("test_arguments_are_forwarded_unchanged", () => {
    // The call-site tests assert toHaveBeenCalledWith(url) on the mocked
    // router, so the hook must not add arguments of its own.
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.push("/services");
    result.current.push("/specialists", { scroll: false });

    expect(pushMock.mock.calls).toEqual([["/services"], ["/specialists", { scroll: false }]]);
    expect(pushMock.mock.calls[0]).toHaveLength(1);
  });

  test("test_on_a_prefixed_address_push_to_the_same_page_does_not_start", () => {
    window.history.replaceState(null, "", "/ka/booking?step=3");
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.push("/booking?step=3");

    expect(pushMock).toHaveBeenCalledWith("/booking?step=3");
    expect(pendingAtPush).toEqual([false]);
  });

  test("test_on_a_prefixed_address_push_to_another_page_starts", () => {
    window.history.replaceState(null, "", "/ka/booking?step=3");
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.push("/booking?step=4");

    expect(pushMock).toHaveBeenCalledWith("/booking?step=4");
    expect(pendingAtPush).toEqual([true]);
  });

  test("test_navigates_with_the_language_aware_router_never_next_router", () => {
    const { result } = renderHook(() => useNavigatingRouter());

    result.current.push("/services");
    result.current.replace("/login");

    expect(pushMock).toHaveBeenCalledTimes(1);
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(nextPushMock).not.toHaveBeenCalled();
    expect(nextReplaceMock).not.toHaveBeenCalled();
  });
});
