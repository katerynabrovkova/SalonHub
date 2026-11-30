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

API serializers do not call these directly: they go through
core.serializers.resolve_for_request, which takes the salon from the request.

A "filled" value is a non-empty string; a missing key, "" or a non-string
value counts as not filled. A non-dict value is not handled (it fails with
AttributeError), so fixtures must use dict-shaped values.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Order matters only to the legacy chain below; nothing here assumes a fixed
# number of languages.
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


def legacy_resolve_translation(value: dict[str, str], requested_lang: str | None) -> str:
    """
    TEMPORARY until Stage 18 sub-step 3b (docs/DECISIONS.md § Localization
    (content)): the pre-3a English chain, kept unchanged for the callers 3b
    moves to the main-language rule (notifications, the assistant, the
    account emails). Requested language, then English, then the first
    filled language in SUPPORTED_LANGUAGES order, then "". 3b deletes it.
    """
    candidates: list[str] = []
    if requested_lang is not None and requested_lang in SUPPORTED_LANGUAGES:
        candidates.append(requested_lang)
    if "en" not in candidates:
        candidates.append("en")
    candidates.extend(lang for lang in SUPPORTED_LANGUAGES if lang not in candidates)

    for lang in candidates:
        resolved = value.get(lang)
        if isinstance(resolved, str) and resolved != "":
            return resolved

    return ""


def legacy_resolve_language_code(requested_lang: str | None) -> str:
    """
    TEMPORARY until Stage 18 sub-step 3b, like legacy_resolve_translation:
    a supported requested code unchanged, anything else English.
    """
    if requested_lang is not None and requested_lang in SUPPORTED_LANGUAGES:
        return requested_lang
    return "en"
