/**
 * The salon's main and enabled languages, for the proxy's language redirects
 * (docs/DECISIONS.md § Frontend › "Site language"), and its look settings
 * from the same response (§ "Design system"). A plain backend request per
 * page view, never cached, read from the public salon-info endpoint, where
 * these fields are raw values that do not depend on `?lang=`.
 *
 * Never throws: any failure (network error, timeout, non-2xx including an
 * unknown salon's 404, a body that is not valid JSON or not an object) gives
 * null and logs one warning with the slug and the reason only, so the proxy
 * can fall back and the page still loads. The look is read independently of
 * the languages: invalid languages give `languages: null` (with the same
 * warning) and keep the look. The look values are passed unchecked; the
 * proxy checks them against the allowlists.
 */
import { buildInternalApiUrl } from "@/lib/api/internalApiUrl";
import { isSupportedLanguage, type Language } from "@/lib/i18n/languages";
import type { SiteLanguages } from "@/lib/i18n/localeRoute";
import type { SalonLookInput } from "@/lib/theme/salonLook";

export interface SalonSite {
  languages: SiteLanguages | null;
  look: SalonLookInput;
}

/** The salon-info field each look value is read from. */
const LOOK_FIELDS: Record<keyof SalonLookInput, string> = {
  palette: "palette",
  buttonShape: "button_shape",
  headingFont: "heading_font",
};

/** A backend that hangs must not hang every page view. */
export const SALON_LANGUAGES_TIMEOUT_MS = 2000;

/** `lang` is required by the request rule (every backend request carries a
 * language); the fields read here (the languages and the look) ignore it. */
export async function getSalonSite(
  slug: string,
  lang: Language,
): Promise<SalonSite | null> {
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

  // A body that is not an object has neither languages nor a look (logged
  // as invalid languages, the reason it has always had).
  if (typeof body !== "object" || body === null) {
    return unavailable(slug, "invalid languages");
  }
  const fields = body as Record<string, unknown>;
  const languages = parseLanguages(fields);
  if (languages === null) {
    // The look is still returned, so this only logs.
    warnUnavailable(slug, "invalid languages");
  }
  return { languages, look: readLook(fields) };
}

function readLook(fields: Record<string, unknown>): SalonLookInput {
  const look: SalonLookInput = {};
  for (const [key, field] of Object.entries(LOOK_FIELDS) as [keyof SalonLookInput, string][]) {
    if (fields[field] !== undefined) {
      look[key] = fields[field];
    }
  }
  return look;
}

function parseLanguages(fields: Record<string, unknown>): SiteLanguages | null {
  const { main_language: main, enabled_languages: enabled } = fields;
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
  warnUnavailable(slug, reason);
  return null;
}

function warnUnavailable(slug: string, reason: string): void {
  console.warn(`Salon languages unavailable: slug=${slug} reason=${reason}`);
}
