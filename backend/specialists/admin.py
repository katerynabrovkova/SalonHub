from django.contrib import admin

from core.admin import SalonScopedAdmin
from core.i18n import resolve_display_name
from specialists.models import Specialist, SpecialistService, TimeOff, WorkingHours


@admin.register(Specialist)
class SpecialistAdmin(SalonScopedAdmin):
    list_display = ("salon", "resolved_name")
    # Photos change only through the photo pipeline (docs/DECISIONS.md §
    # Salon onboarding, "Photo storage and processing"), never through an
    # admin form: an upload through the field raises. Left out of the form
    # until they are shown read-only with a preview.
    exclude = ("photo", "photo_focus_x", "photo_focus_y", "photo_source_sha256")

    @admin.display(description="name")
    def resolved_name(self, obj: Specialist) -> str:
        # The operator display order: uk, ru, en, then the row's own salon's
        # main language; "" when all are empty (docs/DECISIONS.md §
        # Localization (content), "Django admin display").
        # No admin_order_field: a {lang: string} dict is not an ORDER BY key.
        return resolve_display_name(obj.name, "", salon_main_language=obj.salon_main_language)


@admin.register(SpecialistService)
class SpecialistServiceAdmin(SalonScopedAdmin):
    list_display = ("salon", "specialist", "service")


@admin.register(WorkingHours)
class WorkingHoursAdmin(SalonScopedAdmin):
    list_display = ("salon", "specialist", "day_of_week", "start_time", "end_time")


@admin.register(TimeOff)
class TimeOffAdmin(SalonScopedAdmin):
    list_display = ("salon", "specialist", "start_datetime", "end_datetime", "reason")
