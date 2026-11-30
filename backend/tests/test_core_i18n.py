"""
Stage 18 sub-step 3a: the language helpers in core/i18n.py
(docs/DECISIONS.md § Localization (content): "Request language", "Fallback
per field", "Django admin display").

- resolve_translation: the requested language, then the salon's main
  language (with a warning), then "". No English step and no "first filled
  language".
- resolve_language_code: a requested language the salon has enabled, else
  the main language.
- resolve_display_name (Django admin and __str__): the operator languages
  uk, ru, en, then the salon's main language, then the fallback. Never logs.

New names are read through the module (`i18n.X`), not imported, so a missing
name fails each test on its own instead of the whole file at collection.
"""

import logging
from types import SimpleNamespace

import core.i18n as i18n
from catalog.models import Service

SECRET_TEXT = "Стрижка-секрет"


def _source():
    return i18n.TranslationSource(salon_id=7, model="catalog.Service", field="name")


def _resolve(value, lang, main):
    return i18n.resolve_translation(value, lang, main_language=main, source=_source())


# --- resolve_translation ------------------------------------------------------


def test_returns_requested_language_when_filled():
    assert _resolve({"en": "Haircut", "uk": "Стрижка"}, "en", "uk") == "Haircut"


def test_falls_back_to_main_language_when_requested_key_missing(caplog):
    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        assert _resolve({"uk": "Стрижка"}, "en", "uk") == "Стрижка"

    assert len(caplog.records) == 1


def test_falls_back_to_main_language_when_requested_empty_string(caplog):
    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        assert _resolve({"en": "", "uk": "Стрижка"}, "en", "uk") == "Стрижка"

    assert len(caplog.records) == 1


def test_returns_empty_and_logs_nothing_when_requested_and_main_both_empty(caplog):
    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        assert _resolve({"en": "", "uk": ""}, "en", "uk") == ""

    assert caplog.records == []


def test_requested_equal_to_main_and_empty_returns_empty_and_logs_nothing(caplog):
    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        assert _resolve({"en": "Haircut"}, "uk", "uk") == ""

    assert caplog.records == []


def test_no_english_step():
    assert _resolve({"en": "Haircut"}, "ka", "uk") == ""


def test_no_first_filled_language_step():
    assert _resolve({"ru": "Стрижка"}, "en", "uk") == ""


def test_non_string_value_counts_as_not_filled():
    assert _resolve({"en": 5, "uk": "Стрижка"}, "en", "uk") == "Стрижка"  # type: ignore[dict-item]


def test_warning_names_salon_model_field_and_languages_never_the_text(caplog):
    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        _resolve({"uk": SECRET_TEXT}, "en", "uk")

    (record,) = caplog.records
    assert record.levelno == logging.WARNING
    message = record.getMessage()
    assert "salon_id=7" in message
    assert "model=catalog.Service" in message
    assert "field=name" in message
    assert "requested=en" in message
    assert "main=uk" in message
    assert SECRET_TEXT not in message


# --- resolve_language_code -----------------------------------------------------


def test_resolve_language_code_returns_an_enabled_request_unchanged():
    assert (
        i18n.resolve_language_code("en", main_language="uk", enabled_languages=["uk", "en"]) == "en"
    )


def test_resolve_language_code_answers_anything_else_as_the_main_language():
    # Supported but not enabled, unsupported, empty and missing.
    for requested in ("ka", "fr", "", None):
        assert (
            i18n.resolve_language_code(
                requested, main_language="uk", enabled_languages=["uk", "en"]
            )
            == "uk"
        ), requested


# --- resolve_display_name (Django admin, __str__) ---------------------------------


def _display(value, main="ka"):
    return i18n.resolve_display_name(value, "Service #1", salon_main_language=lambda: main)


def test_operator_display_languages_are_uk_ru_en():
    assert tuple(i18n.OPERATOR_DISPLAY_LANGUAGES) == ("uk", "ru", "en")


def test_display_prefers_ukrainian():
    assert _display({"en": "E", "ru": "R", "uk": "U", "ka": "K"}) == "U"


def test_display_prefers_russian_over_english():
    assert _display({"en": "E", "ru": "R", "ka": "K"}) == "R"


def test_display_prefers_english_over_the_main_language():
    assert _display({"en": "E", "ka": "K"}) == "E"


def test_display_uses_the_main_language_when_operator_languages_are_empty():
    assert _display({"uk": "", "ka": "K"}) == "K"


def test_display_falls_back_when_empty_or_no_main_language(caplog):
    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        assert _display({"ka": ""}) == "Service #1"
        assert _display({"ka": "K"}, main=None) == "Service #1"
        assert _display({"uk": "U"}, main=None) == "U"

    assert caplog.records == []


# --- resolve_for_salon (code with no request: notifications, the assistant,
# account emails) -------------------------------------------------------------


def test_resolve_for_salon_uses_the_salons_main_language_and_the_objects_source(caplog):
    salon = SimpleNamespace(id=42, main_language="ka", enabled_languages=["ka", "uk"])
    service = Service(name={"ka": "მანიკური", "en": "Manicure"})

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        name = i18n.resolve_for_salon(salon, service, "name", "uk")

    assert name == "მანიკური"
    (record,) = caplog.records
    message = record.getMessage()
    assert "salon_id=42" in message
    assert "model=catalog.Service" in message
    assert "field=name" in message
    assert "requested=uk" in message
    assert "main=ka" in message
