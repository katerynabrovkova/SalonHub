"""
Tenants API serializers (docs/DECISIONS.md § "Salon look", "Salon APIs";
§ AI assistant: backend, "Salon data for the assistant").
"""

from typing import Any

from rest_framework import serializers

from core.serializers import PhotoURLField, resolve_for_request
from tenants import contacts, phone_numbers
from tenants.models import Salon

# The profile's `contacts` keys, each with its link builder; the three numbers
# are shown in the international format, the account names as stored.
_CONTACT_NUMBER_LINKS = {
    "phone": contacts.phone_link,
    "whatsapp": contacts.whatsapp_link,
    "viber": contacts.viber_link,
}
_CONTACT_ACCOUNT_LINKS = {
    "telegram": contacts.telegram_link,
    "instagram": contacts.instagram_link,
    "facebook": contacts.facebook_link,
}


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
    The customer-facing contacts, address, map location and opening hours
    are page content too: the profile endpoint returns them
    (SalonProfileSerializer). The assistant reads the contacts and the
    address through its own tool (`how_to_find_us` reaches it in D7).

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
    is no cover. The look fields are the stored values.

    Block D's keys (docs/DECISIONS.md § "Salon look", "Salon APIs"):
    - `contacts`: the six fixed keys, each null when empty, otherwise
      `{"value", "url"}`: a number in the `phonenumbers` international format,
      an account name as stored; the link from tenants/contacts.py.
    - `address` and `how_to_find_us` resolve for ``?lang=`` like `about`.
    - `map`: null without coordinates, otherwise the coordinates as JSON
      numbers and both map links; the Apple Maps label is the salon name
      resolved for ``?lang=``. The links are built from the Decimals, never
      from the floats.
    - `opening_hours`: null without rows, otherwise the rows ordered by
      weekday with "HH:MM" times, read through the salon's reverse relation
      in one query (the default manager, so also tenant-filtered).
    """

    about = serializers.SerializerMethodField()
    home_headline = serializers.SerializerMethodField()
    cover = PhotoURLField()
    cover_focus = serializers.SerializerMethodField()
    logo = PhotoURLField()
    contacts = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    how_to_find_us = serializers.SerializerMethodField()
    map = serializers.SerializerMethodField()
    opening_hours = serializers.SerializerMethodField()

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
            "contacts",
            "address",
            "how_to_find_us",
            "map",
            "opening_hours",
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

    def get_contacts(self, obj: Salon) -> dict[str, dict[str, Any] | None]:
        result: dict[str, dict[str, Any] | None] = {}
        for field, number_link in _CONTACT_NUMBER_LINKS.items():
            e164: str = getattr(obj, field)
            result[field] = (
                {"value": phone_numbers.international_format(e164), "url": number_link(e164)}
                if e164
                else None
            )
        for field, account_link in _CONTACT_ACCOUNT_LINKS.items():
            name: str = getattr(obj, field)
            result[field] = {"value": name, "url": account_link(name)} if name else None
        return result

    def get_address(self, obj: Salon) -> str:
        return resolve_for_request(self.context, obj, "address")

    def get_how_to_find_us(self, obj: Salon) -> str:
        return resolve_for_request(self.context, obj, "how_to_find_us")

    def get_map(self, obj: Salon) -> dict[str, Any] | None:
        if obj.latitude is None or obj.longitude is None:
            return None
        label = resolve_for_request(self.context, obj, "name")
        return {
            "latitude": float(obj.latitude),
            "longitude": float(obj.longitude),
            "google_maps_url": contacts.google_maps_link(obj.latitude, obj.longitude),
            "apple_maps_url": contacts.apple_maps_link(obj.latitude, obj.longitude, label),
        }

    def get_opening_hours(self, obj: Salon) -> list[dict[str, Any]] | None:
        rows = [
            {"weekday": row.weekday, "opens": f"{row.opens:%H:%M}", "closes": f"{row.closes:%H:%M}"}
            for row in obj.tenants_openinghours_set.order_by("weekday")
        ]
        return rows or None
