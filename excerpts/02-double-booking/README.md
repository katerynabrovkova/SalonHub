# Double booking

**Problem.** Two clients choose the same specialist and time at the same moment. Both see the time as free, but only one may get it.

**Solution.** There are two levels.
- [`services.py`](services.py) locks the specialist's row first and only then reads and checks everything else. The second request waits, sees the new booking and gets a clear "time is taken" error.
- [`models.py`](models.py) has a PostgreSQL exclusion constraint: active appointments of one specialist cannot overlap. It holds even for code that skips the service. The interval includes the buffer after the service, for example for cleaning.

**What the tests prove.**
- [`test_exclusion_constraint.py`](test_exclusion_constraint.py): the database refuses an overlap for one specialist. It allows the next appointment right after the buffer, the same time with another specialist, and the time of a cancelled appointment.
- [`test_concurrent_booking.py`](test_concurrent_booking.py): two bookings run on two real database connections. The second one waits for the specialist's row, is refused, and leaves no rows behind.

**Not shown.**
- `is_start_offered` checks the time against working hours, time off and booking rules.
- The `sessions` fixture runs each booking in its own thread and connection. `waits_for` asks PostgreSQL who blocks whom, so the test does not depend on timing.
- `_book` makes a guest booking, and `_rows` counts everything such a booking creates. `working` is a specialist with working hours on that day.
