"""
`Appointment.currency_at_booking` (docs/DECISIONS.md § Currency; Stage 19
block F, sub-step F3): the salon's currency is stored on the appointment when
it is booked. Everything about that appointment's money (dashboard, guest
page, emails, payment, refund) uses it, whatever the salon's currency becomes
later. Catalogue prices keep using the salon's current currency.

Three currencies, so that a wrong source cannot pass by luck. In the
`higher_booking` fixture the lower-pk appointment is booked in UAH, the
higher-pk one in EUR, and the salon is in USD by the time a test acts:

- UAH: taken from the wrong appointment of the same salon;
- EUR: correct;
- USD: taken from the salon's current currency.

The amounts differ too: deposit 100.00 for the lower one, 140.00 for the
higher one.

The migration that adds the field is tested in
test_appointment_currency_migration.py.
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

import pytest
from django.core import mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account, AccountRole
from booking.guest_tokens import issue_guest_token
from booking.models import Appointment, AppointmentStatus
from core.tenancy import tenant_context
from payments.models import Payment, PaymentStatus
from payments.services import initiate_payment, initiate_refund
from tenants.demo import bella_demo as demo
from tests.conftest import make_appointment, make_working_hours

pytestmark = pytest.mark.django_db

UTC = dt.UTC
PASSWORD = "a-strong-passw0rd!"

# A Monday with 09:00-18:00 Europe/Kyiv working hours == 06:00-15:00 UTC, so
# 06:00 UTC is the first on-grid candidate for the `service` fixture.
MONDAY = dt.date(2026, 8, 17)
START = dt.datetime(2026, 8, 17, 6, 0, tzinfo=UTC)
NOW = dt.datetime(2026, 8, 16, 0, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen_now(monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: NOW)


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture
def bookable(salon, specialist, service):
    make_working_hours(
        salon=salon,
        specialist=specialist,
        day_of_week=MONDAY.weekday(),
        start_time=dt.time(9, 0),
        end_time=dt.time(18, 0),
    )


def _set_currency(salon, currency: str) -> None:
    salon.currency = currency
    salon.save(update_fields=["currency"])


def _client_account(salon, customer=None) -> Account:
    with tenant_context(salon.id):
        account = Account.objects.create_account(
            salon=salon,
            email="client@example.com",
            password=PASSWORD,
            role=AccountRole.CLIENT,
            customer=customer,
        )
        account.email_verified_at = NOW
        account.save(update_fields=["email_verified_at"])
    return account


def _book_as_guest(client, salon, specialist, service):
    return client.post(
        f"/api/v1/salons/{salon.slug}/bookings/",
        {
            "specialist": specialist.id,
            "service": service.id,
            "start_datetime": START.isoformat(),
            "customer_name": "Alice",
            "customer_email": "alice@example.com",
            "customer_phone": "+10000000000",
        },
        format="json",
    )


def _only_appointment(salon) -> Appointment:
    with tenant_context(salon.id):
        return Appointment.objects.get()


@pytest.fixture
def lower_booking(salon, customer, specialist, service):
    """Booked while the salon was in UAH: 500.00, deposit 100.00."""
    assert salon.currency == "UAH"  # guards the setup, not the code
    return make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START,
        status=AppointmentStatus.PENDING_PAYMENT,
    )


@pytest.fixture
def higher_booking(salon, customer, specialist, service, lower_booking):
    """Booked while the salon was in EUR: 700.00, deposit 140.00. The salon
    switches to USD right after it."""
    _set_currency(salon, "EUR")
    with tenant_context(salon.id):
        service.price = Decimal("700.00")
        service.save(update_fields=["price"])
    appointment = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START + dt.timedelta(days=1),
        status=AppointmentStatus.PENDING_PAYMENT,
    )
    _set_currency(salon, "USD")
    assert lower_booking.pk < appointment.pk  # guards the setup, not the code
    return appointment


# --- 1. Booking stores the salon's currency -------------------------------------


def test_guest_booking_stores_the_salon_currency(client, salon, bookable, specialist, service):
    _set_currency(salon, "EUR")

    response = _book_as_guest(client, salon, specialist, service)

    assert response.status_code == 201
    assert _only_appointment(salon).currency_at_booking == "EUR"


def test_account_booking_stores_the_salon_currency(client, salon, bookable, specialist, service):
    _set_currency(salon, "EUR")
    client.force_authenticate(user=_client_account(salon))

    response = client.post(
        f"/api/v1/salons/{salon.slug}/appointments/",
        {
            "specialist": specialist.id,
            "service": service.id,
            "start_datetime": START.isoformat(),
            "customer_name": "Alice",
            "customer_phone": "+10000000000",
        },
        format="json",
    )

    assert response.status_code == 201
    assert _only_appointment(salon).currency_at_booking == "EUR"


# --- 2. Database check ----------------------------------------------------------


def test_valid_currency_is_accepted_by_the_database(salon, lower_booking):
    with tenant_context(salon.id):
        Appointment.objects.filter(pk=lower_booking.pk).update(currency_at_booking="GEL")
        lower_booking.refresh_from_db()

    assert lower_booking.currency_at_booking == "GEL"


def test_appointment_created_without_a_currency_is_rejected(salon, customer, specialist, service):
    """No default: code that forgets the currency fails in the database
    instead of storing an empty or guessed one."""
    with tenant_context(salon.id):
        with pytest.raises(IntegrityError, match="appointment_currency_iso_4217"):
            with transaction.atomic():
                Appointment.objects.create(
                    salon=salon,
                    customer=customer,
                    specialist=specialist,
                    service=service,
                    start_datetime=START,
                    end_datetime=START + dt.timedelta(hours=1),
                    blocked_until=START + dt.timedelta(hours=1),
                    service_price_at_booking=service.price,
                    deposit_percentage_at_booking=salon.deposit_percentage,
                    hold_expires_at=START,
                )


@pytest.mark.parametrize("currency", ["uah", "US"], ids=["lowercase", "two_letters"])
def test_malformed_currency_is_rejected_by_the_database(salon, lower_booking, currency):
    with tenant_context(salon.id):
        with pytest.raises(IntegrityError, match="appointment_currency_iso_4217"):
            with transaction.atomic():
                Appointment.objects.filter(pk=lower_booking.pk).update(currency_at_booking=currency)


# --- 3. What the customer sees --------------------------------------------------


def test_dashboard_shows_each_unpaid_appointment_in_its_own_currency(
    client, salon, customer, lower_booking, higher_booking
):
    client.force_authenticate(user=_client_account(salon, customer))

    response = client.get(f"/api/v1/salons/{salon.slug}/appointments/mine/")

    assert response.status_code == 200
    rows = {
        row["id"]: (row["deposit_amount"], row["currency"]) for row in response.json()["results"]
    }
    assert rows == {
        lower_booking.pk: ("100.00", "UAH"),
        higher_booking.pk: ("140.00", "EUR"),
    }


def test_guest_page_shows_the_unpaid_appointment_in_its_own_currency(client, salon, higher_booking):
    with tenant_context(salon.id):
        token, _row = issue_guest_token(higher_booking)

    response = client.get(
        f"/api/v1/salons/{salon.slug}/guest/appointments/{higher_booking.id}/",
        HTTP_X_GUEST_TOKEN=token,
    )

    assert response.status_code == 200
    data = response.json()
    assert (data["id"], data["deposit_amount"], data["currency"]) == (
        higher_booking.pk,
        "140.00",
        "EUR",
    )


def test_booking_created_email_keeps_the_currency_of_the_booking(
    client, salon, bookable, specialist, service, django_capture_on_commit_callbacks
):
    """The salon changes its currency after the booking and before the email
    is rendered: the send task is held back, then run."""
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        response = _book_as_guest(client, salon, specialist, service)
    assert response.status_code == 201
    assert mail.outbox == []  # guards the setup: nothing is rendered yet
    _set_currency(salon, "EUR")

    for callback in callbacks:
        callback()

    (message,) = mail.outbox
    lines = message.body.splitlines()
    assert "Deposit: ₴100" in lines
    assert "Pay at the visit: ₴400" in lines
    assert "€" not in message.body


# --- 4. Payment and refund ------------------------------------------------------


@dataclass(frozen=True)
class _Intent:
    provider_reference_id: str
    provider_data: str | None = None


class _RecordingProvider:
    """Records the (amount, currency, reference) of every charge and refund."""

    def __init__(self) -> None:
        self.charges: list[tuple] = []
        self.refunds: list[tuple] = []

    def start_payment(self, *, amount, currency, reference):
        self.charges.append((amount, currency, reference))
        return _Intent(provider_reference_id=f"charge-{reference}-{len(self.charges)}")

    def refund(self, *, provider_reference_id, reference, amount, currency):
        self.refunds.append((amount, currency, reference))
        return _Intent(provider_reference_id=f"refund-{reference}")


def _pay(salon, appointment, provider) -> Payment:
    with tenant_context(salon.id):
        payment, _data, created = initiate_payment(
            appointment_id=appointment.pk, salon=salon, provider=provider, now=NOW
        )
    assert created  # guards the setup: the provider was really called
    return payment


def _set_payment_status(salon, payment, status: str) -> None:
    with tenant_context(salon.id):
        Payment.objects.filter(pk=payment.pk).update(status=status)


def _stored(salon, payment) -> tuple:
    with tenant_context(salon.id):
        row = Payment.objects.get(pk=payment.pk)
    return row.amount, row.currency


@pytest.fixture
def failed_payment(salon, higher_booking, lower_booking):
    """Both appointments have a FAILED payment, each made while the salon was
    still in that appointment's currency. The salon is in USD again after."""
    payments = {}
    for appointment, currency in ((lower_booking, "UAH"), (higher_booking, "EUR")):
        _set_currency(salon, currency)
        payment = _pay(salon, appointment, _RecordingProvider())
        _set_payment_status(salon, payment, PaymentStatus.FAILED)
        payments[appointment.pk] = payment
    _set_currency(salon, "USD")
    return payments[higher_booking.pk]


