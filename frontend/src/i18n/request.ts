/**
 * next-intl's request config (docs/DECISIONS.md § Frontend › "Site
 * language"), loaded by the plugin in next.config.ts. The locale is the site
 * language the proxy accepted; the messages are that language's translation
 * file in `messages/`. NextIntlClientProvider in the layout inherits both.
 *
 * TEMPORARY until the translation step at the end of Stage 20
 * (docs/DECISIONS.md § Localization (content), "Platform texts in translation
 * files"): only Ukrainian has a file, so every other language gets the
 * Ukrainian messages. That step adds the en, ka and ru files, whose
 * missing-key test then guarantees each is complete, and removes this guard.
 *
 * `requestConfig` is exported on its own so it can be tested: the default
 * export is next-intl's wrapper, which only runs in the react-server build.
 */
import { getRequestConfig } from "next-intl/server";

import type { Language } from "@/lib/i18n/languages";
import { getServerSiteLanguage } from "@/lib/i18n/serverSiteLanguage";

import uk from "../../messages/uk.json";

const MESSAGES: Partial<Record<Language, typeof uk>> = { uk };

export async function requestConfig() {
  const locale = await getServerSiteLanguage();
  return { locale, messages: MESSAGES[locale] ?? uk };
}

export default getRequestConfig(requestConfig);
