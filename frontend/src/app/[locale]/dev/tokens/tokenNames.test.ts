import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { type CssRule, parseCssRules, stripCssComments } from "@/testing/parseCss";

import {
  BUTTON_SIZES,
  COLOUR_ROLES,
  RADIUS_ROLES,
  SHADOW_LEVELS,
  SURFACES,
  TEXT_ROLES,
} from "./tokenNames";

// docs/DECISIONS.md § Frontend › "Design system", Verification: the showcase
// shows every token. Each role list equals the names the CSS defines, in both
// directions, so a token added to the CSS without a sample (or a sample for a
// token that does not exist) fails here. Read through the shared CSS parser.
const GLOBALS_CSS = fileURLToPath(new URL("../../../globals.css", import.meta.url));
const GENERATED_CSS = fileURLToPath(new URL("../../../palettes.generated.css", import.meta.url));

const rules = (file: string): CssRule[] =>
  parseCssRules(stripCssComments(readFileSync(file, "utf-8")));

const isTheme = (rule: CssRule): boolean => rule.path.length === 1 && rule.path[0].startsWith("@theme");

/** The `--<prefix>-<name>` names defined in the file's @theme blocks, without
 * the `--line-height` (and other `--`) sub-properties. */
function themeNames(file: string, prefix: string): string[] {
  const names = rules(file)
    .filter(isTheme)
    .flatMap((rule) => rule.declarations.map(([name]) => name))
    .filter((name) => name.startsWith(`--${prefix}-`))
    .map((name) => name.slice(prefix.length + 3))
    .filter((name) => !name.includes("--"));
  return [...new Set(names)].sort();
}

const sorted = (list: readonly string[]): string[] => [...list].sort();

describe("the showcase's role lists equal the token names in the CSS", () => {
  it.each([
    { name: "colour", list: COLOUR_ROLES, file: GENERATED_CSS, prefix: "color" },
    { name: "text", list: TEXT_ROLES, file: GLOBALS_CSS, prefix: "text" },
    { name: "radius", list: RADIUS_ROLES, file: GLOBALS_CSS, prefix: "radius" },
    { name: "shadow", list: SHADOW_LEVELS, file: GLOBALS_CSS, prefix: "shadow" },
  ])("test_role_list_equals_the_css_tokens_($name)", ({ list, file, prefix }) => {
    const defined = themeNames(file, prefix);

    // Guard: the CSS read is not empty, so equality is not vacuous.
    expect(defined.length).toBeGreaterThan(0);
    expect(sorted(list)).toEqual(defined);
    expect(new Set(list).size).toBe(list.length);
  });

  it("test_surfaces_equal_the_utility_classes", () => {
    const utilities = rules(GLOBALS_CSS)
      .filter((rule) => rule.path.length === 1 && rule.path[0].startsWith("@utility "))
      .map((rule) => rule.path[0].slice("@utility ".length).trim())
      .sort();

    expect(utilities).toEqual(["field", "glass-float", "glass-window", "overlay"]);
    expect(sorted(SURFACES)).toEqual(utilities);
  });

  // The three sizes of docs/design/components.md § "Buttons", the same names
  // as their button-text tokens.
  it("test_button_sizes_match_the_button_text_tokens", () => {
    const buttonText = themeNames(GLOBALS_CSS, "text")
      .filter((name) => name.startsWith("button-"))
      .map((name) => name.slice("button-".length));

    expect(sorted(BUTTON_SIZES)).toEqual(["large", "medium", "small"]);
    expect(sorted(BUTTON_SIZES)).toEqual(buttonText);
  });
});
