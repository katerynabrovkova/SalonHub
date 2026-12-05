/**
 * The visitor's light / dark choice (docs/DECISIONS.md § Frontend › "Design
 * system"). By default the device setting applies, in CSS; a choice made
 * with the toggle (Stage 20) overrides it until the cookie expires or is
 * cleared. There is no "follow the device" state.
 *
 * `site_theme`: `light` or `dark`, the same attributes as `site_language` (a
 * year, `Path=/`, host-only, `SameSite=Lax`, `Secure` on https, not
 * httpOnly: this code writes it). Any other value counts as no choice. The
 * root layout reads it on the server (`serverTheme.ts`) and renders
 * `data-theme` on <html>, so the first paint already has it.
 */
import { secureAttribute } from "@/lib/i18n/rememberedLanguage";

export type SiteTheme = "light" | "dark";

export const SITE_THEME_COOKIE = "site_theme";

const SITE_THEME_MAX_AGE_SECONDS = 365 * 24 * 60 * 60;

/** The choice a cookie value stands for, or null for anything but an exact
 * `light` or `dark`. Used by the server and the browser. */
export function parseTheme(value: string | null | undefined): SiteTheme | null {
  return value === "light" || value === "dark" ? value : null;
}

/** Browser-only: remembers the choice and switches the page without a
 * reload. */
export function setTheme(theme: SiteTheme): void {
  document.cookie = `${SITE_THEME_COOKIE}=${theme}; Max-Age=${SITE_THEME_MAX_AGE_SECONDS}; Path=/; SameSite=Lax${secureAttribute(window.location.protocol)}`;
  document.documentElement.dataset.theme = theme;
}
