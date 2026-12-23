"""
Stage 7.C — appointment-creation core (docs/ARCHITECTURE.md § 2, § 7, § 14,
the State machines section; docs/DECISIONS.md § Stage 7.C decisions).
Scoped to `create_appointment` only — Customer get-or-create and
`GuestAccessToken` issuance are 7.C-bis, the `POST` endpoint is 7.D.

Requires tenant context to already be bound (core.tenancy.tenant_context) —
this function does not bind it itself, same convention as
scheduling/services.py and specialists/services.py.

`is_start_offered` is imported here as a bare module-global name, and
`_has_overlapping_active_appointment` is defined as one, on purpose: both
are pinned by the double-booking test suite's
`monkeypatch.setattr(booking.services, "<name>", ...)` calls (the "two
implementation-detail names" in tests/test_booking_create_appointment.py's
module docstring). Do not rename either, or replace the bare import with a
namespaced module reference, without updating
tests/test_booking_create_appointment.py in the same change. Before Stage 16
sub-step 6a the pinned name was `compute_candidate_start_times`
(docs/DECISIONS.md § Stage 16 planning, "Sub-step 6 details", 6a).
"""

import datetime as dt
import logging
import random
from typing import Literal
from zoneinfo import ZoneInfo

import psycopg
from django.db import IntegrityError, transaction
from django.db.models import Count

from accounts.models import Account, Customer
from accounts.services import get_or_create_guest_customer
from booking.constants import SLOT_HOLD_DURATION
from booking.guest_tokens import issue_guest_token
from booking.models import (
    ACTIVE_APPOINTMENT_STATUSES,
    Appointment,
    AppointmentSource,
    AppointmentStatus,
    CancelledBy,
)
from catalog.models import Service
from core.exceptions import (
    AccountLinkUnavailableError,
    AppointmentAlreadyStartedError,
    EmailNotVerifiedError,
    InvalidStateTransitionError,
    PaymentProviderError,
    SlotNotOfferedError,
    SlotUnavailableError,
    SpecialistDoesNotOfferServiceError,
)
from notifications.models import NotificationTrigger
from notifications.services import record_and_dispatch_notification
from payments.models import Payment, PaymentStatus
from payments.providers.base import PaymentProvider
from payments.services import initiate_refund
from scheduling.services import compute_multi_specialist_availability, is_start_offered
from specialists.models import Specialist
from specialists.services import specialist_offers_service
from tenants.models import Salon

logger = logging.getLogger(__name__)


def _has_overlapping_active_appointment(
    *, specialist: Specialist, start_datetime: dt.datetime, blocked_until: dt.datetime
) -> bool:
    """
    Narrow re-check mirroring the exclusion constraint's own condition
    (booking/models.py's `appointment_no_overlapping_active_bookings`) — not
    a re-run of the scheduling engine (docs/DECISIONS.md § Stage 7.C
    decisions).
    """
    return Appointment.objects.filter(
        specialist=specialist,
        status__in=ACTIVE_APPOINTMENT_STATUSES,
        start_datetime__lt=blocked_until,
        blocked_until__gt=start_datetime,
    ).exists()


