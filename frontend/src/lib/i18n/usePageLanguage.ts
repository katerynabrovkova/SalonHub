/**
 * The page language at render time (docs/DECISIONS.md § Frontend › "Site
 * language"): next-intl's locale, which is the `[locale]` segment of the page
 * address in the browser and the proxy's `x-site-language` header on the
 * server (request config), so the page address stays the single source.
 * Works in client components, including their server render, and in
 * non-async server components; `getSiteLanguage()` throws during a server
 * render and `getServerSiteLanguage()` is async, so neither can be read while
 * rendering a component used on both sides (e.g. SpecialistCard). Those two
 * stay for code outside rendering (requests, the switch).
 */
import { useLocale } from "next-intl";

import { isSupportedLanguage, type Language } from "./languages";
import { SITE_LANGUAGE_FALLBACK } from "./siteLanguage";

export function usePageLanguage(): Language {
  const locale = useLocale();
  // Only a guard: the layout 404s any segment that is not a platform language.
  return isSupportedLanguage(locale) ? locale : SITE_LANGUAGE_FALLBACK;
}
