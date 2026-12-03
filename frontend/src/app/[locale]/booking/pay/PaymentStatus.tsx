"use client";

/**
 * Booking step 5 client half (docs/DECISIONS.md § Stage 14 step 5:
 * `/booking/pay` architecture; "Booking > Guest token"). Reads
 * `appointment_id` from `window.location.hash` — unavailable during any
 * server render, hence a "use client" component receiving only `slug` as a
 * prop. The token is read from the hash when it is still there (the page's
 * inline script could not store it), otherwise from sessionStorage under
 * `guest-pay-token:<id>` for that id only, where the inline script or booking
 * step 4 put it. This component never changes the URL.
 *
 * The hash is read through `useSyncExternalStore` (null on the server
 * render), so a missing/malformed fragment is derived during render instead
 * of being set from inside an effect, like `VerifyEmailStatus.tsx`. Its
 * subscribe never fires: the fragment is read when the page loads and a
 * later hash change is ignored. `PaymentFlow` fetches the detail once on
 * mount and sets state only after the request settles.
 *
 * Mirrors ContactInfoForm/LoginPage's conventions: a single
 * `error: string | null`, a `pending: boolean`, submit disabled while
 * pending. A failed detail fetch (bad/expired token) is deliberately not
 * distinguished from a missing/malformed fragment — both render the same
 * "link invalid or expired" message, per the decision.
 *
 * A successful pay call's `provider_data` decides what renders next:
 * `null` (MockPaymentProvider, and any provider with nothing further for
 * the guest to do) keeps the existing static "pending confirmation"
 * message, since payment status stays `pending` until a webhook confirms
 * it. A non-empty string (e.g. WayForPayProvider's invoiceUrl) is a link
 * the guest must follow to actually pay — rendered as a link rather than
 * an automatic `window.location` redirect, consistent with this file's
 * existing pattern of an explicit user action (the "Оплатити" button)
 * rather than anything auto-navigating on its own.
 */
import { useEffect, useState, useSyncExternalStore } from "react";

import { guestApiRequest } from "@/lib/api/guestClient";
import { INVALID_GUEST_LINK_MESSAGE } from "@/lib/booking/guestLinkTexts";
import { usePageLanguage } from "@/lib/i18n/usePageLanguage";
import { formatPrice } from "@/lib/pricing/formatPrice";
import { guestPayTokenKey } from "@/lib/security/fragmentTokenScript";

interface PaymentStatusProps {
  slug: string;
}

interface AppointmentDetail {
  id: number;
  status: string;
}

type Phase =
  | { kind: "loading" }
  | { kind: "invalid" }
  | { kind: "paid"; providerData: string | null; amount: string; currency: string }
  | { kind: "status"; appointmentId: number; token: string; status: string };

interface PayResponse {
  payment: { amount: string; currency: string };
  provider_data: string | null;
}

const INVALID_LINK_MESSAGE = INVALID_GUEST_LINK_MESSAGE;

function parseFragment(hash: string): { appointmentId: number; token: string } | null {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  if (raw === "") {
    return null;
  }

  const params = new URLSearchParams(raw);
  const appointmentIdRaw = params.get("appointment_id");
  if (appointmentIdRaw === null) {
    return null;
  }

  const appointmentId = Number(appointmentIdRaw);
  if (!Number.isInteger(appointmentId)) {
    return null;
  }

  const hashToken = params.get("token");
  const token =
    hashToken !== null && hashToken !== "" ? hashToken : readStoredToken(appointmentId);
  if (token === null) {
    return null;
  }

  return { appointmentId, token };
}

function readStoredToken(appointmentId: number): string | null {
  try {
    const value = window.sessionStorage.getItem(guestPayTokenKey(appointmentId));
    return value === null || value === "" ? null : value;
  } catch {
    return null;
  }
}

function subscribeNever(): () => void {
  return () => {};
}

function readHash(): string | null {
  return window.location.hash;
}

function readServerHash(): string | null {
  return null;
}

export default function PaymentStatus({ slug }: PaymentStatusProps) {
  const hash = useSyncExternalStore(subscribeNever, readHash, readServerHash);

  if (hash === null) {
    return <p>Завантаження...</p>;
  }

  const parsed = parseFragment(hash);
  if (parsed === null) {
    return <p>{INVALID_LINK_MESSAGE}</p>;
  }

  return <PaymentFlow slug={slug} appointmentId={parsed.appointmentId} token={parsed.token} />;
}

interface PaymentFlowProps {
  slug: string;
  appointmentId: number;
  token: string;
}

function PaymentFlow({ slug, appointmentId, token }: PaymentFlowProps) {
  const language = usePageLanguage();
  const [phase, setPhase] = useState<Phase>({ kind: "loading" });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const appointment = await guestApiRequest<AppointmentDetail>(
          slug,
          `/guest/appointments/${appointmentId}/`,
          token,
        );
        if (cancelled) {
          return;
        }
        setPhase({
          kind: "status",
          appointmentId,
          token,
          status: appointment.status,
        });
      } catch {
        if (cancelled) {
          return;
        }
        setPhase({ kind: "invalid" });
      }
    })();

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handlePay() {
    if (phase.kind !== "status") {
      return;
    }
    const { appointmentId, token } = phase;

    setError(null);
    setPending(true);
    try {
      const response = await guestApiRequest<PayResponse>(
        slug,
        `/guest/appointments/${appointmentId}/pay/`,
        token,
        { method: "POST" },
      );
      setPhase({
        kind: "paid",
        providerData: response.provider_data,
        amount: response.payment.amount,
        currency: response.payment.currency,
      });
    } catch {
      setError("Щось пішло не так. Спробуйте ще раз.");
    } finally {
      setPending(false);
    }
  }

  if (phase.kind === "loading") {
    return <p>Завантаження...</p>;
  }

  if (phase.kind === "invalid") {
    return <p>{INVALID_LINK_MESSAGE}</p>;
  }

  if (phase.kind === "paid") {
    // In the page language's price format (docs/DECISIONS.md § Localization
    // (content), "Price format").
    const amount = formatPrice(phase.amount, phase.currency, language);
    if (phase.providerData !== null && phase.providerData !== "") {
      return <a href={phase.providerData}>Перейти до оплати ({amount})</a>;
    }
    return <p>Очікуємо підтвердження оплати. Сума до сплати: {amount}.</p>;
  }

  if (phase.status === "pending_payment") {
    return (
      <div className="flex flex-col gap-4">
        {error !== null ? <p role="alert">{error}</p> : null}
        <button type="button" onClick={handlePay} disabled={pending}>
          Оплатити
        </button>
      </div>
    );
  }

  if (phase.status === "confirmed") {
    return <p>Вже оплачено.</p>;
  }

  return <p>Це бронювання більше недоступне.</p>;
}
