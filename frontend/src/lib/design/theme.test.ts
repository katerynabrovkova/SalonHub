import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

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

const readGlobals = () => readFileSync(GLOBALS_CSS, "utf-8").replace(/\/\*[\s\S]*?\*\//g, "");

/**
 * Declarations per rule, keyed by its enclosing at-rules and selector
 * (blocks with the same key are merged). At-rules other than @theme group
 * rules; statements outside a rule (@import, @custom-variant ...;) are
 * skipped.
 */
function declarationsByRule(css: string): Map<string, Record<string, string>> {
  const rules = new Map<string, Record<string, string>>();
  const groups: string[] = [];
  let current: Record<string, string> | null = null;
  for (const match of css.matchAll(/([^{};]+)\{|([^{};]+);|\}/g)) {
    if (match[1] !== undefined) {
      const prelude = match[1].trim().replace(/\s+/g, " ");
      if (prelude.startsWith("@") && !prelude.startsWith("@theme")) {
        groups.push(prelude);
        current = null;
      } else {
        const key = keyOf([groups.length ? groups.join(" ") : null, prelude]);
        current = rules.get(key) ?? {};
        rules.set(key, current);
      }
    } else if (match[2] !== undefined) {
      if (current === null) continue;
      const [name, ...value] = match[2].split(":");
      current[name.trim()] = value.join(":").trim().replace(/\s+/g, " ");
    } else if (current !== null) {
      current = null;
    } else {
      groups.pop();
    }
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
