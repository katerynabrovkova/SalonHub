"""
Stage 18 sub-step 3b: the email language and the names in an email
(docs/DECISIONS.md § Localization (content): "Email language", "Request
language", "Fallback per field", "Temporary English guard for emails and
dates").

- The email language is the customer's stored language when the salon has
  enabled it, otherwise the salon's main language.
- The texts, dates and names all use that one resolved language; a name
  empty in it falls back to the main language with a warning.
- Until step 7, a resolved language with no email texts (ka, ru) is sent in
  English; the names are then resolved for English, falling back to the main
  language like any field.

Messages are built with `_build_message` directly, like
test_notifications_send_service.py.
"""

import datetime as dt
import logging
from decimal import Decimal

import pytest

from accounts.models import Customer
from booking.models import AppointmentStatus
from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from notifications.models import Notification, NotificationTrigger
from notifications.services import _build_message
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


def _cancelled_email(
    salon: Salon,
    *,
    stored: str,
    service_name: dict[str, str],
    specialist_name: dict[str, str],
) -> tuple[str, list[str]]:
    """BOOKING_CANCELLED for a customer whose stored language is `stored`:
    its subject and body lines (the body carries the service and specialist
    names)."""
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
    appointment = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START,
        status=AppointmentStatus.CANCELLED,
    )
    with tenant_context(salon.id):
        notification = Notification.objects.create(
            salon=salon,
            customer=customer,
            appointment=appointment,
            trigger_type=NotificationTrigger.BOOKING_CANCELLED,
            channel="email",
            dedup_key=f"cancelled:{appointment.id}",
        )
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
    """No `ka` email texts until step 7: the temporary guard sends English,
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
