"""
F4: booking locks the specialist and re-checks the rules under the lock
(docs/DECISIONS.md § Booking, "Creation", "Specialist lock").

Booking takes SELECT ... FOR NO KEY UPDATE on the one specialist it books,
waits if another transaction holds that row, and only then reads the service,
the salon and the schedule. The salon import (F13) will hold the same rows,
so a booking can never be checked against rules that are being replaced.
soft_delete_specialist takes the same lock before it looks for bookings.

How the two-connection tests work: a `Session` is a thread with its own
database connection that runs the functions it is given, one at a time, so a
test can stop one transaction in the middle and start another. A wait is
proven, never assumed from elapsed time: `Session.waits_for` asks PostgreSQL
(pg_blocking_pids) whether the session is blocked by the other one, and
returns None as soon as its function finishes without blocking. The timeouts
only turn a hang into a failure. The `sessions` fixture rolls back and closes
every session, also after a failed assertion.

The outcome is asserted before the wait, so a failure names what went wrong
for the customer first.

All dates are fixed; `now` is passed in or frozen, never the real clock.
"""

import datetime as dt
import queue
import threading
import time
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import OperationalError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

import booking.services as booking_services
from accounts.models import Account, AccountRole, Customer
from booking.models import Appointment, AppointmentStatus, GuestAccessToken
from booking.services import (
    create_account_appointment,
    create_appointment,
    create_guest_appointment,
)
from catalog.models import Service
from core.exceptions import (
    DomainError,
    SlotNotOfferedError,
    SlotUnavailableError,
    SpecialistDoesNotOfferServiceError,
)
from core.tenancy import tenant_context
from notifications.models import Notification
from notifications.tasks import send_notification_task
from specialists.models import Specialist, SpecialistService, WorkingHours
from specialists.services import soft_delete_specialist
from tenants.models import Salon
from tests.conftest import make_appointment, make_time_off, make_working_hours

UTC = dt.UTC

# A Monday, 09:00-18:00 in Kyiv (UTC+3 in August) = 06:00-15:00 UTC. START is
# 09:15 local: on the 15-minute grid but not on an hourly one. The `service`
# fixture lasts 60 minutes plus a 15-minute buffer.
MONDAY = 0
START = dt.datetime(2026, 8, 17, 6, 15, tzinfo=UTC)
NOW = dt.datetime(2026, 8, 16, 0, 0, tzinfo=UTC)

# Only ever fails a test; nothing passes because this time went by.
TIMEOUT_SECONDS = 20

two_connections = pytest.mark.django_db(transaction=True)


# === Sessions ================================================================


class _Task:
    def __init__(self, fn: Callable[[], Any]) -> None:
        self.fn = fn
        self.done = threading.Event()
        self.value: Any = None
        self.error: BaseException | None = None


