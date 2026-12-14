"""
Stage 19: `Salon.timezone` is validated (docs/DECISIONS.md § Timezone and
§ Django admin). Every key of zoneinfo.available_timezones() except
"Factory" is valid, old aliases included; the field validator runs on
full_clean() (Django admin and the salon import), and admin offers a
dropdown of the valid zones.
"""

import pytest
from django import forms
from django.core.exceptions import ValidationError

from core.validators import validate_timezone
from tenants.models import Salon
from tests.admin_forms import change_url, form_post_data, rendered_form

pytestmark = pytest.mark.django_db

UNKNOWN_ZONE = "Unknown time zone."
AREAS = {
    "Africa",
    "America",
    "Antarctica",
    "Asia",
    "Atlantic",
    "Australia",
    "Europe",
    "Indian",
    "Pacific",
}


@pytest.mark.parametrize("zone", ["Asia/Tbilisi", "Europe/Kyiv", "Europe/Kiev"])
def test_validate_timezone_accepts_a_known_zone_and_an_old_alias(zone):
    validate_timezone(zone)


@pytest.mark.parametrize(
    "zone",
    # Not an "Area/City" zone of the nine areas: unknown, empty, legacy
    # aliases, Etc/* (inverted signs), UTC aliases, and the server's own
    # local time (docs/DECISIONS.md § Timezone).
    ["Mars/Olympus", "", "Factory", "Etc/GMT+4", "US/Michigan", "localtime", "UTC"],
)
def test_validate_timezone_rejects_an_unknown_zone(zone):
    with pytest.raises(ValidationError) as excinfo:
        validate_timezone(zone)

    assert excinfo.value.messages == [UNKNOWN_ZONE]


def test_salon_full_clean_rejects_an_unknown_zone(salon):
    salon.timezone = "Mars/Olympus"

    with pytest.raises(ValidationError) as excinfo:
        salon.full_clean()

    assert excinfo.value.message_dict.get("timezone") == [UNKNOWN_ZONE]


def test_salon_admin_offers_a_dropdown_of_valid_zones(client, superuser, salon):
    client.force_login(superuser)

    form = rendered_form(client, change_url(salon))

    field = form.fields["timezone"]
    assert isinstance(field.widget, forms.Select)
    values = set(_option_values(field.choices))
    assert {"Asia/Tbilisi", "Europe/Kyiv", "Europe/Kiev"} <= values
    assert "Factory" not in values
    assert form["timezone"].value() == salon.timezone


def test_salon_admin_dropdown_groups_the_zones_by_area(client, superuser, salon):
    client.force_login(superuser)

    form = rendered_form(client, change_url(salon))

    groups = {
        label: [value for value, _label in options]
        for label, options in form.fields["timezone"].choices
        if isinstance(options, list | tuple)
    }
    assert "Asia/Tbilisi" in groups.get("Asia", [])
    assert list(groups) == sorted(groups)
    assert set(groups) <= AREAS
    assert groups["Asia"] == sorted(groups["Asia"])


def _option_values(choices) -> list[str]:
    """Option values of a flat or grouped (optgroup) choices list."""
    values: list[str] = []
    for value, label_or_options in choices:
        if isinstance(label_or_options, list | tuple):
            values.extend(option for option, _label in label_or_options)
        else:
            values.append(value)
    return values


def test_salon_admin_post_with_an_unknown_zone_is_a_field_error(client, superuser, salon):
    client.force_login(superuser)
    data = form_post_data(rendered_form(client, change_url(salon)))
    data["timezone"] = "Mars/Olympus"

    response = client.post(change_url(salon), data)

    assert response.status_code == 200
    assert "timezone" in response.context["adminform"].form.errors
    assert Salon.objects.get(pk=salon.pk).timezone == "Europe/Kyiv"
