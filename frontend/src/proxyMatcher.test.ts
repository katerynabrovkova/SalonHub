/**
 * Which paths reach the proxy at all (docs/DECISIONS.md § Frontend › "Site
 * language", "How the proxy answers", decided 06.12.2026): nothing under
 * `/_next` and no top-level path with a dot; a dot deeper in the path does
 * not skip the proxy, so client-sent `x-salon-slug`, `x-site-language` and
 * `x-salon-*` headers are stripped there too.
 *
 * The matcher is evaluated by Next.js's own functions, not by a copy of the
 * pattern: the exported `config.matcher` is compiled with
 * `getMiddlewareMatchers` (next/dist/build/analysis/get-page-static-info.js),
 * the function the dev server (`setup-dev-bundler.js`, via
 * `getStaticInfoIncludingLayouts`) and the build use, and applied with
 * `getMiddlewareRouteMatcher`, the function `resolve-routes.js` and
 * `next-server.js` use at request time. The compile step reads `i18n` and
 * `basePath` from the Next config, so the project's real `next.config.ts` is
 * passed in. `resolve-routes.js` runs the proxy when either the raw pathname
 * or its `decodeURIComponent` form matches (an undecodable pathname is only
 * tried raw); `proxyRuns` does exactly that. Next's public test helper
 * `unstable_doesMiddlewareMatch` is not used: it takes a URL and re-parses
 * it, which re-encodes a decoded pathname.
 */
import { readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

import type { ProxyMatcher } from "next/dist/build/analysis/get-page-static-info";
import { getMiddlewareRouteMatcher } from "next/dist/shared/lib/router/utils/middleware-route-matcher";
import { describe, expect, it } from "vitest";

import nextConfig from "../next.config";

import { config } from "./proxy";

// Exported by Next at runtime but missing from its type declarations.
const { getMiddlewareMatchers } = createRequire(import.meta.url)(
  "next/dist/build/analysis/get-page-static-info",
) as {
  getMiddlewareMatchers: (matcher: string[], nextConfig: object) => ProxyMatcher[];
};

const match = getMiddlewareRouteMatcher(getMiddlewareMatchers(config.matcher, nextConfig));

function matches(pathname: string): boolean {
  // The request and query are read only for `has`/`missing` conditions, which
  // this matcher does not use.
  return match(pathname, undefined as never, {});
}

/** Whether a request for `pathname` goes through the proxy. */
function proxyRuns(pathname: string): boolean {
  let decoded = pathname;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    // Same as resolve-routes.js: an undecodable pathname is only tried raw.
  }
  return matches(pathname) || matches(decoded);
}

describe("proxy matcher", () => {
  it.each([
    "/_next/static/chunks/main.js",
    "/_next/webpack-hmr",
    "/favicon.ico",
    "/robots.txt",
    "/sitemap.xml",
    "/file.svg",
    "/.well-known/security.txt",
    "/.well-known/appspecific/com.chrome.devtools.json",
  ])("test_skips_the_proxy_(%s)", (path) => {
    expect(proxyRuns(path)).toBe(false);
  });

  it.each([
    "/uk/specialists/1.0",
    "/uk/appointments/5.0/manage",
    "/uk/a.b",
    "/",
    "/uk",
    "/services",
    "/uk/booking/pay",
  ])("test_goes_through_the_proxy_(%s)", (path) => {
    expect(proxyRuns(path)).toBe(true);
  });
});

describe("public/ files", () => {
  const publicDir = fileURLToPath(new URL("../public", import.meta.url));
  const publicUrls = readdirSync(publicDir, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => {
      const filePath = relative(publicDir, `${entry.parentPath}${sep}${entry.name}`);
      return `/${filePath.split(sep).map(encodeURIComponent).join("/")}`;
    })
    .sort();

  it("test_public_dir_is_listed", () => {
    // Guards the per-file cases below: an empty list would run none of them.
    expect(publicUrls.length).toBeGreaterThan(0);
  });

  it.each(publicUrls)("test_public_file_skips_the_proxy_(%s)", (url) => {
    expect(proxyRuns(url)).toBe(false);
  });
});