class Session:
    """A thread with its own database connection and the salon's tenant bound.

    `start(fn)` runs fn there without waiting for it; `result()` waits and
    returns its value or raises its error; `do(fn)` is both. `begin()` opens
    a transaction that stays open across calls until commit or rollback.
    """

    def __init__(self, salon_id: int) -> None:
        self._salon_id = salon_id
        self._tasks: queue.Queue[_Task | None] = queue.Queue()
        self._last: _Task | None = None
        self._atomic: transaction.Atomic | None = None
        self.pid = 0
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.do(self._connect)

    def _connect(self) -> None:
        with connection.cursor() as cursor:
            # The server gives up a wait by itself, so no thread can hang.
            cursor.execute(f"SET lock_timeout = '{TIMEOUT_SECONDS}s'")
            cursor.execute("SELECT pg_backend_pid()")
            self.pid = cursor.fetchone()[0]

    def _run(self) -> None:
        try:
            with tenant_context(self._salon_id):
                while (task := self._tasks.get()) is not None:
                    try:
                        task.value = task.fn()
                    except BaseException as exc:
                        task.error = exc
                    finally:
                        task.done.set()
                if self._atomic is not None:
                    self._end(rollback=True)
        finally:
            connection.close()

    def start(self, fn: Callable[[], Any]) -> None:
        self._last = _Task(fn)
        self._tasks.put(self._last)

    def result(self) -> Any:
        assert self._last is not None
        if not self._last.done.wait(TIMEOUT_SECONDS + 10):
            pytest.fail("the other session did not finish")
        if self._last.error is not None:
            raise self._last.error
        return self._last.value

    def outcome(self) -> Any:
        """result(), or the class of the DomainError it raised. Any other
        error (a deadlock, a lock timeout) is raised."""
        try:
            return self.result()
        except DomainError as exc:
            return type(exc)

    def do(self, fn: Callable[[], Any]) -> Any:
        self.start(fn)
        return self.result()

    def begin(self) -> None:
        def _begin() -> None:
            atomic = transaction.atomic()
            atomic.__enter__()
            self._atomic = atomic

        self.do(_begin)

    def _end(self, *, rollback: bool) -> None:
        assert self._atomic is not None
        atomic, self._atomic = self._atomic, None
        if rollback:
            transaction.set_rollback(True)
        atomic.__exit__(None, None, None)

    def commit(self) -> None:
        self.do(lambda: self._end(rollback=False))

    def rollback(self) -> None:
        self.do(lambda: self._end(rollback=True))

    def waits_for(self, other: "Session") -> str | None:
        """The statement on which this session is blocked by `other`, or None
        when the started function finished without blocking on it."""
        assert self._last is not None
        deadline = time.monotonic() + TIMEOUT_SECONDS
        while not self._last.done.wait(0.01):
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT query FROM pg_stat_activity"
                    " WHERE pid = %s AND %s = ANY(pg_blocking_pids(pid))",
                    [self.pid, other.pid],
                )
                row = cursor.fetchone()
            if row is not None:
                return str(row[0])
            if time.monotonic() > deadline:
                pytest.fail("the session neither finished nor waited for the other one")
        return None

    def ask_to_stop(self) -> None:
        self._tasks.put(None)


class Sessions:
    def __init__(self) -> None:
        self._opened: list[Session] = []

    def open(self, salon: Salon) -> Session:
        session = Session(salon.id)
        self._opened.append(session)
        return session

    def close_all(self) -> None:
        # All are asked first: a session holding a lock then rolls back and
        # frees the ones still waiting for it.
        for session in self._opened:
            session.ask_to_stop()
        for session in self._opened:
            session.thread.join(TIMEOUT_SECONDS + 10)
        stuck = [session for session in self._opened if session.thread.is_alive()]
        for session in stuck:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_terminate_backend(%s)", [session.pid])
            session.thread.join(TIMEOUT_SECONDS)
        assert not stuck, "a session had to be terminated"


@pytest.fixture
def sessions(transactional_db) -> Iterator[Sessions]:
    # Depends on transactional_db, so the sessions are closed before the
    # tables are emptied, which would otherwise wait for their locks.
    opened = Sessions()
    try:
        yield opened
    finally:
        opened.close_all()


def _waited_for_specialist(statement: str | None) -> bool:
    """The session was blocked by a locking SELECT of the specialist row, not
    by an INSERT or UPDATE that ran into the other transaction. PostgreSQL
    reports only the first 1024 characters, so this looks at the first selected
    column, not at the FROM after them."""
    return statement is not None and statement.startswith('SELECT "specialists_specialist".')


# === Data ====================================================================


def _hours(salon: Salon, specialist: Specialist) -> None:
    make_working_hours(
        salon=salon,
        specialist=specialist,
        day_of_week=MONDAY,
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )


@pytest.fixture
def working(salon, specialist) -> Specialist:
    """The `specialist` fixture with working hours on the day of START."""
    _hours(salon, specialist)
    return specialist


@pytest.fixture
def second(salon, working, service) -> Specialist:
    """Another specialist who performs `service` with the same hours; her pk
    is higher than `working`'s."""
    with tenant_context(salon.id):
        specialist = Specialist.objects.create(salon=salon, name={"en": "Second"})
        SpecialistService.objects.create(salon=salon, specialist=specialist, service=service)
    _hours(salon, specialist)
    assert specialist.pk > working.pk
    return specialist


