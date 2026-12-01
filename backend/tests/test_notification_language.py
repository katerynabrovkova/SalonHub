"""
Stage 18 sub-step 3b: the email language and the names in an email
(docs/DECISIONS.md § Localization (content): "Email language", "Request
language", "Fallback per field", "Temporary English guard for emails and
dates").

- The email language is the customer's stored language when the salon has
  enabled it, otherwise the salon's main language.
- The texts, dates and names all use that one resolved language; a name
  empty in it falls back to the main language with a warning.
- Until the translation step at the end of Stage 20, a resolved language
  with no email texts (ka, ru) is sent in English; the names are then
  resolved for English, falling back to the main language like any field.
- Stage 18 sub-step 6: for an account holder the stored language is
  `Account.language` (the Account in the notification's salon linked to the
  Customer), never `Customer.preferred_language`; for a guest it is
  `Customer.preferred_language` (docs/DECISIONS.md § Identity, "Email
  language"; § Notifications, "Language").

Messages are built with `_build_message` directly, like
test_notifications_send_service.py.
"""

import datetime as dt
import logging
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Account, AccountRole, Customer
from booking.models import AppointmentStatus
from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from notifications.channels.mock import MockNotificationChannel
from notifications.models import Notification, NotificationTrigger
from notifications.services import _build_message, send_notification
from specialists.models import Specialist
from tenants.models import Salon
from tests.conftest import make_appointment

pytestmark = pytest.mark.django_db

NOW = dt.datetime(2026, 9, 3, 12, 0, tzinfo=dt.UTC)
START = dt.datetime(2026, 9, 26, 11, 0, tzinfo=dt.UTC)
_slugs = iter(range(1, 100))


def _salon(*, main: str, enabled: list[str], name: dict[str, str]) -> Salon:
    n = next(_slugs)
    return Salon.objects.create(
        name=name,
        slug=f"lang-salon-{n}",
        currency="UAH",
        contact_email=f"owner@lang-salon-{n}.example",
        main_language=main,
        enabled_languages=enabled,
    )


def _cancelled_notification(
    salon: Salon,
    *,
    stored: str,
    service_name: dict[str, str],
    specialist_name: dict[str, str],
    account_language: str | None = None,
    account_salon: Salon | None = None,
    trigger: str = NotificationTrigger.BOOKING_CANCELLED,
) -> Notification:
    """A notification for a customer whose stored language is `stored`. With
    `account_language`, the customer also has a linked Account with that
    language, in `account_salon` (default: the same salon)."""
    with tenant_context(salon.id):
        category = ServiceCategory.objects.create(salon=salon, name={salon.main_language: "Cat"})
        service = Service.objects.create(
            salon=salon,
            category=category,
            name=service_name,
            duration_minutes=60,
            # A Decimal, not a string: make_appointment copies the in-memory
            # price into the appointment, and the email's money lines divide it.
            price=Decimal("500.00"),
        )
        specialist = Specialist.objects.create(salon=salon, name=specialist_name)
        customer = Customer.objects.create(
            salon=salon,
            name="Olena",
            email=f"olena@{salon.slug}.example",
            phone="+380000000001",
            preferred_language=stored,
        )
    if account_language is not None:
        owner = account_salon or salon
        with tenant_context(owner.id):
            Account.objects.create_account(
                salon=owner,
                email=customer.email,
                password="a-strong-passw0rd!",
                role=AccountRole.CLIENT,
                customer=customer,
                language=account_language,
            )
    reminder = trigger == NotificationTrigger.APPOINTMENT_REMINDER
    appointment = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START,
        status=AppointmentStatus.CONFIRMED if reminder else AppointmentStatus.CANCELLED,
    )
    with tenant_context(salon.id):
        return Notification.objects.create(
            salon=salon,
            customer=customer,
            appointment=appointment,
            trigger_type=trigger,
            channel="email",
            dedup_key=f"{trigger}:{appointment.id}",
        )


def _cancelled_email(salon: Salon, **kwargs) -> tuple[str, list[str]]:
    """BOOKING_CANCELLED (see _cancelled_notification): its subject and body
    lines (the body carries the service and specialist names)."""
    notification = _cancelled_notification(salon, **kwargs)
    with tenant_context(salon.id):
        subject, body = _build_message(notification, now=NOW)
    return subject, body.splitlines()


def test_a_stored_language_the_salon_has_not_enabled_gets_the_main_language_texts_and_names():
    salon = _salon(main="uk", enabled=["uk"], name={"uk": "Белла", "en": "Bella"})

    subject, lines = _cancelled_email(
        salon,
        stored="en",
        service_name={"uk": "Манікюр", "en": "Manicure"},
        specialist_name={"uk": "Яна", "en": "Jane"},
    )

    assert subject == "Ваш запис у Белла скасовано"
    assert "Ваш запис скасовано:" in lines
    assert "Послуга: Манікюр" in lines
    assert "Майстер: Яна" in lines


def test_a_name_empty_in_the_email_language_falls_back_to_main_with_a_warning(caplog):
    salon = _salon(main="en", enabled=["en", "uk"], name={"en": "Bella"})

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        subject, lines = _cancelled_email(
            salon,
            stored="uk",
            service_name={"en": "Manicure"},
            specialist_name={"uk": "Яна", "en": "Jane"},
        )

    assert subject == "Ваш запис у Bella скасовано"
    assert "Послуга: Manicure" in lines
    assert "Майстер: Яна" in lines
    messages = [r.getMessage() for r in caplog.records if r.name == "core.i18n"]
    for model in ("tenants.Salon", "catalog.Service"):
        assert any(
            f"salon_id={salon.id}" in m
            and f"model={model}" in m
            and "field=name" in m
            and "requested=uk" in m
            and "main=en" in m
            for m in messages
        ), (model, messages)
    assert not any("model=specialists.Specialist" in m for m in messages)


