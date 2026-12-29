# Refund on cancellation

**Problem.** When a paid booking is cancelled, the client may be owed the deposit. The refund goes through an external provider, which can fail or be slow. A refund must not be lost, and it must not be sent twice.

**Solution.**
- [`booking_services.py`](booking_services.py) cancels the booking and saves the decision that a refund is owed in one transaction. The provider is called only after the commit, so no lock is held during a network call. A client gets the deposit back at least 24 hours before the visit; if the salon cancels, always. The rule for the salon is ready and tested, but salons have no screen for cancelling yet.
- [`payments_services.py`](payments_services.py) saves the status "refund pending" before it calls the provider. A second call sees this status and does nothing.

**What the tests prove.**
- [`test_cancel_appointment.py`](test_cancel_appointment.py): exactly 24 hours before the visit there is a refund, one minute later there is none. If the provider fails, the booking is still cancelled and the payment stays "refund pending".
- [`test_refund_right_payment.py`](test_refund_right_payment.py): with two paid bookings in one salon, only the payment of the cancelled one is refunded.

**Not shown.**
- The provider in use is a mock. The tests use small fake providers that record their calls.
- Two background jobs: one starts refunds that are owed but were not started, the other flags refunds that stay pending for too long.
- `_appt`, `_payment` and `_payment_row` in the second test create and read rows.
