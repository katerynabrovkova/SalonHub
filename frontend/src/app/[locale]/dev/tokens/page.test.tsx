// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Language } from "@/lib/i18n/languages";
import { usePageLanguage } from "@/lib/i18n/usePageLanguage";
import { BUTTON_SHAPES, HEADING_FONTS, PALETTES } from "@/lib/theme/salonLook";

import { type FrameSettings, parseFrameSettings } from "./frameSettings";
import TokenShowcasePage from "./page";
import {
  COLOUR_ROLES,
  RADIUS_ROLES,
  SHADOW_LEVELS,
  SURFACES,
  TEXT_ROLES,
} from "./tokenNames";

// docs/DECISIONS.md § Frontend › "Design system", Verification: all 5
// palettes in light and dark, the type scale on the phone (w-sm) and on
// desktop (72rem, w-6xl: a scrollbar inside a 64rem frame would push it below
// lg), the 8 heading fonts and a Georgian sample at a /ka/ address, buttons in
// both shapes; every other frame is the phone width. Every frame address is
// in the page language (usePageLanguage is a vi.fn from vitest.setup.ts),
// except the Georgian one.

interface Frame {
  pathname: string;
  settings: FrameSettings | null;
  classes: string[];
  title: string;
}

function framesOf(container: HTMLElement): Frame[] {
  return [...container.querySelectorAll("iframe")].map((iframe) => {
    const url = new URL(iframe.getAttribute("src") ?? "", "http://localhost");
    const query: Record<string, string | string[]> = {};
    for (const [name, value] of url.searchParams) {
      const seen = query[name];
      query[name] = seen === undefined ? value : [seen, value].flat();
    }
    return {
      pathname: url.pathname,
      settings: parseFrameSettings(query),
      classes: iframe.className.split(/\s+/),
      title: iframe.getAttribute("title") ?? "",
    };
  });
}

function renderPage(language: Language): { frames: Frame[]; container: HTMLElement } {
  vi.mocked(usePageLanguage).mockReturnValue(language);
  const { container } = render(<TokenShowcasePage />);
  return { frames: framesOf(container), container };
}

const isGeorgianFrame = (frame: Frame): boolean => frame.pathname.startsWith("/ka/");

const ofView = (frames: Frame[], view: FrameSettings["view"]): Frame[] =>
  frames.filter((frame) => !isGeorgianFrame(frame) && frame.settings?.view === view);

// Only the frame addresses depend on the page language: the content is
// checked once, in uk, and the addresses in every language below.
const language = "uk";

describe("the token showcase page's addresses", () => {
  it.each(["uk", "en", "ru"] as const)(
    "test_every_frame_address_carries_the_page_language_(%s)",
    (pageLanguage) => {
      const { frames } = renderPage(pageLanguage);

      expect(frames).toHaveLength(10 + 2 + 8 + 1 + 2);
      expect(frames.filter((frame) => frame.settings === null)).toEqual([]);
      const others = frames.filter((frame) => !isGeorgianFrame(frame));
      expect(others).toHaveLength(22);
      for (const frame of others) {
        expect(frame.pathname).toBe(`/${pageLanguage}/dev/tokens/frame`);
      }
      // The Georgian frame stays at /ka/ whatever the page language.
      const georgian = frames.filter(isGeorgianFrame);
      expect(georgian).toHaveLength(1);
      expect(georgian[0].pathname).toBe("/ka/dev/tokens/frame");
      expect(georgian[0].settings?.view).toBe("font");
    },
  );
});

describe("the token showcase page", () => {
  it("test_every_frame_address_parses", () => {
    const { frames } = renderPage(language);

    expect(frames).toHaveLength(10 + 2 + 8 + 1 + 2);
    expect(frames.filter((frame) => frame.settings === null)).toEqual([]);
  });

  it("test_ten_palette_frames_in_light_and_dark", () => {
    const frames = ofView(renderPage(language).frames, "colours");

    expect(frames.map((frame) => `${frame.settings?.palette}/${frame.settings?.theme}`).sort()).toEqual(
      PALETTES.flatMap((palette) => [`${palette}/dark`, `${palette}/light`]).sort(),
    );
  });

  it("test_the_type_frames_are_phone_and_desktop_width", () => {
    const frames = ofView(renderPage(language).frames, "type");

    expect(frames).toHaveLength(2);
    expect(frames.filter((frame) => frame.classes.includes("w-sm"))).toHaveLength(1);
    expect(frames.filter((frame) => frame.classes.includes("w-6xl"))).toHaveLength(1);
    // The type frames show sizes only (the fonts per role come in Stage 20).
    for (const frame of frames) {
      expect(frame.title).toMatch(/sizes only/);
    }
  });

  it("test_only_the_desktop_type_frame_is_wide_every_other_frame_is_phone_width", () => {
    const { frames } = renderPage(language);

    const wide = frames.filter((frame) => frame.classes.includes("w-6xl"));
    expect(wide).toHaveLength(1);
    expect(wide[0].settings?.view).toBe("type");
    expect(frames.filter((frame) => !frame.classes.includes("w-6xl"))).toHaveLength(22);
    for (const frame of frames.filter((frame) => !frame.classes.includes("w-6xl"))) {
      expect(frame.classes, frame.title).toContain("w-sm");
    }
  });

  it("test_one_frame_per_heading_font", () => {
    const frames = ofView(renderPage(language).frames, "font");

    expect(frames.map((frame) => frame.settings?.headingFont).sort()).toEqual([...HEADING_FONTS].sort());
  });

  it("test_one_georgian_frame_at_a_ka_address", () => {
    const georgian = renderPage(language).frames.filter(isGeorgianFrame);

    expect(georgian).toHaveLength(1);
    expect(georgian[0].pathname).toBe("/ka/dev/tokens/frame");
    expect(georgian[0].settings?.view).toBe("font");
  });

  it("test_round_and_soft_shape_frames", () => {
    const frames = ofView(renderPage(language).frames, "shape");

    expect(frames.map((frame) => frame.settings?.buttonShape).sort()).toEqual([...BUTTON_SHAPES].sort());
  });

  it("test_every_frame_has_its_own_plain_english_title", () => {
    const { frames } = renderPage(language);

    const titles = frames.map((frame) => frame.title);
    expect(titles.filter((title) => title.trim() === "")).toEqual([]);
    expect(new Set(titles).size).toBe(titles.length);
    // Plain English labels, not messages: the same in every page language.
    expect(titles.filter((title) => /[^\x20-\x7E]/.test(title))).toEqual([]);
  });
});

// Rows are named by the custom property without its "--" (the glass, field
// and overlay classes by their utility name).
describe("the token showcase page's token list", () => {
  it("test_one_row_per_token_name", () => {
    const { container } = renderPage("uk");
    const rows = [...container.querySelectorAll<HTMLElement>("[data-token-row]")].map(
      (row) => row.dataset.tokenRow ?? "",
    );

    const expected = [
      ...COLOUR_ROLES.map((role) => `color-${role}`),
      ...TEXT_ROLES.map((role) => `text-${role}`),
      ...RADIUS_ROLES.map((role) => `radius-${role}`),
      ...SHADOW_LEVELS.map((level) => `shadow-${level}`),
      ...SURFACES,
    ];
    // Guard: the lists are checked against the CSS in tokenNames.test.ts;
    // here, that the shadow and surface rows are not left out.
    expect(SHADOW_LEVELS.length).toBeGreaterThan(0);
    expect(SURFACES.length).toBeGreaterThan(0);
    expect([...rows].sort()).toEqual([...expected].sort());
    expect(new Set(rows).size).toBe(rows.length);
  });
});
