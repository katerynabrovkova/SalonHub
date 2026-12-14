import { notFound } from "next/navigation";
import type { ReactNode } from "react";

/**
 * The gate for every development-only page under `/[locale]/dev`
 * (docs/DECISIONS.md § Frontend › "Design system", Verification): it fails
 * closed, only `NODE_ENV` `development` opens it, anything else (unset,
 * unknown, `test`, `production`) is a 404. The frame page repeats the check.
 */
export default function DevLayout({ children }: { children: ReactNode }): ReactNode {
  if (process.env.NODE_ENV !== "development") {
    notFound();
  }
  return children;
}
