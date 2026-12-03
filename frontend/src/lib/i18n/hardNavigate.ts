/**
 * A full page load that replaces the current history entry. Its own module so
 * tests can mock it: jsdom's `window.location` cannot be stubbed. Used by the
 * language switch (docs/DECISIONS.md § Frontend › "Site language"), which
 * reloads on purpose instead of a router navigation.
 */
export function replaceLocation(url: string): void {
  window.location.replace(url);
}
