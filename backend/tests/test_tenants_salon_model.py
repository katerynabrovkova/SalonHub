"""
Salon model tests for the Stage 16 sub-step 1 fields (docs/DECISIONS.md
§ Stage 16 planning, "Sub-step 1 details"): defaults, and the
`assistant_starters` / `instagram_url` validation run by full_clean().
"""

import pytest
from django.core.exceptions import ValidationError

from tenants.models import Salon

pytestmark = pytest.mark.django_db


def test_new_salon_has_assistant_and_contact_defaults():
    salon = Salon.objects.create(
        name={"en": "Fresh Salon"},
        slug="fresh-salon",
        currency="UAH",
        contact_email="owner@fresh-salon.example",
    )
    salon.refresh_from_db()

    assert salon.assistant_enabled is False
    assert salon.assistant_starters == []
    assert salon.phone == ""
    assert salon.address == ""
    assert salon.instagram_url == ""


def test_full_clean_rejects_more_than_3_starters(salon):
    salon.assistant_starters = [{"en": f"Starter {i}"} for i in range(4)]

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert "assistant_starters" in exc_info.value.message_dict


def test_full_clean_rejects_starter_value_over_60_characters(salon):
    salon.assistant_starters = [{"en": "a" * 61}]

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert "assistant_starters" in exc_info.value.message_dict


def test_full_clean_rejects_unknown_language_key_in_starter(salon):
    salon.assistant_starters = [{"en": "Book a manicure", "fr": "Réserver"}]

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert "assistant_starters" in exc_info.value.message_dict


def test_full_clean_rejects_non_dict_starter_and_non_string_value(salon):
    salon.assistant_starters = ["Book a manicure"]
    with pytest.raises(ValidationError) as non_dict_exc:
        salon.full_clean()
    assert "assistant_starters" in non_dict_exc.value.message_dict

    salon.assistant_starters = [{"en": 42}]
    with pytest.raises(ValidationError) as non_string_exc:
        salon.full_clean()
    assert "assistant_starters" in non_string_exc.value.message_dict


def test_full_clean_accepts_3_starters_at_60_characters(salon):
    salon.assistant_starters = [
        {"en": "a" * 60, "uk": "б" * 60},
        {"en": "c" * 60, "uk": "д" * 60},
        {"en": "e" * 60, "uk": "є" * 60},
    ]

    salon.full_clean()


def test_full_clean_rejects_invalid_instagram_url(salon):
    salon.instagram_url = "not a url"

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert "instagram_url" in exc_info.value.message_dict


# --- Stage 18 sub-step 1: main and enabled languages -------------------------
# docs/DECISIONS.md § Localization (content). Each invalid case builds its own
# unsaved salon with explicit language values and asserts that the error is
# keyed to exactly one field, so a case can't pass on an unrelated error.


def _language_salon(*, main_language: str, enabled_languages: list[str]) -> Salon:
    return Salon(
        name={"en": "Language Salon"},
        slug="language-salon",
        currency="UAH",
        contact_email="owner@language-salon.example",
        main_language=main_language,
        enabled_languages=enabled_languages,
    )


def test_new_salon_defaults_to_main_uk_and_enabled_uk():
    salon = Salon.objects.create(
        name={"en": "Fresh Salon"},
        slug="fresh-salon",
        currency="UAH",
        contact_email="owner@fresh-salon.example",
    )
    salon.refresh_from_db()

    assert salon.main_language == "uk"
    assert salon.enabled_languages == ["uk"]


def test_full_clean_rejects_empty_enabled_languages():
    salon = _language_salon(main_language="en", enabled_languages=[])

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert set(exc_info.value.message_dict) == {"enabled_languages"}


def test_full_clean_rejects_unsupported_enabled_language():
    salon = _language_salon(main_language="en", enabled_languages=["en", "de"])

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert set(exc_info.value.message_dict) == {"enabled_languages"}


def test_full_clean_rejects_duplicate_enabled_languages():
    salon = _language_salon(main_language="en", enabled_languages=["en", "en"])

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert set(exc_info.value.message_dict) == {"enabled_languages"}


def test_full_clean_rejects_main_language_that_is_not_enabled():
    salon = _language_salon(main_language="uk", enabled_languages=["en"])

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert set(exc_info.value.message_dict) == {"main_language"}


def test_full_clean_accepts_georgian_and_russian():
    salon = _language_salon(main_language="ka", enabled_languages=["ka", "ru", "en", "uk"])
    # The completeness rule: the name needs text in every enabled language.
    salon.name = dict.fromkeys(["ka", "ru", "en", "uk"], "Language Salon")

    salon.full_clean()
