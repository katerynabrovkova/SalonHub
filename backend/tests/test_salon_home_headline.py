"""
Stage 19 block C, sub-step C4: the home page headline, `Salon.home_headline`
(docs/DECISIONS.md § "Salon look", § Localization (content)): a translatable
`{lang: text}` dict, at most 60 characters per language as a DB check
(`salon_home_headline_max_length_60_per_language`, built from
SUPPORTED_LANGUAGES like the `about` check), under the completeness rule.

The DB cases write with .objects.create(), never full_clean(): that is the
proof the rule holds at the database level. Each failing create() runs in its
own transaction.atomic() savepoint and asserts the constraint name, so a
failure from another constraint can't satisfy it.

Django admin relies on the same DB check, run by the form's
validate_constraints() before the save, as for `about` and
`Service.description` (test_admin_service_form_refuses_a_description_over_600_characters
in tests/test_translation_completeness.py): a non-field error, not a 500.
"""

import json

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from core.i18n import SUPPORTED_LANGUAGES
from tenants.models import Salon
from tests.admin_forms import change_url, form_post_data, rendered_form

pytestmark = pytest.mark.django_db

# docs/DECISIONS.md § "Salon look": at most 60 characters per language. A
# literal, not the model constant: this pins the decided number.
HOME_HEADLINE_MAX_LENGTH = 60
CONSTRAINT = "salon_home_headline_max_length_60_per_language"

# One letter of each language's own script where it has one: a 60-letter
# Ukrainian or Georgian text is 120 or 180 bytes in UTF-8, so passing it
# proves the check counts characters, not bytes.
LETTER = {"uk": "ї", "ru": "ж", "ka": "ა"}


def _create_salon(*, slug: str, home_headline: dict[str, str], **fields) -> Salon:
    enabled = fields.pop("enabled_languages", ["en"])
    return Salon.objects.create(
        name=dict.fromkeys(enabled, "Headline Salon"),
        slug=slug,
        currency="UAH",
        contact_email=f"owner@{slug}.example",
        main_language="en",
        enabled_languages=enabled,
        home_headline=home_headline,
        **fields,
    )


def _form_errors(response) -> dict[str, list[str]]:
    return {key: list(value) for key, value in response.context["adminform"].form.errors.items()}


# --- the database check ----------------------------------------------------------


def test_home_headline_length_limit_in_every_language():
    for lang in SUPPORTED_LANGUAGES:
        letter = LETTER.get(lang, "x")

        at_limit = {lang: letter * HOME_HEADLINE_MAX_LENGTH}
        salon = _create_salon(slug=f"headline-{lang}", home_headline=at_limit)
        salon.refresh_from_db()
        assert salon.home_headline == at_limit, lang

        with pytest.raises(IntegrityError) as exc_info:
            with transaction.atomic():
                _create_salon(
                    slug=f"headline-{lang}-over",
                    home_headline={lang: letter * (HOME_HEADLINE_MAX_LENGTH + 1)},
                )
        assert CONSTRAINT in str(exc_info.value), lang


def test_home_headline_missing_language_key_passes_the_db_check():
    # Only "en": every other language's key is absent, so its length is SQL
    # NULL and the check passes.
    salon = _create_salon(slug="headline-en-only", home_headline={"en": "Welcome"})
    salon.refresh_from_db()

    assert salon.home_headline == {"en": "Welcome"}


# --- the completeness rule --------------------------------------------------------


def test_salon_full_clean_rejects_a_headline_missing_an_enabled_language():
    salon = _create_salon(slug="headline-en-uk", home_headline={}, enabled_languages=["en", "uk"])
    salon.home_headline = {"en": "Only English"}

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert exc_info.value.message_dict == {"home_headline": ["Missing text in: uk."]}


def test_salon_full_clean_accepts_an_empty_headline():
    # The headline is optional in the model: {} has no text in any language,
    # so the completeness rule asks for none.
    salon = _create_salon(slug="headline-empty", home_headline={}, enabled_languages=["en", "uk"])

    salon.full_clean()


# --- Django admin -------------------------------------------------------------------


def test_admin_salon_form_refuses_a_headline_over_60_characters(client, superuser, salon):
    client.force_login(superuser)
    payload = form_post_data(rendered_form(client, change_url(salon)))
    payload["home_headline"] = json.dumps({"en": "x" * (HOME_HEADLINE_MAX_LENGTH + 1)})

    response = client.post(change_url(salon), payload)

    assert response.status_code == 200
    errors = _form_errors(response)
    assert list(errors) == ["__all__"]
    assert CONSTRAINT in errors["__all__"][0]
    salon.refresh_from_db()
    assert salon.home_headline == {}
