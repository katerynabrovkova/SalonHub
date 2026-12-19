"""
Stage 19 block C, sub-step C3: the salon look fields on `Salon`
(docs/DECISIONS.md § "Salon look"): six choice fields, each with `choices`
and a DB `CheckConstraint` named `salon_<field>_valid`, and three show flags.
The allowlists and defaults live in `tenants/look.py`; the palette, button
shape and heading font lists are drift-tested against `shared/` in
tests/test_salon_look_allowlists.py, the three backend-only lists are checked
here against the agreed values.

The constraint cases write with .objects.create(), never full_clean(): that is
the proof the rule holds at the database level. Each failing create() runs in
its own transaction.atomic() savepoint (Postgres aborts the surrounding
transaction after an IntegrityError) and asserts the constraint name, so a
failure from another constraint can't satisfy it.

`tenants.look` is imported inside each test, so a missing name fails each
test on its own instead of the whole file at collection.
"""

import importlib
from types import ModuleType

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from tenants.models import Salon

pytestmark = pytest.mark.django_db

# Choice field -> (its allowlist, its default) in tenants/look.py.
CHOICE_FIELDS: dict[str, tuple[str, str]] = {
    "palette": ("PALETTES", "DEFAULT_PALETTE"),
    "button_shape": ("BUTTON_SHAPES", "DEFAULT_BUTTON_SHAPE"),
    "heading_font": ("HEADING_FONTS", "DEFAULT_HEADING_FONT"),
    "headline_placement": ("HEADLINE_PLACEMENTS", "DEFAULT_HEADLINE_PLACEMENT"),
    "empty_block_display": ("EMPTY_BLOCK_DISPLAYS", "DEFAULT_EMPTY_BLOCK_DISPLAY"),
    "specialist_wording": ("SPECIALIST_WORDINGS", "DEFAULT_SPECIALIST_WORDING"),
}


def _look() -> ModuleType:
    return importlib.import_module("tenants.look")


def _create_salon(*, slug: str = "look-salon", **look: object) -> Salon:
    return Salon.objects.create(
        name={"en": "Look Salon"},
        slug=slug,
        currency="UAH",
        contact_email=f"owner@{slug}.example",
        main_language="en",
        enabled_languages=["en"],
        **look,
    )


# --- defaults -------------------------------------------------------------------


def test_new_salon_gets_every_look_default():
    # The agreed defaults, written out (docs/DECISIONS.md § "Salon look"), so
    # the model is checked against the docs, not against itself.
    salon = _create_salon()
    salon.refresh_from_db()

    assert {
        "palette": salon.palette,
        "button_shape": salon.button_shape,
        "heading_font": salon.heading_font,
        "show_reviews": salon.show_reviews,
        "show_gallery": salon.show_gallery,
        "show_team": salon.show_team,
        "headline_placement": salon.headline_placement,
        "empty_block_display": salon.empty_block_display,
        "specialist_wording": salon.specialist_wording,
    } == {
        "palette": "bordo-cream",
        "button_shape": "round",
        "heading_font": "yeseva-one",
        "show_reviews": True,
        "show_gallery": True,
        "show_team": True,
        "headline_placement": "card",
        "empty_block_display": "hidden",
        "specialist_wording": "feminine",
    }


# --- the database constraints ---------------------------------------------------


@pytest.mark.parametrize("field", CHOICE_FIELDS)
def test_every_allowed_value_saves(field):
    values = getattr(_look(), CHOICE_FIELDS[field][0])

    for index, value in enumerate(values):
        salon = _create_salon(slug=f"look-salon-{index}", **{field: value})
        salon.refresh_from_db()
        assert getattr(salon, field) == value


@pytest.mark.parametrize("field", CHOICE_FIELDS)
def test_unknown_value_is_rejected_by_its_constraint(field):
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _create_salon(**{field: "unknown"})

    assert f"salon_{field}_valid" in str(exc_info.value)


# --- model validation -----------------------------------------------------------


@pytest.mark.parametrize("field", CHOICE_FIELDS)
def test_full_clean_rejects_an_unknown_choice(salon, field):
    setattr(salon, field, "unknown")

    with pytest.raises(ValidationError) as exc_info:
        salon.full_clean()

    assert [error.code for error in exc_info.value.error_dict[field]] == ["invalid_choice"]


# --- the model fields follow tenants/look.py ------------------------------------


@pytest.mark.parametrize("field", CHOICE_FIELDS)
def test_field_choices_and_default_match_the_look_allowlist(field):
    look = _look()
    allowlist_name, default_name = CHOICE_FIELDS[field]
    model_field = Salon._meta.get_field(field)

    assert [value for value, _label in model_field.choices] == list(getattr(look, allowlist_name))
    assert model_field.default == getattr(look, default_name)


# --- the backend-only lists in tenants/look.py ----------------------------------


@pytest.mark.parametrize(
    ("allowlist_name", "default_name", "values", "default"),
    [
        ("HEADLINE_PLACEMENTS", "DEFAULT_HEADLINE_PLACEMENT", ("card", "cover"), "card"),
        ("EMPTY_BLOCK_DISPLAYS", "DEFAULT_EMPTY_BLOCK_DISPLAY", ("hidden", "caption"), "hidden"),
        ("SPECIALIST_WORDINGS", "DEFAULT_SPECIALIST_WORDING", ("feminine", "general"), "feminine"),
    ],
)
def test_backend_only_look_lists_have_the_agreed_values_and_default(
    allowlist_name, default_name, values, default
):
    look = _look()

    assert tuple(getattr(look, allowlist_name)) == values
    assert getattr(look, default_name) == default
