/**
 * The platform languages (docs/DECISIONS.md § Localization), in the same order
 * as the backend's `SUPPORTED_LANGUAGES` in `backend/core/i18n.py`. The two
 * lists are kept in step by hand: adding a language changes both.
 */
export const SUPPORTED_LANGUAGES = ["en", "uk", "ka", "ru"] as const;

export type Language = (typeof SUPPORTED_LANGUAGES)[number];

export function isSupportedLanguage(value: string): value is Language {
  return (SUPPORTED_LANGUAGES as readonly string[]).includes(value);
}