@pytest.fixture
def busier_second(salon, second, service, customer) -> Specialist:
    """`second` with one booking later that day, so that "any specialist"
    tries `working` first."""
    make_appointment(
        salon=salon,
        customer=customer,
        specialist=second,
        service=service,
        start=START + dt.timedelta(hours=5),
    )
    return second


def _book(
    salon: Salon,
    specialist: Any,
    service: Service,
    *,
    start: dt.datetime = START,
    email: str = "guest@example.com",
) -> Appointment:
    appointment, _token = create_guest_appointment(
        salon=salon,
        specialist=specialist,
        service=service,
        start_datetime=start,
        now=NOW,
        customer_name="Guest",
        customer_email=email,
        customer_phone="+10000000009",
    )
    return appointment


def _rows() -> dict[str, int]:
    """Everything a guest booking creates, counted across all salons."""
    return {
        model.__name__: model.unscoped_objects.count()
        for model in (Appointment, Customer, GuestAccessToken, Notification)
    }


NOTHING = {"Appointment": 0, "Customer": 0, "GuestAccessToken": 0, "Notification": 0}


def _lock_all_specialists() -> list[Specialist]:
    """What the import does first: every specialist of the salon, by id."""
    return list(Specialist.objects.select_for_update(no_key=True).order_by("id"))


def _can_lock(specialist: Specialist) -> bool:
    try:
        with transaction.atomic():
            Specialist.objects.select_for_update(no_key=True, nowait=True).get(pk=specialist.pk)
    except OperationalError:
        return False
    return True


# --- One change each, made by the transaction that holds the lock ------------

Change = Callable[[Salon, Specialist, Service], object]


def _remove_hours(salon: Salon, specialist: Specialist, service: Service) -> None:
    WorkingHours.objects.filter(specialist=specialist).delete()


def _add_time_off(salon: Salon, specialist: Specialist, service: Service) -> None:
    make_time_off(
        salon=salon,
        specialist=specialist,
        start_datetime=START,
        end_datetime=START + dt.timedelta(minutes=30),
    )


def _deactivate_specialist(salon: Salon, specialist: Specialist, service: Service) -> None:
    Specialist.objects.filter(pk=specialist.pk).update(is_active=False)


def _unlink_service(salon: Salon, specialist: Specialist, service: Service) -> None:
    SpecialistService.objects.filter(specialist=specialist, service=service).delete()


def _update_service(**values: Any) -> Change:
    return lambda salon, specialist, service: Service.objects.filter(pk=service.pk).update(**values)


def _update_salon(**values: Any) -> Change:
    return lambda salon, specialist, service: Salon.objects.filter(pk=salon.pk).update(**values)


# === Booking waits for the other transaction =================================


@two_connections
@pytest.mark.parametrize(
    ("change", "expected"),
    [
        pytest.param(_remove_hours, SlotNotOfferedError, id="hours_removed"),
        pytest.param(_add_time_off, SlotNotOfferedError, id="time_off_added"),
        pytest.param(_deactivate_specialist, SlotNotOfferedError, id="specialist_inactive"),
        pytest.param(_unlink_service, SpecialistDoesNotOfferServiceError, id="service_unlinked"),
        pytest.param(_update_service(is_active=False), SlotNotOfferedError, id="service_inactive"),
        # From 09:15 there are 525 minutes until 18:00.
        pytest.param(
            _update_service(duration_minutes=540), SlotNotOfferedError, id="duration_too_long"
        ),
        pytest.param(
            _update_service(buffer_minutes=500), SlotNotOfferedError, id="buffer_too_long"
        ),
        pytest.param(
            _update_salon(slot_granularity_minutes=60), SlotNotOfferedError, id="slot_step"
        ),
        # START is about 30 hours after NOW, on the next local day.
        pytest.param(_update_salon(min_lead_time_hours=48), SlotNotOfferedError, id="lead_time"),
        pytest.param(_update_salon(max_advance_days=0), SlotNotOfferedError, id="max_advance"),
        # 02:15 in New York, before the working hours.
        pytest.param(
            _update_salon(timezone="America/New_York"), SlotNotOfferedError, id="time_zone"
        ),
    ],
)
def test_booking_waits_for_a_rule_change_and_is_refused(
    sessions, salon, working, service, change, expected
):
    """The booking was allowed when it started. The other transaction holds
    the specialist and changes one rule; the booking must wait, see the
    change, refuse, and leave no row behind."""
    other = sessions.open(salon)
    other.begin()
    other.do(_lock_all_specialists)
    other.do(lambda: change(salon, working, service))

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, working, service))
    statement = booking.waits_for(other)
    other.commit()

    assert booking.outcome() is expected
    assert _rows() == NOTHING
    assert _waited_for_specialist(statement)


