# Idempotent webhooks

**Problem.** A payment provider reports a payment by calling the API, and it may send the same event more than once, even two copies at the same moment. The second copy must not confirm the booking again or send a second refund. It should still get a normal "200 OK", because it is not an error.

**Solution.**
- [`models.py`](models.py) has a small table of processed events. The event id is unique, so PostgreSQL does not allow the same event twice.
- [`views.py`](views.py) records the event first, in the same transaction as the changes to the payment and the booking. A second copy waits for the first one. If the first is committed, the second gets 200 and changes nothing. If the first is rolled back, its record is gone too, and the second copy is processed.
- If the payment arrives after the booking has expired or was cancelled, the decision to refund it is saved in the same transaction. The provider is called only after the commit.

**What the tests prove.** In [`test_simultaneous_copies.py`](test_simultaneous_copies.py) two copies of one event run on two real database connections, and the test checks that the second one really waits for the first:
- A successful payment: both copies get 200, there is one event record, the booking is confirmed, and one email is queued.
- A payment for an expired booking: both copies get 200, and the refund is requested once.
- A failed payment and a completed refund: both copies get 200, and there is one event record.
- If the first copy fails before its commit, the second one is processed and confirms the booking.

**Not shown.**
- The provider in use is a mock. The tests use a small fake provider that accepts every signature and records the refund calls.
- The start of the view: it checks the signature, reads the event and finds the payment. Some branches are left out too.
- `initiate_refund` is in [refund on cancellation](../03-refund-on-cancellation/). `record_and_dispatch_notification` saves an email and queues it after the commit.
- `sessions` and `waits_for` are the same as in [double booking](../02-double-booking/). `pause` holds the first copy until the test lets it go on. The `_make_...` functions create test rows.
