# Original path: backend/booking/models.py
# ...

ACTIVE_APPOINTMENT_STATUSES = [AppointmentStatus.PENDING_PAYMENT, AppointmentStatus.CONFIRMED]

# ...


class Appointment(TenantScopedModel, TimeStamped):
    # ...

    class Meta(TenantScopedModel.Meta):
        # ...
        constraints = [
            # ...
            # The actual double-booking guard:
            # operates on the buffered interval, filtered to statuses that
            # still hold the slot.
            ExclusionConstraint(
                name="appointment_no_overlapping_active_bookings",
                expressions=[
                    ("specialist", RangeOperators.EQUAL),
                    (
                        models.Func("start_datetime", "blocked_until", function="TSTZRANGE"),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=models.Q(status__in=ACTIVE_APPOINTMENT_STATUSES),
            ),
        ]

    # ...
