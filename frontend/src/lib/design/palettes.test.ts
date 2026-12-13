import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { parseCssRules, stripCssComments } from "@/testing/parseCss";

// docs/DECISIONS.md § Frontend › "Design system" and docs/design/foundations.md
// § "Palettes": the palette colours have one source, shared/palettes.json
// (read-only at /shared in this container). scripts/generate-palette-css.mjs
// writes them into the checked-in src/app/palettes.generated.css that
// globals.css imports. A missing file fails, never skips.
const PALETTES_JSON = "/shared/palettes.json";
const GENERATED_CSS = fileURLToPath(new URL("../../app/palettes.generated.css", import.meta.url));
const GLOBALS_CSS = fileURLToPath(new URL("../../app/globals.css", import.meta.url));

// Recorded in docs/DECISIONS.md ("Names of the look values"; default
// "Бордо і крем") and docs/design/foundations.md ("Token names"). Written out
// here, not read from the JSON, so the tests check the JSON against the docs.
const PALETTES = [
  "bordo-cream",
  "mocha-powder",
  "chocolate-vanilla",
  "olive-linen",
  "wine-ivory",
] as const;
const DEFAULT_PALETTE = "bordo-cream";
const THEMES = ["light", "dark"] as const;
const PALETTE_ROLES = [
  "bg",
  "card",
  "raised",
  "ink",
  "muted",
  "line",
  "accent",
  "accent-text",
  "on-accent",
];
const SHARED_ROLES = ["error", "success"];
const ALL_ROLES = [...PALETTE_ROLES, ...SHARED_ROLES];
const TEXT_ROLES = ["ink", "muted", "accent-text", "error", "success"];
const SURFACE_ROLES = ["bg", "card", "raised"];
const MIN_CONTRAST = 4.5;

const DARK_MEDIA = "@media (prefers-color-scheme: dark)";

type Palette = (typeof PALETTES)[number];
type Theme = (typeof THEMES)[number];
type Colours = Record<string, string>;

interface PalettesFile {
  default: string;
  shared: Record<Theme, Colours>;
  palettes: Record<string, Record<Theme, Colours>>;
}

interface Block {
  media: string | null;
  selector: string;
  declarations: Colours;
}

const readPalettes = (): PalettesFile => JSON.parse(readFileSync(PALETTES_JSON, "utf-8"));

const isMedia = (prelude: string): boolean => prelude.startsWith("@media");

// The generated file's flat shape, read through the shared CSS parser
// (src/testing/parseCss.ts): rule blocks of custom properties, optionally
// inside one @media. A @media groups blocks and is not a block itself; a
// declaration outside a block, or a property repeated in one block, is an
// error.
function parseBlocks(css: string): Block[] {
  const blocks: Block[] = [];
  const rules = parseCssRules(stripCssComments(css), {
    collapseWhitespace: false,
    strayDeclarations: "throw",
  });
  for (const { path, declarations } of rules) {
    const prelude = path[path.length - 1];
    if (isMedia(prelude)) {
      if (declarations.length > 0) {
        throw new Error(`Declaration outside a rule: ${declarations[0].join(": ")}`);
      }
      continue;
    }
    const media = path.slice(0, -1).filter(isMedia).at(-1) ?? null;
    const block: Block = { media, selector: prelude, declarations: {} };
    for (const [property, value] of declarations) {
      if (property in block.declarations) throw new Error(`Duplicate ${property}`);
      block.declarations[property] = value;
    }
    blocks.push(block);
  }
  return blocks;
}

const readBlocks = (): Block[] => parseBlocks(readFileSync(GENERATED_CSS, "utf-8"));

// The selectors the Stage 18 decisions describe: the default palette applies
// without a data-palette attribute; every dark value is written twice, under
// the device media query (unless the visitor chose light) and under
// [data-theme="dark"].
function expectedBlocks(palette: Palette): Record<"light" | "deviceDark" | "chosenDark", [string | null, string]> {
  const attr = palette === DEFAULT_PALETTE ? "" : `[data-palette="${palette}"]`;
  return {
    light: [null, palette === DEFAULT_PALETTE ? "@theme static" : `:root${attr}`],
    deviceDark: [DARK_MEDIA, `:root${attr}:not([data-theme="light"])`],
    chosenDark: [null, `:root${attr}[data-theme="dark"]`],
  };
}

function findBlock(blocks: Block[], [media, selector]: [string | null, string]): Block {
  const found = blocks.filter((b) => b.media === media && b.selector === selector);
  if (found.length !== 1) {
    throw new Error(`Expected one block "${selector}" (media: ${media}), found ${found.length}`);
  }
  return found[0];
}

