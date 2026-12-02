/**
 * An address path without its language prefix (docs/DECISIONS.md § Frontend
 * › "Navigation"): code passes and stores paths without one, and the
 * language-aware navigation adds the current language. Only an exact
 * platform code counts as a prefix, the same rule as the proxy's.
 */
import { isSupportedLanguage } from "./languages";

export function pathWithoutLanguage(pathname: string): string {
  const first = pathname.split("/")[1] ?? "";
  if (!isSupportedLanguage(first)) {
    return pathname;
  }
  const rest = pathname.slice(1 + first.length);
  return rest === "" || rest === "/" ? "/" : rest;
}
