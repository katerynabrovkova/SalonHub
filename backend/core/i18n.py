"""
Language resolution for translatable JSONField values (docs/DECISIONS.md §
Localization (content)): one implementation of each rule, so no serializer,
admin class or model re-derives it, and SUPPORTED_LANGUAGES as the one list
of the languages that exist (also the write-side key allowlist).

- resolve_language_code: the request-language rule. A requested language
  the salon has enabled is used; anything else (not enabled, unsupported,
  empty, missing) is answered as the salon's main language.
- resolve_translation: the fallback per field for API reads. The resolved
  language, then the salon's main language (logging a warning), then "".
  No English step and no "first filled language".
- resolve_display_name: Django admin and __str__, the operator's own view.
  The operator languages (OPERATOR_DISPLAY_LANGUAGES), then the object's
  salon's main language, then a "<Model> #<pk>" fallback. Never logs.

- resolve_for_salon: resolve_translation for one field of a model object
  with a salon's main language, for code with no request (notifications,
  the assistant, account emails).

- enabled_languages_error, main_language_error: the rules for a salon's own
  languages, for Salon.clean() and the salon import.

API serializers do not call these directly: they go through
core.serializers.resolve_for_request, which takes the salon from the request.

A "filled" value is a non-empty string; a missing key, "" or a non-string
value counts as not filled. A non-dict value is not handled (it fails with
AttributeError), so fixtures must use dict-shaped values.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from django.db.models import Model

logger = logging.getLogger(__name__)

# Nothing here assumes a fixed number of languages or depends on their order.
SUPPORTED_LANGUAGES: list[str] = ["en", "uk", "ka", "ru"]

# Django admin is the operator's own tool, so its display of translatable
# names follows the operator's languages, in this order, before the object's
# salon's main language (docs/DECISIONS.md § Localization (content), "Django
# admin display").
OPERATOR_DISPLAY_LANGUAGES: tuple[str, ...] = ("uk", "ru", "en")


@dataclass(frozen=True)
class TranslationSource:
    """Where a resolved value comes from, for the fallback warning: never the
    text itself."""

    salon_id: int
    model: str
    field: str


def _filled(value: dict[str, str], lang: str) -> str | None:
    text = value.get(lang)
    return text if isinstance(text, str) and text != "" else None


def enabled_languages_error(value: Sequence[str]) -> str | None:
    """The first problem with a salon's enabled languages, or None: empty,
    unsupported codes and duplicates. The first two are also DB constraints,
    duplicates are checked only here. For Salon.clean() and the salon import."""
    if not value:
        return "At least one language must be enabled."
    for lang in value:
        if lang not in SUPPORTED_LANGUAGES:
            return f"Unsupported language code: {lang!r}"
    if len(set(value)) != len(value):
        return "Each language can be enabled only once."
    return None


def main_language_error(main_language: str, enabled_languages: Sequence[str]) -> str | None:
    """The problem with a salon's main language, or None. Only for a list that
    enabled_languages_error accepts, so one bad list gives one error."""
    if main_language not in enabled_languages:
        return "The main language must be one of the enabled languages."
    return None


def translation_shape_error(value: object) -> str | None:
    """
    The first problem with the shape of a translatable dict, or None: it must
    be a dict whose keys are SUPPORTED_LANGUAGES codes and whose values are
    strings (docs/DECISIONS.md § Localization (content), "Completeness
    rule"). A list field such as `assistant_starters` checks each item with
    its own validator.
    """
    if not isinstance(value, dict):
        return "Must be an object of language code to text."
    for lang, text in value.items():
        if lang not in SUPPORTED_LANGUAGES:
            return f"Unsupported language code: {lang!r}"
        if not isinstance(text, str):
            return "Each text must be a string."
    return None


def missing_languages(
    value: object, *, main_language: str, enabled_languages: Sequence[str]
) -> list[str]:
    """
    The completeness rule (docs/DECISIONS.md § Localization (content)): a
    value with text in any language must have text in the main language and
    in every enabled language. Returns the languages that lack it, main
    language first, then in ``enabled_languages`` order; [] when no language
    has text. A non-dict has no text here: its shape is reported by
    translation_shape_error, never by a crash.
    """
    if not isinstance(value, dict):
        return []
    if not any(_filled(value, lang) is not None for lang in value):
        return []
    required = [main_language, *(lang for lang in enabled_languages if lang != main_language)]
    return [lang for lang in required if _filled(value, lang) is None]


def missing_text_message(languages: Sequence[str]) -> str:
    return f"Missing text in: {', '.join(languages)}."


def resolve_language_code(
    requested: str | None, *, main_language: str, enabled_languages: Sequence[str]
) -> str:
    """The language to answer a request in: ``requested`` when the salon has
    enabled it, else ``main_language``. Enabled codes are always supported
    (the salon_enabled_languages_supported constraint)."""
    if requested is not None and requested in enabled_languages:
        return requested
    return main_language


def resolve_translation(
    value: dict[str, str], lang: str, *, main_language: str, source: TranslationSource
) -> str:
    """
    ``value`` in ``lang``; else in ``main_language``; else "".

    The main-language step is a safety net (with the completeness check it
    should not happen in normal operation), so it logs a warning, but only
    when it actually supplied the text: never when ``lang`` is the main
    language, never when the main language is empty too. The warning names
    the salon, model, field and both languages, never the text.
    """
    text = _filled(value, lang)
    if text is not None:
        return text
    if lang == main_language:
        return ""
    text = _filled(value, main_language)
    if text is None:
        return ""
    logger.warning(
        "translation fell back to the main language: salon_id=%s model=%s field=%s "
        "requested=%s main=%s",
        source.salon_id,
        source.model,
        source.field,
        lang,
        main_language,
    )
    return text


def resolve_display_name(
    value: dict[str, str], fallback: str, *, salon_main_language: Callable[[], str | None]
) -> str:
    """
    A translatable name for Django admin and __str__: the first filled of
    OPERATOR_DISPLAY_LANGUAGES, then the salon's main language, then
    ``fallback`` (e.g. ``"Specialist #7"``, so an admin link or dropdown entry
    is never empty). ``salon_main_language`` is called only when every
    operator language is empty, so __str__ reads ``obj.salon`` only then; it
    returns None for an object with no salon yet. Display only: never logs.
    """
    for lang in OPERATOR_DISPLAY_LANGUAGES:
        text = _filled(value, lang)
        if text is not None:
            return text
    main_language = salon_main_language()
    if main_language is not None:
        text = _filled(value, main_language)
        if text is not None:
            return text
    return fallback


class SalonLanguages(Protocol):
    """What resolve_for_salon needs from a salon. A Protocol, not
    tenants.models.Salon: tenants.models imports this module."""

    id: int
    main_language: str
    enabled_languages: list[str]


def resolve_for_salon(
    salon: SalonLanguages,
    obj: Model,
    field: str,
    lang: str,
    value: dict[str, str] | None = None,
) -> str:
    """
    ``obj.<field>`` (or ``value``, for one item of a list field) resolved for
    ``lang`` with ``salon``'s main-language fallback: resolve_translation with
    the warning naming the salon, ``obj``'s model and ``field``. For code with
    no request (notifications, the assistant, account emails) and, through
    core.serializers.resolve_for_request, for API reads. ``lang`` is used as
    given: a caller resolving a requested language applies
    resolve_language_code first.
    """
    return resolve_translation(
        getattr(obj, field) if value is None else value,
        lang,
        main_language=salon.main_language,
        source=TranslationSource(salon_id=salon.id, model=obj._meta.label, field=field),
    )
