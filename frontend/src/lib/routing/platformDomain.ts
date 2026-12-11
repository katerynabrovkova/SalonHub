/**
 * The platform domain: each salon is served from `<slug>.<PLATFORM_DOMAIN>`
 * (docs/DECISIONS.md § Frontend › "Routing and hosts"). One source,
 * `NEXT_PUBLIC_PLATFORM_DOMAIN`, so the proxy, server code and browser code
 * resolve a host the same way; it must match the backend's `PLATFORM_DOMAIN`.
 * The default mirrors the backend's (config/settings/base.py), a placeholder
 * domain, not a real one.
 */
export const PLATFORM_DOMAIN = process.env.NEXT_PUBLIC_PLATFORM_DOMAIN ?? "salonhub.com";
