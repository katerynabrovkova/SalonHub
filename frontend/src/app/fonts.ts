import {
  Cormorant_Garamond,
  Forum,
  Golos_Text,
  Lora,
  Montserrat,
  Noto_Sans_Georgian,
  Playfair_Display,
  Prata,
  Raleway,
  Yeseva_One,
} from "next/font/google";

import type { SalonLook } from "@/lib/theme/salonLook";

/**
 * Every font of the site (docs/DECISIONS.md § Frontend › "Design system",
 * the Fonts bullets; docs/design/foundations.md § "Fonts"), self-hosted by
 * next/font. Each one only defines a CSS variable; globals.css builds the
 * stacks from them (`--font-sans`, `--font-heading`, the `:lang(ka)` rule).
 *
 * - Golos Text, the body font, is the only preloaded one. Subsets only decide
 *   which files are preloaded; every subset file is emitted with its
 *   `unicode-range` and downloaded only when the text needs it.
 * - Noto Sans Georgian and the 8 heading fonts use `preload: false`: preloads
 *   are decided per layout file at build time, not per request, so preloading
 *   the salon's heading font would preload all eight.
 * - Golos and Noto take no weight option: the whole variable range, in the
 *   same file bytes as 400/500, so existing `font-semibold` gets a real 600.
 * - Noto has no fallback face of its own: next/font's generated
 *   `local(Arial)` face has no `unicode-range` and would catch every Cyrillic
 *   letter on `/ka/` pages before Golos, while giving nothing for Georgian.
 *   Turbopack ignores `adjustFontFallback: false` for Google fonts and still
 *   emits that face; the empty `fallback: []` is what removes it there.
 *   `adjustFontFallback: false` stays for the webpack loader.
 *
 * next/font calls must be module-level `const`s with literal options, so
 * the heading fonts are written out one by one; the `Record` below makes the
 * typecheck fail if one of the allowlisted heading fonts is missing.
 */

const golosText = Golos_Text({
  subsets: ["latin", "cyrillic"],
  variable: "--font-golos",
});

const notoSansGeorgian = Noto_Sans_Georgian({
  preload: false,
  adjustFontFallback: false,
  fallback: [],
  variable: "--font-noto-georgian",
});

const yesevaOne = Yeseva_One({ weight: "400", preload: false, variable: "--font-yeseva-one" });
const playfairDisplay = Playfair_Display({
  weight: "500",
  preload: false,
  variable: "--font-playfair-display",
});
const cormorantGaramond = Cormorant_Garamond({
  weight: "600",
  preload: false,
  variable: "--font-cormorant-garamond",
});
const prata = Prata({ weight: "400", preload: false, variable: "--font-prata" });
const lora = Lora({ weight: "500", preload: false, variable: "--font-lora" });
const forum = Forum({ weight: "400", preload: false, variable: "--font-forum" });
const montserrat = Montserrat({ weight: "500", preload: false, variable: "--font-montserrat" });
const raleway = Raleway({ weight: "500", preload: false, variable: "--font-raleway" });

const HEADING_FONT_FACES: Record<SalonLook["headingFont"], { variable: string }> = {
  "yeseva-one": yesevaOne,
  "playfair-display": playfairDisplay,
  "cormorant-garamond": cormorantGaramond,
  prata,
  lora,
  forum,
  montserrat,
  raleway,
};

/** The classes that define every font variable; the root layout puts them on <html>. */
export const FONT_VARIABLE_CLASSES = [
  golosText.variable,
  notoSansGeorgian.variable,
  ...Object.values(HEADING_FONT_FACES).map((font) => font.variable),
].join(" ");