@two_connections
def test_waiting_booking_stores_the_new_price_currency_deposit_and_duration_together(
    sessions, salon, working, service
):
    """The service and the salon were loaded before the wait; what is stored
    must be the values committed meanwhile, never a mix."""
    other = sessions.open(salon)
    other.begin()
    other.do(_lock_all_specialists)
    other.do(
        lambda: Service.objects.filter(pk=service.pk).update(
            price=Decimal("750.00"), duration_minutes=90, buffer_minutes=30
        )
    )
    other.do(
        lambda: Salon.objects.filter(pk=salon.pk).update(
            currency="GEL", deposit_percentage=Decimal("35.00")
        )
    )

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, working, service).pk)
    statement = booking.waits_for(other)
    other.commit()

    row = Appointment.unscoped_objects.get(pk=booking.result())
    assert (
        row.service_price_at_booking,
        row.currency_at_booking,
        row.deposit_percentage_at_booking,
        row.end_datetime,
        row.blocked_until,
    ) == (
        Decimal("750.00"),
        "GEL",
        Decimal("35.00"),
        START + dt.timedelta(minutes=90),
        START + dt.timedelta(minutes=120),
    )
    assert _waited_for_specialist(statement)


@two_connections
def test_waiting_booking_succeeds_when_the_other_transaction_rolls_back(
    sessions, salon, working, service
):
    other = sessions.open(salon)
    other.begin()
    other.do(_lock_all_specialists)
    other.do(lambda: _remove_hours(salon, working, service))

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, working, service))
    statement = booking.waits_for(other)
    other.rollback()

    assert booking.result().specialist_id == working.pk
    assert _waited_for_specialist(statement)


@two_connections
def test_account_booking_waits_and_is_refused(sessions, salon, working, service):
    """The account path: the Account row is locked first, and a refusal rolls
    back its new Customer and the link."""
    with tenant_context(salon.id):
        account = Account.objects.create_account(
            salon=salon,
            email="account@example.com",
            password="a-strong-passw0rd!",
            role=AccountRole.CLIENT,
        )
        account.email_verified_at = NOW
        account.save(update_fields=["email_verified_at"])
    other = sessions.open(salon)
    other.begin()
    other.do(_lock_all_specialists)
    other.do(lambda: _remove_hours(salon, working, service))

    booking = sessions.open(salon)
    booking.start(
        lambda: create_account_appointment(
            salon=salon,
            account=account,
            specialist=working,
            service=service,
            start_datetime=START,
            now=NOW,
            customer_name="Dana",
            customer_phone="+10000000005",
        )
    )
    statement = booking.waits_for(other)
    other.commit()

    assert booking.outcome() is SlotNotOfferedError
    assert _rows() == NOTHING
    assert Account.unscoped_objects.get(pk=account.pk).customer_id is None
    assert _waited_for_specialist(statement)


@two_connections
def test_holder_of_all_specialists_can_lock_and_update_the_salon_while_a_booking_waits(
    sessions, salon, working, service
):
    """The import's order: specialists first, then the Salon row. A waiting
    guest booking (a new Customer already inserted) must hold nothing the
    import needs, or the two deadlock."""
    other = sessions.open(salon)
    other.begin()
    other.do(_lock_all_specialists)

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, working, service).pk)
    statement = booking.waits_for(other)

    def _update_locked_salon() -> None:
        locked = Salon.objects.select_for_update(no_key=True).get(pk=salon.pk)
        locked.currency = "GEL"
        locked.save(update_fields=["currency"])

    other.do(_update_locked_salon)
    other.commit()

    row = Appointment.unscoped_objects.get(pk=booking.result())
    assert row.currency_at_booking == "GEL"
    assert _waited_for_specialist(statement)


