// @vitest-environment node
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { compile } from "tailwindcss";
import { beforeAll, describe, expect, it } from "vitest";

import { type CssRule, parseCssRules, stripCssComments } from "@/testing/parseCss";

// docs/DECISIONS.md § Frontend › "Design system" (the elevation and glass
// levels): what Tailwind itself builds from globals.css, compiled with the
// installed Tailwind. Tailwind copies a --shadow-* token's value into the
// class, so the shadow classes must carry only var(--elevation-*), where the
// dark overrides can reach them, never a colour copied in. Glass and the
// overlay are @utility classes with both backdrop properties (Safari before
// 18 reads only -webkit-backdrop-filter).
const GLOBALS_CSS = fileURLToPath(new URL("./globals.css", import.meta.url));
const TAILWIND_INDEX_CSS = fileURLToPath(
  new URL("../../node_modules/tailwindcss/index.css", import.meta.url),
);

const SHADOW_LEVELS = ["soft", "float", "menu", "window"] as const;
const BACKDROP_CLASSES = ["glass-window", "glass-float", "overlay"] as const;

/** Stylesheets for `@import`: Tailwind's own, or a path relative to the importer. */
async function loadStylesheet(id: string, base: string) {
  const path = id === "tailwindcss" ? TAILWIND_INDEX_CSS : resolve(base, id);
  return { path, base: dirname(path), content: readFileSync(path, "utf-8") };
}

let built: CssRule[] = [];

beforeAll(async () => {
  const compiler = await compile(readFileSync(GLOBALS_CSS, "utf-8"), {
    base: dirname(GLOBALS_CSS),
    loadStylesheet,
  });
  const css = compiler.build([
    ...SHADOW_LEVELS.map((level) => `shadow-${level}`),
    ...BACKDROP_CLASSES,
  ]);
  built = parseCssRules(stripCssComments(css));
});

/** The declarations of the built `.<className>` rule. */
function builtClass(className: string): [string, string][] {
  const found = built.filter((rule) => rule.path.at(-1) === `.${className}`);
  expect(found, `.${className} was built`).not.toEqual([]);
  return found.flatMap((rule) => rule.declarations);
}

describe("classes built from globals.css", () => {
  it.each(SHADOW_LEVELS)("test_shadow_class_reads_its_elevation_variable_(%s)", (level) => {
    const declarations = builtClass(`shadow-${level}`);
    const shadow = declarations.filter(([property]) => property === "--tw-shadow");

    expect(shadow, "--tw-shadow").not.toEqual([]);
    for (const [, value] of shadow) {
      expect(value).toMatch(new RegExp(`var\\(--elevation-${level}\\)\\)*$`));
      expect(value, "no colour copied in").not.toMatch(/\b(?:rgba?|hsla?|oklch|lab|hwb)\(|#[0-9a-f]{3}/i);
    }
    expect(declarations.map(([property]) => property)).toContain("box-shadow");
  });

  it.each(BACKDROP_CLASSES)("test_class_has_both_backdrop_properties_(%s)", (className) => {
    const properties = builtClass(className).map(([property]) => property);

    expect(properties).toContain("-webkit-backdrop-filter");
    expect(properties).toContain("backdrop-filter");
    expect(properties.indexOf("-webkit-backdrop-filter")).toBeLessThan(
      properties.indexOf("backdrop-filter"),
    );
  });
});
