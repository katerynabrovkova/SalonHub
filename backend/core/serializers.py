"""
The one place API read serializers resolve a translatable value for the
request (docs/DECISIONS.md § Localization (content), "Read API" and
"Helpers").

The salon's languages come from `request.salon`, the Salon that
TenantResolutionMiddleware already loaded for /api/v1/salons/<slug>/...
(no extra query). `?lang=` goes through the request-language rule (a
language the salon has not enabled is answered as the main language), then
the field through the main-language fallback.
"""

from collections.abc import Mapping
from typing import Any

from django.db.models import Model

from core.i18n import TranslationSource, resolve_language_code, resolve_translation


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
    return resolve_translation(
        getattr(obj, field) if value is None else value,
        lang,
        main_language=salon.main_language,
        source=TranslationSource(salon_id=salon.id, model=obj._meta.label, field=field),
    )
