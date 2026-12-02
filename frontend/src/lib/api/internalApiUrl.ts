/**
 * The one builder of server-side backend URLs (docs/DECISIONS.md § Frontend ›
 * "Site language" and "API client"). Every Server Component fetcher calls it,
 * so every request carries the site language as `lang=` and no new page can
 * forget it. An ESLint rule keeps `process.env.INTERNAL_API_URL` out of every
 * other file.
 *
 * `params` keep their order; `lang` always comes last and always the
 * request's site language (`getServerSiteLanguage()`, the address prefix the
 * proxy accepted), overriding any `lang` a caller passed. Async because the
 * request's headers are.
 *
 * `buildInternalApiUrl` takes the language as an argument, for the one
 * caller that runs before the site language exists: the proxy, which fetches
 * the salon's languages to decide it. Every other caller uses
 * `internalApiUrl`.
 */
import { getServerSiteLanguage } from "@/lib/i18n/serverSiteLanguage";

export async function internalApiUrl(
  slug: string,
  path: string,
  params: Record<string, string> = {},
): Promise<string> {
  return buildInternalApiUrl(slug, path, params, await getServerSiteLanguage());
}

export function buildInternalApiUrl(
  slug: string,
  path: string,
  params: Record<string, string>,
  lang: string,
): string {
  const query = new URLSearchParams(params);
  query.set("lang", lang);
  return `${process.env.INTERNAL_API_URL}/api/v1/salons/${slug}${path}?${query.toString()}`;
}
