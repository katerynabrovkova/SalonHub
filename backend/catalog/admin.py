from django.contrib import admin

from catalog.models import Service, ServiceCategory
from core.admin import ProtectedReasonAdminMixin, SalonScopedAdmin
from core.i18n import resolve_display_name


@admin.register(ServiceCategory)
class ServiceCategoryAdmin(SalonScopedAdmin):
    list_display = ("salon", "resolved_name", "ordering")

    @admin.display(description="name")
    def resolved_name(self, obj: ServiceCategory) -> str:
        # The operator display order: uk, ru, en, then the row's own salon's
        # main language; "" when all are empty (docs/DECISIONS.md §
        # Localization (content), "Django admin display").
        # No admin_order_field: a {lang: string} dict is not an ORDER BY key.
        return resolve_display_name(obj.name, "", salon_main_language=obj.salon_main_language)


@admin.register(Service)
class ServiceAdmin(ProtectedReasonAdminMixin, SalonScopedAdmin):
    list_display = (
        "salon",
        "resolved_name",
        "category",
        "duration_minutes",
        "price",
        "buffer_minutes",
    )

    @admin.display(description="name")
    def resolved_name(self, obj: Service) -> str:
        return resolve_display_name(obj.name, "", salon_main_language=obj.salon_main_language)
