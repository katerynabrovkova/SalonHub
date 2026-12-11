/**
 * The salon on the server (docs/DECISIONS.md § Frontend › "Routing and
 * hosts"): resolved from the request's `Host` with the same rules and
 * platform domain as the proxy, so the two always agree. Never from a
 * client-sent `x-salon-slug` or from `X-Forwarded-Host`. `null` on the apex,
 * `www` and any host that is not a salon's.
 */
import { headers } from "next/headers";

import { PLATFORM_DOMAIN } from "@/lib/routing/platformDomain";
import { resolveSlugFromHost } from "@/lib/routing/resolveSlugFromHost";

export async function getServerSalonSlug(): Promise<string | null> {
  return resolveSlugFromHost((await headers()).get("host") ?? "", PLATFORM_DOMAIN);
}
