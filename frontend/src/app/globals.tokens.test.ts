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

describe("token names", () => {
  // A name equal to a Tailwind default (text-sm, rounded-lg) would change
  // every existing page that uses that class; they keep their look until
  // Stage 20.
  it("test_no_text_or_radius_token_overrides_a_tailwind_default", () => {
    const defaults = themeNames(rules(TAILWIND_THEME_CSS));
    expect(defaults, "Tailwind's theme was read").toContain("--text-sm");
    expect(defaults, "Tailwind's theme was read").toContain("--radius-lg");

    const ours = [...themeNames(rules()), ...themeNames(rules(GENERATED_CSS))].filter(
      (name) => name.startsWith("--text-") || name.startsWith("--radius-"),
    );
    expect(ours.filter((name) => defaults.has(name))).toEqual([]);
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
