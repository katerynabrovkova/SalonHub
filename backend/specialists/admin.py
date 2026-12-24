from django.contrib import admin

from core.admin import (
    PhotoPreviewAdminMixin,
    ProtectedReasonAdminMixin,
    SalonScopedAdmin,
    TenantBoundModelForm,
)
from core.i18n import resolve_display_name
from specialists.hours import outside_opening_hours_messages, saved_opening_hours
from specialists.models import Specialist, SpecialistService, TimeOff, WorkingHours


class SpecialistForm(TenantBoundModelForm):
    """Hours of an inactive specialist may lie outside the salon's opening
    hours, so they are checked when the specialist becomes active again
    (docs/DECISIONS.md § Scheduling, "Salon opening hours are content only")."""

    def _post_clean(self) -> None:
        super()._post_clean()
        specialist = self.instance
        # Never on the add page, where the box is ticked from the start.
        reactivated = "is_active" in self.changed_data and specialist.is_active
        if self.errors or not reactivated:
            return
        rows = (
            WorkingHours.unscoped_objects.filter(specialist=specialist)
            .select_related("specialist__salon")
            .order_by("day_of_week", "start_time", "id")
        )
        messages = outside_opening_hours_messages(rows, saved_opening_hours(specialist.salon_id))
        for message in messages:
            self.add_error("is_active", message)


@admin.register(Specialist)
class SpecialistAdmin(PhotoPreviewAdminMixin, ProtectedReasonAdminMixin, SalonScopedAdmin):
    form = SpecialistForm
    list_display = ("salon", "resolved_name")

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


class WorkingHoursForm(TenantBoundModelForm):
    """An active specialist's hours must lie inside the salon's opening hours
    (docs/DECISIONS.md § Scheduling, "Salon opening hours are content only")."""

    def _post_clean(self) -> None:
        super()._post_clean()
        row = self.instance
        # A wrong field has its own error, and saving an unchanged row changes nothing.
        if self.errors or not self.changed_data or not row.specialist.is_active:
            return
        for message in outside_opening_hours_messages([row], saved_opening_hours(row.salon_id)):
            self.add_error(None, message)


@admin.register(WorkingHours)
class WorkingHoursAdmin(SalonScopedAdmin):
    form = WorkingHoursForm
    list_display = ("salon", "specialist", "day_of_week", "start_time", "end_time")


@admin.register(TimeOff)
class TimeOffAdmin(SalonScopedAdmin):
    list_display = ("salon", "specialist", "start_datetime", "end_datetime", "reason")
