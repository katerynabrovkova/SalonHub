/**
 * A review count with its plural form in the page language ("1 відгук",
 * "2 відгуки", "5 відгуків", "21 відгук"; docs/DECISIONS.md § "Stage 17
 * sub-step order", 17.6-pre). Shared by SpecialistCard and the assistant
 * card. The words are the `format.reviewCount` message (ICU plural) in
 * `messages/<language>.json` (§ Localization (content), "Platform texts in
 * translation files"); next-intl picks the plural category with the page
 * language's rules. Until the end of Stage 20 only Ukrainian has a file (the
 * guard in `src/i18n/request.ts`).
 */
import { useTranslations } from "next-intl";

export function useReviewCount(): (count: number) => string {
  const t = useTranslations("format");
  return (count) => t("reviewCount", { count });
}
