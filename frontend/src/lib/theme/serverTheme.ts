/**
 * The visitor's theme choice on the server (docs/DECISIONS.md § Frontend ›
 * "Design system"): the `site_theme` cookie, read by the root layout to
 * render `data-theme` on <html>. The proxy does not touch the theme. A
 * separate module from `siteTheme.ts` because it imports `next/headers`,
 * which must stay out of the client bundle.
 */
import { cookies } from "next/headers";

import { parseTheme, SITE_THEME_COOKIE, type SiteTheme } from "./siteTheme";

/** The choice, or null when there is none (the device setting applies). */
export async function getServerTheme(): Promise<SiteTheme | null> {
  return parseTheme((await cookies()).get(SITE_THEME_COOKIE)?.value);
}
