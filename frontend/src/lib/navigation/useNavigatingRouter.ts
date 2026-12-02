"use client";

// The one place allowed to import useRouter from @/i18n/navigation: the
// no-restricted-imports rule in eslint.config.mjs exempts only this file.
import { useMemo } from "react";

import { useRouter } from "@/i18n/navigation";
import { pathWithoutLanguage } from "@/lib/i18n/languagePath";

import { start } from "./pendingNavigation";
import { isRouteChange } from "./shouldTrackClick";

type IntlRouter = ReturnType<typeof useRouter>;
type NavigateArgs<M extends "push" | "replace"> = [
  href: string,
  options?: Parameters<IntlRouter[M]>[1],
];

/** The language-aware router, with targets limited to strings (every caller
 * passes one, and only a string can be compared with the current URL). */
export type Router = Omit<IntlRouter, "push" | "replace"> & {
  push: (...args: NavigateArgs<"push">) => void;
  replace: (...args: NavigateArgs<"replace">) => void;
};

/**
 * The language-aware router (it adds the page's language prefix to every
 * target, docs/DECISIONS.md § Frontend › "Navigation") whose `push`/`replace`
 * call `start()` first when the target differs from the current URL
 * (docs/DECISIONS.md § Stage 17 sub-step order, 17.6c). Targets are passed
 * without a prefix, so they are compared with the current address without
 * its prefix. The current URL comes from `window.location`, not usePathname /
 * useSearchParams, so call-site tests that mock only `useRouter` keep
 * working. Arguments are passed through unchanged, and the router methods are
 * looked up only when called, since those mocks may provide only one of them.
 */
export function useNavigatingRouter(): Router {
  const router = useRouter();
  return useMemo<Router>(
    () => ({
      ...router,
      push: (...args: NavigateArgs<"push">) => {
        startIfRouteChange(args[0]);
        return router.push(...args);
      },
      replace: (...args: NavigateArgs<"replace">) => {
        startIfRouteChange(args[0]);
        return router.replace(...args);
      },
    }),
    [router],
  );
}

function startIfRouteChange(href: string): void {
  const current = new URL(window.location.href);
  current.pathname = pathWithoutLanguage(current.pathname);
  if (isRouteChange(href, current.href)) {
    start();
  }
}
