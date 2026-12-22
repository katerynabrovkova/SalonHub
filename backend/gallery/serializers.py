"""
Gallery API serializers (docs/DECISIONS.md § "Salon look", "Gallery of
works").
"""

from typing import Any

from rest_framework import serializers

from catalog.models import ServiceCategory
from core.serializers import PhotoURLField, resolve_for_request
from gallery.models import GalleryItem
from specialists.models import Specialist


class GalleryWorkSerializer(serializers.ModelSerializer):
    """
    One work, read-only. Photos are absolute storage URLs, each with its
    focus point `{"x", "y"}` in percent; without a "before" photo both its
    keys are null. Names resolve for the request's ``?lang=``.

    An inactive specialist is null, exactly as when none is set. An inactive
    service keeps its name, with `is_active` false.

    Reads `service` and `specialist`, which gallery.services.visible_works
    joins.
    """

    photo = PhotoURLField()
    photo_focus = serializers.SerializerMethodField()
    before_photo = PhotoURLField()
    before_photo_focus = serializers.SerializerMethodField()
    service = serializers.SerializerMethodField()
    specialist = serializers.SerializerMethodField()

    class Meta:
        model = GalleryItem
        fields = [
            "id",
            "photo",
            "photo_focus",
            "before_photo",
            "before_photo_focus",
            "service",
            "specialist",
        ]
        read_only_fields = fields

    def get_photo_focus(self, obj: GalleryItem) -> dict[str, int]:
        return {"x": obj.photo_focus_x, "y": obj.photo_focus_y}

    def get_before_photo_focus(self, obj: GalleryItem) -> dict[str, int] | None:
        if not obj.before_photo:
            return None
        return {"x": obj.before_photo_focus_x, "y": obj.before_photo_focus_y}

    def get_service(self, obj: GalleryItem) -> dict[str, Any]:
        service = obj.service
        return {
            "id": service.id,
            "name": resolve_for_request(self.context, service, "name"),
            "is_active": service.is_active,
        }

    def get_specialist(self, obj: GalleryItem) -> dict[str, Any] | None:
        specialist = obj.specialist
        if specialist is None or not specialist.is_active:
            return None
        return {
            "id": specialist.id,
            "name": resolve_for_request(self.context, specialist, "name"),
        }


class GalleryFilterOptionSerializer(serializers.Serializer):
    """One option of a filter, a category or a specialist: `{id, name}`, the
    name resolved for the request's ``?lang=``."""

    id = serializers.IntegerField(read_only=True)
    name = serializers.SerializerMethodField()

    def get_name(self, obj: ServiceCategory | Specialist) -> str:
        return resolve_for_request(self.context, obj, "name")
