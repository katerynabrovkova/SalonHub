"""
Tenants API serializers (docs/DECISIONS.md § "Salon look", "Salon APIs";
§ AI assistant: backend, "Salon data for the assistant").
"""

from rest_framework import serializers

from core.serializers import PhotoURLField, resolve_for_request
from tenants.models import Salon


class SalonInfoSerializer(serializers.ModelSerializer):
    """
    Public per-salon info read, used by SalonInfoDetailView (tenants/views.py).
    Read-only: the endpoint is GET-only (a RetrieveAPIView with no write
    method), so every field is read-only — there is no write path to guard.
    Deliberately narrow: `name` and `currency`, the assistant widget fields
    (`assistant_enabled`, `assistant_starters`), the site languages
    (`main_language`, `enabled_languages`, raw codes the frontend proxy reads
    to pick the page language) and the look the proxy applies on every page
    view (`palette`, `button_shape`, `heading_font`, raw allowlist keys;
    docs/DECISIONS.md § "Salon look"). Languages and look are never resolved
    by ``?lang=``. The rest of the look is page content and is not here.
    Every other Salon field stays backend-internal, including the
    customer-facing contacts (the numbers, the account names, the
    translatable `address` and `how_to_find_us`) until the profile endpoint
    returns them (block D's D6); the assistant reads all but
    `how_to_find_us` through its own tool (that one reaches it in D7).

    `name` and each `{lang_code: string}` item of `assistant_starters`
    resolve to a plain string for the request's ``?lang=`` through
    `core.serializers.resolve_for_request` (docs/DECISIONS.md § Localization
    (content), "Read API"); `name` can resolve to "", a starter that resolves
    to "" is omitted.
    """

    name = serializers.SerializerMethodField()
    assistant_starters = serializers.SerializerMethodField()

    class Meta:
        model = Salon
        fields = [
            "name",
            "currency",
            "assistant_enabled",
            "assistant_starters",
            "main_language",
            "enabled_languages",
            "palette",
            "button_shape",
            "heading_font",
        ]
        read_only_fields = fields

    def get_name(self, obj: Salon) -> str:
        return resolve_for_request(self.context, obj, "name")

    def get_assistant_starters(self, obj: Salon) -> list[str]:
        resolved = (
            resolve_for_request(self.context, obj, "assistant_starters", item)
            for item in obj.assistant_starters
        )
        return [text for text in resolved if text != ""]


class SalonProfileSerializer(serializers.ModelSerializer):
    """
    Public salon profile read, used by SalonProfileDetailView
    (tenants/views.py): the page content that salon-info does not carry
    (docs/DECISIONS.md § "Salon look", "Salon APIs"). GET-only, so every field
    is read-only. Not the salon's name, look keys or languages: those stay in
    SalonInfoSerializer.

    `about` and `home_headline` resolve to a plain string for the request's
    ``?lang=`` through `core.serializers.resolve_for_request`, as
    SalonInfoSerializer's `name` does. `cover` and `logo` are absolute storage
    URLs or null (`core.serializers.PhotoURLField`). `cover_focus` is the
    cover's focus point, `{"x": int, "y": int}` in percent, or null when there
    is no cover. The other fields are the stored values.
    """

    about = serializers.SerializerMethodField()
    home_headline = serializers.SerializerMethodField()
    cover = PhotoURLField()
    cover_focus = serializers.SerializerMethodField()
    logo = PhotoURLField()

    class Meta:
        model = Salon
        fields = [
            "about",
            "home_headline",
            "cover",
            "cover_focus",
            "logo",
            "show_reviews",
            "show_gallery",
            "show_team",
            "headline_placement",
            "empty_block_display",
            "specialist_wording",
        ]
        read_only_fields = fields

    def get_about(self, obj: Salon) -> str:
        return resolve_for_request(self.context, obj, "about")

    def get_home_headline(self, obj: Salon) -> str:
        return resolve_for_request(self.context, obj, "home_headline")

    def get_cover_focus(self, obj: Salon) -> dict[str, int] | None:
        if not obj.cover:
            return None
        return {"x": obj.cover_focus_x, "y": obj.cover_focus_y}
