/**
 * The salon's look on the server (docs/DECISIONS.md § Frontend › "Design
 * system"): the proxy's request headers, checked against the allowlists
 * again; a missing or unknown value gives that field's default. Read by the
 * root layout, which always renders all three attributes.
 */
import { headers } from "next/headers";

import { DEFAULT_SALON_LOOK, parseSalonLook, SALON_LOOK_HEADERS, type SalonLook } from "./salonLook";

export async function getServerSalonLook(): Promise<SalonLook> {
  const requestHeaders = await headers();
  const look = parseSalonLook({
    palette: requestHeaders.get(SALON_LOOK_HEADERS.palette),
    buttonShape: requestHeaders.get(SALON_LOOK_HEADERS.buttonShape),
    headingFont: requestHeaders.get(SALON_LOOK_HEADERS.headingFont),
  });
  return { ...DEFAULT_SALON_LOOK, ...look };
}
