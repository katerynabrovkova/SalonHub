import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { HEADING_FONTS, type SalonLook } from "@/lib/theme/salonLook";

// docs/DECISIONS.md § Frontend › "Design system" (Fonts and Token names
// bullets) and docs/design/foundations.md § "Token names" and "Fonts":
// `--font-sans` is the body stack (Golos Text), `--font-heading` the heading
// stack, picked by `data-heading-font` on <html>, with its weight in the plain
// variable `--heading-weight` (never a `--font-weight-heading` theme token).
// Noto Sans Georgian comes after the page's own font, except on `:lang(ka)`
// pages, where it comes first and headings are uppercase (mtavruli) at 500.
// The font variables themselves (`--font-golos`, `--font-noto-georgian`,
// `--font-<heading key>`) are set on <html> by next/font (src/app/fonts.ts).
const GLOBALS_CSS = fileURLToPath(new URL("./globals.css", import.meta.url));

// Design weights from docs/design/foundations.md § "Fonts".
const HEADING_WEIGHTS: Record<SalonLook["headingFont"], string> = {
  "yeseva-one": "400",
  "playfair-display": "500",
  "cormorant-garamond": "600",
  prata: "400",
  lora: "500",
  forum: "400",
  montserrat: "500",
  raleway: "500",
};

const GOLOS = "var(--font-golos)";
const NOTO = "var(--font-noto-georgian)";

interface Rule {
  /** Preludes from the outermost at-rule or selector to this rule. */
  path: string[];
  declarations: Record<string, string>;
}

