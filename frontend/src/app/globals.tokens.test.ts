import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { BUTTON_SHAPES, type SalonLook } from "@/lib/theme/salonLook";
import { type CssRule, parseCssRules, stripCssComments } from "@/testing/parseCss";

// docs/DECISIONS.md § Frontend › "Design system" (scope, "Desktop starts at
// Tailwind lg", button shape, Token names) and docs/design/foundations.md
// § "Token names", "Type scale" and "Radii": text sizes, radii and the header
// height are role-named Tailwind theme tokens in rem. A value that changes
// on desktop is overridden on :root at Tailwind's lg (64rem, never 1024px);
// the salon's button shape sets --radius-button on :root[data-button-shape].
// `@theme static` is required: inline would copy the phone value into the
// utility, and the :root overrides would never reach it; plain @theme emits
// only the variables a utility uses, so var(--radius-control) in the soft
// button rule could point at an undefined variable.
const GLOBALS_CSS = fileURLToPath(new URL("./globals.css", import.meta.url));
const GENERATED_CSS = fileURLToPath(new URL("./palettes.generated.css", import.meta.url));
// Tailwind's own defaults, read from the installed package, never from memory.
const TAILWIND_THEME_CSS = fileURLToPath(
  new URL("../../node_modules/tailwindcss/theme.css", import.meta.url),
);

const REM_PX = 16;

/** Tailwind's own `rounded-full` value. */
const FULLY_ROUND = "calc(infinity * 1px)";

// Text sizes in px as foundations.md gives them (phone / desktop) and their
// line heights.
const TEXT_SIZES = [
  { role: "title", phone: 32, desktop: 40, lineHeight: 1.15 },
  { role: "window-title", phone: 32, desktop: 32, lineHeight: 1.15 },
  { role: "subtitle", phone: 24, desktop: 28, lineHeight: 1.15 },
  { role: "card-title", phone: 22, desktop: 22, lineHeight: 1.15 },
  { role: "state-title", phone: 28, desktop: 40, lineHeight: 1.15 },
  { role: "lead", phone: 17, desktop: 18, lineHeight: 1.5 },
  { role: "body", phone: 15, desktop: 16, lineHeight: 1.5 },
  { role: "secondary", phone: 14, desktop: 14, lineHeight: 1.5 },
  { role: "hint", phone: 13, desktop: 13, lineHeight: 1.5 },
  { role: "small", phone: 12, desktop: 12, lineHeight: 1.5 },
  { role: "input", phone: 16, desktop: 16, lineHeight: 1.4 },
  { role: "rating", phone: 40, desktop: 40, lineHeight: 1 },
  { role: "logo", phone: 20, desktop: 24, lineHeight: 1.2 },
  { role: "tag", phone: 10, desktop: 10, lineHeight: 1.2 },
  { role: "button-large", phone: 16, desktop: 16, lineHeight: 1.2 },
  { role: "button-medium", phone: 15, desktop: 15, lineHeight: 1.2 },
  { role: "button-small", phone: 14, desktop: 14, lineHeight: 1.2 },
];

// Fixed radii in px (foundations.md § "Radii").
const RADII = [
  { role: "control", px: 14 },
  { role: "card", px: 18 },
  { role: "window", px: 22 },
  { role: "sheet", px: 26 },
];

const BUTTON_RADIUS: Record<SalonLook["buttonShape"], string> = {
  round: FULLY_ROUND,
  soft: "var(--radius-control)",
};

const read = (file: string): string => stripCssComments(readFileSync(file, "utf-8"));

const rules = (file = GLOBALS_CSS): CssRule[] => parseCssRules(read(file));

/** The last value of `property` in `rule` (a repeated property keeps its last value). */
const valueIn = (rule: CssRule, property: string): string | undefined =>
  rule.declarations.filter(([name]) => name === property).at(-1)?.[1];

const declares = (rule: CssRule, property: string): boolean => valueIn(rule, property) !== undefined;

const isTheme = (rule: CssRule): boolean => rule.path.length === 1 && rule.path[0].startsWith("@theme");

/** Tailwind's lg: `@variant lg`, or the 64rem media query (never 1024px). */
const isLg = (prelude: string): boolean =>
  prelude === "@variant lg" || /^@media \(\s*(min-width:\s*64rem|width\s*>=\s*64rem)\s*\)$/.test(prelude);

/** A rule on :root that applies only at lg, in either nesting order. */
const isLgRootOverride = (rule: CssRule): boolean =>
  rule.path.length === 2 && rule.path.includes(":root") && rule.path.some(isLg);

