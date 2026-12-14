/**
 * The token names the showcase shows (docs/DECISIONS.md § Frontend › "Design
 * system", Token names and Verification; docs/design/foundations.md § "Token
 * names", docs/design/components.md § "Elevation and glass tokens"). A test
 * checks each list against the names defined in the CSS, in both directions.
 */

/** `--color-*` roles (palettes.generated.css). */
export const COLOUR_ROLES = [
  "bg",
  "card",
  "raised",
  "ink",
  "muted",
  "line",
  "accent",
  "accent-text",
  "on-accent",
  "error",
  "success",
] as const;

/** `--text-*` sizes (globals.css). */
export const TEXT_ROLES = [
  "title",
  "window-title",
  "subtitle",
  "card-title",
  "state-title",
  "lead",
  "body",
  "secondary",
  "hint",
  "small",
  "input",
  "rating",
  "logo",
  "tag",
  "button-large",
  "button-medium",
  "button-small",
] as const;

/** `--radius-*` radii (globals.css). */
export const RADIUS_ROLES = ["control", "card", "window", "sheet", "button"] as const;

/** `--shadow-*` levels (globals.css). */
export const SHADOW_LEVELS = ["soft", "float", "menu", "window"] as const;

/** The glass, field and overlay `@utility` classes (globals.css). */
export const SURFACES = ["glass-window", "glass-float", "field", "overlay"] as const;

/** The three button sizes (docs/design/components.md § "Buttons"). */
export const BUTTON_SIZES = ["large", "medium", "small"] as const;

export type ColourRole = (typeof COLOUR_ROLES)[number];
export type TextRole = (typeof TEXT_ROLES)[number];
export type RadiusRole = (typeof RADIUS_ROLES)[number];
export type ShadowLevel = (typeof SHADOW_LEVELS)[number];

/** Each level's class, which is also its token name without "--". Written
 * out, never built from a bare "shadow" string: the hardcoded-values test
 * reads that as Tailwind's default `shadow` class. */
export const SHADOW_CLASS: Record<ShadowLevel, string> = {
  soft: "shadow-soft",
  float: "shadow-float",
  menu: "shadow-menu",
  window: "shadow-window",
};
export type Surface = (typeof SURFACES)[number];
export type ButtonSize = (typeof BUTTON_SIZES)[number];
