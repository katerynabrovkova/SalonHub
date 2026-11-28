/**
 * Whether an appointment has started at `nowMs`: the exact start counts as
 * started, the backend's own rule for refusing a cancel
 * (docs/DECISIONS.md § Cancellation, 28.11.2026). Shared by the client
 * dashboard and the guest manage page, which hide the cancel button once it
 * is true; the backend still makes the final decision (409
 * `appointment_already_started`).
 */
export function hasStarted(startDatetime: string, nowMs: number): boolean {
  return new Date(startDatetime).getTime() <= nowMs;
}
