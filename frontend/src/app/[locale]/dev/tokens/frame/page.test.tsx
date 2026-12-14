// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// docs/DECISIONS.md § Frontend › "Design system", Verification: the frame
// page repeats the /dev gate (only NODE_ENV `development` opens it), parses
// its query parameters, applies them to its own <html> and renders the view
// they name. A repeated parameter is a 404.

vi.mock("next/navigation", () => ({
  notFound: vi.fn(() => {
    throw new Error("NEXT_NOT_FOUND");
  }),
}));

import { notFound } from "next/navigation";

import type { FrameSearchParams } from "../frameSettings";
import TokenFramePage from "./page";

const html = document.documentElement;

const renderFrame = async (searchParams: FrameSearchParams) =>
  render(await TokenFramePage({ searchParams: Promise.resolve(searchParams) }));

beforeEach(() => {
  vi.mocked(notFound).mockClear();
  vi.stubEnv("NODE_ENV", "development");
});

afterEach(() => {
  vi.unstubAllEnvs();
  for (const name of ["data-theme", "data-palette", "data-button-shape", "data-heading-font"]) {
    html.removeAttribute(name);
  }
});

describe("the frame page gate", () => {
  it.each([
    { name: "production", value: "production" },
    { name: "test", value: "test" },
    { name: "unknown", value: "staging" },
  ])("test_any_environment_but_development_gives_not_found_($name)", async ({ value }) => {
    vi.stubEnv("NODE_ENV", value);

    await expect(renderFrame({ view: "type" })).rejects.toThrow("NEXT_NOT_FOUND");
    expect(notFound).toHaveBeenCalledTimes(1);
  });

  it("test_development_renders_the_frame", async () => {
    const { container } = await renderFrame({ view: "type" });

    expect(notFound).not.toHaveBeenCalled();
    expect(container.querySelector("[data-sample]")).not.toBeNull();
  });
});

describe("the frame page", () => {
  it("test_a_repeated_parameter_gives_not_found", async () => {
    await expect(renderFrame({ view: "type", palette: ["olive-linen", "wine-ivory"] })).rejects.toThrow(
      "NEXT_NOT_FOUND",
    );
    expect(notFound).toHaveBeenCalledTimes(1);
  });

  it.each([
    { view: "colours", params: {}, sample: "color-accent" },
    { view: "type", params: {}, sample: "text-body" },
    { view: "font", params: { "heading-font": "lora" }, sample: "font-lora" },
    { view: "shape", params: {}, sample: "radius-button" },
  ])("test_the_view_parameter_picks_the_view_($view)", async ({ view, params, sample }) => {
    const { container } = await renderFrame({ view, ...params });

    expect(container.querySelector(`[data-sample="${sample}"]`)).not.toBeNull();
  });

  it("test_no_view_shows_the_colours", async () => {
    const { container } = await renderFrame({});

    expect(container.querySelector('[data-sample="color-accent"]')).not.toBeNull();
  });

  it("test_the_settings_reach_html", async () => {
    await renderFrame({
      view: "shape",
      theme: "dark",
      palette: "olive-linen",
      "button-shape": "soft",
      "heading-font": "forum",
    });

    expect(html.getAttribute("data-theme")).toBe("dark");
    expect(html.getAttribute("data-palette")).toBe("olive-linen");
    expect(html.getAttribute("data-button-shape")).toBe("soft");
    expect(html.getAttribute("data-heading-font")).toBe("forum");
  });
});
