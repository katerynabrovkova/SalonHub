/**
 * The one parser for tests that read CSS source (docs/DECISIONS.md §
 * Frontend › "Design system", Verification: the tests that read CSS source
 * share one parsing helper, so they cannot read the same file differently).
 *
 * A small parser for nested rule blocks: every `{` opens a rule (an at-rule
 * or a selector) under the enclosing ones; `name: value;` statements belong
 * to the innermost open rule. Statements without a colon (`@slot`) and
 * statements starting with `@` (`@import`) are skipped. Rules are listed in
 * source order (the order their `{` appears); each test builds the shape it
 * reads (records, blocks, keyed maps) from this list.
 */

export interface CssRule {
  /** Preludes from the outermost at-rule or selector to this rule. */
  path: string[];
  /** The rule's own declarations in source order; duplicates are kept. */
  declarations: [string, string][];
}

export interface ParseCssOptions {
  /** Collapse whitespace runs inside values to one space (default true). */
  collapseWhitespace?: boolean;
  /** A declaration outside any rule: skipped (default) or an error. */
  strayDeclarations?: "skip" | "throw";
}

/** The source without its comments. */
export const stripCssComments = (css: string): string => css.replace(/\/\*[\s\S]*?\*\//g, "");

/** The rules of `source` (pass it through `stripCssComments` first). */
export function parseCssRules(source: string, options: ParseCssOptions = {}): CssRule[] {
  const { collapseWhitespace = true, strayDeclarations = "skip" } = options;
  const rules: CssRule[] = [];
  const open: CssRule[] = [];
  // A statement ends at ";" or, for the last one of a block, right before
  // "}" (CSS allows the final ";" to be left out).
  for (const match of source.matchAll(/([^{};]+)\{|([^{};]+)(?:;|(?=\}))|\}/g)) {
    if (match[1] !== undefined) {
      const prelude = match[1].trim().replace(/\s+/g, " ");
      const rule: CssRule = { path: [...(open.at(-1)?.path ?? []), prelude], declarations: [] };
      rules.push(rule);
      open.push(rule);
    } else if (match[2] !== undefined) {
      const statement = match[2].trim();
      // Whitespace before a "}" is not a statement.
      if (statement === "") continue;
      const current = open.at(-1);
      if (current === undefined) {
        if (strayDeclarations === "throw") throw new Error(`Declaration outside a rule: ${statement}`);
        continue;
      }
      const colon = statement.indexOf(":");
      if (colon > 0 && !statement.startsWith("@")) {
        const value = statement.slice(colon + 1).trim();
        current.declarations.push([
          statement.slice(0, colon).trim(),
          collapseWhitespace ? value.replace(/\s+/g, " ") : value,
        ]);
      }
    } else {
      open.pop();
    }
  }
  return rules;
}
