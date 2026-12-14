// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { FrameSettings } from "../frameSettings";
import FrameLook from "./FrameLook";

// docs/DECISIONS.md § Frontend › "Design system", Verification: a frame's
// settings are applied client-side to the frame's own <html>, as the same
// four attributes the root layout renders, and the frame never writes the
// theme cookie (the visitor's choice must survive a look at the showcase).

const html = document.documentElement;

const SETTINGS: FrameSettings = {
  view: "colours",
  theme: "dark",
  palette: "wine-ivory",
  buttonShape: "soft",
  headingFont: "lora",
};

/** What the root layout rendered before the frame's settings apply. */
function layoutAttributes(theme: string | null): void {
  if (theme === null) {
    html.removeAttribute("data-theme");
  } else {
    html.setAttribute("data-theme", theme);
  }
  html.setAttribute("data-palette", "bordo-cream");
  html.setAttribute("data-button-shape", "round");
  html.setAttribute("data-heading-font", "yeseva-one");
}

let cookieWrites: ReturnType<typeof vi.spyOn>;

/** Expires every cookie, so no case sees one an earlier case wrote. Runs
 * outside the spy's lifetime, so its own writes are never counted. */
function clearCookies(): void {
  for (const entry of document.cookie.split(";")) {
    const name = entry.split("=")[0].trim();
    if (name !== "") {
      document.cookie = `${name}=; Max-Age=0; Path=/`;
    }
  }
}

beforeEach(() => {
  clearCookies();
  layoutAttributes("light");
  cookieWrites = vi.spyOn(Document.prototype, "cookie", "set");
});

afterEach(() => {
  cookieWrites.mockRestore();
  clearCookies();
  for (const name of ["data-theme", "data-palette", "data-button-shape", "data-heading-font"]) {
    html.removeAttribute(name);
  }
});

describe("FrameLook", () => {
  it("test_sets_the_four_attributes_on_html", () => {
    render(<FrameLook settings={SETTINGS} />);

    expect(html.getAttribute("data-theme")).toBe("dark");
    expect(html.getAttribute("data-palette")).toBe("wine-ivory");
    expect(html.getAttribute("data-button-shape")).toBe("soft");
    expect(html.getAttribute("data-heading-font")).toBe("lora");
  });

  it("test_sets_light_over_a_dark_choice", () => {
    layoutAttributes("dark");

    render(<FrameLook settings={{ ...SETTINGS, theme: "light" }} />);

    expect(html.getAttribute("data-theme")).toBe("light");
  });

  // No theme in the frame's settings: the device setting applies, so a
  // theme the layout rendered from the visitor's cookie is removed.
  it("test_no_theme_removes_data_theme", () => {
    render(<FrameLook settings={{ ...SETTINGS, theme: null }} />);

    expect(html.hasAttribute("data-theme")).toBe(false);
    expect(html.getAttribute("data-palette")).toBe("wine-ivory");
  });

  it.each([
    { name: "dark", theme: "dark" as const },
    { name: "light", theme: "light" as const },
    { name: "device", theme: null },
  ])("test_writes_no_cookie_($name)", ({ theme }) => {
    render(<FrameLook settings={{ ...SETTINGS, theme }} />);

    // Guard: the settings were applied, so the check ran after the effect.
    expect(html.getAttribute("data-palette")).toBe("wine-ivory");
    expect(cookieWrites).not.toHaveBeenCalled();
    expect(document.cookie).toBe("");
  });

  it("test_renders_nothing", () => {
    const { container } = render(<FrameLook settings={SETTINGS} />);

    expect(container).toBeEmptyDOMElement();
  });
});
