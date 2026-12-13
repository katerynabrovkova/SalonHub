import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { parseCssRules, stripCssComments } from "@/testing/parseCss";

// docs/DECISIONS.md § Frontend › "Design system": Tailwind's `dark:` variant,
// body's --background/--foreground block and the CSS `color-scheme` use the
// same selectors as the colour tokens: dark when data-theme="dark", or when
// the device is dark and data-theme is not "light". `color-scheme` is
// hand-written in globals.css. Body keeps today's colours.
const GLOBALS_CSS = fileURLToPath(new URL("../../app/globals.css", import.meta.url));

const DARK_MEDIA = "@media (prefers-color-scheme: dark)";
const LIGHT = [null, ":root"] as const;
const DEVICE_DARK = [DARK_MEDIA, ':root:not([data-theme="light"])'] as const;
const CHOSEN_DARK = [null, ':root[data-theme="dark"]'] as const;

type Where = readonly [string | null, string];

const readGlobals = () => stripCssComments(readFileSync(GLOBALS_CSS, "utf-8"));

/** At-rules other than @theme group rules; they are not rules themselves. */
const isGroup = (prelude: string): boolean => prelude.startsWith("@") && !prelude.startsWith("@theme");

/**
 * Declarations per rule, keyed by its enclosing at-rules and selector
 * (blocks with the same key are merged, later values winning), read through
 * the shared CSS parser (src/testing/parseCss.ts). Statements outside a rule
 * (@import, @custom-variant ...;) and directly inside a group are skipped.
 */
function declarationsByRule(css: string): Map<string, Record<string, string>> {
  const rules = new Map<string, Record<string, string>>();
  for (const { path, declarations } of parseCssRules(css)) {
    const prelude = path[path.length - 1];
    if (isGroup(prelude)) continue;
    const groups = path.slice(0, -1).filter(isGroup);
    const key = keyOf([groups.length ? groups.join(" ") : null, prelude]);
    const current = rules.get(key) ?? {};
    rules.set(key, current);
    for (const [name, value] of declarations) current[name] = value;
  }
  return rules;
}

const keyOf = ([media, selector]: Where) => `${media ?? ""}|${selector}`;

/** Every rule that declares `property`, with its value. */
function rulesDeclaring(css: string, property: string): Record<string, string> {
  const found: Record<string, string> = {};
  for (const [key, declarations] of declarationsByRule(css)) {
    if (property in declarations) found[key] = declarations[property];
  }
  return found;
}

describe("theme rule in globals.css", () => {
  it("test_color_scheme_follows_the_theme_rule", () => {
    expect(rulesDeclaring(readGlobals(), "color-scheme")).toEqual({
      [keyOf(LIGHT)]: "light",
      [keyOf(DEVICE_DARK)]: "dark",
      [keyOf(CHOSEN_DARK)]: "dark",
    });
  });

  it("test_the_dark_variant_follows_the_theme_rule", () => {
    const css = readGlobals().replace(/\s+/g, " ");
    const start = css.indexOf("@custom-variant dark");
    expect(start, "@custom-variant dark is missing").toBeGreaterThanOrEqual(0);
    // The variant: a block form ends at its matching brace, the short form
    // at its semicolon.
    let depth = 0;
    let end = start;
    for (; end < css.length; end++) {
      if (css[end] === "{") depth++;
      if (css[end] === "}" && --depth === 0) break;
      if (css[end] === ";" && depth === 0) break;
    }
    const variant = css.slice(start, end + 1);
    // Only <html> decides, as for the tokens: never a bare [data-theme="dark"].
    expect(variant).toContain(':root[data-theme="dark"]');
    expect(variant).not.toMatch(/(?<!:root)\[data-theme="dark"\]/);
    expect(variant).toContain(DARK_MEDIA);
    expect(variant).toContain(':not([data-theme="light"])');
  });

  it("test_body_colours_keep_todays_values_and_follow_the_theme_rule", () => {
    const css = readGlobals();
    const today = { light: ["#ffffff", "#171717"], dark: ["#0a0a0a", "#ededed"] };
    expect(rulesDeclaring(css, "--background")).toEqual({
      [keyOf(LIGHT)]: today.light[0],
      [keyOf(DEVICE_DARK)]: today.dark[0],
      [keyOf(CHOSEN_DARK)]: today.dark[0],
    });
    expect(rulesDeclaring(css, "--foreground")).toEqual({
      [keyOf(LIGHT)]: today.light[1],
      [keyOf(DEVICE_DARK)]: today.dark[1],
      [keyOf(CHOSEN_DARK)]: today.dark[1],
    });
  });
});

// docs/design/components.md § "Elevation and glass tokens" and
// docs/DECISIONS.md § Frontend › "Design system" (the elevation and glass
// levels): the shadow values live in --elevation-* custom properties (the
// --shadow-* tokens only point at them, globals.tokens.test.ts), light on
// :root and dark under the theme rule's two selectors. Dark soft and menu are
// rgb(241,231,218) at exactly 0.45 of the light opacity; float is the same in
// both themes, so it has no dark override; dark window adds the top edge and
// the glow (decided 03.12.2026).
const WINDOW_LIGHT = "0 24px 60px rgba(40,20,14,.28)";
const ELEVATION_LEVELS = [
  {
    level: "soft",
    light: "0 2px 10px rgba(59,42,32,.07)",
    dark: "0 2px 10px rgba(241,231,218,.0315)",
  },
  { level: "float", light: "0 8px 24px rgba(0,0,0,.12)", dark: null },
  {
    level: "menu",
    light: "0 12px 32px rgba(59,42,32,.16)",
    dark: "0 12px 32px rgba(241,231,218,.072)",
  },
  {
    level: "window",
    light: WINDOW_LIGHT,
    dark:
      `${WINDOW_LIGHT}, inset 0 1px 0 rgba(241,231,218,.24), ` +
      "inset 0 0 0 1px rgba(241,231,218,.07), 0 0 44px 2px rgba(241,231,218,.11)",
  },
] as const;

/**
 * A value with whitespace around `(`, `)` and `,` removed and `0.` written as
 * `.`, so `rgba(0, 0, 0, 0.12)` and `rgba(0,0,0,.12)` compare equal.
 */
const normalize = (value: string): string =>
  value.replace(/\s*([(),])\s*/g, "$1").replace(/(?<![\d.])0\.(?=\d)/g, ".");

describe("elevation levels in globals.css", () => {
  it.each(ELEVATION_LEVELS)("test_elevation_light_and_dark_values_($level)", (row) => {
    const { level, light, dark } = row;
    const found = rulesDeclaring(readGlobals(), `--elevation-${level}`);
    const normalized = Object.fromEntries(
      Object.entries(found).map(([key, value]) => [key, normalize(value)]),
    );

    expect(normalized).toEqual(
      dark === null
        ? { [keyOf(LIGHT)]: normalize(light) }
        : {
            [keyOf(LIGHT)]: normalize(light),
            [keyOf(DEVICE_DARK)]: normalize(dark),
            [keyOf(CHOSEN_DARK)]: normalize(dark),
          },
    );
  });
});
