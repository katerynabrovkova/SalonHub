from typing import Any

from django import forms
from django.contrib import admin
from django.forms.models import BaseInlineFormSet
from django.http import HttpRequest

from core.admin import PhotoPreviewAdminMixin, SalonScopedAdmin, TenantBoundModelForm
from core.i18n import resolve_display_name
from core.models import DayOfWeek
from core.tenancy import tenant_context
from core.validators import valid_timezones
from specialists.hours import Interval, outside_opening_hours_messages, saved_opening_hours
from specialists.models import WorkingHours
from tenants.models import (
    OPENING_HOURS_DUPLICATE_WEEKDAY_MESSAGE,
    FAQItem,
    OpeningHours,
    Salon,
)


def _timezone_choices() -> list[tuple[str, list[tuple[str, str]]]]:
    """The valid zones grouped by area (one optgroup each), both sorted."""
    zones = sorted(valid_timezones())
    areas = sorted({zone.split("/", 1)[0] for zone in zones})
    return [
        (area, [(zone, zone) for zone in zones if zone.split("/", 1)[0] == area]) for area in areas
    ]


class SalonAdminForm(forms.ModelForm):
    # A dropdown of the valid zones grouped by area (docs/DECISIONS.md
    # § Django admin, § Timezone); the model field's validator still runs on
    # save.
    timezone = forms.ChoiceField(choices=_timezone_choices)

    class Meta:
        model = Salon
        # SalonAdmin's fieldsets decide which fields the page shows; a shorter
        # list here would hide fields from the admin page.
        fields = "__all__"  # noqa: DJ007


class OpeningHoursFormSet(BaseInlineFormSet):
    """Django builds each row's hidden `id` field from the model's default
    manager (BaseModelFormSet.add_fields), which raises with no tenant bound.
    Bound to the parent salon here, that queryset only holds this salon's
    rows, so a posted id of another salon's row gets a visible "Select a
    valid choice" error (unless the row is ticked for deletion: Django drops
    the errors of a deleted row). Another salon's row is never edited or
    deleted either way: Django resolves a row's instance through the
    formset's own queryset, already narrowed to the parent, and skips a row
    it can't find. The add page has no saved salon yet: a sentinel id gives
    an empty queryset, and there are no rows to edit."""

    def add_fields(self, form: Any, index: Any) -> None:
        salon_id = self.instance.pk if self.instance.pk is not None else -1
        with tenant_context(salon_id):
            super().add_fields(form, index)

    def clean(self) -> None:
        """Every active specialist's hours must lie inside the new opening
        hours, on the weekdays this save changes (docs/DECISIONS.md
        § Scheduling, "Salon opening hours are content only")."""
        super().clean()
        # A new salon has no specialists; a wrong row has its own error.
        if self.instance.pk is None or any(self.errors):
            return
        before = saved_opening_hours(self.instance.pk)
        after = self._opening_hours_after_save()
        # Without saved hours the rule did not apply, so every day is new.
        changed = {day for day in DayOfWeek if not before or before.get(day) != after.get(day)}
        rows = (
            WorkingHours.unscoped_objects.filter(
                salon_id=self.instance.pk, specialist__is_active=True, day_of_week__in=changed
            )
            .select_related("specialist__salon")
            .order_by("specialist__created_at", "specialist_id", "day_of_week", "start_time", "id")
        )
        messages = outside_opening_hours_messages(rows, after)
        if messages:
            raise forms.ValidationError(messages)

    def _opening_hours_after_save(self) -> dict[int, Interval]:
        """From the saved rows, so a row the page did not show still counts."""
        saved = OpeningHours.unscoped_objects.filter(salon_id=self.instance.pk)
        rows = {row.pk: row for row in saved}
        for form in self.initial_forms:
            if form in self.deleted_forms:
                rows.pop(form.instance.pk, None)
            else:
                rows[form.instance.pk] = form.instance
        added = [
            form.instance
            for form in self.extra_forms
            if form.has_changed() and form not in self.deleted_forms
        ]
        return {row.weekday: Interval(row.opens, row.closes) for row in [*rows.values(), *added]}