# === Booking goes first ======================================================


@two_connections
def test_exclusive_lock_waits_for_a_booking_in_progress_and_then_sees_it(
    sessions, salon, working, service
):
    """The import's side: once it holds the specialists, every booking that
    was in progress is committed and visible to its conflict check."""
    booking = sessions.open(salon)
    booking.begin()
    booking.do(lambda: _book(salon, working, service))

    other = sessions.open(salon)
    other.begin()

    def _lock_and_count() -> int:
        _lock_all_specialists()
        return Appointment.objects.count()

    other.start(_lock_and_count)
    statement = other.waits_for(booking)
    booking.commit()

    assert other.result() == 1
    assert _waited_for_specialist(statement)


@two_connections
def test_second_booking_of_the_same_slot_waits_for_the_specialist_and_gets_slot_unavailable(
    sessions, salon, working, service
):
    """The wait must be on the specialist row. Waiting on the overlap
    constraint instead (an INSERT) is what lets two bookings deadlock."""
    first = sessions.open(salon)
    first.begin()
    first.do(lambda: _book(salon, working, service, email="first@example.com"))

    loser = sessions.open(salon)
    loser.start(lambda: _book(salon, working, service, email="loser@example.com"))
    statement = loser.waits_for(first)
    first.commit()

    assert loser.outcome() is SlotUnavailableError
    assert _rows() == {
        "Appointment": 1,
        "Customer": 1,
        "GuestAccessToken": 1,
        "Notification": 1,
    }
    assert _waited_for_specialist(statement)


@two_connections
def test_bookings_of_one_specialist_at_different_times_run_one_after_the_other(
    sessions, salon, working, service
):
    first = sessions.open(salon)
    first.begin()
    first.do(lambda: _book(salon, working, service, email="first@example.com"))

    later = sessions.open(salon)
    later.start(
        lambda: _book(
            salon, working, service, start=START + dt.timedelta(hours=3), email="later@example.com"
        )
    )
    statement = later.waits_for(first)
    first.commit()

    assert later.result().start_datetime == START + dt.timedelta(hours=3)
    assert _rows()["Appointment"] == 2
    assert _waited_for_specialist(statement)


@two_connections
def test_booking_does_not_block_foreign_key_checks_on_its_specialist(
    sessions, salon, working, service
):
    """Guard for the lock mode: FOR UPDATE would make every insert that
    points at the specialist wait."""
    booking = sessions.open(salon)
    booking.begin()
    booking.do(lambda: _book(salon, working, service))

    clerk = sessions.open(salon)
    clerk.start(
        lambda: make_time_off(
            salon=salon,
            specialist=working,
            start_datetime=START + dt.timedelta(days=7),
            end_datetime=START + dt.timedelta(days=8),
        )
    )

    assert clerk.waits_for(booking) is None
    assert clerk.result().specialist_id == working.pk


# === Which specialist is locked ==============================================


@two_connections
def test_booking_locks_the_chosen_specialist_when_her_pk_is_the_higher_one(
    sessions, salon, second, service
):
    other = sessions.open(salon)
    other.begin()
    other.do(lambda: Specialist.objects.select_for_update(no_key=True).get(pk=second.pk))
    other.do(lambda: _remove_hours(salon, second, service))

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, second, service))
    statement = booking.waits_for(other)
    other.commit()

    assert booking.outcome() is SlotNotOfferedError
    assert _rows() == NOTHING
    assert _waited_for_specialist(statement)


@two_connections
def test_booking_does_not_wait_for_another_specialist_of_the_salon(
    sessions, salon, working, second, service
):
    """Guard: one locked specialist never stops the others' bookings."""
    other = sessions.open(salon)
    other.begin()
    other.do(lambda: Specialist.objects.select_for_update(no_key=True).get(pk=working.pk))

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, second, service))

    assert booking.waits_for(other) is None
    assert booking.result().specialist_id == second.pk