// The CSS variables of one palette variant, keyed by role.
function variantColours(blocks: Block[], palette: Palette, theme: Theme): Colours {
  const where = expectedBlocks(palette)[theme === "light" ? "light" : "deviceDark"];
  const colours: Colours = {};
  for (const [property, value] of Object.entries(findBlock(blocks, where).declarations)) {
    colours[property.replace(/^--color-/, "")] = value;
  }
  return colours;
}

// WCAG 2 relative luminance and contrast ratio.
function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const VARIANTS = PALETTES.flatMap((palette) => THEMES.map((theme) => ({ palette, theme })));

describe("palettes", () => {
  it("test_generated_css_matches_the_generator_output", async () => {
    const { buildPaletteCss } = await import("../../../scripts/generate-palette-css.mjs");
    expect(readFileSync(GENERATED_CSS, "utf-8")).toBe(buildPaletteCss(readPalettes()));
  });

  it("test_globals_css_imports_the_generated_file", () => {
    expect(readFileSync(GLOBALS_CSS, "utf-8")).toContain('@import "./palettes.generated.css";');
  });

  it("test_the_json_has_exactly_the_five_recorded_palettes", () => {
    expect(Object.keys(readPalettes().palettes).sort()).toEqual([...PALETTES].sort());
  });

  it("test_every_variant_in_the_json_has_every_role", () => {
    const data = readPalettes();
    for (const theme of THEMES) {
      expect(Object.keys(data.shared[theme]).sort(), `shared ${theme}`).toEqual(
        [...SHARED_ROLES].sort(),
      );
      for (const value of Object.values(data.shared[theme])) {
        expect(value).toMatch(/^#[0-9A-F]{6}$/);
      }
      for (const palette of PALETTES) {
        const colours = data.palettes[palette][theme];
        expect(Object.keys(colours).sort(), `${palette} ${theme}`).toEqual(
          [...PALETTE_ROLES].sort(),
        );
        for (const value of Object.values(colours)) {
          expect(value, `${palette} ${theme}`).toMatch(/^#[0-9A-F]{6}$/);
        }
      }
    }
  });

  it("test_every_generated_block_defines_every_role", () => {
    const blocks = readBlocks();
    const expected = PALETTES.flatMap((palette) => Object.values(expectedBlocks(palette)));
    expect(blocks).toHaveLength(expected.length);
    for (const where of expected) {
      expect(Object.keys(findBlock(blocks, where).declarations).sort(), where[1]).toEqual(
        ALL_ROLES.map((role) => `--color-${role}`).sort(),
      );
    }
  });

  it("test_dark_values_are_written_under_the_media_query_and_under_data_theme", () => {
    const blocks = readBlocks();
    for (const palette of PALETTES) {
      const where = expectedBlocks(palette);
      expect(findBlock(blocks, where.chosenDark).declarations, palette).toEqual(
        findBlock(blocks, where.deviceDark).declarations,
      );
    }
  });

  it.each(VARIANTS)("test_text_pairs_reach_4_5_contrast_($palette $theme)", ({ palette, theme }) => {
    const colours = variantColours(readBlocks(), palette, theme);
    const pairs = [
      ...TEXT_ROLES.flatMap((text) => SURFACE_ROLES.map((surface) => [text, surface])),
      ["on-accent", "accent"],
    ];
    const failing = pairs
      .map(([text, surface]) => ({ text, surface, ratio: contrast(colours[text], colours[surface]) }))
      .filter(({ ratio }) => !(ratio >= MIN_CONTRAST));
    expect(pairs).toHaveLength(16);
    expect(failing).toEqual([]);
  });

  it.each(THEMES)("test_error_and_success_are_identical_across_palettes_(%s)", (theme) => {
    const blocks = readBlocks();
    for (const role of SHARED_ROLES) {
      const values = new Set(PALETTES.map((palette) => variantColours(blocks, palette, theme)[role]));
      expect([...values], role).toHaveLength(1);
      expect([...values][0], role).toMatch(/^#[0-9A-F]{6}$/);
    }
  });

  it("test_the_default_palette_is_bordo_cream", () => {
    const data = readPalettes();
    expect(data.default).toBe(DEFAULT_PALETTE);
    // The unattributed (default) light block carries that palette's values.
    expect(variantColours(readBlocks(), DEFAULT_PALETTE, "light")).toEqual({
      ...data.palettes[DEFAULT_PALETTE].light,
      ...data.shared.light,
    });
  });
});
