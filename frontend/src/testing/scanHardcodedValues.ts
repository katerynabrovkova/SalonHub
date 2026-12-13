/**
 * The scanner of the "no hardcoded colours or arbitrary sizes in the frontend
 * source" test (docs/DECISIONS.md § Frontend › "Design system",
 * Verification): what counts, which files are scanned, and the comparison
 * with the exception list in `hardcodedValueExceptions.ts`.
 *
 * TS/TSX is read through the TypeScript parser, so comments, JSX text and
 * import paths are never scanned; string literals and the fixed parts of
 * template literals are split into class tokens. CSS is read through the
 * shared parser (`parseCss.ts`). Tailwind's default names come from the
 * installed `tailwindcss/theme.css`, never from memory.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

import ts from "typescript";

import { parseCssRules } from "./parseCss";

export const CATEGORIES = [
  "colour-literal",
  "palette-colour",
  "text-size",
  "radius",
  "shadow-blur",
  "arbitrary",
  "spacing",
  "inline-px",
  "inline-font-family",
  "dynamic-class",
  "css-length",
] as const;

export type Category = (typeof CATEGORIES)[number];

export interface Finding {
  category: Category;
  /** 1-based line in the scanned file. */
  line: number;
  /** The class token with its variants, or the literal as written. */
  token: string;
  /** Which token to use instead (docs/design/foundations.md § Token names). */
  hint: string;
}

export type CategoryCounts = Partial<Record<Category, number>>;

/** Counts per file (path relative to `frontend/src`) and per category. */
export type ExceptionList = Readonly<Record<string, CategoryCounts>>;

const LIST_FILE = "src/testing/hardcodedValueExceptions.ts";

// ---------------------------------------------------------------------------
// Tailwind's defaults, read from the installed theme.

const TAILWIND_THEME_CSS = fileURLToPath(
  new URL("../../node_modules/tailwindcss/theme.css", import.meta.url),
);

interface Patterns {
  palette: RegExp;
  textSize: RegExp;
  radius: RegExp;
  shadowBlur: RegExp;
}

let patterns: Patterns | undefined;

/** Names `x` of `--<prefix>-x` theme variables (no further hyphen). */
const themeNames = (variables: string[], prefix: string): string =>
  variables
    .map((name) => new RegExp(`^--${prefix}-([a-z0-9]+)$`).exec(name)?.[1])
    .filter((name): name is string => name !== undefined)
    .join("|");

function tailwindPatterns(): Patterns {
  if (patterns !== undefined) return patterns;
  const css = readFileSync(TAILWIND_THEME_CSS, "utf-8").replace(/\/\*[\s\S]*?\*\//g, "");
  const variables = parseCssRules(css).flatMap((rule) => rule.declarations.map(([name]) => name));
  const families = [
    ...new Set(
      variables
        .map((name) => /^--color-([a-z]+)-\d+$/.exec(name)?.[1])
        .filter((name): name is string => name !== undefined),
    ),
  ].join("|");
  patterns = {
    palette: new RegExp(`^(?:[a-z]+-)+(?:(?:${families})-\\d{2,3}|black|white)(?:/\\S+)?$`),
    textSize: new RegExp(`^text-(?:${themeNames(variables, "text")})(?:/\\S+)?$`),
    radius: new RegExp(
      `^rounded(?:-(?:t|r|b|l|s|e|tl|tr|br|bl|ss|se|es|ee))?(?:-(?:${themeNames(variables, "radius")}))?$`,
    ),
    shadowBlur: new RegExp(
      `^(?:shadow(?:-(?:${themeNames(variables, "shadow")}))?` +
        `|inset-shadow-(?:${themeNames(variables, "inset-shadow")})` +
        `|drop-shadow(?:-(?:${themeNames(variables, "drop-shadow")}))?` +
        `|text-shadow-(?:${themeNames(variables, "text-shadow")})` +
        `|(?:backdrop-)?blur(?:-(?:${themeNames(variables, "blur")}))?)$`,
    ),
  };
  return patterns;
}

// ---------------------------------------------------------------------------
// Rules shared by TS and CSS.

const COLOUR_LITERAL =
  /(?<![\w/&])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b|\b(?:rgba?|hsla?|oklch|lab|hwb)\([^)]*\)/g;

