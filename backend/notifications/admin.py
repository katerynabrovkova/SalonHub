from django.contrib import admin

from core.admin import ReadOnlySalonScopedAdmin
from notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(ReadOnlySalonScopedAdmin):
    """Read-only: status drives the dedup/idempotency machinery (Stage 9)."""

    list_display = ("salon", "trigger_type", "channel", "status", "sent_at")
    list_filter = (*ReadOnlySalonScopedAdmin.list_filter, "trigger_type", "channel", "status")
