# Original path: backend/tests/test_booking_cancel_appointment.py
# ...

pytestmark = pytest.mark.django_db

START = dt.datetime(2026, 8, 20, 10, 0, tzinfo=dt.UTC)

# ...


@dataclass(frozen=True)
class _FakeRefundIntent:
    provider_reference_id: str


class _FakeRefundProvider:
    """Records every refund() call for call-count/argument assertions — same
    shape as test_payments_initiate_refund.py's _FakeProvider (a separate,
    self-contained double rather than an import across test files).
    start_payment is not exercised by cancel_appointment and raises if
    somehow called."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def start_payment(self, *, amount, currency, reference):
        raise NotImplementedError("not exercised by cancel_appointment tests")

    def refund(self, *, provider_reference_id, reference, amount, currency):
        self.calls.append(
            {
                "provider_reference_id": provider_reference_id,
                "reference": reference,
                "amount": amount,
                "currency": currency,
            }
        )
        return _FakeRefundIntent(provider_reference_id=f"fake_refund_{len(self.calls)}")


def _make_succeeded_payment(salon, appt, *, provider_reference_id="existing_ref"):
    with tenant_context(salon.id):
        return Payment.objects.create(
            salon=salon,
            appointment=appt,
            amount=Decimal("100.00"),
            currency=salon.currency,
            status=PaymentStatus.SUCCEEDED,
            provider_reference_id=provider_reference_id,
        )


def _payment_status(salon, payment_id) -> str:
    with tenant_context(salon.id):
        return Payment.objects.get(pk=payment_id).status


# ...


def test_cancel_appointment_customer_initiated_at_least_24h_before_start_triggers_refund(
    salon, specialist, service, customer
):
    appt = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START,
        status=AppointmentStatus.CONFIRMED,
    )
    payment = _make_succeeded_payment(salon, appt)
    provider = _FakeRefundProvider()

    with tenant_context(salon.id):
        cancel_appointment(
            appointment_id=appt.id,
            salon=salon,
            cancelled_by=CancelledBy.CUSTOMER,
            now=START - dt.timedelta(hours=24),  # exactly the cutoff -> eligible ("≥24h")
            provider=provider,
        )

    assert len(provider.calls) == 1
    assert _payment_status(salon, payment.id) == PaymentStatus.REFUND_PENDING


# ...


def test_cancel_appointment_customer_initiated_less_than_24h_before_start_triggers_no_refund(
    salon, specialist, service, customer
):
    appt = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START,
        status=AppointmentStatus.CONFIRMED,
    )
    payment = _make_succeeded_payment(salon, appt)
    provider = _FakeRefundProvider()

    with tenant_context(salon.id):
        cancel_appointment(
            appointment_id=appt.id,
            salon=salon,
            cancelled_by=CancelledBy.CUSTOMER,
            now=START - dt.timedelta(hours=23, minutes=59),  # just under -> ineligible
            provider=provider,
        )

    assert provider.calls == []
    assert _payment_status(salon, payment.id) == PaymentStatus.SUCCEEDED


# ...


class _RaisingRefundProvider:
    """refund() always raises — same shape as
    test_payments_initiate_refund.py's _RaisingProvider. Used to prove
    cancel_appointment does not let a provider failure undo or mask an
    already-committed cancellation."""

    def __init__(self, exc: Exception) -> None:
        self.calls = 0
        self._exc = exc

    def start_payment(self, *, amount, currency, reference):
        raise NotImplementedError("not exercised by cancel_appointment tests")

    def refund(self, *, provider_reference_id, reference, amount, currency):
        self.calls += 1
        raise self._exc


def test_cancel_appointment_still_cancels_even_when_the_refund_provider_call_fails(
    salon, specialist, service, customer
):
    """A failing provider.refund() must not undo or mask the cancellation,
    which already committed in its own, earlier transaction: the
    appointment stays CANCELLED, and cancel_appointment does not raise —
    initiate_refund already left Payment REFUND_PENDING (committed before
    its own provider call) for the stuck-refund sweep to recover, so there's
    nothing further to signal synchronously to this function's caller."""
    appt = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START,
        status=AppointmentStatus.CONFIRMED,
    )
    payment = _make_succeeded_payment(salon, appt)
    provider = _RaisingRefundProvider(RuntimeError("network down"))

    with tenant_context(salon.id):
        result = cancel_appointment(
            appointment_id=appt.id,
            salon=salon,
            cancelled_by=CancelledBy.STAFF,
            now=START - dt.timedelta(hours=48),
            provider=provider,
        )

    assert provider.calls == 1
    assert result.status == AppointmentStatus.CANCELLED
    assert result.cancelled_at == START - dt.timedelta(hours=48)

    with tenant_context(salon.id):
        row = Appointment.objects.get(pk=appt.id)
    assert row.status == AppointmentStatus.CANCELLED
    assert _payment_status(salon, payment.id) == PaymentStatus.REFUND_PENDING


# ...
