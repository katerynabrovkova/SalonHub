# Original path: backend/tests/test_payments_webhook.py
# ...

# Both copies are being handled at once, each on a database connection of its
# own. The first copy is stopped after its ledger INSERT and before its commit;
# the second is let in, and PostgreSQL is asked whether it really waits for the
# first.

_LEDGER_INSERT = 'INSERT INTO "payments_processedwebhookevent"'


def _deliver(body: dict[str, str]) -> tuple[int, Any]:
    """One copy, as the provider sends it: the status and the body it gets."""
    client = APIClient(raise_request_exception=False)
    response = client.post(_webhook_url(), body, format="json", HTTP_X_SIGNATURE="sig")
    return response.status_code, response.data


def _deliver_two_at_once(
    sessions: Sessions,
    salon: Salon,
    pause: Pause,
    body: dict[str, str],
    *,
    first_fails: bool = False,
) -> tuple[tuple[int, Any], tuple[int, Any], str | None]:
    """Both answers, and the statement on which the second copy waited for the
    first (None if it never did). With `first_fails` the first copy breaks off
    before its commit, so everything it wrote is rolled back."""
    first, second = sessions.open(salon), sessions.open(salon)

    def hold(execute: Any, sql: str, *arguments: Any) -> Any:
        result = execute(sql, *arguments)
        if sql.startswith(_LEDGER_INSERT):
            pause()
            if first_fails:
                raise RuntimeError("simulated failure before the commit")
        return result

    def deliver_and_hold() -> tuple[int, Any]:
        with connection.execute_wrapper(hold):
            return _deliver(body)

    first.start(deliver_and_hold)
    pause.wait()
    second.start(lambda: _deliver(body))
    waited_on = second.waits_for(first)
    pause.go()
    return first.result(), second.result(), waited_on


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The ids of the notifications whose email was queued, in place of sending."""
    ids: list[int] = []
    monkeypatch.setattr(
        send_notification_task,
        "delay",
        lambda notification_id, salon_id: ids.append(notification_id),
    )
    return ids


def _recorded(salon: Salon) -> list[tuple[int, str]]:
    with tenant_context(salon.id):
        return list(Notification.objects.order_by("pk").values_list("pk", "trigger_type"))


def _statuses(salon: Salon, payment: Payment) -> tuple[str, str]:
    """Of the payment and of its appointment, as committed."""
    with tenant_context(salon.id):
        row = Payment.objects.select_related("appointment").get(pk=payment.pk)
        return row.status, row.appointment.status


@two_connections
def test_simultaneous_copies_of_a_success_both_get_200_and_confirm_once(
    sessions, pause, queued, salon, specialist, service, customer, monkeypatch
):
    monkeypatch.setattr(PaymentWebhookView, "provider_class", _FakeProvider)
    appt = _make_pending_appointment(salon, specialist, service, customer)
    payment = _make_payment(
        salon, appt, status=PaymentStatus.PENDING, provider_reference_id="ref_16"
    )

    first, second, waited_on = _deliver_two_at_once(
        sessions,
        salon,
        pause,
        {
            "event_id": "evt_16",
            "event_type": "payment_succeeded",
            "provider_reference_id": "ref_16",
        },
    )

    assert _statuses(salon, payment) == (PaymentStatus.SUCCEEDED, AppointmentStatus.CONFIRMED)
    recorded = _recorded(salon)
    assert [trigger for _, trigger in recorded] == [NotificationTrigger.BOOKING_CONFIRMED]
    assert queued == [pk for pk, _ in recorded]
    assert ProcessedWebhookEvent.objects.filter(provider_event_id="evt_16").count() == 1
    assert waited_on is not None
    assert [first, second] == [(200, None), (200, None)]


@two_connections
def test_simultaneous_copies_of_a_late_success_both_get_200_and_refund_once(
    sessions, pause, queued, salon, specialist, service, customer, monkeypatch
):
    monkeypatch.setattr(PaymentWebhookView, "provider_class", _FakeProvider)
    appt = _make_expired_appointment(salon, specialist, service, customer)
    payment = _make_payment(
        salon, appt, status=PaymentStatus.PENDING, provider_reference_id="ref_17"
    )

    first, second, waited_on = _deliver_two_at_once(
        sessions,
        salon,
        pause,
        {
            "event_id": "evt_17",
            "event_type": "payment_succeeded",
            "provider_reference_id": "ref_17",
        },
    )

    assert _FakeProvider.calls == [{"provider_reference_id": "ref_17", "reference": str(appt.id)}]
    assert _statuses(salon, payment) == (PaymentStatus.REFUND_PENDING, AppointmentStatus.EXPIRED)
    recorded = _recorded(salon)
    assert [trigger for _, trigger in recorded] == [NotificationTrigger.LATE_PAYMENT_REFUNDED]
    assert queued == [pk for pk, _ in recorded]
    assert ProcessedWebhookEvent.objects.filter(provider_event_id="evt_17").count() == 1
    assert waited_on is not None
    assert [first, second] == [(200, None), (200, None)]


@two_connections
@pytest.mark.parametrize(
    ("event_type", "before", "after", "triggers"),
    [
        pytest.param(
            "payment_failed",
            (PaymentStatus.PENDING, AppointmentStatus.PENDING_PAYMENT),
            (PaymentStatus.FAILED, AppointmentStatus.PENDING_PAYMENT),
            [NotificationTrigger.PAYMENT_FAILED],
            id="payment_failed",
        ),
        pytest.param(
            "refund_succeeded",
            (PaymentStatus.REFUND_PENDING, AppointmentStatus.CANCELLED),
            (PaymentStatus.REFUNDED, AppointmentStatus.CANCELLED),
            [],
            id="refund_succeeded",
        ),
    ],
)
def test_simultaneous_copies_of_the_other_events_both_get_200(
    sessions,
    pause,
    queued,
    salon,
    specialist,
    service,
    customer,
    monkeypatch,
    event_type,
    before,
    after,
    triggers,
):
    """refund_succeeded locks only the Payment, the other events the
    Appointment first."""
    monkeypatch.setattr(PaymentWebhookView, "provider_class", _FakeProvider)
    payment_status, appointment_status = before
    appt = make_appointment(
        salon=salon,
        customer=customer,
        specialist=specialist,
        service=service,
        start=START,
        status=appointment_status,
    )
    payment = _make_payment(salon, appt, status=payment_status, provider_reference_id="ref_18")

    first, second, waited_on = _deliver_two_at_once(
        sessions,
        salon,
        pause,
        {"event_id": "evt_18", "event_type": event_type, "provider_reference_id": "ref_18"},
    )

    assert _statuses(salon, payment) == after
    recorded = _recorded(salon)
    assert [trigger for _, trigger in recorded] == triggers
    assert queued == [pk for pk, _ in recorded]
    assert ProcessedWebhookEvent.objects.filter(provider_event_id="evt_18").count() == 1
    assert waited_on is not None
    assert [first, second] == [(200, None), (200, None)]


@two_connections
def test_waiting_copy_is_processed_when_the_first_copy_rolls_back(
    sessions, pause, queued, salon, specialist, service, customer, monkeypatch
):
    """Guard: a copy that waited is a duplicate only if the first one was
    committed. A 200 without processing it would tell the provider that the
    payment is recorded when it is not."""
    monkeypatch.setattr(PaymentWebhookView, "provider_class", _FakeProvider)
    appt = _make_pending_appointment(salon, specialist, service, customer)
    payment = _make_payment(
        salon, appt, status=PaymentStatus.PENDING, provider_reference_id="ref_19"
    )

    first, second, waited_on = _deliver_two_at_once(
        sessions,
        salon,
        pause,
        {
            "event_id": "evt_19",
            "event_type": "payment_succeeded",
            "provider_reference_id": "ref_19",
        },
        first_fails=True,
    )

    assert first[0] == 500
    assert _statuses(salon, payment) == (PaymentStatus.SUCCEEDED, AppointmentStatus.CONFIRMED)
    recorded = _recorded(salon)
    assert [trigger for _, trigger in recorded] == [NotificationTrigger.BOOKING_CONFIRMED]
    assert queued == [pk for pk, _ in recorded]
    assert ProcessedWebhookEvent.objects.filter(provider_event_id="evt_19").count() == 1
    assert waited_on is not None
    assert second == (200, None)
