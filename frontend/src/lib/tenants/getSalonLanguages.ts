/**
 * The salon's main and enabled languages, for the proxy's language redirects
 * (docs/DECISIONS.md § Frontend › "Site language"). A plain backend request
 * per page view, never cached, read from the public salon-info endpoint,
 * where both fields are raw codes that do not depend on `?lang=`.
 *
 * Never throws: any failure (network error, timeout, non-2xx including an
 * unknown salon's 404, a body that is not valid JSON or not valid languages)
 * gives null and logs one warning with the slug and the reason only, so the
 * proxy can fall back and the page still loads.
 */
import { buildInternalApiUrl } from "@/lib/api/internalApiUrl";
import { isSupportedLanguage, type Language } from "@/lib/i18n/languages";
import type { SiteLanguages } from "@/lib/i18n/localeRoute";

/** A backend that hangs must not hang every page view. */
export const SALON_LANGUAGES_TIMEOUT_MS = 2000;

/** `lang` is required by the request rule (every backend request carries a
 * language); the two fields read here ignore it. */
export async function getSalonLanguages(
  slug: string,
  lang: Language,
): Promise<SiteLanguages | null> {
  let response: Response;
  try {
    response = await fetch(buildInternalApiUrl(slug, "/", {}, lang), {
      cache: "no-store",
      signal: AbortSignal.timeout(SALON_LANGUAGES_TIMEOUT_MS),
    });
  } catch (error) {
    return unavailable(slug, errorName(error));
  }
  if (!response.ok) {
    return unavailable(slug, `status ${response.status}`);
  }

  let body: unknown;
  try {
    body = await response.json();
  } catch (error) {
    return unavailable(slug, `invalid body (${errorName(error)})`);
  }

  const languages = parseLanguages(body);
  if (languages === null) {
    return unavailable(slug, "invalid languages");
  }
  return languages;
}

function parseLanguages(body: unknown): SiteLanguages | null {
  if (typeof body !== "object" || body === null) {
    return null;
  }
  const { main_language: main, enabled_languages: enabled } = body as Record<string, unknown>;
  if (typeof main !== "string" || !isSupportedLanguage(main)) {
    return null;
  }
  if (!Array.isArray(enabled) || enabled.length === 0) {
    return null;
  }
  const codes: Language[] = [];
  for (const code of enabled) {
    if (typeof code !== "string" || !isSupportedLanguage(code)) {
      return null;
    }
    codes.push(code);
  }
  if (!codes.includes(main)) {
    return null;
  }
  return { main, enabled: codes };
}

function errorName(error: unknown): string {
  if (typeof error === "object" && error !== null && "name" in error) {
    return String(error.name);
  }
  return "unknown error";
}

function unavailable(slug: string, reason: string): null {
  console.warn(`Salon languages unavailable: slug=${slug} reason=${reason}`);
  return null;
}
