/**
 * The site language in the browser (docs/DECISIONS.md § Frontend › "Site
 * language"): the language prefix of the page address. It drives the `?lang=`
 * of every browser backend request (added by `apiRequest`, `guestApiRequest`
 * and the assistant API) and the `language` a guest booking and a
 * registration send (stored as the guest customer's or the new account
 * holder's email language).
 *
 * Server code reads the same language with `getServerSiteLanguage()` from
 * `serverSiteLanguage.ts`, a separate module because it imports
 * `next/headers`, which must stay out of the client bundle.
 */
import { isSupportedLanguage, type Language } from "./languages";

/** Only a guard: the proxy redirects every page to an address with a
 * platform-language prefix. */
export const SITE_LANGUAGE_FALLBACK: Language = "uk";

export function getSiteLanguage(): Language {
  if (typeof window === "undefined") {
    throw new Error(
      "getSiteLanguage() reads the page address and runs only in the browser; server code uses getServerSiteLanguage().",
    );
  }
  const first = window.location.pathname.split("/")[1] ?? "";
  return isSupportedLanguage(first) ? first : SITE_LANGUAGE_FALLBACK;
}
