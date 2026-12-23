import { ApiError } from "@/lib/api/errors";

/**
 * Whether a failed booking POST means "this slot is gone — send the user back
 * to pick another one" (booking step 3). The backend has two codes for it
 * (backend `core/exceptions.py`):
 *
 * - `SLOT_NO_LONGER_AVAILABLE` (409): another booking holds the time, whether
 *   it was taken before the request or in a race.
 * - `SLOT_NOT_OFFERED` (400): the time is not offered, e.g. the working hours
 *   or the service changed. Also "any specialist" when nobody was free from the
 *   start, even if that is because other bookings took the time.
 *
 * Branches on the code, never the status alone: any other 400 (e.g. a
 * validation error) is not a slot problem.
 */
export function isSlotGoneError(err: unknown): boolean {
  return (
    err instanceof ApiError &&
    (err.code === "SLOT_NO_LONGER_AVAILABLE" || err.code === "SLOT_NOT_OFFERED")
  );
}