/** The one @theme declaring `property`; it must be `@theme static`. */
function themeRule(all: CssRule[], property: string): CssRule {
  const found = all.filter((rule) => isTheme(rule) && declares(rule, property));
  expect(found, `${property} in @theme`).toHaveLength(1);
  expect(found[0].path[0], `the @theme declaring ${property}`).toBe("@theme static");
  return found[0];
}

/** A rem value as px; fails for any other unit. */
function remToPx(value: string | undefined, what: string): number {
  const match = /^(\d*\.?\d+)rem$/.exec(value ?? "");
  expect(match, `${what} in rem, got ${value}`).not.toBeNull();
  return Number(match?.[1]) * REM_PX;
}

/**
 * The phone value (from the @theme static block) and the desktop value (the lg
 * override on :root when the value differs) of `property`. No other rule may
 * declare it: an override that does not change the value, or one at another
 * width (1024px), fails.
 */
function phoneAndDesktop(all: CssRule[], property: string, differs: boolean): [string, string] {
  const theme = themeRule(all, property);
  const phone = valueIn(theme, property) ?? "";
  const others = all.filter((rule) => rule !== theme && declares(rule, property));
  if (!differs) {
    expect(
      others.map((rule) => rule.path),
      `${property} has no override`,
    ).toEqual([]);
    return [phone, phone];
  }
  expect(
    others.map((rule) => rule.path),
    `${property}: one override on :root at lg`,
  ).toHaveLength(1);
  expect(isLgRootOverride(others[0]), `${property} override at ${others[0].path.join(" > ")}`).toBe(true);
  return [phone, valueIn(others[0], property) ?? ""];
}

/** Every property name declared anywhere in `all`. */
const allNames = (all: CssRule[]): Set<string> =>
  new Set(all.flatMap((rule) => rule.declarations.map(([name]) => name)));

/** Names declared in any @theme of `all`. */
const themeNames = (all: CssRule[]): Set<string> =>
  allNames(all.filter((rule) => rule.path[0].startsWith("@theme")));

/** The `<name>` part of `--<namespace>-<name>` tokens, without sub-keys like `--line-height`. */
const namespaceNames = (names: Set<string>, namespace: string): string[] =>
  [...names]
    .filter((name) => name.startsWith(`--${namespace}-`))
    .map((name) => name.slice(`--${namespace}-`.length))
    .filter((name) => !name.includes("--"));

describe("globals.css type scale", () => {
  it.each(TEXT_SIZES)("test_text_size_phone_desktop_and_line_height_($role)", (row) => {
    const { role, phone, desktop, lineHeight } = row;
    const all = rules();
    const property = `--text-${role}`;

    const [phoneValue, desktopValue] = phoneAndDesktop(all, property, phone !== desktop);
    expect(remToPx(phoneValue, `${property} on the phone`)).toBeCloseTo(phone, 6);
    expect(remToPx(desktopValue, `${property} on desktop`)).toBeCloseTo(desktop, 6);

    const lineHeightProperty = `${property}--line-height`;
    const [lineHeightValue] = phoneAndDesktop(all, lineHeightProperty, false);
    expect(lineHeightValue, lineHeightProperty).toMatch(/^\d*\.?\d+$/);
    expect(Number(lineHeightValue), lineHeightProperty).toBeCloseTo(lineHeight, 6);
  });
});

describe("globals.css radii", () => {
  it.each(RADII)("test_fixed_radius_($role)", ({ role, px }) => {
    const property = `--radius-${role}`;

    const [value] = phoneAndDesktop(rules(), property, false);
    expect(remToPx(value, property)).toBeCloseTo(px, 6);
  });

  it("test_button_radius_defaults_to_fully_round", () => {
    const theme = themeRule(rules(), "--radius-button");

    expect(valueIn(theme, "--radius-button")).toBe(FULLY_ROUND);
  });

  it.each(BUTTON_SHAPES)("test_data_button_shape_sets_the_button_radius_(%s)", (shape) => {
    const selector = `:root[data-button-shape="${shape}"]`;
    const found = rules().filter((rule) => rule.path.length === 1 && rule.path[0] === selector);

    expect(found, selector).toHaveLength(1);
    expect(valueIn(found[0], "--radius-button"), selector).toBe(BUTTON_RADIUS[shape]);
  });
});

describe("globals.css header height", () => {
  it("test_header_height_is_3rem_and_4_5rem_at_lg", () => {
    const [phone, desktop] = phoneAndDesktop(rules(), "--spacing-header", true);

    expect(phone).toBe("3rem");
    expect(desktop).toBe("4.5rem");
  });
});

