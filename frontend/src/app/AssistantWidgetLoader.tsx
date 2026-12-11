import { getSalonInfoPage, type SalonInfo } from "@/lib/tenants/getSalonInfoPage";
import { getServerSalonSlug } from "@/lib/tenants/serverSalonSlug";

import AssistantWidget from "./AssistantWidget";

/**
 * Server loader for the assistant widget, rendered by the root layout on
 * every page (docs/DECISIONS.md § "Stage 17 sub-step order", 17.3b).
 *
 * Renders nothing on a null slug (apex, www, unknown host), on any error
 * from the salon-info fetch (unknown salon, backend down) or when the salon
 * has the assistant off. The catch is what keeps a failed fetch here from
 * breaking every other page through the root layout. The slug comes only
 * from the host (`getServerSalonSlug`, docs/DECISIONS.md § Frontend ›
 * "Routing and hosts").
 *
 * The salon info comes in the site language (`getSalonInfoPage` always sends
 * it, the same value as `<html lang>` in layout.tsx), so the salon name in
 * the widget header matches the interface.
 */
export default async function AssistantWidgetLoader() {
  const slug = await getServerSalonSlug();
  if (slug === null) {
    return null;
  }

  let salon: SalonInfo;
  try {
    salon = await getSalonInfoPage(slug);
  } catch {
    return null;
  }

  if (!salon.assistant_enabled) {
    return null;
  }

  return (
    <AssistantWidget salonName={salon.name} slug={slug} starters={salon.assistant_starters} />
  );
}
