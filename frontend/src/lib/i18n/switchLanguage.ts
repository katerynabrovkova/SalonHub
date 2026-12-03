/**
 * The language switch (docs/DECISIONS.md § Frontend › "Site language" and
 * § Identity). Browser-only; the switcher itself is Stage 20's.
 *
 * 1. Remembers the choice in `site_language`.
 * 2. When a session may exist (the `session_hint` cookie), saves it as the
 *    account holder's language with `PATCH auth/me/language/`, waiting at most
 *    `SWITCH_SAVE_WAIT_MS`; a failure never blocks the switch. Otherwise, or
 *    when that session turns out to be gone (401), marks the choice pending
 *    so the next login sends it.
 * 3. Loads the same page in the chosen language as a full page load (path,
 *    query and `#` part kept), so the server renders everything in the new
 *    language and no client data fetched in the old one stays on screen.
 *    Choosing the current language reloads nothing.
 */
import { apiRequest } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { hasSessionHint } from "@/lib/api/sessionHint";
import { resolveSlugFromHost } from "@/lib/routing/resolveSlugFromHost";

import { replaceLocation } from "./hardNavigate";
import { pathWithoutLanguage } from "./languagePath";
import type { Language } from "./languages";
import { markLanguageChoicePending, rememberLanguage } from "./rememberedLanguage";
import { getSiteLanguage } from "./siteLanguage";

// Client-side, only `NEXT_PUBLIC_*` variables reach the bundle; the same
// resolution as AuthContext.
const PLATFORM_DOMAIN = process.env.NEXT_PUBLIC_PLATFORM_DOMAIN ?? "salonhub.com";

/** The longest the switch waits for the account save before loading the page. */
export const SWITCH_SAVE_WAIT_MS = 2000;

export async function switchLanguage(language: Language): Promise<void> {
  rememberLanguage(language);

  if (hasSessionHint()) {
    const saved = await saveAccountLanguage(language);
    if (saved === "not_logged_in") {
      markLanguageChoicePending();
    }
  } else {
    markLanguageChoicePending();
  }

  if (language === getSiteLanguage()) {
    return;
  }
  const { pathname, search, hash } = window.location;
  const path = pathWithoutLanguage(pathname);
  replaceLocation(`/${language}${path === "/" ? "" : path}${search}${hash}`);
}

type SaveOutcome = "saved" | "not_logged_in" | "unknown";

async function saveAccountLanguage(language: Language): Promise<SaveOutcome> {
  const slug = resolveSlugFromHost(window.location.host, PLATFORM_DOMAIN) ?? "";
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<SaveOutcome>((resolve) => {
    timer = setTimeout(() => resolve("unknown"), SWITCH_SAVE_WAIT_MS);
  });
  const save = apiRequest(slug, "/auth/me/language/", {
    method: "PATCH",
    body: JSON.stringify({ language }),
  }).then(
    (): SaveOutcome => "saved",
    (error: unknown): SaveOutcome =>
      error instanceof ApiError && error.status === 401 ? "not_logged_in" : "unknown",
  );
  try {
    return await Promise.race([save, timeout]);
  } finally {
    clearTimeout(timer);
  }
}
