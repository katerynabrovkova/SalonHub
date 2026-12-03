/**
 * Which language a page address is shown in, or where it redirects
 * (docs/DECISIONS.md § Frontend › "Site language"). Pure: the proxy passes
 * the address, the browser's Accept-Language header and the languages that
 * apply, and acts on the answer.
 *
 * - The first path segment is an enabled language: serve the page in it.
 * - It is a platform language the salon has not enabled: the same page in
 *   the main language.
 * - No language prefix: the remembered manual choice (the `site_language`
 *   cookie) if enabled, otherwise the browser's language if enabled,
 *   otherwise the main language. A remembered value that is not an enabled
 *   platform code is skipped, never an error.
 *
 * A redirect location is the path and query only. It never carries a `#`
 * part, so the browser keeps the original fragment (the token in an email
 * link) across the redirect, and the server never sees it.
 */
import { isSupportedLanguage, type Language, SUPPORTED_LANGUAGES } from "./languages";

export interface SiteLanguages {
  main: Language;
  enabled: readonly Language[];
}

/** The apex has no salon: every platform language, English as the fallback
 * (the marketing site's language rule). */
export const APEX_LANGUAGES: SiteLanguages = { main: "en", enabled: SUPPORTED_LANGUAGES };

/** The salon's languages could not be fetched: any platform prefix is served
 * as it is (the backend answers a language the salon has not enabled in its
 * main language), and an address without one goes to the browser language if
 * it is a platform language, otherwise Ukrainian. */
export const LANGUAGES_WHEN_UNAVAILABLE: SiteLanguages = {
  main: "uk",
  enabled: SUPPORTED_LANGUAGES,
};

export type LocaleRoute =
  | { kind: "serve"; language: Language }
  | { kind: "redirect"; location: string };

export function decideLocaleRoute(
  pathname: string,
  search: string,
  acceptLanguage: string | null,
  languages: SiteLanguages,
  remembered: string | null,
): LocaleRoute {
  const first = pathname.split("/")[1] ?? "";

  if (isSupportedLanguage(first) && languages.enabled.includes(first)) {
    return { kind: "serve", language: first };
  }

  let path: string;
  if (isSupportedLanguage(first)) {
    path = `/${languages.main}${pathname.slice(1 + first.length)}`;
  } else {
    const language =
      rememberedLanguage(remembered, languages.enabled) ??
      pickBrowserLanguage(acceptLanguage, languages.enabled) ??
      languages.main;
    path = `/${language}${pathname === "/" ? "" : pathname}`;
  }
  return { kind: "redirect", location: `${path}${search}` };
}

function rememberedLanguage(
  remembered: string | null,
  enabled: readonly Language[],
): Language | null {
  return remembered !== null && isSupportedLanguage(remembered) && enabled.includes(remembered)
    ? remembered
    : null;
}

/**
 * The first language in the Accept-Language header, by preference (`q`,
 * ties in header order), whose base language (`ru` for `ru-RU`) is enabled.
 * `*`, `q=0` and entries with an invalid `q` are skipped; a missing or
 * unusable header gives null.
 */
export function pickBrowserLanguage(
  acceptLanguage: string | null,
  enabled: readonly Language[],
): Language | null {
  if (acceptLanguage === null) {
    return null;
  }
  const entries: { base: string; q: number }[] = [];
  for (const part of acceptLanguage.split(",")) {
    const [rawTag, ...params] = part.split(";");
    const tag = rawTag.trim().toLowerCase();
    if (tag === "" || tag === "*") {
      continue;
    }
    let q = 1;
    const qParam = params.map((p) => p.trim().toLowerCase()).find((p) => p.startsWith("q="));
    if (qParam !== undefined) {
      q = Number(qParam.slice(2));
      if (qParam.slice(2) === "" || !Number.isFinite(q) || q < 0 || q > 1) {
        continue;
      }
    }
    if (q === 0) {
      continue;
    }
    entries.push({ base: tag.split("-")[0], q });
  }
  // Array.prototype.sort is stable, so equal q keeps the header order.
  entries.sort((a, b) => b.q - a.q);
  for (const { base } of entries) {
    if (isSupportedLanguage(base) && enabled.includes(base)) {
      return base;
    }
  }
  return null;
}
