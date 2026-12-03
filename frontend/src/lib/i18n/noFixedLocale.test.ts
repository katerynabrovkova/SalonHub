import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

// docs/DECISIONS.md § Frontend › "Site language": dates, plurals and prices
// are formatted in the page language. A fixed locale in production code
// (`"uk-UA"`, `Intl.PluralRules("uk")`, a bare Intl formatter with a
// hardcoded "uk") would silently show Ukrainian formats on every page.
const SRC = fileURLToPath(new URL("../..", import.meta.url));
const FIXED_LOCALE = /["'`]uk-UA["'`]|PluralRules\(\s*["'`]|(?:DateTimeFormat|NumberFormat)\(\s*["'`]uk["'`]/;

function productionFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) {
      return productionFiles(path);
    }
    return /\.(ts|tsx)$/.test(entry.name) && !/\.test\.(ts|tsx)$/.test(entry.name) ? [path] : [];
  });
}

describe("no fixed formatting locale", () => {
  it("test_production_code_has_no_hardcoded_formatting_locale", () => {
    const offenders = productionFiles(SRC)
      .filter((path) => FIXED_LOCALE.test(readFileSync(path, "utf-8")))
      .map((path) => relative(SRC, path));
    expect(offenders).toEqual([]);
  });
});
