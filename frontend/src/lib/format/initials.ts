/**
 * Initials avatar-fallback text for a translated display name (up to two
 * words, uppercased first letters). Used by the specialist card when a
 * specialist has no photo, and by services/page.tsx for every category,
 * since categories have no photo (docs/DECISIONS.md § Salon onboarding,
 * "Photo storage and processing").
 */
export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}