def create_appointment(
    *,
    salon: Salon,
    specialist: Specialist,
    service: Service,
    customer: Customer,
    start_datetime: dt.datetime,
    now: dt.datetime,
    source: AppointmentSource = AppointmentSource.DIRECT,
) -> Appointment:
    """
    docs/DECISIONS.md § Booking, "Creation". Locks the specialist, waiting if
    another booking or the salon import holds that row, and only then reads
    and checks everything the booking depends on. The `specialist`, `service`
    and `salon` arguments may have been loaded before that wait, so they only
    say which rows to read; what is checked and stored is the current state.

    Raises, checked in this order:

    - SlotNotOfferedError when the specialist or the service no longer exists,
      or the service is no longer active;
    - SpecialistDoesNotOfferServiceError when no SpecialistService row links
      the specialist to the service: the engine does not check the link, and
      an unlinked pair must not look like a slot that could be retried;
    - SlotUnavailableError when an active appointment holds the time (the
      exclusion constraint stays the final guard at the insert);
    - SlotNotOfferedError when the engine does not offer `start_datetime`.

    `source` is stored as given; it is analytics only and never affects
    money or access (docs/DECISIONS.md § Stage 16 planning, "Sub-step 9
    details").
    """
    if specialist.salon_id != salon.id or service.salon_id != salon.id:
        raise ValueError(
            f"Specialist {specialist.id} and service {service.id} must belong to salon {salon.id}."
        )

    with transaction.atomic():
        # No join here: after a wait PostgreSQL returns the locked row as it is
        # now, but rows joined to it as they were before the wait.
        locked_specialist = (
            Specialist.objects.select_for_update(no_key=True).filter(pk=specialist.pk).first()
        )
        # One query, so one snapshot: price and currency always belong
        # together. Between two queries an import that does not hold this
        # specialist (just added in the admin) could commit.
        current_service = (
            Service.objects.select_related("salon").filter(pk=service.pk, is_active=True).first()
        )
        if locked_specialist is None or current_service is None:
            logger.warning(
                "create_appointment: specialist or service gone (specialist_id=%s, service_id=%s)",
                specialist.pk,
                service.pk,
            )
            raise SlotNotOfferedError()
        specialist, service, salon = locked_specialist, current_service, current_service.salon

        if not specialist_offers_service(specialist, service):
            raise SpecialistDoesNotOfferServiceError()

        end_datetime = start_datetime + dt.timedelta(minutes=service.duration_minutes)
        blocked_until = end_datetime + dt.timedelta(minutes=service.buffer_minutes)

        # Before is_start_offered, which also leaves out taken times: the other
        # way round a taken slot would be reported as never offered.
        if _has_overlapping_active_appointment(
            specialist=specialist, start_datetime=start_datetime, blocked_until=blocked_until
        ):
            raise SlotUnavailableError()

        if not is_start_offered(
            salon=salon, service=service, specialist=specialist, start=start_datetime, now=now
        ):
            logger.warning(
                "create_appointment: slot not offered (specialist_id=%s, start_datetime=%s)",
                specialist.id,
                start_datetime.isoformat(),
            )
            raise SlotNotOfferedError()

        try:
            return Appointment.objects.create(
                salon=salon,
                customer=customer,
                specialist=specialist,
                service=service,
                start_datetime=start_datetime,
                end_datetime=end_datetime,
                blocked_until=blocked_until,
                service_price_at_booking=service.price,
                deposit_percentage_at_booking=salon.deposit_percentage,
                currency_at_booking=salon.currency,
                hold_expires_at=now + SLOT_HOLD_DURATION,
                status=AppointmentStatus.PENDING_PAYMENT,
                source=source,
            )
        except IntegrityError as exc:
            if isinstance(exc.__cause__, psycopg.errors.ExclusionViolation):
                raise SlotUnavailableError() from exc
            raise


def select_specialist_for_any(
    candidates: list[Specialist],
    salon: Salon,
    date: dt.date,
    rng: random.Random | None = None,
) -> list[Specialist]:
    """
    docs/DECISIONS.md § Stage 14 scope revision ("Assignment rule") and its
    15.09.2026 tie-break clarification. `candidates` is a list of
    specialists already confirmed free at the chosen slot — e.g. one value
    from compute_multi_specialist_availability's per-slot mapping, not the
    full qualifying-specialist set.

    Orders `candidates` by same-day ACTIVE_APPOINTMENT_STATUSES appointment
    count ascending (one aggregate query, not one per candidate),
    randomizing within equal-count groups via `rng` — a real random.Random()
    built here when not passed, so tests inject a seeded instance for a
    deterministic order. Returns the full ordering, not just the top pick:
    create_appointment_for_any_specialist walks it as the retry sequence on
    a later candidate's booking conflict — one ordering computed once, not
    re-rolled per attempt.
    """
    if not candidates:
        return []
    if rng is None:
        rng = random.Random()

    tz = ZoneInfo(salon.timezone)
    day_start = dt.datetime.combine(date, dt.time.min, tzinfo=tz)
    day_end = day_start + dt.timedelta(days=1)

    candidate_ids = [specialist.id for specialist in candidates]
    counts = dict.fromkeys(candidate_ids, 0)
    rows = (
        Appointment.objects.filter(
            salon=salon,
            specialist_id__in=candidate_ids,
            status__in=ACTIVE_APPOINTMENT_STATUSES,
            start_datetime__gte=day_start,
            start_datetime__lt=day_end,
        )
        .values("specialist_id")
        .annotate(appointment_count=Count("id"))
    )
    for row in rows:
        counts[row["specialist_id"]] = row["appointment_count"]

    groups: dict[int, list[Specialist]] = {}
    for specialist in candidates:
        groups.setdefault(counts[specialist.id], []).append(specialist)

    ordered: list[Specialist] = []
    for count in sorted(groups):
        group = groups[count]
        rng.shuffle(group)
        ordered.extend(group)
    return ordered


