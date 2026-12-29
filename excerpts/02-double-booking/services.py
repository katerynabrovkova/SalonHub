# Original path: backend/booking/services.py
# ...


def _has_overlapping_active_appointment(
    *, specialist: Specialist, start_datetime: dt.datetime, blocked_until: dt.datetime
) -> bool:
    """
    Narrow re-check mirroring the exclusion constraint's own condition
    (booking/models.py's `appointment_no_overlapping_active_bookings`) — not
    a re-run of the scheduling engine.
    """
    return Appointment.objects.filter(
        specialist=specialist,
        status__in=ACTIVE_APPOINTMENT_STATUSES,
        start_datetime__lt=blocked_until,
        blocked_until__gt=start_datetime,
    ).exists()


def create_appointment(
    *,
    salon: Salon,
    specialist: Specialist,
    service: Service,
    customer: Customer,
    start_datetime: dt.datetime,
    now: dt.datetime,
    source: AppointmentSource = AppointmentSource.DIRECT,
) -> Appointment:
    """
    Locks the specialist, waiting if another transaction holds that row, and only then reads
    and checks everything the booking depends on. The `specialist`, `service`
    and `salon` arguments may have been loaded before that wait, so they only
    say which rows to read; what is checked and stored is the current state.

    Raises, checked in this order:

    - SlotNotOfferedError when the specialist or the service no longer exists,
      or the service is no longer active;
    - SpecialistDoesNotOfferServiceError when no SpecialistService row links
      the specialist to the service: the engine does not check the link, and
      an unlinked pair must not look like a slot that could be retried;
    - SlotUnavailableError when an active appointment holds the time (the
      exclusion constraint stays the final guard at the insert);
    - SlotNotOfferedError when the engine does not offer `start_datetime`.

    `source` is stored as given; it is analytics only and never affects
    money or access.
    """
    if specialist.salon_id != salon.id or service.salon_id != salon.id:
        raise ValueError(
            f"Specialist {specialist.id} and service {service.id} must belong to salon {salon.id}."
        )

    with transaction.atomic():
        # No join here: after a wait PostgreSQL returns the locked row as it is
        # now, but rows joined to it as they were before the wait.
        locked_specialist = (
            Specialist.objects.select_for_update(no_key=True).filter(pk=specialist.pk).first()
        )
        # One query, so one snapshot: price and currency always belong
        # together. Between two queries another transaction could commit.
        current_service = (
            Service.objects.select_related("salon").filter(pk=service.pk, is_active=True).first()
        )
        if locked_specialist is None or current_service is None:
            logger.warning(
                "create_appointment: specialist or service gone (specialist_id=%s, service_id=%s)",
                specialist.pk,
                service.pk,
            )
            raise SlotNotOfferedError()
        specialist, service, salon = locked_specialist, current_service, current_service.salon

        if not specialist_offers_service(specialist, service):
            raise SpecialistDoesNotOfferServiceError()

        end_datetime = start_datetime + dt.timedelta(minutes=service.duration_minutes)
        blocked_until = end_datetime + dt.timedelta(minutes=service.buffer_minutes)

        # Before is_start_offered, which also leaves out taken times: the other
        # way round a taken slot would be reported as never offered.
        if _has_overlapping_active_appointment(
            specialist=specialist, start_datetime=start_datetime, blocked_until=blocked_until
        ):
            raise SlotUnavailableError()

        if not is_start_offered(
            salon=salon, service=service, specialist=specialist, start=start_datetime, now=now
        ):
            logger.warning(
                "create_appointment: slot not offered (specialist_id=%s, start_datetime=%s)",
                specialist.id,
                start_datetime.isoformat(),
            )
            raise SlotNotOfferedError()

        try:
            return Appointment.objects.create(
                salon=salon,
                customer=customer,
                specialist=specialist,
                service=service,
                start_datetime=start_datetime,
                end_datetime=end_datetime,
                blocked_until=blocked_until,
                service_price_at_booking=service.price,
                deposit_percentage_at_booking=salon.deposit_percentage,
                currency_at_booking=salon.currency,
                hold_expires_at=now + SLOT_HOLD_DURATION,
                status=AppointmentStatus.PENDING_PAYMENT,
                source=source,
            )
        except IntegrityError as exc:
            if isinstance(exc.__cause__, psycopg.errors.ExclusionViolation):
                raise SlotUnavailableError() from exc
            raise


# ...
