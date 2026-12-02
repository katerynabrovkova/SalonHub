/**
 * The site language on the server (docs/DECISIONS.md § Frontend › "Site
 * language"): the address prefix the proxy accepted, passed in its
 * `x-site-language` request header (any client-sent value is deleted by the
 * proxy). Used by `internalApiUrl` for the `?lang=` of every server-side
 * backend request, and by next-intl's request config.
 */
import { headers } from "next/headers";

import { isSupportedLanguage, type Language } from "./languages";
import { SITE_LANGUAGE_FALLBACK } from "./siteLanguage";
import { SITE_LANGUAGE_HEADER } from "./siteLanguageHeader";

export async function getServerSiteLanguage(): Promise<Language> {
  const value = (await headers()).get(SITE_LANGUAGE_HEADER) ?? "";
  return isSupportedLanguage(value) ? value : SITE_LANGUAGE_FALLBACK;
}