@two_connections
def test_booking_does_not_wait_for_another_salons_specialists(
    sessions, salon, other_salon, working, service
):
    """Guard: an import of one salon never stops bookings in another."""
    with tenant_context(other_salon.id):
        Specialist.objects.create(salon=other_salon, name={"en": "Elsewhere"})
    other = sessions.open(other_salon)
    other.begin()
    assert len(other.do(_lock_all_specialists)) == 1

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, working, service))

    assert booking.waits_for(other) is None
    assert booking.result().specialist_id == working.pk


# === "Any specialist" ========================================================


@two_connections
@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_remove_hours, id="hours_removed"),
        pytest.param(_unlink_service, id="service_unlinked"),
        pytest.param(_deactivate_specialist, id="specialist_inactive"),
    ],
)
def test_any_books_the_next_specialist_when_the_first_is_outdated(
    sessions, salon, working, busier_second, service, change
):
    """`working` is tried first and changes while the booking waits. Her
    failed attempt leaves nothing behind, and the one appointment carries the
    specialist really booked and the current price."""
    before = _rows()
    other = sessions.open(salon)
    other.begin()
    other.do(_lock_all_specialists)
    other.do(lambda: change(salon, working, service))
    other.do(lambda: Service.objects.filter(pk=service.pk).update(price=Decimal("750.00")))

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, "any", service))
    statement = booking.waits_for(other)
    other.commit()

    outcome = booking.outcome()
    assert isinstance(outcome, Appointment), outcome
    assert outcome.specialist_id == busier_second.pk
    row = Appointment.unscoped_objects.get(pk=outcome.pk)
    assert row.specialist_id == busier_second.pk
    assert row.service_price_at_booking == Decimal("750.00")
    assert _rows() == {name: count + 1 for name, count in before.items()}
    assert not Appointment.unscoped_objects.filter(specialist=working).exists()
    assert _waited_for_specialist(statement)


@two_connections
def test_any_reports_slot_unavailable_when_one_was_taken_and_the_rest_are_outdated(
    sessions, salon, customer, working, busier_second, service
):
    """The taken specialist is tried first, so the last error is "not
    offered"; the customer must still hear that the time was taken."""
    before = _rows()
    other = sessions.open(salon)
    other.begin()
    other.do(_lock_all_specialists)
    other.do(
        lambda: make_appointment(
            salon=salon, customer=customer, specialist=working, service=service, start=START
        )
    )
    other.do(lambda: _remove_hours(salon, busier_second, service))

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, "any", service))
    statement = booking.waits_for(other)
    other.commit()

    assert booking.outcome() is SlotUnavailableError
    assert _rows() == {**before, "Appointment": before["Appointment"] + 1}
    assert _waited_for_specialist(statement)


@two_connections
def test_any_reports_slot_not_offered_when_every_specialist_is_outdated(
    sessions, salon, working, busier_second, service
):
    before = _rows()
    other = sessions.open(salon)
    other.begin()
    other.do(_lock_all_specialists)
    other.do(lambda: WorkingHours.objects.all().delete())

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, "any", service))
    statement = booking.waits_for(other)
    other.commit()

    assert booking.outcome() is SlotNotOfferedError
    assert _rows() == before
    assert _waited_for_specialist(statement)


@two_connections
def test_any_holds_only_the_lock_of_the_specialist_it_booked(
    sessions, monkeypatch, salon, working, busier_second, service
):
    """While the booking's transaction is still open, the specialist whose
    attempt failed is free again: a booking never holds two of these locks,
    so two "any" bookings cannot deadlock. The candidate list is patched to
    an outdated one, in which `working` still looked free."""
    with tenant_context(salon.id):
        _remove_hours(salon, working, service)
    monkeypatch.setattr(
        booking_services,
        "compute_multi_specialist_availability",
        lambda **kwargs: {START: [working, busier_second]},
    )
    booking = sessions.open(salon)
    booking.begin()
    booking.start(lambda: _book(salon, "any", service))
    outcome = booking.outcome()
    other = sessions.open(salon)

    assert isinstance(outcome, Appointment), outcome
    assert outcome.specialist_id == busier_second.pk
    assert other.do(lambda: _can_lock(working)) is True
    assert other.do(lambda: _can_lock(busier_second)) is False


