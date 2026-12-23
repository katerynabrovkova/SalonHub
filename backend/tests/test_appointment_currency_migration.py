"""
The migration that adds `Appointment.currency_at_booking` (docs/DECISIONS.md §
Currency: no backfill, "The migration fails with an error if any appointment
still exists and never guesses a currency").

These tests run the real `migrate` command on the test database: back to the
state before the migration, then forward again. That needs committed data
(`transaction=True`). The `before_currency` fixture always deletes the
appointments and migrates forward again, so later tests get the full schema.
"""

import datetime as dt
import importlib

import psycopg
import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, migrations, transaction
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder

from accounts.models import Customer
from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from specialists.models import Specialist
from tests.conftest import make_appointment

pytestmark = pytest.mark.django_db(transaction=True)

BEFORE = "0004_appointment_source"
MIGRATION = "0005_appointment_currency_at_booking"
START = dt.datetime(2026, 8, 20, 10, 0, tzinfo=dt.UTC)


def _migrate(*args: str) -> None:
    call_command("migrate", *args, verbosity=0, interactive=False)


def _applied() -> set[str]:
    return {
        name for app, name in MigrationRecorder(connection).applied_migrations() if app == "booking"
    }


def _rows(sql: str) -> list[tuple]:
    with connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchall()


def _schema() -> tuple[list[tuple], list[tuple]]:
    """Every column and constraint of the appointment table."""
    columns = _rows(
        "SELECT column_name, data_type, character_maximum_length, is_nullable, column_default"
        " FROM information_schema.columns WHERE table_name = 'booking_appointment'"
        " ORDER BY column_name"
    )
    constraints = _rows(
        "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint"
        " WHERE conrelid = 'booking_appointment'::regclass ORDER BY conname"
    )
    return columns, constraints


def _appointment_ids() -> list[tuple]:
    return _rows("SELECT id FROM booking_appointment ORDER BY id")


def _currency_column() -> list[tuple]:
    return [column for column in _schema()[0] if column[0] == "currency_at_booking"]


@pytest.fixture
def three_appointments(salon, other_salon, customer, specialist, service):
    """Two in `salon` and one in `other_salon`, made with the current model
    before the schema goes back."""
    for day in range(2):
        make_appointment(
            salon=salon,
            customer=customer,
            specialist=specialist,
            service=service,
            start=START + dt.timedelta(days=day),
        )
    with tenant_context(other_salon.id):
        category = ServiceCategory.objects.create(salon=other_salon, name={"en": "Hair"})
        other_service = Service.objects.create(
            salon=other_salon,
            category=category,
            name={"en": "Cut"},
            duration_minutes=60,
            price="200.00",
        )
        other_specialist = Specialist.objects.create(salon=other_salon, name={"en": "Sam"})
        other_customer = Customer.objects.create(
            salon=other_salon, name="Nino", email="nino@example.com", phone="+20000000000"
        )
    make_appointment(
        salon=other_salon,
        customer=other_customer,
        specialist=other_specialist,
        service=other_service,
        start=START,
    )


@pytest.fixture
def before_currency():
    """Call it to take the schema back to before the migration."""
    assert ("booking", MIGRATION) in MigrationLoader(connection).disk_migrations, (
        f"booking.{MIGRATION} does not exist"
    )
    try:
        yield lambda: _migrate("booking", BEFORE)
    finally:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM booking_appointment")
            if MIGRATION not in _applied():
                # Only after a failed test: a half-applied column would stop
                # the migration below and break every later test.
                cursor.execute(
                    "ALTER TABLE booking_appointment DROP COLUMN IF EXISTS currency_at_booking"
                )
        _migrate()


def test_migration_refuses_while_appointments_exist_and_changes_nothing(
    salon, other_salon, three_appointments, before_currency
):
    before_currency()
    schema, applied, ids = _schema(), _applied(), _appointment_ids()
    assert _currency_column() == []  # guards the setup: the column is really gone
    assert MIGRATION not in applied
    assert len(ids) == 3

    with pytest.raises(RuntimeError) as error:
        _migrate("booking", MIGRATION)

    assert str(error.value) == (
        "Appointment.currency_at_booking cannot be added: 3 appointment(s) still exist, "
        f"in the salons with these ids: {salon.id}, {other_salon.id}. This migration never "
        "guesses a currency. Delete these appointments with the previous version of the code "
        "(for the demo salon: reset_bella_demo --yes), because this version cannot read them "
        "before the migration has run. Then run the migration again."
    )
    assert _schema() == schema
    assert _applied() == applied
    assert _appointment_ids() == ids


def test_migration_adds_a_required_column_without_a_default_when_there_are_no_appointments(
    before_currency,
):
    before_currency()
    assert _currency_column() == []  # guards the setup: the column is really gone

    _migrate("booking", MIGRATION)

    assert MIGRATION in _applied()
    assert _currency_column() == [("currency_at_booking", "character varying", 3, "NO", None)]
    assert "appointment_currency_iso_4217" in [name for name, _definition in _schema()[1]]


def test_without_the_refusal_the_database_still_rejects_existing_appointments(
    three_appointments, before_currency
):
    """The second guard, for an appointment created just after the refusal
    check. It holds only while the migration has no one-off default, which
    would fill existing rows with a guessed currency."""
    before_currency()
    migration = importlib.import_module(f"booking.migrations.{MIGRATION}").Migration(
        MIGRATION, "booking"
    )
    migration.operations = [
        operation
        for operation in migration.operations
        if not isinstance(operation, migrations.RunPython)
    ]
    state = MigrationLoader(connection).project_state(("booking", BEFORE))

    with pytest.raises(IntegrityError) as error:
        with transaction.atomic(), connection.schema_editor() as schema_editor:
            migration.apply(state, schema_editor)

    assert isinstance(error.value.__cause__, psycopg.errors.NotNullViolation)
    assert _currency_column() == []