const CSS_LENGTH =
  /(?<![\w.#-])-?(?:\d+\.?\d*|\.\d+)(?:px|rem|em|vh|vw|vmin|vmax|svh|dvh|lvh|ch|ex|cm|mm|in|pt|pc)\b/g;

const ARBITRARY = /^[a-z][a-z0-9-]*-\[\S+\](?:\/\S+)?$|^\[[a-z-]+:\S+\]$/;

// gap-x and gap-y before gap: otherwise gap-x-4 reads as gap with value x-4.
const SPACING =
  /^(p|px|py|pt|pr|pb|pl|ps|pe|m|mx|my|mt|mr|mb|ml|ms|me|gap-x|gap-y|gap|space-x|space-y)-(.+)$/;

/** Tailwind steps of 4/8/12/16/24/32/48 px, zero, and the named values. */
const SPACING_STEPS = [0, 1, 2, 3, 4, 6, 8, 12];
const SPACING_ALLOWED = new Set([...SPACING_STEPS.map(String), "auto", "header"]);

/** Utility prefixes a class fragment before `${` can end in. */
const DYNAMIC_PREFIX = new RegExp(
  "^(?:[a-z0-9-]+:)*-?(?:text|bg|border(?:-[trblxyse])?|rounded(?:-[a-z]{1,2})?|shadow|inset-shadow" +
    "|drop-shadow|blur|backdrop-blur|ring|outline|fill|stroke|from|via|to|divide|decoration" +
    "|placeholder|caret|accent|font|leading|tracking|p[xytrblse]?|m[xytrblse]?|gap(?:-[xy])?" +
    "|space-[xy]|w|h|size|min-w|max-w|min-h|max-h|inset|top|right|bottom|left|z|opacity)-$",
);

/** The utility of a class token: no variants, no `!`, no leading `-`. */
function utilityOf(token: string): string {
  let depth = 0;
  let start = 0;
  for (let i = 0; i < token.length; i++) {
    const char = token[i];
    if (char === "[" || char === "(") depth++;
    else if (char === "]" || char === ")") depth--;
    else if (char === ":" && depth === 0) start = i + 1;
  }
  return token
    .slice(start)
    .replace(/^!|!$/g, "")
    .replace(/^-/, "");
}

// ---------------------------------------------------------------------------
// Hints (docs/design/foundations.md § Token names).

const COLOUR_ROLES =
  "use a colour role (bg-bg, bg-card, bg-raised, text-ink, text-muted, border-line, bg-accent, " +
  "text-accent-text, text-on-accent, text-error, text-success); a fixed tint is a custom " +
  "property in globals.css (foundations.md § Glass and overlays)";

const TEXT_SIZE_ROLES: Record<string, string> = {
  xs: "text-small",
  sm: "text-secondary or text-button-small",
  base: "text-input, text-body or text-button-large",
  lg: "text-lead",
  xl: "text-logo",
  "2xl": "text-subtitle",
};

function spacingHint(utility: string): string {
  const [, prefix, value] = SPACING.exec(utility) ?? [];
  const step = value === "px" ? 0.25 : Number(value);
  const below = SPACING_STEPS.filter((s) => s <= step).at(-1);
  const above = SPACING_STEPS.find((s) => s >= step);
  const options = [below, above]
    .filter((s): s is number => s !== undefined)
    .filter((s, i, all) => all.indexOf(s) === i)
    .map((s) => `${prefix}-${s}`);
  return `use ${options.join(" or ")} (spacing is only 4/8/12/16/24/32/48 px, foundations.md § Spacing)`;
}

function hintFor(category: Category, token: string): string {
  const utility = utilityOf(token);
  switch (category) {
    case "colour-literal":
    case "palette-colour":
      return COLOUR_ROLES;
    case "text-size": {
      const size = /^text-([a-z0-9]+)/.exec(utility)?.[1] ?? "";
      const roles = TEXT_SIZE_ROLES[size] ?? "text-title, text-state-title or text-rating";
      return `use ${roles}; choose by role, not by size (foundations.md § Type scale)`;
    }
    case "radius":
      return (
        "use rounded-control (fields, rows), rounded-card, rounded-window, rounded-sheet, " +
        "rounded-button or rounded-full (foundations.md § Radii)"
      );
    case "shadow-blur":
      return (
        "use shadow-soft, shadow-float, shadow-menu or shadow-window for shadows, and " +
        "glass-window, glass-float or overlay for blurs (components.md § Elevation and glass tokens)"
      );
    case "arbitrary":
      return (
        "use a token; a fixed size is defined once as a custom property in globals.css and " +
        "used as utility-(--name)"
      );
    case "spacing":
      return spacingHint(utility);
    case "inline-px":
      return "use a token class instead of a px value in an inline style";
    case "inline-font-family":
      return "fonts come only from fonts.ts: use font-sans or font-heading";
    case "dynamic-class":
      return "write the full class name: Tailwind never generates a class built at runtime";
    case "css-length":
      return "define the value once as a custom property (a token) and use the variable";
  }
}

// ---------------------------------------------------------------------------
// TS / TSX.

interface Located {
  category: Category;
  pos: number;
  token: string;
}

/** The findings of one string's text, starting at source offset `base`. */
function scanText(text: string, base: number, out: Located[]): void {
  const { palette, textSize, radius, shadowBlur } = tailwindPatterns();
  const arbitraryRanges: [number, number][] = [];
  for (const match of text.matchAll(/\S+/g)) {
    const token = match[0];
    const pos = base + match.index;
    const utility = utilityOf(token);
    if (ARBITRARY.test(utility)) {
      arbitraryRanges.push([match.index, match.index + token.length]);
      out.push({ category: "arbitrary", pos, token });
      continue;
    }
    if (palette.test(utility)) out.push({ category: "palette-colour", pos, token });
    else if (textSize.test(utility)) out.push({ category: "text-size", pos, token });
    else if (radius.test(utility)) out.push({ category: "radius", pos, token });
    else if (shadowBlur.test(utility)) out.push({ category: "shadow-blur", pos, token });
    else {
      const spacing = SPACING.exec(utility);
      if (spacing && !SPACING_ALLOWED.has(spacing[2]) && !/^[([]/.test(spacing[2])) {
        out.push({ category: "spacing", pos, token });
      }
    }
  }
  for (const match of text.matchAll(COLOUR_LITERAL)) {
    const inArbitrary = arbitraryRanges.some(
      ([start, end]) => match.index >= start && match.index < end,
    );
    if (!inArbitrary) out.push({ category: "colour-literal", pos: base + match.index, token: match[0] });
  }
}

/** React's unitless style properties: a number there is not a px value. */
const UNITLESS = new Set([
  "animationIterationCount", "aspectRatio", "borderImageOutset", "borderImageSlice",
  "borderImageWidth", "columnCount", "columns", "flex", "flexGrow", "flexShrink", "flexOrder",
  "gridArea", "gridRow", "gridRowEnd", "gridRowSpan", "gridRowStart", "gridColumn",
  "gridColumnEnd", "gridColumnSpan", "gridColumnStart", "fontWeight", "lineClamp", "lineHeight",
  "opacity", "order", "orphans", "scale", "tabSize", "widows", "zIndex", "zoom", "fillOpacity",
  "floodOpacity", "stopOpacity", "strokeDasharray", "strokeDashoffset", "strokeMiterlimit",
  "strokeOpacity", "strokeWidth",
]);

/** The findings of a `style={{ ... }}` object. */
function scanStyleObject(object: ts.ObjectLiteralExpression, out: Located[]): void {
  for (const property of object.properties) {
    if (!ts.isPropertyAssignment(property)) continue;
    const name = property.name.getText().replace(/^["']|["']$/g, "");
    const value = property.initializer;
    const pos = property.getStart();
    const token = property.getText();
    if (name === "fontFamily") {
      out.push({ category: "inline-font-family", pos, token });
    } else if (ts.isNumericLiteral(value)) {
      if (!UNITLESS.has(name) && !name.startsWith("--") && Number(value.text) !== 0) {
        out.push({ category: "inline-px", pos, token });
      }
    } else if (
      (ts.isStringLiteral(value) ||
        ts.isNoSubstitutionTemplateLiteral(value) ||
        ts.isTemplateExpression(value)) &&
      /px\b/.test(value.getText())
    ) {
      out.push({ category: "inline-px", pos, token });
    }
  }
}

const isImportPath = (node: ts.Node): boolean =>
  ts.isImportDeclaration(node.parent) ||
  ts.isExportDeclaration(node.parent) ||
  ts.isExternalModuleReference(node.parent) ||
  (ts.isCallExpression(node.parent) && node.parent.expression.kind === ts.SyntaxKind.ImportKeyword);

/** The findings in a `.ts`/`.tsx` source; `fileName` decides TS or TSX. */
export function scanSource(source: string, fileName: string): Finding[] {
  const file = ts.createSourceFile(
    fileName,
    source,
    ts.ScriptTarget.Latest,
    true,
    fileName.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  const found: Located[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
      if (!isImportPath(node)) scanText(node.text, node.getStart() + 1, found);
    } else if (
      ts.isTemplateHead(node) ||
      ts.isTemplateMiddle(node) ||
      ts.isTemplateTail(node)
    ) {
      const base = node.getStart() + 1;
      // A head or middle is followed by `${`: its last token is a fragment.
      const fragment =
        ts.isTemplateTail(node) ? null : /(?:^|\s)(\S+)$/.exec(node.text);
      let text = node.text;
      if (fragment && DYNAMIC_PREFIX.test(fragment[1])) {
        const at = node.text.length - fragment[1].length;
        found.push({ category: "dynamic-class", pos: base + at, token: fragment[1] });
        text = node.text.slice(0, at);
      }
      scanText(text, base, found);
    } else if (
      ts.isJsxAttribute(node) &&
      node.name.getText() === "style" &&
      node.initializer !== undefined &&
      ts.isJsxExpression(node.initializer) &&
      node.initializer.expression !== undefined &&
      ts.isObjectLiteralExpression(node.initializer.expression)
    ) {
      scanStyleObject(node.initializer.expression, found);
    }
    ts.forEachChild(node, visit);
  };
  visit(file);
  return found
    .sort((a, b) => a.pos - b.pos)
    .map(({ category, pos, token }) => ({
      category,
      line: file.getLineAndCharacterOfPosition(pos).line + 1,
      token,
      hint: hintFor(category, token),
    }));
}

// ---------------------------------------------------------------------------
// CSS.

/** The findings in a CSS source (custom property definitions are allowed). */
export function scanCss(source: string): Finding[] {
  // Comments become spaces, so offsets and line numbers stay those of the source.
  const blanked = source.replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, " "));
  const found: Located[] = [];
  let cursor = 0;
  const rules = parseCssRules(blanked, { collapseWhitespace: false });
  for (const rule of rules) {
    for (const [property, value] of rule.declarations) {
      if (property.startsWith("--")) continue;
      // Rules are listed in the order their `{` appears, so a rule's own
      // declarations after a nested block come before it: search from the
      // last match, then from the start.
      let key = blanked.indexOf(`${property}:`, cursor);
      if (key < 0) key = blanked.indexOf(`${property}:`);
      const at = key < 0 ? -1 : blanked.indexOf(value, key + property.length);
      const base = at >= 0 ? at : 0;
      if (at >= 0) cursor = at;
      for (const match of value.matchAll(COLOUR_LITERAL)) {
        found.push({ category: "colour-literal", pos: base + match.index, token: match[0] });
      }
      for (const match of value.matchAll(CSS_LENGTH)) {
        found.push({ category: "css-length", pos: base + match.index, token: match[0] });
      }
    }
  }
  // @apply class lists count like classes in TS strings (the shared parser
  // skips statements starting with @).
  for (const match of blanked.matchAll(/@apply\s+([^;{}]+)/g)) {
    scanText(match[1], match.index + match[0].length - match[1].length, found);
  }
  const lineOf = (pos: number): number => blanked.slice(0, pos).split("\n").length;
  return found
    .sort((a, b) => a.pos - b.pos)
    .map(({ category, pos, token }) => ({
      category,
      line: lineOf(pos),
      token,
      hint: hintFor(category, token),
    }));
}

// ---------------------------------------------------------------------------
// The tree.

const GLOBALS_CSS = "app/globals.css";

/** The scanned files under `srcDir`, as POSIX paths relative to it. */
export function listScannedFiles(srcDir: string): string[] {
  const walk = (dir: string): string[] =>
    readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
      const path = join(dir, entry.name);
      return entry.isDirectory() ? walk(path) : [path];
    });
  return walk(srcDir)
    .map((path) => relative(srcDir, path).split(sep).join("/"))
    .filter(
      (path) =>
        path === GLOBALS_CSS ||
        (/\.tsx?$/.test(path) &&
          !/\.test\.tsx?$/.test(path) &&
          !path.endsWith(".d.ts") &&
          !path.startsWith("testing/")),
    )
    .sort();
}

/** The findings of every scanned file under `srcDir` that has any. */
export function scanTree(srcDir: string): Record<string, Finding[]> {
  const found: Record<string, Finding[]> = {};
  for (const path of listScannedFiles(srcDir)) {
    const source = readFileSync(join(srcDir, path), "utf-8");
    const findings = path.endsWith(".css") ? scanCss(source) : scanSource(source, path);
    if (findings.length > 0) found[path] = findings;
  }
  return found;
}

// ---------------------------------------------------------------------------
// The comparison with the exception list.

const describeFindings = (findings: readonly Finding[]): string =>
  findings.map(({ line, token, hint }) => `  ${line}  ${token}  ${hint}`).join("\n");

/**
 * The failure messages for the difference between the findings and the
 * exception list: a count that grows, a new file with findings, a drop the
 * list was not lowered for, a stale entry. Empty when they match exactly.
 */
export function compareWithExceptions(
  found: Readonly<Record<string, readonly Finding[]>>,
  allowed: ExceptionList,
): string[] {
  const messages: string[] = [];
  const files = [...new Set([...Object.keys(found), ...Object.keys(allowed)])].sort();
  for (const file of files) {
    const findings = found[file] ?? [];
    const entry = allowed[file];
    if (entry === undefined) {
      if (findings.length > 0) {
        messages.push(
          `${file} has findings and is not in the list (new files never go into it):\n` +
            describeFindings(findings),
        );
      }
      continue;
    }
    if (findings.length === 0) {
      messages.push(`${file} has no findings; remove its entry from ${LIST_FILE}`);
      continue;
    }
    for (const category of CATEGORIES) {
      const inCategory = findings.filter((finding) => finding.category === category);
      const listed = entry[category] ?? 0;
      const now = inCategory.length;
      if (now > listed) {
        messages.push(
          `${file}: ${category} ${listed} → ${now}; the list may only shrink. Use a token instead:\n` +
            describeFindings(inCategory),
        );
      } else if (now === 0 && listed > 0) {
        messages.push(
          `${file}: ${category} ${listed} → 0; remove ${category} from its entry in ${LIST_FILE}`,
        );
      } else if (now < listed) {
        messages.push(`${file}: ${category} ${listed} → ${now}; lower it to ${now} in ${LIST_FILE}`);
      }
    }
  }
  return messages;
}
