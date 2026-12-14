import { notFound } from "next/navigation";
import type { ReactNode } from "react";

import { type FrameSearchParams, type FrameSettings, parseFrameSettings } from "../frameSettings";
import FrameLook from "./FrameLook";
import { ColoursView, FontView, ShapeView, TypeView } from "./views";

/**
 * One showcase frame (docs/DECISIONS.md § Frontend › "Design system",
 * Verification): repeats the `/dev` gate (only NODE_ENV `development` opens
 * it), parses its query parameters and applies them client-side to its own
 * <html> (FrameLook, no cookie), then renders the view they name. A repeated
 * parameter is a 404. The proxy and the root layout are not involved: the
 * root layout renders the host's look, FrameLook replaces it.
 */
export default async function TokenFramePage({
  searchParams,
}: {
  searchParams: Promise<FrameSearchParams>;
}): Promise<ReactNode> {
  if (process.env.NODE_ENV !== "development") {
    notFound();
  }
  const settings = parseFrameSettings(await searchParams);
  if (settings === null) {
    notFound();
  }
  return (
    <main className="flex-1 bg-bg p-4 text-ink">
      <FrameLook settings={settings} />
      <View settings={settings} />
    </main>
  );
}

function View({ settings }: { settings: FrameSettings }): ReactNode {
  switch (settings.view) {
    case "colours":
      return <ColoursView />;
    case "type":
      return <TypeView />;
    case "font":
      return <FontView headingFont={settings.headingFont} />;
    case "shape":
      return <ShapeView />;
  }
}
