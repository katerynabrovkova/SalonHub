# Original path: backend/tests/test_payments_refund_due.py
# ...

START = dt.datetime(2026, 8, 20, 10, 0, tzinfo=dt.UTC)
ELIGIBLE_NOW = START - dt.timedelta(hours=48)

# ...


def _cancel(salon, appt, *, cancelled_by, now, provider=None):
    with tenant_context(salon.id):
        return cancel_appointment(
            appointment_id=appt.id,
            salon=salon,
            cancelled_by=cancelled_by,
            now=now,
            provider=provider if provider is not None else _FakeRefundProvider(),
        )


# ...


def test_cancel_sets_refund_due_only_on_the_cancelled_appointments_payment(
    salon, specialist, service, customer
):
    """Two paid appointments in the same salon. The second one is cancelled,
    so a Payment lookup that ignored the appointment (and took the first row
    by pk) would mark and refund the wrong customer's deposit."""
    first_appt = _appt(salon, specialist, service, customer, status=AppointmentStatus.CONFIRMED)
    first_payment = _payment(
        salon, first_appt, status=PaymentStatus.SUCCEEDED, provider_reference_id="ref_first"
    )
    second_appt = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START + dt.timedelta(hours=3),
        status=AppointmentStatus.CONFIRMED,
    )
    second_payment = _payment(
        salon, second_appt, status=PaymentStatus.SUCCEEDED, provider_reference_id="ref_second"
    )
    provider = _FakeRefundProvider()

    _cancel(salon, second_appt, cancelled_by=CancelledBy.STAFF, now=ELIGIBLE_NOW, provider=provider)

    second_row = _payment_row(salon, second_payment.id)
    assert second_row.refund_due is True
    assert second_row.status == PaymentStatus.REFUND_PENDING
    first_row = _payment_row(salon, first_payment.id)
    assert first_row.refund_due is False
    assert first_row.status == PaymentStatus.SUCCEEDED
    assert [call["provider_reference_id"] for call in provider.calls] == ["ref_second"]


# ...