describe("globals.css breakpoint", () => {
  // The assistant panel shifts the page from Tailwind's lg, the width the
  // widget's matchMedia uses (AssistantWidget.test.tsx).
  it("test_assistant_panel_padding_applies_at_lg_not_1024px", () => {
    const all = rules();
    const panel = all.filter(
      (rule) => rule.path.at(-1) === "html[data-assistant-panel] body" && declares(rule, "padding-right"),
    );

    expect(panel, "the assistant panel padding rule").toHaveLength(1);
    expect(panel[0].path.slice(0, -1).some(isLg), panel[0].path.join(" > ")).toBe(true);
    expect(all.flatMap((rule) => rule.path).filter((prelude) => prelude.includes("1024px"))).toEqual([]);
  });
});

// docs/DECISIONS.md § Frontend › "Design system" (the elevation and glass
// levels) and docs/design/components.md § "Elevation and glass tokens".
// Shadows are two layers: Tailwind copies a --shadow-* token's value into the
// class, so the token only points at an --elevation-* custom property, which
// carries the values and their dark overrides (theme.test.ts). Glass, the
// field and the overlay are @utility classes; blur sizes, the glass-float
// border and the overlay fill are custom properties, so no length or colour
// literal is written in a declaration (the hardcoded-values test).
const SHADOW_LEVELS = ["soft", "float", "menu", "window"] as const;

/**
 * A value with whitespace around `(`, `)` and `,` removed and `0.` written as
 * `.`, so `rgba(0, 0, 0, 0.12)` and `rgba(0,0,0,.12)` compare equal.
 */
const normalize = (value: string | undefined): string =>
  (value ?? "").replace(/\s*([(),])\s*/g, "$1").replace(/(?<![\d.])0\.(?=\d)/g, ".");

/** The one `@utility <name>` rule. */
function utilityRule(all: CssRule[], name: string): CssRule {
  const found = all.filter((rule) => rule.path.length === 1 && rule.path[0] === `@utility ${name}`);
  expect(found, `@utility ${name}`).toHaveLength(1);
  return found[0];
}

/**
 * The value of a custom property declared exactly once, in a rule on :root
 * (a selector list such as `:root, ::backdrop` is allowed); the same in both
 * themes, so no other rule may declare it.
 */
function rootProperty(all: CssRule[], property: string): string {
  const found = all.filter((rule) => declares(rule, property));
  expect(
    found.map((rule) => rule.path),
    `${property}: declared once`,
  ).toHaveLength(1);
  const { path } = found[0];
  expect(path, `${property} at the top level`).toHaveLength(1);
  expect(
    path[0].split(",").map((selector) => selector.trim()),
    `${property} on :root`,
  ).toContain(":root");
  return valueIn(found[0], property) ?? "";
}

/**
 * The backdrop filter of `rule`: `-webkit-backdrop-filter` (Safari before 18)
 * declared before `backdrop-filter`, both once, with the same value.
 */
function backdropFilter(rule: CssRule, name: string): string {
  const names = rule.declarations.map(([property]) => property);
  const prefixed = names.indexOf("-webkit-backdrop-filter");
  const plain = names.indexOf("backdrop-filter");
  expect(prefixed, `${name}: -webkit-backdrop-filter`).toBeGreaterThanOrEqual(0);
  expect(plain, `${name}: backdrop-filter`).toBeGreaterThanOrEqual(0);
  expect(prefixed, `${name}: -webkit-backdrop-filter before backdrop-filter`).toBeLessThan(plain);
  expect(names.filter((property) => property.endsWith("backdrop-filter")), name).toHaveLength(2);
  expect(normalize(valueIn(rule, "backdrop-filter")), `${name}: the same value`).toBe(
    normalize(valueIn(rule, "-webkit-backdrop-filter")),
  );
  return valueIn(rule, "backdrop-filter") ?? "";
}

const GLASS_LEVELS = [
  {
    name: "glass-window",
    fill: 88,
    blur: "blur(var(--glass-window-blur))",
    blurSizes: { "--glass-window-blur": "14px" },
    border: null,
  },
  {
    name: "glass-float",
    fill: 72,
    blur: "blur(var(--glass-float-blur)) saturate(1.3)",
    blurSizes: { "--glass-float-blur": "22px" },
    border: "1px solid color-mix(in srgb, var(--color-raised) 60%, transparent)",
  },
] as const;

