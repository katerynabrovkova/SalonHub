# Original path: backend/tests/test_booking_specialist_lock.py
# ...

two_connections = pytest.mark.django_db(transaction=True)

# ...


def _waited_for_specialist(statement: str | None) -> bool:
    """The session was blocked by a locking SELECT of the specialist row, not
    by an INSERT or UPDATE that ran into the other transaction. PostgreSQL
    reports only the first 1024 characters, so this looks at the first selected
    column, not at the FROM after them."""
    return statement is not None and statement.startswith('SELECT "specialists_specialist".')


# ...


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


# ...
