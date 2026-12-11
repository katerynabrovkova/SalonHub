import { beforeEach, describe, expect, it, vi } from "vitest";

import { HEADING_FONTS, type SalonLook } from "@/lib/theme/salonLook";

// docs/DECISIONS.md § Frontend › "Design system" (the Fonts bullets) and
// docs/design/foundations.md § "Fonts": every next/font call lives in
// src/app/fonts.ts. Golos Text is the body font and the only preloaded one;
// Noto Sans Georgian and the 8 heading fonts use `preload: false`. Golos and
// Noto take no weight option (the whole variable range); each heading font is
// declared at its design weight. Noto has no metric-matched fallback.
//
// next/font/google is a build-time transform, so it is replaced by a recorder
// of the calls. The module is imported inside each test (after a module
// reset), so each test runs the calls afresh and fails on its own.

type Options = Record<string, unknown>;

const calls = vi.hoisted(() => [] as { name: string; options: Options }[]);

vi.mock("next/font/google", () => {
  const loader = (name: string) => (options: Options) => {
    calls.push({ name, options });
    return { className: `class-${name}`, variable: `variable-${name}`, style: { fontFamily: name } };
  };
  return {
    Golos_Text: loader("Golos_Text"),
    Noto_Sans_Georgian: loader("Noto_Sans_Georgian"),
    Yeseva_One: loader("Yeseva_One"),
    Playfair_Display: loader("Playfair_Display"),
    Cormorant_Garamond: loader("Cormorant_Garamond"),
    Prata: loader("Prata"),
    Lora: loader("Lora"),
    Forum: loader("Forum"),
    Montserrat: loader("Montserrat"),
    Raleway: loader("Raleway"),
  };
});

// The heading fonts and their design weights, written out from
// docs/design/foundations.md § "Fonts", keyed by the allowlist names.
const HEADING_FONT_CALLS: Record<SalonLook["headingFont"], { loader: string; weight: string }> = {
  "yeseva-one": { loader: "Yeseva_One", weight: "400" },
  "playfair-display": { loader: "Playfair_Display", weight: "500" },
  "cormorant-garamond": { loader: "Cormorant_Garamond", weight: "600" },
  prata: { loader: "Prata", weight: "400" },
  lora: { loader: "Lora", weight: "500" },
  forum: { loader: "Forum", weight: "400" },
  montserrat: { loader: "Montserrat", weight: "500" },
  raleway: { loader: "Raleway", weight: "500" },
};

beforeEach(() => {
  calls.length = 0;
  vi.resetModules();
});

async function loadFonts(): Promise<void> {
  await import("./fonts");
}

/** The options of the one call to `loader`; fails on none or several. */
function optionsOf(loader: string): Options {
  const found = calls.filter((call) => call.name === loader);
  expect(found, `calls to ${loader}`).toHaveLength(1);
  return found[0].options;
}

// next/font preloads unless the call says `preload: false`.
const isPreloaded = (options: Options): boolean => options.preload !== false;

describe("fonts", () => {
  it("test_golos_text_is_the_preloaded_body_font", async () => {
    await loadFonts();

    const options = optionsOf("Golos_Text");
    expect(isPreloaded(options)).toBe(true);
    expect([...(options.subsets as string[])].sort()).toEqual(["cyrillic", "latin"]);
    expect(options.variable).toBe("--font-golos");
    expect(options).not.toHaveProperty("weight");
  });

  it("test_noto_sans_georgian_is_not_preloaded_and_has_no_metric_fallback", async () => {
    await loadFonts();

    const options = optionsOf("Noto_Sans_Georgian");
    expect(options.preload).toBe(false);
    expect(options.adjustFontFallback).toBe(false);
    // Turbopack ignores adjustFontFallback and still adds a local(Arial)
    // fallback face; an empty manual fallback list is what removes it.
    expect(options.fallback).toEqual([]);
    expect(options.variable).toBe("--font-noto-georgian");
    expect(options).not.toHaveProperty("weight");
  });

  it.each(HEADING_FONTS)("test_heading_font_is_not_preloaded_at_its_design_weight_(%s)", async (key) => {
    await loadFonts();

    const { loader, weight } = HEADING_FONT_CALLS[key];
    const options = optionsOf(loader);
    expect(options.preload).toBe(false);
    expect(options.weight).toBe(weight);
    expect(options.variable).toBe(`--font-${key}`);
  });

  it("test_only_golos_text_is_preloaded", async () => {
    await loadFonts();

    expect(calls.filter((call) => isPreloaded(call.options)).map((call) => call.name)).toEqual([
      "Golos_Text",
    ]);
  });
});