def create_appointment_for_any_specialist(
    *,
    salon: Salon,
    service: Service,
    customer: Customer,
    start_datetime: dt.datetime,
    now: dt.datetime,
    rng: random.Random | None = None,
    source: AppointmentSource = AppointmentSource.DIRECT,
) -> Appointment:
    """
    docs/DECISIONS.md § Stage 14 scope revision + tie-break clarification.
    Resolves who's free at `start_datetime` via
    compute_multi_specialist_availability, orders them with
    select_specialist_for_any, then attempts create_appointment once per
    candidate in that order — the same ordering is the retry sequence, not
    a fresh roll per attempt.

    The list is computed without a lock, so it is only a hint: a candidate
    may have been taken, or their rules changed, by the time
    create_appointment locks the row. Any such refusal moves on to the next
    candidate. Once all have failed, SlotUnavailableError is raised if at
    least one was taken, otherwise SlotNotOfferedError.

    A failed attempt rolls back create_appointment's savepoint, which also
    releases that specialist's lock, so a booking never holds two of them and
    two "any" bookings cannot deadlock (docs/DECISIONS.md § Booking,
    "Creation").
    """
    # Not scheduling.services.is_start_offered: this path needs the list of
    # specialists free at the start (to order and try them), not a bool.
    local_date = start_datetime.astimezone(ZoneInfo(salon.timezone)).date()
    availability = compute_multi_specialist_availability(
        service=service, salon=salon, date_from=local_date, date_to=local_date, now=now
    )
    candidates = availability.get(start_datetime, [])
    if not candidates:
        logger.warning(
            "create_appointment_for_any_specialist: slot not offered (start_datetime=%s)",
            start_datetime.isoformat(),
        )
        raise SlotNotOfferedError()

    ordered = select_specialist_for_any(candidates, salon, local_date, rng=rng)

    taken = False
    for specialist in ordered:
        try:
            return create_appointment(
                salon=salon,
                specialist=specialist,
                service=service,
                customer=customer,
                start_datetime=start_datetime,
                now=now,
                source=source,
            )
        except SlotUnavailableError:
            taken = True
        except (SlotNotOfferedError, SpecialistDoesNotOfferServiceError):
            continue
    raise SlotUnavailableError() if taken else SlotNotOfferedError()


def create_guest_appointment(
    *,
    salon: Salon,
    specialist: Specialist | Literal["any"],
    service: Service,
    start_datetime: dt.datetime,
    now: dt.datetime,
    customer_name: str,
    customer_email: str,
    customer_phone: str,
    language: str | None = None,
    rng: random.Random | None = None,
    source: AppointmentSource = AppointmentSource.DIRECT,
) -> tuple[Appointment, str]:
    """
    docs/DECISIONS.md § Stage 7.C-bis decisions. Guest path only. The outer
    transaction.atomic() here is the entire source of the
    "no orphaned Customer / no appointment without a token" guarantee —
    ATOMIC_REQUESTS is not set, so there is no request-level atomicity to
    lean on. create_appointment's own internal atomic() nests as a
    savepoint inside this one, same as create_appointment_for_any_specialist's
    own nested per-candidate atomic() blocks.

    `specialist` is either an already-resolved Specialist (existing path,
    unchanged) or the literal string "any" (docs/DECISIONS.md § Stage 14
    scope revision), dispatched to create_appointment_for_any_specialist.
    `rng` only matters on the "any" path — passed through for test
    determinism, ignored otherwise. `language` is passed to
    get_or_create_guest_customer, which decides whether it is stored.
    """
    with transaction.atomic():
        customer = get_or_create_guest_customer(
            salon=salon,
            name=customer_name,
            email=customer_email,
            phone=customer_phone,
            language=language,
        )
        if specialist == "any":
            appointment = create_appointment_for_any_specialist(
                salon=salon,
                service=service,
                customer=customer,
                start_datetime=start_datetime,
                now=now,
                rng=rng,
                source=source,
            )
        else:
            appointment = create_appointment(
                salon=salon,
                specialist=specialist,
                service=service,
                customer=customer,
                start_datetime=start_datetime,
                now=now,
                source=source,
            )
        raw_token, _token_row = issue_guest_token(appointment)
        record_and_dispatch_notification(
            salon=salon,
            trigger_type=NotificationTrigger.BOOKING_CREATED,
            appointment=appointment,
            dedup_key=f"booking_created:appointment:{appointment.pk}",
            booking_link_mode="guest",
        )
        return appointment, raw_token


