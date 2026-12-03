/**
 * The remembered manual language choice (docs/DECISIONS.md § Frontend › "Site
 * language" and § Identity). Browser-only: reads and writes `document.cookie`.
 *
 * - `site_language`: the language chosen in the switcher, for later visits on
 *   this device. A year, host-only (each salon subdomain keeps its own),
 *   `SameSite=Lax` so the proxy sees it on the first request from an email
 *   link, `Secure` on https. Read by the proxy for an address without a
 *   language prefix; never written by the proxy or the backend.
 * - `site_language_pending`: a session-only marker written by a switch made
 *   while logged out. Only with it does the next login send the choice as
 *   `chosen_language`; a successful login clears it. So "logging in after
 *   switching" means right after, never months later.
 *
 * Not httpOnly: browser code writes both. next-intl's own locale cookie stays
 * off (`src/i18n/routing.ts`).
 */
import { readCookie } from "@/lib/api/browserContext";

import { isSupportedLanguage, type Language } from "./languages";

export const REMEMBERED_LANGUAGE_COOKIE = "site_language";
export const LANGUAGE_CHOICE_PENDING_COOKIE = "site_language_pending";

const REMEMBERED_LANGUAGE_MAX_AGE_SECONDS = 365 * 24 * 60 * 60;

/** `Secure` only on https: production; the http dev site could not store it. */
export function secureAttribute(protocol: string): string {
  return protocol === "https:" ? "; Secure" : "";
}

function baseAttributes(): string {
  return `; Path=/; SameSite=Lax${secureAttribute(window.location.protocol)}`;
}

export function rememberLanguage(language: Language): void {
  document.cookie = `${REMEMBERED_LANGUAGE_COOKIE}=${language}; Max-Age=${REMEMBERED_LANGUAGE_MAX_AGE_SECONDS}${baseAttributes()}`;
}

/** The remembered choice, or null when there is none or the value is not an
 * exact platform code. */
export function readRememberedLanguage(): Language | null {
  const value = readCookie(REMEMBERED_LANGUAGE_COOKIE);
  return value !== null && isSupportedLanguage(value) ? value : null;
}

export function markLanguageChoicePending(): void {
  document.cookie = `${LANGUAGE_CHOICE_PENDING_COOKIE}=1${baseAttributes()}`;
}

export function hasPendingLanguageChoice(): boolean {
  return readCookie(LANGUAGE_CHOICE_PENDING_COOKIE) !== null;
}

export function clearPendingLanguageChoice(): void {
  document.cookie = `${LANGUAGE_CHOICE_PENDING_COOKIE}=; Max-Age=0${baseAttributes()}`;
}
