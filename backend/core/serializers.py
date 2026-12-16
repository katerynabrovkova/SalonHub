"""
Shared serializer helpers: the one place API read serializers resolve a
translatable value for the request (docs/DECISIONS.md § Localization
(content), "Read API" and "Helpers"), and the read field for a photo.

The salon's languages come from `request.salon`, the Salon that
TenantResolutionMiddleware already loaded for /api/v1/salons/<slug>/...
(no extra query). `?lang=` goes through the request-language rule (a
language the salon has not enabled is answered as the main language), then
the field through the main-language fallback.
"""

from collections.abc import Mapping
from typing import Any, cast

from django.db.models import Model
from django.db.models.fields.files import FieldFile
from rest_framework import serializers

from core.i18n import (
    missing_languages,
    missing_text_message,
    resolve_for_salon,
    resolve_language_code,
    translation_shape_error,
)


def resolve_for_request(
    context: Mapping[str, Any],
    obj: Model,
    field: str,
    value: dict[str, str] | None = None,
) -> str:
    """
    ``obj.<field>`` (or ``value``, for one item of a list field such as
    `assistant_starters`) resolved for the request in ``context``.

    A serializer built without a request, or a request with no salon, is a
    programming mistake (a hand-built serializer must get
    ``context={"request": request}``): RuntimeError, never a silent guess at
    the language.
    """
    request = context.get("request")
    salon = getattr(request, "salon", None) if request is not None else None
    if request is None or salon is None:
        raise RuntimeError(
            "resolve_for_request needs context['request'] with request.salon "
            "(set by TenantResolutionMiddleware for /api/v1/salons/<slug>/...)"
        )
    lang = resolve_language_code(
        request.query_params.get("lang"),
        main_language=salon.main_language,
        enabled_languages=salon.enabled_languages,
    )
    return resolve_for_salon(salon, obj, field, lang, value)


class PhotoURLField(serializers.Field):
    """
    Read-only `photo: string | null` (docs/DECISIONS.md § Salon onboarding,
    "Photo storage and processing"): the absolute URL from the storage
    (MEDIA_URL), or null when no photo is stored. Never built from the
    request host, unlike DRF's own FileField/ImageField, which call
    request.build_absolute_uri(): Next.js server fetches reach the backend
    through the internal container host.
    """

    def __init__(self, **kwargs: Any) -> None:
        kwargs["read_only"] = True
        super().__init__(**kwargs)

    def to_representation(self, value: FieldFile) -> str | None:
        return value.url if value else None


def validate_translatable(context: Mapping[str, Any], value: object) -> dict[str, str]:
    """
    A write serializer's ``validate_<field>`` for a translatable dict: the
    shape (a dict of supported language codes to strings), then the
    completeness rule against the request's salon (docs/DECISIONS.md §
    Localization (content), "Completeness rule"). The same rules as the
    models' clean() for Django admin, from the same helpers. Errors are
    field-level 400s; a serializer built without a request raises
    RuntimeError, as resolve_for_request does.
    """
    shape_error = translation_shape_error(value)
    if shape_error is not None:
        raise serializers.ValidationError(shape_error)
    request = context.get("request")
    salon = getattr(request, "salon", None) if request is not None else None
    if salon is None:
        raise RuntimeError(
            "validate_translatable needs context['request'] with request.salon "
            "(set by TenantResolutionMiddleware for /api/v1/salons/<slug>/...)"
        )
    missing = missing_languages(
        value, main_language=salon.main_language, enabled_languages=salon.enabled_languages
    )
    if missing:
        raise serializers.ValidationError(missing_text_message(missing))
    # translation_shape_error passed: a dict of supported codes to strings.
    return cast(dict[str, str], value)