def test_new_payment_uses_the_appointment_currency_after_the_salon_changes_its_own(
    salon, higher_booking
):
    provider = _RecordingProvider()

    payment = _pay(salon, higher_booking, provider)

    assert provider.charges == [(Decimal("140.00"), "EUR", str(higher_booking.pk))]
    assert _stored(salon, payment) == (Decimal("140.00"), "EUR")


def test_retried_payment_calls_the_provider_with_the_appointment_currency(
    salon, higher_booking, failed_payment
):
    provider = _RecordingProvider()

    _pay(salon, higher_booking, provider)

    assert provider.charges == [(Decimal("140.00"), "EUR", str(higher_booking.pk))]


def test_retried_payment_row_keeps_the_appointment_currency(salon, higher_booking, failed_payment):
    retried = _pay(salon, higher_booking, _RecordingProvider())

    assert retried.pk == failed_payment.pk
    assert (retried.amount, retried.currency) == (Decimal("140.00"), "EUR")
    assert _stored(salon, retried) == (Decimal("140.00"), "EUR")


def test_refund_of_a_retried_payment_uses_the_currency_that_was_charged(
    salon, higher_booking, failed_payment
):
    provider = _RecordingProvider()
    retried = _pay(salon, higher_booking, provider)
    _set_payment_status(salon, retried, PaymentStatus.SUCCEEDED)

    with tenant_context(salon.id):
        initiate_refund(payment_id=retried.pk, salon=salon, provider=provider, now=NOW)

    assert provider.refunds == [(Decimal("140.00"), "EUR", str(higher_booking.pk))]
    assert provider.refunds == provider.charges


# --- 5. Demo seed ---------------------------------------------------------------


def test_seed_stores_the_salon_currency_on_the_demo_appointments(salon, settings):
    """`GEL`: neither the fixture's UAH nor the demo salon's usual USD."""
    settings.DEBUG = True
    _set_currency(salon, "GEL")

    demo.seed_bella_demo(now=NOW)

    with tenant_context(salon.id):
        currencies = list(Appointment.objects.values_list("currency_at_booking", flat=True))
    assert len(currencies) == len(demo.REVIEWS) > 0
    assert set(currencies) == {"GEL"}


# --- 6. Catalogue prices stay on the salon's current currency (guard) -----------


def test_salon_info_keeps_the_salon_current_currency(client, salon, higher_booking):
    response = client.get(f"/api/v1/salons/{salon.slug}/")

    assert response.status_code == 200
    assert response.json()["currency"] == "USD"
