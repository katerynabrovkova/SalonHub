/**
 * The salon's look (docs/DECISIONS.md § Frontend › "Design system"): palette,
 * button shape and heading font, rendered by the root layout as
 * `data-palette`, `data-button-shape` and `data-heading-font` on <html>. The
 * proxy takes the values from the salon request and passes them in request
 * headers. Values are accepted only from these allowlists, by both the proxy
 * and the layout; anything else is dropped and the field renders its default.
 *
 * The palettes and the default palette are a copy of `shared/palettes.json`,
 * and the button shapes, heading fonts and their defaults a copy of
 * `shared/salon_look.json` (the bundle cannot read `/shared`); drift tests in
 * salonLook.test.ts keep them in step, the shapes and fonts in order (the
 * admin dropdown order).
 */

export const PALETTES = [
  "bordo-cream",
  "mocha-powder",
  "chocolate-vanilla",
  "olive-linen",
  "wine-ivory",
] as const;

export const BUTTON_SHAPES = ["round", "soft"] as const;

export const HEADING_FONTS = [
  "yeseva-one",
  "playfair-display",
  "cormorant-garamond",
  "prata",
  "lora",
  "forum",
  "montserrat",
  "raleway",
] as const;

export interface SalonLook {
  palette: (typeof PALETTES)[number];
  buttonShape: (typeof BUTTON_SHAPES)[number];
  headingFont: (typeof HEADING_FONTS)[number];
}

/** Unchecked values, as the salon request or the request headers give them. */
export type SalonLookInput = Partial<Record<keyof SalonLook, unknown>>;

export const DEFAULT_SALON_LOOK: SalonLook = {
  palette: "bordo-cream",
  buttonShape: "round",
  headingFont: "yeseva-one",
};

/** The request headers the proxy passes the look in; client-sent copies are
 * deleted. */
export const SALON_LOOK_HEADERS: Record<keyof SalonLook, string> = {
  palette: "x-salon-palette",
  buttonShape: "x-salon-button-shape",
  headingFont: "x-salon-heading-font",
};

/** Only the allowlisted values; any other field is left out. */
export function parseSalonLook(input: SalonLookInput): Partial<SalonLook> {
  const look: Partial<SalonLook> = {};
  const palette = pick(PALETTES, input.palette);
  if (palette !== null) {
    look.palette = palette;
  }
  const buttonShape = pick(BUTTON_SHAPES, input.buttonShape);
  if (buttonShape !== null) {
    look.buttonShape = buttonShape;
  }
  const headingFont = pick(HEADING_FONTS, input.headingFont);
  if (headingFont !== null) {
    look.headingFont = headingFont;
  }
  return look;
}

function pick<T extends string>(allowed: readonly T[], value: unknown): T | null {
  return typeof value === "string" && (allowed as readonly string[]).includes(value)
    ? (value as T)
    : null;
}
