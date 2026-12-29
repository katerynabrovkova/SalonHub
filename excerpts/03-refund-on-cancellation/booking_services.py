# Original path: backend/booking/services.py
# ...


# Customer-initiated cancellations (the client themselves — GUEST via a
# guest-token link, CUSTOMER via an Account-authenticated cancel path)
# are the only ones the ≥24h cutoff applies to. STAFF/SYSTEM are not the client,
# so they fall through to the "always eligible" branch below — the
# "salon-initiated" case (specialist illness, TimeOff, working-hours
# changes), even though the enum has no literal "salon" member.
_CUSTOMER_INITIATED_CANCELLATIONS = frozenset({CancelledBy.CUSTOMER, CancelledBy.GUEST})
REFUND_ELIGIBILITY_CUTOFF = dt.timedelta(hours=24)


def refund_deadline(start_datetime: dt.datetime) -> dt.datetime:
    """
    The last moment a customer-initiated cancellation is still
    refund-eligible: cancelling at or before it qualifies (">=24h before
    start"), after it does not. The single place REFUND_ELIGIBILITY_CUTOFF is
    applied, shared by `_is_refund_eligible` (the cancel-time decision) and
    `booking.serializers.AppointmentAccountSerializer.refund_deadline` (the
    dashboard's click-time hint), so the two can never disagree.
    Reads the module-level constant at call time.
    """
    return start_datetime - REFUND_ELIGIBILITY_CUTOFF


def customer_cancellation_refunds(*, now: dt.datetime, start_datetime: dt.datetime) -> bool:
    """
    Whether a customer cancelling at `now` still gets the deposit back:
    `now <= refund_deadline(start)`, the boundary inclusive. The one
    comparison behind both the cancel-time decision (`_is_refund_eligible`)
    and the BOOKING_CONFIRMED email's deadline sentence
    (notifications.services), so the email can never promise a refund the
    cancel flow would refuse.
    """
    return now <= refund_deadline(start_datetime)


def _is_refund_eligible(
    *, cancelled_by: str, now: dt.datetime, start_datetime: dt.datetime
) -> bool:
    if cancelled_by not in _CUSTOMER_INITIATED_CANCELLATIONS:
        return True
    return customer_cancellation_refunds(now=now, start_datetime=start_datetime)


def cancel_appointment(
    *,
    appointment_id: int,
    salon: Salon,
    cancelled_by: str,
    now: dt.datetime,
    provider: PaymentProvider,
    reason: str = "",
) -> Appointment:
    """
    Role-agnostic — knows nothing about guest tokens; callers
    (e.g. the guest cancel view) handle their own credential-specific side effects after this returns.

    The select_for_update() fetch and the ACTIVE_APPOINTMENT_STATUSES
    recheck both happen inside the same atomic() block, in that order, so
    the row is locked before its status is read — closing the lost-update
    window a concurrent sweep could otherwise race
    through between an unlocked read and the write. After the status check,
    a cancel at or after `start_datetime` raises
    AppointmentAlreadyStartedError (409), for every caller.

    Refund eligibility is decided inside the cancellation
    transaction and persisted as `Payment.refund_due`, so a crash after the commit cannot
    lose it. The Payment is locked second, after the Appointment — the
    parent-before-child order every path locking both rows follows. Only
    the refund itself runs after the commit: `initiate_refund`
    (payments/services.py) manages its own atomic()/select_for_update()
    plus an out-of-transaction provider network call; nesting that inside
    this function's own atomic() block would hold this row's lock for the
    duration of that network call, the same mistake
    payments/views.py's PaymentWebhookView avoids for the same reason. A
    Payment that doesn't exist, or exists but never reached SUCCEEDED (no
    money collected), is left untouched — cancellation always succeeds
    regardless of Payment/refund outcome, since it's a separate concern. If
    such a Payment succeeds later, the payment webhook makes the decision.

    A `PaymentProviderError` from `initiate_refund` (the provider's
    `refund()` call itself failing) is caught here and swallowed, not
    re-raised: by the time it can be raised, `initiate_refund` has already
    committed `Payment.status = REFUND_PENDING` in its own transaction, so
    the failure is already recorded as an async-recoverable state for the
    stuck-refund sweep to flag — a synchronous error back to the
    caller would only contradict that design (the cancellation itself, a
    separate already-committed transaction, isn't and shouldn't be made to
    look like it failed) without adding any information the sweep doesn't
    already have.
    """
    with transaction.atomic():
        appointment = Appointment.objects.select_for_update().get(salon=salon, pk=appointment_id)
        if appointment.status not in ACTIVE_APPOINTMENT_STATUSES:
            raise InvalidStateTransitionError(details={"current_status": appointment.status})
        # The exact start counts as started. Checked on the locked row, before any write, so
        # nothing is saved, notified or refunded.
        if now >= appointment.start_datetime:
            raise AppointmentAlreadyStartedError()

        appointment.status = AppointmentStatus.CANCELLED
        appointment.cancelled_at = now
        appointment.cancelled_by = cancelled_by
        appointment.cancellation_reason = reason
        appointment.save(
            update_fields=["status", "cancelled_at", "cancelled_by", "cancellation_reason"]
        )
        record_and_dispatch_notification(
            salon=salon,
            trigger_type=NotificationTrigger.BOOKING_CANCELLED,
            appointment=appointment,
            dedup_key=(
                f"booking_cancelled:appointment:{appointment.pk}:"
                f"{appointment.cancelled_at.isoformat()}"
            ),
        )

        refund_payment_id: int | None = None
        payment = (
            Payment.objects.select_for_update().filter(salon=salon, appointment=appointment).first()
        )
        if (
            payment is not None
            and payment.status == PaymentStatus.SUCCEEDED
            and _is_refund_eligible(
                cancelled_by=cancelled_by, now=now, start_datetime=appointment.start_datetime
            )
        ):
            payment.refund_due = True
            payment.save(update_fields=["refund_due"])
            refund_payment_id = payment.id

    if refund_payment_id is not None:
        try:
            initiate_refund(payment_id=refund_payment_id, salon=salon, provider=provider, now=now)
        except PaymentProviderError:
            # initiate_refund already committed Payment.status =
            # REFUND_PENDING before calling provider.refund() (its own
            # docstring, "Writing first makes the failure mode
            # reversible") — a failed provider call is already an
            # async-recoverable state, with the stuck-refund
            # sweep as its recovery path. Re-raising here would only turn an
            # already-committed, successful cancellation into a
            # caller-visible error for no gain: nothing further needs
            # doing synchronously, and the sweep doesn't need this
            # exception to do its job.
            pass

    return appointment


# ...
