import datetime as dt
from urllib.parse import urlsplit

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from accounts.models import Account, AccountRole, Customer, User
from ai_assistant import session_store
from booking.constants import SLOT_HOLD_DURATION
from booking.models import Appointment, AppointmentStatus
from catalog.models import Service, ServiceCategory
from core.tenancy import tenant_context
from specialists.models import Specialist, SpecialistService, TimeOff, WorkingHours
from tenants.models import FAQ_ITEMS_MAX_ACTIVE, FAQItem, Salon


@pytest.fixture(autouse=True)
def _celery_eager(settings):
    """
    Runs @shared_task calls inline instead of dispatching to a real worker —
    .delay()/.apply_async() still go through Celery's own machinery, so this
    doesn't hide a view that forgot to enqueue at all (docs/DECISIONS.md §
    Stage 3 decisions). Combined with pytest-django's automatic EMAIL_BACKEND
    override to locmem, sent mail lands in django.core.mail.outbox.
    """
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.CELERY_TASK_EAGER_PROPAGATES = True


@pytest.fixture(autouse=True)
def _clear_cache():
    """DRF throttling counts requests in the Django cache (real Redis here,
    same as dev/prod) — clear it so one test's throttle counter can't leak
    into the next."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def _assistant_mock_provider(settings):
    """The mock provider and no OpenAI key, whatever the developer's .env
    says, so no test depends on it or can reach the real OpenAI provider.
    Tests that need the openai provider set it explicitly, after this
    fixture has run."""
    settings.ASSISTANT_PROVIDER = "mock"
    settings.ASSISTANT_OPENAI_API_KEY = ""


TEST_MEDIA_URL = "http://media.test/media/"


@pytest.fixture(autouse=True)
def _media_storage(settings, tmp_path):
    """Every test writes media under its own tmp_path, never into
    backend/media, and sees a fixed absolute MEDIA_URL whatever the
    developer's .env says (docs/DECISIONS.md § Salon onboarding, "Photo
    storage and processing")."""
    settings.MEDIA_ROOT = str(tmp_path / "media")
    settings.MEDIA_URL = TEST_MEDIA_URL


ASSISTANT_TEST_REDIS_DB = 15


@pytest.fixture(autouse=True)
def _assistant_redis(settings):
    """Points the assistant session store at Redis DB 15 and flushes only
    that DB, so a test run never wipes live dev sessions in DB 3
    (docs/DECISIONS.md § "Sub-step 5 details")."""
    url = urlsplit(settings.ASSISTANT_REDIS_URL)
    settings.ASSISTANT_REDIS_URL = url._replace(path=f"/{ASSISTANT_TEST_REDIS_DB}").geturl()
    client = session_store._client()
    client.flushdb()
    yield client
    client.flushdb()


@pytest.fixture
def salon(db):
    return Salon.objects.create(
        name={"en": "Bella Demo Salon"},
        slug="bella-demo",
        currency="UAH",
        contact_email="owner@bella-demo.example",
        main_language="en",
        enabled_languages=["en"],
    )


@pytest.fixture
def other_salon(db):
    return Salon.objects.create(
        name={"en": "Other Salon"},
        slug="other-salon",
        currency="UAH",
        contact_email="owner@other-salon.example",
        main_language="en",
        enabled_languages=["en"],
    )


@pytest.fixture
def service_category(salon):
    with tenant_context(salon.id):
        return ServiceCategory.objects.create(salon=salon, name={"en": "Nails"})


@pytest.fixture
def service(salon, service_category):
    with tenant_context(salon.id):
        return Service.objects.create(
            salon=salon,
            category=service_category,
            name={"en": "Manicure"},
            duration_minutes=60,
            price="500.00",
            buffer_minutes=15,
        )


@pytest.fixture
def specialist(request, salon):
    """
    When the test also uses the default `service` fixture, linked to it via
    SpecialistService, as in a real salon where a specialist performs the
    service they are booked for. Without `service` no service row is
    created here, so tests that build their own services keep exactly the
    rows they create. A test that needs an unlinked pair creates its own
    specialist.
    """
    with tenant_context(salon.id):
        specialist = Specialist.objects.create(salon=salon, name={"en": "Jane"})
    if "service" in request.fixturenames:
        service = request.getfixturevalue("service")
        with tenant_context(salon.id):
            SpecialistService.objects.create(salon=salon, specialist=specialist, service=service)
    return specialist


@pytest.fixture
def customer(salon):
    with tenant_context(salon.id):
        return Customer.objects.create(
            salon=salon, name="Alice", email="alice@example.com", phone="+10000000000"
        )