def create_account_appointment(
    *,
    salon: Salon,
    account: Account,
    specialist: Specialist | Literal["any"],
    service: Service,
    start_datetime: dt.datetime,
    now: dt.datetime,
    customer_name: str | None,
    customer_phone: str | None,
    rng: random.Random | None = None,
    source: AppointmentSource = AppointmentSource.DIRECT,
) -> Appointment:
    """
    docs/DECISIONS.md § Stage 15 planning, item 5, "Cycle B — account
    booking endpoint contract, decided 20.09.2026", built on the Customer-
    resolution shape from the Refined 19.09.2026 entry above.

    The outer transaction.atomic() here plays the same role as
    create_guest_appointment's: the entire source of "no orphaned Customer
    / no appointment without its notification journalled" atomicity, since
    ATOMIC_REQUESTS isn't set. `select_for_update()` on the Account row is
    taken first, inside this same transaction, so two simultaneous first
    bookings from the same Account serialize on that lock: the second
    request's SELECT ... FOR UPDATE blocks until the first commits its
    Customer link, then sees `customer_id` already set and reuses it,
    never racing `get_or_create` into two Customers for the same email.

    Customer resolution: if the (locked) Account already has a linked
    Customer, that Customer is used unchanged --
    customer_name/customer_phone are never applied in this branch, even if
    sent, regardless of what the account row's own email is (the caller
    supplied a real name/phone once already, when that Customer was first
    created or claimed). Otherwise, get_or_create a Customer by
    (salon, account.email) -- never a payload-supplied email -- and link it
    to the Account. This mirrors accounts.services.get_or_create_guest_customer's
    Option A: name/phone are applied unconditionally in this branch, so a
    returning guest Customer picked up by an Account also gets its
    name/phone refreshed from what the Account holder just typed, not
    silently kept stale from an old guest booking.

    A Customer found by that lookup but already linked to another Account
    raises AccountLinkUnavailableError (409) before its name/phone are
    touched or the link is written (docs/DECISIONS.md § "Account linked to
    a Customer held by another Account"). The one-to-one constraint on
    Account.customer, translated by core.exceptions.exception_handler,
    stays the backstop.

    No language is written, in either branch (docs/DECISIONS.md § Identity,
    "Email language"): a booking is not a language choice. The account
    holder's emails use Account.language; Customer.preferred_language is
    guest-only.

    create_appointment / create_appointment_for_any_specialist are reused
    completely unchanged -- only this function's Customer-resolution step
    and its lack of a guest token differ from create_guest_appointment's.
    No guest token is issued; record_and_dispatch_notification is called
    with booking_link_mode="account", same dedup_key format as the guest
    path (docs/DECISIONS.md § Stage 15 planning, item 5, Cycle C).
    """
    with transaction.atomic():
        locked_account = Account.objects.select_for_update().get(pk=account.pk)
        # Defense in depth: AccountBookingCreateView.post() already checks
        # this before this function is ever called, but this function must
        # not trust every future caller to remember that -- checked again
        # here, on the just-locked row (not the `account` argument's
        # possibly-stale copy), before any Customer lookup or write.
        if locked_account.email_verified_at is None:
            raise EmailNotVerifiedError()
        if locked_account.customer_id is not None:
            customer = Customer.objects.get(pk=locked_account.customer_id)
        else:
            # AccountBookingRequestSerializer.validate() already required
            # both fields whenever account.customer_id is None -- this
            # branch is only reached in exactly that case, so both are
            # guaranteed non-None here, not just optimistically assumed.
            assert customer_name is not None
            assert customer_phone is not None
            defaults: dict[str, str] = {"name": customer_name, "phone": customer_phone}
            customer, created = Customer.objects.get_or_create(
                salon=salon, email=locked_account.email, defaults=defaults
            )
            if not created and Account.objects.filter(customer=customer).exists():
                raise AccountLinkUnavailableError()
            if not created:
                customer.name = customer_name
                customer.phone = customer_phone
                customer.save(update_fields=["name", "phone", "updated_at"])
            locked_account.customer = customer
            locked_account.save(update_fields=["customer"])

        if specialist == "any":
            appointment = create_appointment_for_any_specialist(
                salon=salon,
                service=service,
                customer=customer,
                start_datetime=start_datetime,
                now=now,
                rng=rng,
                source=source,
            )
        else:
            appointment = create_appointment(
                salon=salon,
                specialist=specialist,
                service=service,
                customer=customer,
                start_datetime=start_datetime,
                now=now,
                source=source,
            )
        record_and_dispatch_notification(
            salon=salon,
            trigger_type=NotificationTrigger.BOOKING_CREATED,
            appointment=appointment,
            dedup_key=f"booking_created:appointment:{appointment.pk}",
            booking_link_mode="account",
        )
        return appointment