class OpeningHoursForm(TenantBoundModelForm):
    """Django never validates the (salon, weekday) constraint on an inline
    row: ModelForm._post_clean excludes the inline foreign key from model
    validation, so only the formset's own check among the submitted rows
    would catch a duplicate. A new row for a weekday the salon already has
    is checked here instead, through unscoped_objects with an explicit salon
    filter (the FAQItem.clean pattern), with the constraint's own message.
    The DB constraint stays the guarantee."""

    def _post_clean(self) -> None:
        # On the Salon add page the parent salon is not saved yet, so
        # TenantBoundModelForm has no id to bind, and Django's
        # UniqueConstraint.validate touches the scoped default manager even
        # for a constraint it then skips. The sentinel id (as in the formset)
        # binds a tenant with no rows, which is exact for a new salon.
        salon = self.cleaned_data.get("salon")
        if salon is not None and salon.pk is None:
            with tenant_context(-1):
                super()._post_clean()
        else:
            super()._post_clean()

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or self.cleaned_data
        salon = cleaned.get("salon")
        weekday = cleaned.get("weekday")
        # A salon on the add page is not saved yet: it has no saved rows, and
        # Django's formset check compares the submitted rows among themselves.
        if salon is not None and salon.pk is not None and weekday is not None:
            taken = OpeningHours.unscoped_objects.filter(salon=salon, weekday=weekday)
            if self.instance.pk is not None:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                raise forms.ValidationError(OPENING_HOURS_DUPLICATE_WEEKDAY_MESSAGE)
        return cleaned


class OpeningHoursInline(admin.TabularInline):
    """The salon's weekly opening hours on its change page (docs/DECISIONS.md
    § Scheduling, "Salon opening hours are content only"). The tenant-scoped
    admin pattern of core/admin.py's SalonScopedAdmin: rows from
    unscoped_objects (the admin binds no tenant; the formset still narrows
    them to this salon), and TenantBoundModelForm binds the row's salon while
    model validation runs the uniqueness check through the scoped manager."""

    model = OpeningHours
    form = OpeningHoursForm
    formset = OpeningHoursFormSet
    fields = ("weekday", "opens", "closes")
    ordering = ("weekday",)
    extra = 0

    def get_queryset(self, request: HttpRequest) -> Any:
        qs = OpeningHours.unscoped_objects.get_queryset()
        ordering = self.get_ordering(request)
        if ordering:
            qs = qs.order_by(*ordering)
        return qs


@admin.register(Salon)
class SalonAdmin(PhotoPreviewAdminMixin, admin.ModelAdmin):
    form = SalonAdminForm
    inlines = (OpeningHoursInline,)
    list_display = ("resolved_name", "slug", "is_active", "timezone")
    list_filter = ("is_active",)
    # The change form shows only the fields listed here: every concrete field
    # except `id` must sit in exactly one fieldset
    # (tests/test_admin_salon_fieldsets.py). The photo fields appear as their
    # read-only previews (PhotoPreviewAdminMixin leaves the file inputs out
    # and makes the previews, focus points and hashes read-only).
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (
            "Basics",
            {
                "fields": (
                    "name",
                    "slug",
                    "is_active",
                    "timezone",
                    "currency",
                    "main_language",
                    "enabled_languages",
                    "contact_email",
                    "created_at",
                    "updated_at",
                )
            },
        ),
        ("Texts", {"fields": ("about", "home_headline")}),
        (
            "Contacts",
            {
                "fields": (
                    "phone",
                    "whatsapp",
                    "viber",
                    "telegram",
                    "instagram",
                    "facebook",
                    "address",
                    "how_to_find_us",
                    "latitude",
                    "longitude",
                )
            },
        ),
        (
            "Look",
            {
                "fields": (
                    "palette",
                    "button_shape",
                    "heading_font",
                    "headline_placement",
                    "empty_block_display",
                    "specialist_wording",
                    "show_reviews",
                    "show_gallery",
                    "show_team",
                )
            },
        ),
        (
            "Photos",
            {
                "fields": (
                    "cover_preview",
                    "cover_focus_x",
                    "cover_focus_y",
                    "cover_source_sha256",
                    "logo_preview",
                    "logo_source_sha256",
                )
            },
        ),
        (
            "Booking and payments",
            {
                "fields": (
                    "deposit_percentage",
                    "min_lead_time_hours",
                    "max_advance_days",
                    "slot_granularity_minutes",
                )
            },
        ),
        ("Assistant", {"fields": ("assistant_enabled", "assistant_starters")}),
    )

    def has_delete_permission(self, request: HttpRequest, obj: Salon | None = None) -> bool:
        # No delete page, button or "delete selected" action: salons are
        # paused, not deleted (docs/DECISIONS.md § Identity).
        return False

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
