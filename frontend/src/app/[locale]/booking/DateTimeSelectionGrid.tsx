"use client";

/**
 * Client Component for booking step 3, date/time selection
 * (docs/DECISIONS.md § "Stage 14 UI decisions: booking step 3 (date/time
 * selection)"). Mirrors services/ServiceSelectionGrid.tsx's and
 * specialists/SpecialistSelectionGrid.tsx's shape: selection lives in local
 * state, navigation happens via a plain template-string URL, and the
 * component does not fetch — `availabilityByDay` and `dateFrom` are the
 * already-server-fetched, already-grouped (groupAvailabilityByDay) props for
 * the currently loaded 14-day window.
 *
 * Unlike those two grids, this one has two navigation targets, not one:
 * selecting a time slot advances to step 4 (`handleSelectSlot`, a
 * `router.push`, same mechanics as the other grids' confirm buttons); "load
 * next window" is a plain `<Link>` doing a full server re-navigation
 * (mirroring services/page.tsx's `?page=N` pagination), not a client fetch
 * — per today's "Data fetching" clarification, since getAvailability.ts is
 * server-only and this endpoint needs no client auth model to justify one.
 *
 * Days with no available times render disabled, with no reason shown (the
 * API returns absence, not a reason code) — the full 14-day range is
 * generated from `dateFrom` here, rather than only rendering
 * `Object.keys(availabilityByDay)`, precisely because a day with zero slots
 * is absent from that object entirely and still needs a (disabled) place in
 * the strip.
 */
import { Link } from "@/i18n/navigation";
import { formatClock } from "@/lib/datetime/formatClock";
import { usePageLanguage } from "@/lib/i18n/usePageLanguage";
import { useNavigatingRouter } from "@/lib/navigation/useNavigatingRouter";
import { useState } from "react";

const WINDOW_DAYS = 14;

interface DateTimeSelectionGridProps {
  availabilityByDay: Record<string, string[]>;
  /** YYYY-MM-DD, the first day of the currently loaded window. */
  dateFrom: string;
  /** YYYY-MM-DD, the earliest window start "← Назад" is allowed to reach
   * (today, per booking/page.tsx). */
  minDateFrom: string;
  entry: "service" | "specialist";
  /** Service id as it already appears in the URL. */
  service: string;
  /** Specialist id, or "any", as it already appears in the URL. */
  specialist: string;
  /** True when the user was sent back here because the slot they chose was
   * taken meanwhile (booking/page.tsx, from `notice=slot_taken`). */
  slotTaken?: boolean;
}

/**
 * Pure calendar-date arithmetic, entirely in UTC (`Date.UTC` /
 * `toISOString`) — `dateFrom` is a plain YYYY-MM-DD with no time or offset
 * of its own, so anchoring the arithmetic to UTC (rather than the host
 * machine's local timezone, which is what bare `new Date(dateFrom)` methods
 * like `getDate()`/`toLocaleDateString()` would use) is what keeps this
 * immune to where the code happens to run — same reasoning as
 * groupAvailabilityByDay's string-slicing day key.
 */
function addDays(date: string, days: number): string {
  const [year, month, day] = date.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day + days)).toISOString().slice(0, 10);
}

function buildBaseParams(entry: "service" | "specialist", service: string, specialist: string): string {
  return `entry=${entry}&service=${service}&specialist=${specialist}`;
}

function buildNextWindowUrl(
  entry: "service" | "specialist",
  service: string,
  specialist: string,
  dateFrom: string,
): string {
  const nextDateFrom = addDays(dateFrom, WINDOW_DAYS);
  return `/booking?${buildBaseParams(entry, service, specialist)}&step=3&date_from=${nextDateFrom}`;
}

/** Plain string comparison, not Date arithmetic — YYYY-MM-DD sorts
 * lexicographically the same as chronologically, same reasoning
 * groupAvailabilityByDay.ts's day-key slicing already relies on. */
function buildPreviousWindowUrl(
  entry: "service" | "specialist",
  service: string,
  specialist: string,
  dateFrom: string,
  minDateFrom: string,
): string {
  const candidate = addDays(dateFrom, -WINDOW_DAYS);
  const previousDateFrom = candidate < minDateFrom ? minDateFrom : candidate;
  return `/booking?${buildBaseParams(entry, service, specialist)}&step=3&date_from=${previousDateFrom}`;
}

function buildSlotUrl(
  entry: "service" | "specialist",
  service: string,
  specialist: string,
  slot: string,
): string {
  return `/booking?${buildBaseParams(entry, service, specialist)}&step=4&slot=${encodeURIComponent(slot)}`;
}

export default function DateTimeSelectionGrid({
  availabilityByDay,
  dateFrom,
  minDateFrom,
  entry,
  service,
  specialist,
  slotTaken = false,
}: DateTimeSelectionGridProps) {
  const router = useNavigatingRouter();
  const language = usePageLanguage();
  const [selectedDay, setSelectedDay] = useState<string | null>(null);

  const days = Array.from({ length: WINDOW_DAYS }, (_, i) => addDays(dateFrom, i));
  const slotsForSelectedDay =
    selectedDay !== null ? (availabilityByDay[selectedDay] ?? []) : [];

  function handleSelectSlot(slot: string) {
    router.push(buildSlotUrl(entry, service, specialist, slot));
  }

  return (
    <div className="flex flex-col gap-6">
      {slotTaken && (
        <p role="status">На жаль, цей час щойно зайняли. Оберіть, будь ласка, інший.</p>
      )}
      <div className="flex gap-2 overflow-x-auto">
        {days.map((day) => {
          const hasSlots = (availabilityByDay[day]?.length ?? 0) > 0;
          return (
            <button
              key={day}
              type="button"
              disabled={!hasSlots}
              aria-pressed={selectedDay === day}
              onClick={() => setSelectedDay(day)}
              className="shrink-0 rounded border border-zinc-200 px-3 py-2 disabled:cursor-not-allowed disabled:opacity-50 dark:border-zinc-700"
            >
              {day}
            </button>
          );
        })}
      </div>

      {/* Own row directly under the day strip — not inline within the
          horizontal day-scroll and not below the time-slot grid below. Text
          and (lack of) styling mirror services/page.tsx's pagination
          `<Link>` exactly: a bare `<Link>`, no className, inside a flex row
          that does the layout. Right-aligned (justify-end) when "Далі →" is
          the only link, same as before this prop existed; "← Назад" appearing
          switches the row to justify-between so both ends stay put. */}
      <nav className={`flex ${dateFrom > minDateFrom ? "justify-between" : "justify-end"}`}>
        {dateFrom > minDateFrom ? (
          <Link href={buildPreviousWindowUrl(entry, service, specialist, dateFrom, minDateFrom)}>
            ← Назад
          </Link>
        ) : null}
        <Link href={buildNextWindowUrl(entry, service, specialist, dateFrom)}>Далі →</Link>
      </nav>

      {selectedDay !== null && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {slotsForSelectedDay.map((slot) => (
            <button
              key={slot}
              type="button"
              onClick={() => handleSelectSlot(slot)}
              className="rounded border border-zinc-200 px-3 py-2 dark:border-zinc-700"
            >
              {formatClock(slot.slice(11, 16), language)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