@pytest.fixture
def admin_account(salon):
    """A per-salon back-office login: an Account with role=admin at `salon`
    (docs/DECISIONS.md § Stage 3-R decisions). Replaces the pre-3-R
    User + SalonStaff pairing that IsSalonStaff used to check."""
    with tenant_context(salon.id):
        return Account.objects.create_account(
            salon=salon,
            email="admin@example.com",
            password="a-strong-passw0rd!",
            role=AccountRole.ADMIN,
        )


@pytest.fixture
def other_salon_admin_account(other_salon):
    with tenant_context(other_salon.id):
        return Account.objects.create_account(
            salon=other_salon,
            email="other-admin@example.com",
            password="a-strong-passw0rd!",
            role=AccountRole.ADMIN,
        )


@pytest.fixture
def superuser(db):
    """Platform-operator Django `/admin/` login (is_staff/is_superuser). The
    cross-tenant exception (docs/DECISIONS.md § Stage 3-R decisions,
    "deliberate exception") — distinct from a per-salon `admin_account`."""
    return User.objects.create_superuser(
        email="superuser@example.com", password="a-strong-passw0rd!"
    )


def make_working_hours(
    *,
    salon: Salon,
    specialist: Specialist,
    day_of_week: int,
    start_time: dt.time,
    end_time: dt.time,
) -> WorkingHours:
    with tenant_context(salon.id):
        return WorkingHours.objects.create(
            salon=salon,
            specialist=specialist,
            day_of_week=day_of_week,
            start_time=start_time,
            end_time=end_time,
        )


def make_time_off(
    *,
    salon: Salon,
    specialist: Specialist,
    start_datetime: dt.datetime,
    end_datetime: dt.datetime,
    reason: str = "",
) -> TimeOff:
    with tenant_context(salon.id):
        return TimeOff.objects.create(
            salon=salon,
            specialist=specialist,
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            reason=reason,
        )


def make_appointment(
    *,
    salon: Salon,
    customer: Customer,
    specialist: Specialist,
    service: Service,
    start: dt.datetime,
    status: str = AppointmentStatus.CONFIRMED,
    hold_expires_at: dt.datetime | None = None,
) -> Appointment:
    end = start + dt.timedelta(minutes=service.duration_minutes)
    blocked_until = end + dt.timedelta(minutes=service.buffer_minutes)
    # hold_expires_at is NOT NULL on every row regardless of status — a
    # CONFIRMED appointment still carries the value it got at birth in
    # PENDING_PAYMENT, just stale and unread past that point.
    if hold_expires_at is None:
        hold_expires_at = timezone.now() + SLOT_HOLD_DURATION
    with tenant_context(salon.id):
        return Appointment.objects.create(
            salon=salon,
            customer=customer,
            specialist=specialist,
            service=service,
            start_datetime=start,
            end_datetime=end,
            blocked_until=blocked_until,
            service_price_at_booking=service.price,
            deposit_percentage_at_booking=salon.deposit_percentage,
            currency_at_booking=salon.currency,
            hold_expires_at=hold_expires_at,
            status=status,
        )


def enable_uk(salon: Salon) -> None:
    """A `?lang=uk` read needs `uk` enabled: a language the salon has not
    enabled is answered as the main language (docs/DECISIONS.md §
    Localization (content), "Request language"). The shared `salon`
    fixture is `en` / `[en]`; this keeps `en` as the main language."""
    salon.enabled_languages = ["en", "uk"]
    salon.save(update_fields=["enabled_languages"])


def serializer_context(salon: Salon, lang: str | None = None) -> dict[str, Request]:
    """
    A serializer context for building a read serializer by hand: a DRF
    Request carrying `request.salon`, as TenantResolutionMiddleware sets it
    for /api/v1/salons/<slug>/... requests, and `?lang=` when given. The
    translated fields resolve with that salon's languages
    (docs/DECISIONS.md § Localization (content), "Read API").
    """
    query = "" if lang is None else f"?lang={lang}"
    django_request = APIRequestFactory().get(f"/api/v1/salons/{salon.slug}/{query}")
    django_request.salon = salon  # type: ignore[attr-defined]
    return {"request": Request(django_request)}


def make_active_faq_items(salon: Salon, count: int = FAQ_ITEMS_MAX_ACTIVE) -> list[FAQItem]:
    """`count` active FAQ items for `salon` in one INSERT (defaults to the cap)."""
    return FAQItem.unscoped_objects.bulk_create(
        FAQItem(salon=salon, question=f"Question {i}?", answer=f"Answer {i}.") for i in range(count)
    )
