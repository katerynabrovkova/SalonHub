"""
Tenants API serializers (docs/DECISIONS.md § "Resolution: frontend price
display shows no currency unit", part (B); § Stage 16 planning, "Sub-step 1
details").
"""

from rest_framework import serializers

from core.serializers import resolve_for_request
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
    customer-facing contacts (`phone`, `address`, `instagram_url`), which the
    assistant reads through its own tool until a frontend consumer exists.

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
