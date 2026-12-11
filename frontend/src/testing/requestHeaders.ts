/**
 * Request headers as server code sees them through `headers()` from
 * `next/headers`, for tests that mock that module. A real `Headers` object,
 * so a lookup behaves as in Next (case-insensitive, `null` when missing).
 *
 * The salon comes from the `Host` header (docs/DECISIONS.md § Frontend ›
 * "Routing and hosts"); the proxy never sets `x-salon-slug`, so
 * `pageRequestHeaders` sends `Host` only.
 */
import type { headers } from "next/headers";

type RequestHeaders = Awaited<ReturnType<typeof headers>>;

export const SALON_HOST = "bella-demo.localhost:3000";
export const APEX_HOST = "localhost:3000";

/** Exactly these request headers, nothing added. */
export function requestHeaders(values: Record<string, string>): RequestHeaders {
  return new Headers(values) as unknown as RequestHeaders;
}

/** A page request on `slug`'s host, or on the apex for `null`. */
export function pageRequestHeaders(slug: string | null): RequestHeaders {
  if (slug === null) {
    return requestHeaders({ host: APEX_HOST });
  }
  return requestHeaders({ host: `${slug}.localhost:3000` });
}
