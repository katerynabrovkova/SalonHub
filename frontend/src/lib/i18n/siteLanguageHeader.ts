/**
 * Request header carrying the page language (the address prefix the proxy
 * accepted) to the server code (docs/DECISIONS.md § Frontend › "Site
 * language"). Its own module so the proxy, which sets it, and
 * `serverSiteLanguage.ts`, which reads it, share it without importing each
 * other (the proxy's imports lead back to `serverSiteLanguage.ts`).
 */
export const SITE_LANGUAGE_HEADER = "x-site-language";
