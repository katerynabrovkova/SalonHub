/**
 * next-intl's routing config (docs/DECISIONS.md § Frontend › "Site language"
 * and "Navigation"), used only for its navigation helpers: every platform
 * language, always as an address prefix, and no locale cookie (the
 * remembered manual choice is our own `site_language` cookie, see
 * `lib/i18n/rememberedLanguage.ts`). Which languages a salon serves is
 * decided per request by the proxy, not here; `defaultLocale` is never used
 * for a redirect.
 */
import { defineRouting } from "next-intl/routing";

import { SUPPORTED_LANGUAGES } from "@/lib/i18n/languages";

export const routing = defineRouting({
  locales: SUPPORTED_LANGUAGES,
  defaultLocale: "uk",
  localePrefix: "always",
  localeCookie: false,
});