def test_a_ka_main_salon_with_english_names_sends_an_english_email():
    """No `ka` email texts until the translation step at the end of Stage 20:
    the temporary guard sends English,
    and the names are resolved for English too."""
    salon = _salon(main="ka", enabled=["ka"], name={"ka": "ბელა", "en": "Bella"})

    subject, lines = _cancelled_email(
        salon,
        stored="",
        service_name={"ka": "მანიკური", "en": "Manicure"},
        specialist_name={"ka": "ჯეინი", "en": "Jane"},
    )

    assert subject == "Your booking at Bella is cancelled"
    assert "Service: Manicure" in lines
    assert "Specialist: Jane" in lines


def test_a_ka_main_salon_with_only_ka_names_sends_english_texts_with_ka_names(caplog):
    """The guard makes the texts English; the names, empty in English, fall
    back to the main language (ka) like any field, with a warning."""
    salon = _salon(main="ka", enabled=["ka"], name={"ka": "ბელა"})

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        subject, lines = _cancelled_email(
            salon,
            stored="ka",
            service_name={"ka": "მანიკური"},
            specialist_name={"ka": "ჯეინი"},
        )

    assert subject == "Your booking at ბელა is cancelled"
    assert "Service: მანიკური" in lines
    assert "Specialist: ჯეინი" in lines
    messages = [r.getMessage() for r in caplog.records if r.name == "core.i18n"]
    assert any("requested=en" in m and "main=ka" in m for m in messages), messages


def test_the_same_stored_language_follows_each_salons_own_enabled_languages():
    with_uk = _salon(main="en", enabled=["en", "uk"], name={"en": "A", "uk": "А"})
    without_uk = _salon(main="en", enabled=["en"], name={"en": "B", "uk": "Б"})
    names = {"service_name": {"en": "Cut", "uk": "Стрижка"}, "specialist_name": {"en": "Sam"}}

    subject_a, _lines = _cancelled_email(with_uk, stored="uk", **names)
    subject_b, lines_b = _cancelled_email(without_uk, stored="uk", **names)

    assert subject_a == "Ваш запис у А скасовано"
    assert subject_b == "Your booking at B is cancelled"
    assert "Service: Cut" in lines_b


# --- Stage 18 sub-step 6: the account holder's language ---------------------------

_NAMES = {"service_name": {"en": "Cut", "uk": "Стрижка"}, "specialist_name": {"en": "Sam"}}


def _en_uk_salon() -> Salon:
    return _salon(main="en", enabled=["en", "uk"], name={"en": "Bella", "uk": "Белла"})


def test_an_account_holder_gets_the_account_language_not_the_customers():
    salon = _en_uk_salon()

    subject, _lines = _cancelled_email(salon, stored="en", account_language="uk", **_NAMES)

    assert subject == "Ваш запис у Белла скасовано"


def test_an_account_holder_with_no_language_gets_the_main_language_not_the_customers():
    # Customer.preferred_language is guest-only: an account holder's "" means
    # the salon's main language, even with a language left on the Customer.
    salon = _en_uk_salon()

    subject, _lines = _cancelled_email(salon, stored="uk", account_language="", **_NAMES)

    assert subject == "Your booking at Bella is cancelled"


def test_an_account_language_the_salon_has_not_enabled_gets_the_main_language():
    salon = _salon(main="en", enabled=["en"], name={"en": "Bella", "uk": "Белла"})

    subject, _lines = _cancelled_email(salon, stored="", account_language="uk", **_NAMES)

    assert subject == "Your booking at Bella is cancelled"


def test_a_reminder_sent_to_an_account_holder_uses_the_account_language():
    salon = _en_uk_salon()
    notification = _cancelled_notification(
        salon,
        stored="en",
        account_language="uk",
        trigger=NotificationTrigger.APPOINTMENT_REMINDER,
        **_NAMES,
    )
    channel = MockNotificationChannel()

    with tenant_context(salon.id):
        send_notification(notification_id=notification.id, salon=salon, channel=channel, now=NOW)

    assert len(channel.sent) == 1
    assert channel.sent[0][1].startswith("Нагадування: завтра о ")


def test_an_account_in_another_salon_linked_to_the_customer_is_not_used(other_salon):
    # A mismatched link (possible only through admin edits): the Account is
    # not this salon's account holder, so the guest rule applies.
    salon = _en_uk_salon()

    subject, _lines = _cancelled_email(
        salon, stored="en", account_language="uk", account_salon=other_salon, **_NAMES
    )

    assert subject == "Your booking at Bella is cancelled"


def _send_queries(salon: Salon, **kwargs) -> list[str]:
    notification = _cancelled_notification(salon, stored="uk", **_NAMES, **kwargs)
    channel = MockNotificationChannel()
    with tenant_context(salon.id), CaptureQueriesContext(connection) as queries:
        send_notification(notification_id=notification.id, salon=salon, channel=channel, now=NOW)
    assert len(channel.sent) == 1
    return [query["sql"] for query in queries]


def test_the_account_lookup_costs_no_query_on_the_send_path():
    # The Account is joined into send_notification's one locking query, so
    # no query reads accounts_account on its own: without the join, a guest
    # and an account holder would each pay one lazy `customer.account`
    # lookup, and equal counts alone would not show it.
    guest = _send_queries(_en_uk_salon())
    account_holder = _send_queries(_en_uk_salon(), account_language="uk")

    assert len(account_holder) == len(guest)
    for sql in (*guest, *account_holder):
        assert 'FROM "accounts_account"' not in sql, sql