# Customer-initiated cancellations (the client themselves — GUEST via a
# guest-token link, CUSTOMER via a future Account-authenticated cancel
# path, § Stage 15 planning item 4) are the only ones the ≥24h cutoff
# applies to. STAFF/SYSTEM are not the client, so they fall through to the
# "always eligible" branch below — the same "salon-initiated" case
# docs/DECISIONS.md § Business rules describes (specialist illness,
# TimeOff, working-hours changes), even though the enum has no literal
# "salon" member (docs/DECISIONS.md § "Refund-eligibility gap (found
# 19.09.2026, closing Stage 8)").
_CUSTOMER_INITIATED_CANCELLATIONS = frozenset({CancelledBy.CUSTOMER, CancelledBy.GUEST})
REFUND_ELIGIBILITY_CUTOFF = dt.timedelta(hours=24)


def refund_deadline(start_datetime: dt.datetime) -> dt.datetime:
    """
    The last moment a customer-initiated cancellation is still
    refund-eligible: cancelling at or before it qualifies (">=24h before
    start"), after it does not. The single place REFUND_ELIGIBILITY_CUTOFF is
    applied, shared by `_is_refund_eligible` (the cancel-time decision) and
    `booking.serializers.AppointmentAccountSerializer.refund_deadline` (the
    dashboard's click-time hint), so the two can never disagree
    (docs/DECISIONS.md § Stage 15 planning, item 14 design details). Reads
    the module-level constant at call time.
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
    docs/DECISIONS.md § Stage 7.E decisions. Role-agnostic — knows nothing
    about guest tokens; callers (e.g. the guest cancel view) handle their
    own credential-specific side effects after this returns.

    The select_for_update() fetch and the ACTIVE_APPOINTMENT_STATUSES
    recheck both happen inside the same atomic() block, in that order, so
    the row is locked before its status is read — closing the lost-update
    window a future concurrent sweep (Stage 7.F) could otherwise race
    through between an unlocked read and the write. After the status check,
    a cancel at or after `start_datetime` raises
    AppointmentAlreadyStartedError (409), for every caller.

    Refund eligibility (docs/DECISIONS.md § "Refund-eligibility gap (found
    19.09.2026, closing Stage 8)") is decided inside the cancellation
    transaction and persisted as `Payment.refund_due` (§ "Persisted refund
    decision (`Payment.refund_due`)"), so a crash after the commit cannot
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
    Stage 8.G stuck-refund sweep to flag — a synchronous error back to the
    caller would only contradict that design (the cancellation itself, a
    separate already-committed transaction, isn't and shouldn't be made to
    look like it failed) without adding any information the sweep doesn't
    already have.
    """
    with transaction.atomic():
        appointment = Appointment.objects.select_for_update().get(salon=salon, pk=appointment_id)
        if appointment.status not in ACTIVE_APPOINTMENT_STATUSES:
            raise InvalidStateTransitionError(details={"current_status": appointment.status})
        # docs/DECISIONS.md § Cancellation (28.11.2026): the exact start
        # counts as started. Checked on the locked row, before any write, so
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
            # async-recoverable state, with the Stage 8.G stuck-refund
            # sweep as its recovery path (docs/DECISIONS.md § Stage
            # 8.G decisions). Re-raising here would only turn an
            # already-committed, successful cancellation into a
            # caller-visible error for no gain: nothing further needs
            # doing synchronously, and the sweep doesn't need this
            # exception to do its job.
            pass

    return appointment


