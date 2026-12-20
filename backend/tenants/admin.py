from django import forms
from django.contrib import admin

from core.admin import PhotoPreviewAdminMixin, SalonScopedAdmin
from core.i18n import resolve_display_name
from core.validators import valid_timezones
from tenants.models import FAQItem, Salon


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


@admin.register(Salon)
class SalonAdmin(PhotoPreviewAdminMixin, admin.ModelAdmin):
    form = SalonAdminForm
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
