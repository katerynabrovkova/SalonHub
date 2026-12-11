import { type NextRequest, NextResponse } from "next/server";

import { isSupportedLanguage, type Language, SUPPORTED_LANGUAGES } from "@/lib/i18n/languages";
import {
  APEX_LANGUAGES,
  decideLocaleRoute,
  LANGUAGES_WHEN_UNAVAILABLE,
  pickBrowserLanguage,
} from "@/lib/i18n/localeRoute";
import { REMEMBERED_LANGUAGE_COOKIE } from "@/lib/i18n/rememberedLanguage";
import { SITE_LANGUAGE_HEADER } from "@/lib/i18n/siteLanguageHeader";
import { resolveSlugFromHost } from "@/lib/routing/resolveSlugFromHost";
import { getSalonSite } from "@/lib/tenants/getSalonSite";
import { parseSalonLook, SALON_LOOK_HEADERS } from "@/lib/theme/salonLook";

// The proxy runs server-side (Node.js runtime), so a plain server env var would
// work here. We use the NEXT_PUBLIC_ name because the active salon slug is also
// useful to client components later, and reading one canonical var keeps the
// two in sync. The literal fallback mirrors the backend's PLATFORM_DOMAIN
// default (config/settings/base.py) — a placeholder domain, not a real one.
const PLATFORM_DOMAIN =
  process.env.NEXT_PUBLIC_PLATFORM_DOMAIN ?? process.env.PLATFORM_DOMAIN ?? "salonhub.com";

/** Header carrying the resolved tenant slug into the downstream request. */
export const SALON_SLUG_HEADER = "x-salon-slug";

/** Header carrying the page language (the address prefix the proxy accepted)
 * into the downstream request (docs/DECISIONS.md § Frontend › "Site
 * language"). Like the slug, never taken from the client. Defined in its own
 * module, which `serverSiteLanguage.ts` reads it from. */
export { SITE_LANGUAGE_HEADER };

export async function proxy(request: NextRequest): Promise<NextResponse> {
  const host = request.headers.get("host") ?? "";
  const slug = resolveSlugFromHost(host, PLATFORM_DOMAIN);
  const acceptLanguage = request.headers.get("accept-language");
  const { pathname, search } = request.nextUrl;

  // Idiomatic Next.js way to pass request-scoped data to Server Components:
  // clone the incoming headers, add ours, and hand them back via
  // NextResponse.next({ request }). A cookie would persist to the browser and a
  // rewrite would change the matched route — neither is wanted; we only need
  // the values readable server-side for this one request.
  const requestHeaders = new Headers(request.headers);
  // Client-sent values must never reach the app, or the client would choose
  // the salon or the language (docs/DECISIONS.md § "Stage 17 sub-step order",
  // 17.3a).
  requestHeaders.delete(SITE_LANGUAGE_HEADER);
  // The same for the salon's look (docs/DECISIONS.md § Frontend › "Design
  // system"), on every host.
  for (const header of Object.values(SALON_LOOK_HEADERS)) {
    requestHeaders.delete(header);
  }
  if (slug === null) {
    // Apex / www / unrecognized host — no salon.
    requestHeaders.delete(SALON_SLUG_HEADER);
  } else {
    requestHeaders.set(SALON_SLUG_HEADER, slug);
  }

  // One salon request per page view gives the languages and the look. The
  // apex has no salon and fetches nothing.
  const site =
    slug === null ? null : await getSalonSite(slug, requestLanguage(pathname, acceptLanguage));
  const languages =
    slug === null ? APEX_LANGUAGES : (site?.languages ?? LANGUAGES_WHEN_UNAVAILABLE);
  // The remembered manual choice: read only, never written here (the switch
  // in the browser writes it).
  const remembered = request.cookies.get(REMEMBERED_LANGUAGE_COOKIE)?.value ?? null;
  const route = decideLocaleRoute(pathname, search, acceptLanguage, languages, remembered);

  if (route.kind === "redirect") {
    // Temporary and never cached: the answer depends on the browser, the
    // remembered choice and the salon's settings. The location is path and
    // query only, so the browser keeps an email link's #token across the
    // redirect.
    const response = NextResponse.redirect(new URL(route.location, request.url), 307);
    response.headers.set("Cache-Control", "no-store");
    response.headers.set("Vary", "Accept-Language, Cookie");
    return response;
  }

  requestHeaders.set(SITE_LANGUAGE_HEADER, route.language);
  // Only allowlisted values; a missing one is left to the layout's default
  // (as is the whole look on the apex and when the salon request failed).
  const look = parseSalonLook(site?.look ?? {});
  for (const [key, value] of Object.entries(look) as [keyof typeof look, string][]) {
    requestHeaders.set(SALON_LOOK_HEADERS[key], value);
  }
  return NextResponse.next({ request: { headers: requestHeaders } });
}

/** The `lang` of the languages request, which runs before the page language
 * is known: the address prefix, otherwise the browser language, otherwise
 * `uk`. The fields read from that response ignore it. */
function requestLanguage(pathname: string, acceptLanguage: string | null): Language {
  const first = pathname.split("/")[1] ?? "";
  if (isSupportedLanguage(first)) {
    return first;
  }
  return pickBrowserLanguage(acceptLanguage, SUPPORTED_LANGUAGES) ?? "uk";
}

export const config = {
  // Every page goes through the proxy; nothing under /_next (assets, images,
  // dev HMR, data) or /.well-known/ (security.txt, the DevTools probe) and no
  // top-level path with a dot (favicon.ico, robots.txt, top-level public/
  // files) does, so none of them is ever redirected. Only top-level public/
  // files skip it: a file in a public/ subfolder would go through the proxy
  // and be redirected, which the public/ test in proxyMatcher.test.ts
  // catches. A dot deeper in the path (/uk/specialists/1.0) does not skip it,
  // so client-sent headers are stripped there too (docs/DECISIONS.md §
  // Frontend › "Site language").
  matcher: ["/((?!_next|\\.well-known/|[^/]*\\.[^/]*$).*)"],
};