const readSource = (): string => readFileSync(GLOBALS_CSS, "utf-8").replace(/\/\*[\s\S]*?\*\//g, "");

// A small parser for nested rule blocks: every `{` opens a rule (an at-rule
// or a selector) under the enclosing ones; `name: value;` statements belong
// to the innermost open rule. Statements outside a rule (`@import`) and
// without a colon (`@slot`) are ignored. Rules are listed in source order.
function parseRules(source: string): Rule[] {
  const rules: Rule[] = [];
  const open: Rule[] = [];
  for (const match of source.matchAll(/([^{};]+)\{|([^{};]+);|\}/g)) {
    if (match[1] !== undefined) {
      const prelude = match[1].trim().replace(/\s+/g, " ");
      const rule: Rule = { path: [...(open.at(-1)?.path ?? []), prelude], declarations: {} };
      rules.push(rule);
      open.push(rule);
    } else if (match[2] !== undefined) {
      const statement = match[2].trim();
      const colon = statement.indexOf(":");
      const current = open.at(-1);
      if (current !== undefined && colon > 0 && !statement.startsWith("@")) {
        current.declarations[statement.slice(0, colon).trim()] = statement
          .slice(colon + 1)
          .trim()
          .replace(/\s+/g, " ");
      }
    } else {
      open.pop();
    }
  }
  return rules;
}

/** The families of a font stack, split on top-level commas. */
function stack(value: string): string[] {
  const items: string[] = [];
  let depth = 0;
  let item = "";
  for (const char of value) {
    if (char === "(") depth += 1;
    if (char === ")") depth -= 1;
    if (char === "," && depth === 0) {
      items.push(item.trim());
      item = "";
    } else {
      item += char;
    }
  }
  items.push(item.trim());
  return items;
}

const rules = (): Rule[] => parseRules(readSource());

const isTheme = (rule: Rule): boolean => rule.path.length === 1 && rule.path[0].startsWith("@theme");

const isKa = (rule: Rule): boolean => rule.path.some((prelude) => prelude.includes(":lang(ka)"));

const headingRuleSelector = (key: string): string => `:root[data-heading-font="${key}"]`;

/** The one top-level `:root[data-heading-font="<key>"]` rule. */
function headingRule(all: Rule[], key: string): Rule {
  const found = all.filter((rule) => rule.path.length === 1 && rule.path[0] === headingRuleSelector(key));
  expect(found, headingRuleSelector(key)).toHaveLength(1);
  return found[0];
}

// `@theme inline` copies a token's value into its utility class, so the
// overrides on `:root[data-heading-font]` and `:root:lang(ka)` would never
// reach `font-sans` or `font-heading`; the font tokens need a plain @theme,
// whose utilities read the variable.

/** The one @theme rule declaring `property`; it must not be `@theme inline`. */
function themeRuleDeclaring(all: Rule[], property: string): Rule {
  const found = all.filter((rule) => isTheme(rule) && property in rule.declarations);
  expect(found, `${property} in @theme`).toHaveLength(1);
  expect(found[0].path[0], `the @theme declaring ${property}`).not.toMatch(/\binline\b/);
  return found[0];
}

/** The `--font-sans` value declared once, in a plain (not inline) @theme. */
const themeFontSans = (all: Rule[]): string => themeRuleDeclaring(all, "--font-sans").declarations["--font-sans"];

/** Source index of the last `:root[data-heading-font]` rule (-1 if none). */
const lastHeadingRuleIndex = (all: Rule[]): number =>
  Math.max(
    ...HEADING_FONTS.map((key) =>
      all.findIndex((rule) => rule.path.length === 1 && rule.path[0] === headingRuleSelector(key)),
    ),
  );

describe("globals.css fonts", () => {
  it.each(HEADING_FONTS)("test_data_heading_font_selects_its_font_and_weight_(%s)", (key) => {
    const rule = headingRule(rules(), key);

    expect(stack(rule.declarations["--font-heading"] ?? "")[0]).toBe(`var(--font-${key})`);
    expect(rule.declarations["--heading-weight"]).toBe(HEADING_WEIGHTS[key]);
  });

  it("test_body_stack_starts_with_golos_and_arial_is_gone", () => {
    expect(stack(themeFontSans(rules()))[0]).toBe(GOLOS);
    expect(readSource()).not.toMatch(/\bArial\b/i);
  });

  // All text on /ka/ pages uses Noto Sans Georgian, headings included. The ka
  // heading stack must come after the data-heading-font rules: both match
  // <html> with the same specificity, so the later one wins.
  it("test_ka_pages_put_noto_first", () => {
    const all = rules();

    for (const property of ["--font-sans", "--font-heading"]) {
      const kaRules = all.filter((rule) => isKa(rule) && property in rule.declarations);
      expect(kaRules.length, `${property} under :lang(ka)`).toBeGreaterThan(0);
      for (const rule of kaRules) {
        expect(stack(rule.declarations[property])[0], property).toBe(NOTO);
      }
      if (property === "--font-heading") {
        for (const rule of kaRules) {
          expect(all.indexOf(rule), "ka --font-heading after the data-heading-font rules").toBeGreaterThan(
            lastHeadingRuleIndex(all),
          );
        }
      }
    }
  });

  it("test_noto_comes_after_the_page_font_in_body_and_heading_stacks", () => {
    const all = rules();

    const body = stack(themeFontSans(all));
    expect(body).toContain(NOTO);
    expect(body.indexOf(NOTO)).toBeGreaterThan(body.indexOf(GOLOS));
    for (const key of HEADING_FONTS) {
      const heading = stack(headingRule(all, key).declarations["--font-heading"] ?? "");
      expect(heading, key).toContain(NOTO);
      expect(heading.indexOf(NOTO), key).toBeGreaterThan(heading.indexOf(`var(--font-${key})`));
    }
  });

  // The ka weight rule must come after the data-heading-font rules: both
  // match <html> with the same specificity, so the later one wins.
  it("test_ka_headings_are_uppercase_at_500", () => {
    const all = rules();

    expect(all.some((rule) => isKa(rule) && rule.declarations["text-transform"] === "uppercase")).toBe(
      true,
    );
    const kaWeight = all.findIndex((rule) => isKa(rule) && rule.declarations["--heading-weight"] === "500");
    expect(kaWeight).toBeGreaterThanOrEqual(0);
    expect(kaWeight).toBeGreaterThan(lastHeadingRuleIndex(all));
  });

  // Text in the heading font always takes the heading weight (it wins over
  // weight classes: some heading fonts have only 400, so font-semibold on a
  // heading would be a faked bold). :root carries a default, Yeseva One's 400,
  // for a page without a data-heading-font rule.
  it("test_font_heading_takes_the_heading_weight_with_a_root_default", () => {
    const all = rules();

    expect(
      all.some(
        (rule) =>
          rule.path.at(-1) === ".font-heading" &&
          rule.declarations["font-weight"] === "var(--heading-weight)",
      ),
    ).toBe(true);
    const root = all.filter((rule) => rule.path.length === 1 && rule.path[0] === ":root");
    expect(root.map((rule) => rule.declarations["--heading-weight"])).toContain("400");
  });

  // Mtavruli applies only to text in the heading font, never to body text:
  // every selector that uppercases names .font-heading.
  it("test_uppercase_only_on_font_heading_selectors", () => {
    const uppercase = rules().filter((rule) => rule.declarations["text-transform"] === "uppercase");

    expect(uppercase.length).toBeGreaterThan(0);
    for (const rule of uppercase) {
      for (const selector of stack(rule.path.at(-1) ?? "")) {
        expect(selector, "an uppercase selector").toContain(".font-heading");
      }
    }
  });

  // The default (no override) heading stack is Yeseva One's, declared in the
  // same plain @theme as --font-sans.
  it("test_theme_declares_font_heading_and_no_font_weight_heading", () => {
    const all = rules();

    const headingTheme = themeRuleDeclaring(all, "--font-heading");
    expect(headingTheme, "--font-heading and --font-sans in the same @theme").toBe(
      themeRuleDeclaring(all, "--font-sans"),
    );
    expect(stack(headingTheme.declarations["--font-heading"])[0]).toBe("var(--font-yeseva-one)");
    expect(readSource()).not.toContain("--font-weight-heading");
  });
});