describe("globals.css elevation and glass", () => {
  it.each(SHADOW_LEVELS)("test_shadow_token_points_at_its_elevation_level_(%s)", (level) => {
    const property = `--shadow-${level}`;

    const [value] = phoneAndDesktop(rules(), property, false);
    expect(value, property).toBe(`var(--elevation-${level})`);
  });

  it.each(GLASS_LEVELS)("test_glass_level_fill_blur_and_border_($name)", (level) => {
    const all = rules();
    const rule = utilityRule(all, level.name);

    expect(normalize(valueIn(rule, "background-color")), `${level.name} fill`).toBe(
      normalize(`color-mix(in srgb, var(--color-bg) ${level.fill}%, transparent)`),
    );
    expect(normalize(backdropFilter(rule, level.name)), `${level.name} backdrop`).toBe(
      normalize(level.blur),
    );
    for (const [property, size] of Object.entries(level.blurSizes)) {
      expect(rootProperty(all, property), property).toBe(size);
    }
    if (level.border === null) {
      expect(declares(rule, "border"), `${level.name} has no border`).toBe(false);
    } else {
      expect(valueIn(rule, "border"), `${level.name} border`).toBe("var(--glass-float-border)");
      expect(normalize(rootProperty(all, "--glass-float-border"))).toBe(normalize(level.border));
    }
  });

  it("test_field_fill_is_ink_6_percent_into_bg_without_border_or_shadow", () => {
    const rule = utilityRule(rules(), "field");

    expect(normalize(valueIn(rule, "background-color"))).toBe(
      normalize("color-mix(in srgb, var(--color-ink) 6%, var(--color-bg))"),
    );
    expect(valueIn(rule, "border-radius")).toBe("var(--radius-control)");
    const names = rule.declarations.map(([property]) => property);
    expect(
      names.filter((property) => property.startsWith("border") && property !== "border-radius"),
      "no border",
    ).toEqual([]);
    expect(
      names.filter((property) => property.includes("shadow") || property.includes("filter")),
      "no shadow and no blur",
    ).toEqual([]);
  });

  it("test_overlay_fill_and_backdrop_blur", () => {
    const all = rules();
    const rule = utilityRule(all, "overlay");

    expect(valueIn(rule, "background-color")).toBe("var(--overlay-fill)");
    expect(normalize(rootProperty(all, "--overlay-fill"))).toBe(normalize("rgba(30,22,18,.25)"));
    expect(normalize(backdropFilter(rule, "overlay"))).toBe(normalize("blur(var(--overlay-blur))"));
    expect(rootProperty(all, "--overlay-blur")).toBe("6px");
  });
});

describe("token names", () => {
  // A name equal to a Tailwind default (text-sm, rounded-lg, shadow-sm) would
  // change every existing page that uses that class; they keep their look
  // until Stage 20.
  it("test_no_token_overrides_a_tailwind_default", () => {
    const defaults = themeNames(rules(TAILWIND_THEME_CSS));
    const namespaces = [
      "--text-",
      "--radius-",
      "--shadow-",
      "--inset-shadow-",
      "--drop-shadow-",
      "--text-shadow-",
      "--blur-",
    ];
    for (const namespace of namespaces) {
      expect(defaults, `Tailwind's theme was read (${namespace}sm)`).toContain(
        namespace === "--radius-" ? "--radius-lg" : `${namespace}sm`,
      );
    }

    const ours = [...themeNames(rules()), ...themeNames(rules(GENERATED_CSS))].filter((name) =>
      namespaces.some((namespace) => name.startsWith(namespace)),
    );
    expect(ours.filter((name) => defaults.has(name))).toEqual([]);
  });

  // --shadow-* levels and --color-* colours both generate shadow-<name>
  // classes (shadow-card is already "a shadow in the card colour").
  it("test_no_shadow_level_shares_a_name_with_a_colour", () => {
    const colours = new Set([
      ...namespaceNames(allNames(rules()), "color"),
      ...namespaceNames(allNames(rules(GENERATED_CSS)), "color"),
      ...namespaceNames(themeNames(rules(TAILWIND_THEME_CSS)), "color"),
    ]);
    expect(colours, "colours were read").toContain("card");

    const shadows = namespaceNames(themeNames(rules()), "shadow");
    expect([...shadows].sort(), "the shadow levels").toEqual([...SHADOW_LEVELS].sort());
    expect(shadows.filter((name) => colours.has(name))).toEqual([]);
  });

  // --text-* sizes and --color-* colours both generate text-<name> classes.
  it("test_no_text_size_shares_a_name_with_a_colour", () => {
    const colours = new Set([
      ...namespaceNames(allNames(rules()), "color"),
      ...namespaceNames(allNames(rules(GENERATED_CSS)), "color"),
      ...namespaceNames(themeNames(rules(TAILWIND_THEME_CSS)), "color"),
    ]);
    expect(colours, "colours were read").toContain("accent");
    expect(colours, "colours were read").toContain("red-500");

    const sizes = namespaceNames(themeNames(rules()), "text");
    expect(sizes.filter((name) => colours.has(name))).toEqual([]);
  });
});
