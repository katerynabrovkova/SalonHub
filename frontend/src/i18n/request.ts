/**
 * next-intl's request config (docs/DECISIONS.md § Frontend › "Site
 * language"), loaded by the plugin in next.config.ts. The locale is the site
 * language the proxy accepted; there are no messages until pages move into
 * translation files (Stage 20).
 *
 * `requestConfig` is exported on its own so it can be tested: the default
 * export is next-intl's wrapper, which only runs in the react-server build.
 */
import { getRequestConfig } from "next-intl/server";

import { getServerSiteLanguage } from "@/lib/i18n/serverSiteLanguage";

export async function requestConfig() {
  return { locale: await getServerSiteLanguage(), messages: {} };
}

export default getRequestConfig(requestConfig);