def expire_overdue_appointments(*, salon: Salon, now: dt.datetime) -> int:
    """
    docs/DECISIONS.md § Stage 7.F decisions. Requires tenant context to
    already be bound (core.tenancy.tenant_context) — this function does not
    bind it itself, same convention as create_appointment/cancel_appointment.
    Called once per salon by booking.tasks.expire_pending_payment_appointments,
    which owns the cross-salon loop and the tenant-context binding.

    Candidate ids are found with an unlocked query, then each row is locked
    and rechecked independently under its own transaction.atomic() — not one
    lock over the whole batch — so a single row can't hold up or roll back
    every other row in the same sweep. A row whose recheck finds it's no
    longer PENDING_PAYMENT (already CONFIRMED or already EXPIRED) is
    silently skipped, not raised: unlike cancel_appointment, a sweep is
    unattended background cleanup with no user to hand an error to, and the
    skip is also what makes a redelivered/overlapping run idempotent (rule 4
    of the sweep-vs-webhook policy, § Stage 7 decisions).

    Also dispatches a BOOKING_EXPIRED notification to the customer, right
    after the status write to EXPIRED (docs/DECISIONS.md § Stage 14 planning
    decisions).
    """
    candidate_ids = Appointment.objects.filter(
        salon=salon, status=AppointmentStatus.PENDING_PAYMENT, hold_expires_at__lte=now
    ).values_list("id", flat=True)

    expired_count = 0
    for appointment_id in candidate_ids:
        with transaction.atomic():
            appointment = Appointment.objects.select_for_update().get(
                salon=salon, pk=appointment_id
            )
            if appointment.status != AppointmentStatus.PENDING_PAYMENT:
                continue
            appointment.status = AppointmentStatus.EXPIRED
            appointment.save(update_fields=["status"])
            record_and_dispatch_notification(
                salon=salon,
                trigger_type=NotificationTrigger.BOOKING_EXPIRED,
                appointment=appointment,
                dedup_key=f"booking_expired:appointment:{appointment.pk}",
            )
            expired_count += 1
    return expired_count


def complete_overdue_appointments(*, salon: Salon, now: dt.datetime) -> int:
    """
    docs/DECISIONS.md § Stage 11. Requires tenant context to already be
    bound (core.tenancy.tenant_context) — this function does not bind it
    itself, same convention as expire_overdue_appointments. Called once per
    salon by booking.tasks.complete_finished_appointments, which owns the
    cross-salon loop and the tenant-context binding.

    Candidate ids are found with an unlocked query, then each row is locked
    and rechecked independently under its own transaction.atomic() — not one
    lock over the whole batch — so a single row can't hold up or roll back
    every other row in the same sweep. A row whose recheck finds it's no
    longer CONFIRMED (already CANCELLED, or already COMPLETED by an
    overlapping run) is silently skipped, not raised: same unattended-
    background-cleanup reasoning as expire_overdue_appointments, and the
    skip is what makes a redelivered/overlapping run idempotent.

    The COMPLETED status is itself the natural dedup — a row only leaves
    CONFIRMED once — so this sweep needs no explicit flag or pre-check,
    unlike flag_stuck_refunds (flagged_for_review) or
    send_due_appointment_reminders (an .exists() check on the notification
    journal).
    """
    candidate_ids = Appointment.objects.filter(
        salon=salon, status=AppointmentStatus.CONFIRMED, end_datetime__lte=now
    ).values_list("id", flat=True)

    completed_count = 0
    for appointment_id in candidate_ids:
        with transaction.atomic():
            appointment = Appointment.objects.select_for_update().get(
                salon=salon, pk=appointment_id
            )
            if appointment.status != AppointmentStatus.CONFIRMED:
                continue
            appointment.status = AppointmentStatus.COMPLETED
            appointment.save(update_fields=["status"])
            completed_count += 1
    return completed_count
