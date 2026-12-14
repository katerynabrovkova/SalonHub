/**
 * The settings of one showcase frame (docs/DECISIONS.md § Frontend › "Design
 * system", Verification): each variant is an iframe at
 * `/[locale]/dev/tokens/frame`, its settings in query parameters parsed
 * through the existing salon-look and theme allowlists. An unknown value
 * falls back to that field's default; a repeated parameter rejects the whole
 * address.
 */
import type { Language } from "@/lib/i18n/languages";
import { DEFAULT_SALON_LOOK, parseSalonLook, type SalonLook } from "@/lib/theme/salonLook";
import { parseTheme, type SiteTheme } from "@/lib/theme/siteTheme";

/** What a frame shows. */
export const FRAME_VIEWS = ["colours", "type", "font", "shape"] as const;

export type FrameView = (typeof FRAME_VIEWS)[number];

const DEFAULT_VIEW: FrameView = "colours";

export interface FrameSettings extends SalonLook {
  view: FrameView;
  /** `null`: no `data-theme`, the device setting applies. */
  theme: SiteTheme | null;
}

/** The query parameter of each setting. */
export const FRAME_PARAMS: Record<keyof FrameSettings, string> = {
  view: "view",
  theme: "theme",
  palette: "palette",
  buttonShape: "button-shape",
  headingFont: "heading-font",
};

/** Search parameters as Next.js gives them to a page. */
export type FrameSearchParams = Record<string, string | string[] | undefined>;

const SETTING_KEYS = Object.keys(FRAME_PARAMS) as (keyof FrameSettings)[];

/** The frame's settings, or `null` when a parameter is repeated. */
export function parseFrameSettings(params: FrameSearchParams): FrameSettings | null {
  const raw: Partial<Record<keyof FrameSettings, string>> = {};
  for (const key of SETTING_KEYS) {
    const value = params[FRAME_PARAMS[key]];
    // Next gives a repeated parameter as an array: reject rather than pick one.
    if (Array.isArray(value)) {
      return null;
    }
    if (value !== undefined) {
      raw[key] = value;
    }
  }
  const view = (FRAME_VIEWS as readonly string[]).includes(raw.view ?? "")
    ? (raw.view as FrameView)
    : DEFAULT_VIEW;
  return {
    view,
    theme: parseTheme(raw.theme),
    ...DEFAULT_SALON_LOOK,
    ...parseSalonLook({
      palette: raw.palette,
      buttonShape: raw.buttonShape,
      headingFont: raw.headingFont,
    }),
  };
}

/** The frame's address in `language`; a setting left out is not written. */
export function frameAddress(language: Language, settings: Partial<FrameSettings>): string {
  const query = new URLSearchParams();
  for (const key of SETTING_KEYS) {
    const value = settings[key];
    if (value !== undefined && value !== null) {
      query.set(FRAME_PARAMS[key], value);
    }
  }
  const search = query.toString();
  return `/${language}/dev/tokens/frame${search === "" ? "" : `?${search}`}`;
}
