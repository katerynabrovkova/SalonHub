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
        # SalonAdmin decides which fields the page shows (all of them, as
        # before); a shorter list here would hide fields from the admin page.
        fields = "__all__"  # noqa: DJ007


@admin.register(Salon)
class SalonAdmin(PhotoPreviewAdminMixin, admin.ModelAdmin):
    form = SalonAdminForm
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
