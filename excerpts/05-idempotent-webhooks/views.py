# Original path: backend/payments/views.py
# ...


class PaymentWebhookView(PublicEndpointMixin, APIView):
    """
    POST /api/v1/webhooks/payments/ — a top-level route outside
    /api/v1/salons/<slug>/: the provider has no notion of a salon slug.
    AllowAny; the real gate is verify_signature, not tenant or user auth.
    """

    permission_classes = [AllowAny]
    # ...

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        # ...

        should_initiate_refund = False
        with tenant_context(payment.salon_id):
            # ...

            # Record the ledger row, lock, recheck under the lock, and
            # transition — all in one short atomic() block. Deliberately
            # CLOSED before any call to initiate_refund below, so no row lock
            # is held during its network call.
            with transaction.atomic():
                # First, before any lock: a second copy of the event that
                # arrives now waits here for the first one. If that commits,
                # the copy is a duplicate; if it rolls back, its row is gone
                # and the copy is processed.
                _, is_new_event = ProcessedWebhookEvent.objects.get_or_create(
                    provider_event_id=event_id
                )
                if not is_new_event:
                    return Response(status=status.HTTP_200_OK)

                if event_type in (_PAYMENT_SUCCEEDED, _PAYMENT_FAILED):
                    # Appointment before Payment: the parent-before-child
                    # lock order cancel_appointment also follows, so a
                    # concurrent cancel and payment webhook cannot deadlock.
                    appointment_row = Appointment.objects.select_for_update().get(
                        pk=payment.appointment_id
                    )
                payment_row = Payment.objects.select_for_update().get(pk=payment.pk)

                if event_type == _PAYMENT_SUCCEEDED:
                    if payment_row.status == PaymentStatus.PENDING:
                        payment_row.status = PaymentStatus.SUCCEEDED
                        payment_row.save(update_fields=["status"])

                        if appointment_row.status == AppointmentStatus.PENDING_PAYMENT:
                            appointment_row.status = AppointmentStatus.CONFIRMED
                            appointment_row.save(update_fields=["status"])
                            # BOOKING_CONFIRMED only: it already says the
                            # deposit is paid, so PAYMENT_SUCCEEDED is not
                            # sent.
                            record_and_dispatch_notification(
                                salon=salon,
                                trigger_type=NotificationTrigger.BOOKING_CONFIRMED,
                                appointment=appointment_row,
                                dedup_key=(f"booking_confirmed:appointment:{appointment_row.pk}"),
                            )
                        elif appointment_row.status in (
                            AppointmentStatus.EXPIRED,
                            AppointmentStatus.CANCELLED,
                        ):
                            # The slot was already released. Do not resurrect
                            # it to CONFIRMED —
                            # the payment still succeeded, so it's settled
                            # to SUCCEEDED above, and refunded once this
                            # transaction commits and releases its lock. The
                            # decision is persisted here, in the transaction
                            # of the ledger row above, so it commits with it.
                            payment_row.refund_due = True
                            payment_row.save(update_fields=["refund_due"])
                            should_initiate_refund = True
                            # The refund email is recorded in this same
                            # transaction, so it commits with the refund
                            # decision or not at all.
                            record_and_dispatch_notification(
                                salon=salon,
                                trigger_type=NotificationTrigger.LATE_PAYMENT_REFUNDED,
                                appointment=appointment_row,
                                dedup_key=f"late_payment_refunded:payment:{payment_row.pk}",
                            )
                    # ...

                elif event_type == _PAYMENT_FAILED:
                    if payment_row.status == PaymentStatus.PENDING:
                        payment_row.status = PaymentStatus.FAILED
                        payment_row.save(update_fields=["status"])
                        # Sent only while the appointment still waits for
                        # payment: an
                        # expired or cancelled appointment's customer
                        # already has that email, and "we are still holding
                        # this time" would be false.
                        if appointment_row.status == AppointmentStatus.PENDING_PAYMENT:
                            record_and_dispatch_notification(
                                salon=salon,
                                trigger_type=NotificationTrigger.PAYMENT_FAILED,
                                appointment=appointment_row,
                                dedup_key=(
                                    f"payment_failed:payment:{payment_row.pk}:"
                                    f"{payment_row.provider_reference_id}"
                                ),
                            )
                    # ...

                elif event_type == _REFUND_SUCCEEDED:
                    if payment_row.status == PaymentStatus.REFUND_PENDING:
                        payment_row.status = PaymentStatus.REFUNDED
                        payment_row.save(update_fields=["status"])
                    # ...

            if should_initiate_refund:
                initiate_refund(payment_id=payment_row.id, salon=salon, provider=provider, now=now)

        return Response(status=status.HTTP_200_OK)