@pytest.mark.django_db
def test_any_stays_slot_not_offered_when_nobody_was_free_from_the_start(
    salon, customer, working, service
):
    """Guard for the agreed exception: with a chosen specialist a taken slot
    is 409, with "any" and no free candidate it stays 400."""
    make_appointment(
        salon=salon, customer=customer, specialist=working, service=service, start=START
    )
    with tenant_context(salon.id), pytest.raises(SlotNotOfferedError):
        _book(salon, "any", service)


# === Deactivating a specialist ===============================================


def _delete_url(salon: Salon, specialist: Specialist) -> str:
    return f"/api/v1/salons/{salon.slug}/specialists/{specialist.id}/"


@two_connections
def test_deactivation_waits_for_a_booking_in_progress_and_is_refused_with_409(
    sessions, monkeypatch, salon, admin_account, working, service
):
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    client = APIClient()
    client.force_authenticate(user=admin_account)
    booking = sessions.open(salon)
    booking.begin()
    appointment = booking.do(lambda: _book(salon, working, service))

    admin = sessions.open(salon)
    admin.start(lambda: client.delete(_delete_url(salon, working)))
    statement = admin.waits_for(booking)
    booking.commit()

    response = admin.result()
    assert response.status_code == 409
    assert response.data["error"]["code"] == "specialist_has_future_appointments"
    assert response.data["error"]["details"]["future_appointment_ids"] == [appointment.pk]
    assert Specialist.unscoped_objects.get(pk=working.pk).is_active is True
    assert _waited_for_specialist(statement)


@two_connections
def test_booking_waits_for_a_deactivation_in_progress_and_is_refused(
    sessions, monkeypatch, salon, working, service
):
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    admin = sessions.open(salon)
    admin.begin()
    # A fresh instance: soft_delete_specialist changes the one it is given,
    # and the booking must not learn about it that way.
    admin.do(lambda: soft_delete_specialist(Specialist.objects.get(pk=working.pk)))

    booking = sessions.open(salon)
    booking.start(lambda: _book(salon, working, service))
    statement = booking.waits_for(admin)
    admin.commit()

    assert booking.outcome() is SlotNotOfferedError
    assert _rows() == NOTHING
    assert _waited_for_specialist(statement)


# === Reads under the lock, one connection ====================================


@pytest.mark.django_db
def test_specialist_is_locked_alone_and_every_rule_is_read_after_it(salon, working, service):
    """One lock, FOR NO KEY UPDATE, on the specialist row without a join: rows
    joined into a locking query keep their old values after a wait. The
    Customer comes before it, everything the checks use after it."""
    with tenant_context(salon.id), CaptureQueriesContext(connection) as captured:
        _book(salon, working, service)

    selects = [q["sql"] for q in captured.captured_queries if q["sql"].startswith("SELECT")]
    locks = [i for i, sql in enumerate(selects) if " FOR " in sql]
    assert len(locks) == 1, selects
    lock = selects[locks[0]]
    assert 'FROM "specialists_specialist"' in lock
    assert lock.endswith("FOR NO KEY UPDATE")
    assert " JOIN " not in lock

    def _reads_of(table: str) -> list[int]:
        return [
            i
            for i, sql in enumerate(selects)
            if f'FROM "{table}"' in sql or f'JOIN "{table}"' in sql
        ]

    assert min(_reads_of("accounts_customer")) < locks[0]
    for table in (
        "catalog_service",
        "tenants_salon",
        "specialists_specialistservice",
        "specialists_workinghours",
        "specialists_timeoff",
        "booking_appointment",
    ):
        reads = _reads_of(table)
        assert reads, f"{table} was never read"
        assert min(reads) > locks[0], f"{table} was read before the lock"


