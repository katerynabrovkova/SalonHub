import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

// docs/DECISIONS.md § Frontend › "Design system": the salon's look (palette,
// button shape, heading font) reaches <html> as data attributes. Values are
// accepted only from allowlists, checked by both the proxy and the root
// layout; anything else is dropped and that field renders its default. The
// palette allowlist and default come from shared/palettes.json; this module
// keeps a TypeScript copy, guarded by the drift test below.
//
// The module is loaded inside each test, so a missing module fails each test
// on its own.

const loadSalonLook = () => import("./salonLook");

// Recorded in docs/DECISIONS.md ("Names of the look values"). Written out
// here, not read from the module, so the tests check the module against the
// docs.
const PALETTES = [
  "bordo-cream",
  "mocha-powder",
  "chocolate-vanilla",
  "olive-linen",
  "wine-ivory",
] as const;
const BUTTON_SHAPES = ["round", "soft"] as const;
const HEADING_FONTS = [
  "yeseva-one",
  "playfair-display",
  "cormorant-garamond",
  "prata",
  "lora",
  "forum",
  "montserrat",
  "raleway",
] as const;

const PALETTES_JSON = "/shared/palettes.json";

describe("parseSalonLook: allowlisted values", () => {
  it.each(PALETTES)("test_accepts_the_palette_(%s)", async (palette) => {
    const { parseSalonLook } = await loadSalonLook();

    expect(parseSalonLook({ palette })).toEqual({ palette });
  });

  it.each(BUTTON_SHAPES)("test_accepts_the_button_shape_(%s)", async (buttonShape) => {
    const { parseSalonLook } = await loadSalonLook();

    expect(parseSalonLook({ buttonShape })).toEqual({ buttonShape });
  });

  it.each(HEADING_FONTS)("test_accepts_the_heading_font_(%s)", async (headingFont) => {
    const { parseSalonLook } = await loadSalonLook();

    expect(parseSalonLook({ headingFont })).toEqual({ headingFont });
  });
});

describe("parseSalonLook: anything else", () => {
  it.each<{ name: string; field: "palette" | "buttonShape" | "headingFont"; value: unknown }>([
    { name: "palette_empty", field: "palette", value: "" },
    { name: "palette_upper_case", field: "palette", value: "Bordo-Cream" },
    { name: "palette_unknown", field: "palette", value: "red" },
    { name: "palette_with_space", field: "palette", value: " olive-linen" },
    { name: "palette_not_a_string", field: "palette", value: 1 },
    { name: "button_shape_empty", field: "buttonShape", value: "" },
    { name: "button_shape_upper_case", field: "buttonShape", value: "ROUND" },
    { name: "button_shape_unknown", field: "buttonShape", value: "square" },
    { name: "button_shape_with_space", field: "buttonShape", value: "soft " },
    { name: "button_shape_not_a_string", field: "buttonShape", value: true },
    { name: "heading_font_empty", field: "headingFont", value: "" },
    { name: "heading_font_upper_case", field: "headingFont", value: "Lora" },
    { name: "heading_font_unknown", field: "headingFont", value: "toString" },
    { name: "heading_font_with_space", field: "headingFont", value: "lora\n" },
    { name: "heading_font_not_a_string", field: "headingFont", value: ["lora"] },
  ])("test_a_value_off_the_allowlist_is_dropped_($name)", async ({ field, value }) => {
    const { parseSalonLook } = await loadSalonLook();

    expect(parseSalonLook({ [field]: value })).toEqual({});
  });

  it("test_an_invalid_field_leaves_the_others", async () => {
    const { parseSalonLook } = await loadSalonLook();

    expect(parseSalonLook({ palette: "red", buttonShape: "soft", headingFont: "lora" })).toEqual({
      buttonShape: "soft",
      headingFont: "lora",
    });
  });
});

describe("salon look defaults", () => {
  it("test_the_defaults_are_bordo_cream_round_and_yeseva_one", async () => {
    const { DEFAULT_SALON_LOOK } = await loadSalonLook();

    expect(DEFAULT_SALON_LOOK).toEqual({
      palette: "bordo-cream",
      buttonShape: "round",
      headingFont: "yeseva-one",
    });
  });

  it("test_the_palettes_and_default_match_shared_palettes_json", async () => {
    const { DEFAULT_SALON_LOOK, PALETTES: modulePalettes } = await loadSalonLook();
    const file = JSON.parse(readFileSync(PALETTES_JSON, "utf8")) as {
      default: string;
      palettes: Record<string, unknown>;
    };

    expect([...modulePalettes].sort()).toEqual(Object.keys(file.palettes).sort());
    expect(DEFAULT_SALON_LOOK.palette).toBe(file.default);
  });
});
