"""
The completeness check for translatable fields: the one shared place
(docs/DECISIONS.md § Localization (content), "Completeness rule").

A model declares its translatable fields in two class attributes:
``translatable_fields`` (each a ``{lang: text}`` dict) and
``translatable_list_fields`` (each a list of such dicts, e.g.
`Salon.assistant_starters`). A field becoming translatable (Stage 18 step 5's
`Service.description`, Stage 19's home page headline) is added there and
nothing else changes; tests/test_translation_completeness.py fails while a
JSONField is undeclared.

- object_errors: one object's own fields against a salon's languages, as
  ``{field: [message]}`` for a Django ValidationError. Each model's clean()
  calls it, so Django admin shows the errors on the form's fields.
- salon_row_errors: every row of every translatable tenant-scoped model in
  one salon, active or not, against that salon's languages as they are on the
  instance (the proposed values while a form is being validated). Salon.clean()
  calls it on every validation, so enabling a language and every later save
  are both checked. The Stage 19 import and the owner dashboard call the same
  two functions.

Malformed values never crash: a field with the wrong shape gets the shape
error and no completeness error; a malformed row in salon_row_errors has no
text to check.
"""

from collections.abc import Sequence

from django.apps import apps
from django.db.models import Model

from core.i18n import (
    SalonLanguages,
    missing_languages,
    missing_text_message,
    resolve_display_name,
    translation_shape_error,
)
from core.models import TenantScopedModel

# How many rows salon_row_errors lists before "…and N more.".
MAX_LISTED_ROWS = 20


def translatable_fields(model: type[Model] | Model) -> tuple[str, ...]:
    return tuple(getattr(model, "translatable_fields", ()))


def translatable_list_fields(model: type[Model] | Model) -> tuple[str, ...]:
    return tuple(getattr(model, "translatable_list_fields", ()))


def object_errors(
    obj: Model, *, main_language: str | None, enabled_languages: Sequence[str] | None
) -> dict[str, list[str]]:
    """
    Shape and completeness errors for ``obj``'s own translatable fields.
    With no languages (no salon yet, or the salon's own language fields are
    invalid) only the shape is checked. List fields are checked for
    completeness only: their shape has its own validator (Salon.clean()), so
    a malformed list or item is skipped here.
    """
    errors: dict[str, list[str]] = {}
    for field in translatable_fields(obj):
        value = getattr(obj, field)
        shape_error = translation_shape_error(value)
        if shape_error is not None:
            errors[field] = [shape_error]
            continue
        if main_language is None or enabled_languages is None:
            continue
        missing = missing_languages(
            value, main_language=main_language, enabled_languages=enabled_languages
        )
        if missing:
            errors[field] = [missing_text_message(missing)]
    if main_language is None or enabled_languages is None:
        return errors
    for field in translatable_list_fields(obj):
        items = getattr(obj, field)
        if not isinstance(items, list):
            continue
        messages = []
        for position, item in enumerate(items, start=1):
            if translation_shape_error(item) is not None:
                continue
            missing = missing_languages(
                item, main_language=main_language, enabled_languages=enabled_languages
            )
            if missing:
                messages.append(f"Starter {position}: {missing_text_message(missing).lower()}")
        if messages:
            errors[field] = messages
    return errors


def check_tenant_object(obj: TenantScopedModel) -> dict[str, list[str]]:
    """object_errors for a tenant-scoped row against its own salon's saved
    languages; shape only while no salon is set (the form reports that)."""
    if obj.salon_id is None:
        return object_errors(obj, main_language=None, enabled_languages=None)
    salon = obj.salon
    return object_errors(
        obj, main_language=salon.main_language, enabled_languages=salon.enabled_languages
    )


# Categories, then services, then specialists: the order an operator fills
# them in. Any other translatable model follows, by label.
_LISTING_ORDER = ["catalog.ServiceCategory", "catalog.Service", "specialists.Specialist"]


def _listing_key(model: type[TenantScopedModel]) -> tuple[int, str]:
    label = model._meta.label
    position = _LISTING_ORDER.index(label) if label in _LISTING_ORDER else len(_LISTING_ORDER)
    return position, label


def _translatable_tenant_models() -> list[type[TenantScopedModel]]:
    found = [
        model
        for model in apps.get_models()
        if issubclass(model, TenantScopedModel)
        and (translatable_fields(model) or translatable_list_fields(model))
    ]
    return sorted(found, key=_listing_key)


def salon_row_errors(salon: SalonLanguages) -> list[str]:
    """
    One line per row and field of ``salon`` that breaks the completeness
    rule against ``salon``'s languages, inactive rows included (their names
    still show in appointment history and emails). Reads through
    unscoped_objects with an explicit salon filter, so it needs no tenant
    context (Django admin binds none). Never another salon's rows. A salon
    with no pk yet has no rows.
    """
    if salon.id is None:
        return []
    lines: list[str] = []
    for model in _translatable_tenant_models():
        fields = translatable_fields(model)
        rows = (
            model.unscoped_objects.filter(salon_id=salon.id)  # type: ignore[attr-defined]
            .order_by("pk")
            .only("pk", *fields)
        )
        for row in rows:
            for field in fields:
                missing = missing_languages(
                    getattr(row, field),
                    main_language=salon.main_language,
                    enabled_languages=salon.enabled_languages,
                )
                if not missing:
                    continue
                name = getattr(row, "name", None)
                label = resolve_display_name(
                    name if isinstance(name, dict) else {},
                    f"#{row.pk}",
                    salon_main_language=lambda: salon.main_language,
                )
                lines.append(
                    f"{model.__name__} #{row.pk} «{label}», {field}: "
                    f"{missing_text_message(missing).lower()}"
                )
    if len(lines) > MAX_LISTED_ROWS:
        rest = len(lines) - MAX_LISTED_ROWS
        lines = [*lines[:MAX_LISTED_ROWS], f"…and {rest} more."]
    return lines