def _create(salon: Salon, specialist: Specialist, service: Service, customer: Customer) -> Any:
    return create_appointment(
        salon=salon,
        specialist=specialist,
        service=service,
        customer=customer,
        start_datetime=START,
        now=NOW,
    )


@pytest.mark.django_db
def test_stale_service_object_is_not_used(salon, working, service, customer):
    with tenant_context(salon.id):
        Service.objects.filter(pk=service.pk).update(
            price=Decimal("750.00"), duration_minutes=90, buffer_minutes=30
        )
        appointment = _create(salon, working, service, customer)
        appointment.refresh_from_db()

    assert appointment.service_price_at_booking == Decimal("750.00")
    assert appointment.end_datetime == START + dt.timedelta(minutes=90)
    assert appointment.blocked_until == START + dt.timedelta(minutes=120)


@pytest.mark.django_db
def test_stale_salon_object_is_not_used(salon, working, service, customer):
    with tenant_context(salon.id):
        Salon.objects.filter(pk=salon.pk).update(
            currency="GEL", deposit_percentage=Decimal("35.00")
        )
        appointment = _create(salon, working, service, customer)
        appointment.refresh_from_db()

    assert appointment.currency_at_booking == "GEL"
    assert appointment.deposit_percentage_at_booking == Decimal("35.00")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_deactivate_specialist, id="specialist"),
        pytest.param(_update_service(is_active=False), id="service"),
    ],
)
def test_stale_active_flag_is_not_used(salon, working, service, customer, change):
    with tenant_context(salon.id):
        change(salon, working, service)
        with pytest.raises(SlotNotOfferedError):
            _create(salon, working, service, customer)
        assert Appointment.objects.count() == 0


@pytest.mark.django_db
def test_slot_taken_before_the_request_is_a_409_for_a_chosen_specialist(
    monkeypatch, salon, customer, working, service
):
    """Agreed for F4: a taken slot is SLOT_NO_LONGER_AVAILABLE whenever it was
    taken, not only in a race."""
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    make_appointment(
        salon=salon,
        customer=customer,
        specialist=working,
        service=service,
        start=START,
        status=AppointmentStatus.CONFIRMED,
    )

    response = APIClient().post(
        f"/api/v1/salons/{salon.slug}/bookings/",
        {
            "specialist": working.id,
            "service": service.id,
            "start_datetime": START.isoformat(),
            "customer_name": "Guest",
            "customer_email": "guest@example.com",
            "customer_phone": "+10000000009",
        },
        format="json",
    )

    assert (response.status_code, response.data["error"]["code"]) == (
        409,
        "SLOT_NO_LONGER_AVAILABLE",
    )


@pytest.mark.django_db
def test_create_appointment_query_count(
    salon, working, service, customer, django_assert_num_queries
):
    """The lock, the service with its salon, the link, the overlap check, the
    schedule (hours, time off, appointments) and the insert, plus the
    savepoint and its release. Service and salon are one statement, so price
    and currency always come from one snapshot."""
    with tenant_context(salon.id), django_assert_num_queries(10):
        _create(salon, working, service, customer)


# === What the design relies on ===============================================


@pytest.mark.django_db
def test_transactions_run_at_read_committed():
    """Guard: a read after waiting for the lock sees the other transaction's
    commit only at this level. At REPEATABLE READ it would silently see the
    old rules, or fail if the specialist's own row was changed."""
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SHOW transaction_isolation")
        assert cursor.fetchone()[0] == "read committed"


@two_connections
def test_email_is_queued_only_after_the_lock_is_released(
    sessions, monkeypatch, salon, working, service
):
    """Guard: when the email task is queued, another session can already lock
    the specialist, so nothing external runs while the lock is held."""
    other = sessions.open(salon)
    lock_was_free: list[bool] = []
    monkeypatch.setattr(
        send_notification_task,
        "delay",
        lambda *args: lock_was_free.append(other.do(lambda: _can_lock(working))),
    )
    with tenant_context(salon.id):
        _book(salon, working, service)

    assert lock_was_free == [True]
