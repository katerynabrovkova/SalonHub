from django.contrib import admin

from core.admin import SalonScopedAdmin
from core.i18n import resolve_display_name
from tenants.models import FAQItem, Salon


@admin.register(Salon)
class SalonAdmin(admin.ModelAdmin):
    list_display = ("resolved_name", "slug", "is_active", "timezone")
    list_filter = ("is_active",)

    @admin.display(description="name")
    def resolved_name(self, obj: Salon) -> str:
        # The operator display order: uk, ru, en, then this salon's own main
        # language; "" when all are empty (docs/DECISIONS.md § Localization
        # (content), "Django admin display").
        # No admin_order_field: a {lang: string} dict is not an ORDER BY key.
        return resolve_display_name(obj.name, "", salon_main_language=lambda: obj.main_language)


@admin.register(FAQItem)
class FAQItemAdmin(SalonScopedAdmin):
    list_display = ("salon", "question", "ordering", "is_active")
    list_filter = ("salon", "is_active")
