# Original path: backend/payments/models.py
# ...


class ProcessedWebhookEvent(models.Model):
    """
    Idempotency ledger for inbound payment-provider webhooks.
    Not a TenantScopedModel: an event arrives
    before we know which salon its payment belongs to.
    """

    provider_event_id = models.CharField(max_length=255, unique=True)
    processed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.provider_event_id
