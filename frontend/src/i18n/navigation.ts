/**
 * Language-aware navigation (docs/DECISIONS.md § Frontend › "Navigation"):
 * code passes addresses without a language prefix and these add the page's
 * current one, so a click or a router navigation never goes through the
 * proxy's redirect (which could switch to the browser language). ESLint
 * forbids next/link and next/navigation's usePathname/redirect elsewhere,
 * and useRouter here except in useNavigatingRouter.
 */
import { createNavigation } from "next-intl/navigation";

import { routing } from "./routing";

export const { Link, redirect, usePathname, useRouter, getPathname } = createNavigation(routing);
