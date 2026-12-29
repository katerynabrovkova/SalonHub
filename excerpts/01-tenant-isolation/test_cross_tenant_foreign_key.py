# Original path: backend/tests/test_booking_create_appointment.py
# ...

FIRST_CANDIDATE = dt.datetime(2026, 8, 17, 6, 0, tzinfo=UTC)

# ...


def test_cross_tenant_appointment_saved_directly_is_rejected_by_the_composite_fk(
    salon, other_salon, specialist, service, customer
):
    """
    Bypasses the service layer, so the salon guard never runs: the composite
    tenant FK (core/db.py's composite_tenant_fk) is the last line of defence.
    Matching the constraint name proves it is that FK and not some other IntegrityError.
    """
    with pytest.raises(IntegrityError, match="composite_fk"), transaction.atomic():
        make_appointment(
            salon=other_salon,
            customer=customer,
            specialist=specialist,
            service=service,
            start=FIRST_CANDIDATE,
        )
    assert (
        Appointment.unscoped_objects.filter(
            specialist=specialist, start_datetime=FIRST_CANDIDATE
        ).count()
        == 0
    )


# ...
