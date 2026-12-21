"""
Stage 19 block D, sub-step D6: the five keys block D adds to the public
salon profile, `GET /api/v1/salons/<slug>/profile/` (docs/DECISIONS.md §
"Salon look", "Salon APIs", "Contact fields on `Salon`", "Map location";
§ Scheduling, "Salon opening hours are content only").

- `contacts`: exactly phone, whatsapp, viber, telegram, instagram, facebook;
  each null when empty, otherwise exactly {"value", "url"}. The numbers'
  value is the international format, the account names' value is the stored
  name as is (no "@", decided 21.12.2026); url is the tenants/contacts.py
  link.
- `address` and `how_to_find_us`: resolved for ?lang= with the usual
  fallback, "" when empty.
- `map`: null without coordinates, otherwise exactly latitude and longitude
  (JSON numbers), google_maps_url and apple_maps_url; the Apple Maps label is
  the salon name resolved for ?lang= (`Salon.name` is translatable).
- `opening_hours`: null without rows, otherwise the rows ordered by weekday,
  each exactly {"weekday", "opens", "closes"} with "HH:MM" times.
- Two salons: each profile shows only its own values.

Every field gets a value no other field has (the WhatsApp number differs from
the phone, the latitude from the longitude), so a swapped mapping fails.

The exact key set and the query count are in tests/test_salon_profile_api.py.
Not here: the assistant (D7), the frontend.
"""

import datetime as dt
import logging
from typing import Any

import pytest
from rest_framework.test import APIClient

from tenants.models import OpeningHours, Salon
from tests.conftest import enable_uk

pytestmark = pytest.mark.django_db

CONTACT_KEYS = ("phone", "whatsapp", "viber", "telegram", "instagram", "facebook")


def _update(salon: Salon, **fields: Any) -> None:
    Salon.objects.filter(pk=salon.pk).update(**fields)


def _hours(salon: Salon, weekday: int, opens: dt.time, closes: dt.time) -> None:
    OpeningHours.unscoped_objects.create(salon=salon, weekday=weekday, opens=opens, closes=closes)


def _get(salon: Salon, params: dict[str, str] | None = None) -> dict[str, Any]:
    response = APIClient().get(f"/api/v1/salons/{salon.slug}/profile/", params or {})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def _i18n_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "core.i18n"]


# --- empty salon ------------------------------------------------------------------


def test_profile_new_keys_are_empty_for_a_salon_without_them(salon):
    # The fixture salon has no contacts, address, hint, coordinates or hours.
    body = _get(salon)

    assert body["contacts"] == dict.fromkeys(CONTACT_KEYS)
    assert body["address"] == ""
    assert body["how_to_find_us"] == ""
    assert body["map"] is None
    assert body["opening_hours"] is None


# --- contacts ---------------------------------------------------------------------


def test_profile_contacts_show_each_value_and_link(salon):
    _update(
        salon,
        phone="+380440000000",
        whatsapp="+995555123456",
        viber="+380441234567",
        telegram="bella_chat",
        instagram="bella.studio",
        facebook="BellaPage",
    )

    assert _get(salon)["contacts"] == {
        "phone": {"value": "+380 44 000 0000", "url": "tel:+380440000000"},
        "whatsapp": {"value": "+995 555 12 34 56", "url": "https://wa.me/995555123456"},
        "viber": {"value": "+380 44 123 4567", "url": "viber://chat?number=%2B380441234567"},
        "telegram": {"value": "bella_chat", "url": "https://t.me/bella_chat"},
        "instagram": {"value": "bella.studio", "url": "https://www.instagram.com/bella.studio/"},
        "facebook": {"value": "BellaPage", "url": "https://www.facebook.com/BellaPage"},
    }


def test_profile_contacts_left_empty_are_null(salon):
    # Only Viber and a numeric Facebook page id: every other key stays, as null.
    _update(salon, viber="+380441234567", facebook="1234567890")

    assert _get(salon)["contacts"] == {
        "phone": None,
        "whatsapp": None,
        "viber": {"value": "+380 44 123 4567", "url": "viber://chat?number=%2B380441234567"},
        "telegram": None,
        "instagram": None,
        "facebook": {"value": "1234567890", "url": "https://www.facebook.com/1234567890"},
    }


# --- address and how_to_find_us ---------------------------------------------------


def test_profile_address_and_hint_resolve_for_requested_lang(salon):
    enable_uk(salon)
    _update(
        salon,
        address={"en": "1 Rustaveli Ave", "uk": "просп. Руставелі, 1"},
        how_to_find_us={"en": "Yard entrance", "uk": "Вхід з двору"},
    )

    body = _get(salon, {"lang": "uk"})

    assert body["address"] == "просп. Руставелі, 1"
    assert body["how_to_find_us"] == "Вхід з двору"


def test_profile_address_and_hint_fall_back_to_main_language_with_warning(salon, caplog):
    enable_uk(salon)
    _update(salon, address={"en": "1 Rustaveli Ave"}, how_to_find_us={"en": "Yard entrance"})

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        body = _get(salon, {"lang": "uk"})

    assert body["address"] == "1 Rustaveli Ave"
    assert body["how_to_find_us"] == "Yard entrance"
    warnings = _i18n_warnings(caplog)
    for field in ("address", "how_to_find_us"):
        assert (
            "translation fell back to the main language: "
            f"salon_id={salon.id} model=tenants.Salon field={field} requested=uk main=en"
        ) in warnings


# --- map --------------------------------------------------------------------------


def test_profile_map_has_coordinates_as_numbers_and_both_links(salon):
    _update(salon, latitude="41.716667", longitude="44.783333")

    map_ = _get(salon)["map"]

    assert map_ == {
        "latitude": 41.716667,
        "longitude": 44.783333,
        "google_maps_url": "https://www.google.com/maps/search/?api=1&query=41.716667%2C44.783333",
        "apple_maps_url": "https://maps.apple.com/?ll=41.716667,44.783333&q=Bella%20Demo%20Salon",
    }
    # The coordinates are JSON numbers, not strings: they are not money.
    assert type(map_["latitude"]) is float
    assert type(map_["longitude"]) is float


def test_profile_apple_maps_label_is_the_name_for_requested_lang(salon):
    enable_uk(salon)
    _update(
        salon,
        name={"en": "Bella Demo Salon", "uk": "Белла"},
        latitude="41.716667",
        longitude="44.783333",
    )

    map_ = _get(salon, {"lang": "uk"})["map"]

    assert map_["apple_maps_url"] == (
        "https://maps.apple.com/?ll=41.716667,44.783333&q=%D0%91%D0%B5%D0%BB%D0%BB%D0%B0"
    )


# --- opening hours ----------------------------------------------------------------


def test_profile_opening_hours_are_ordered_by_weekday(salon):
    # Created out of weekday order, so an order by id fails. Tuesday,
    # Thursday, Friday and Saturday have no row: closed, not listed.
    _hours(salon, 6, dt.time(11, 0), dt.time(16, 45))
    _hours(salon, 0, dt.time(9, 0), dt.time(18, 0))
    _hours(salon, 2, dt.time(10, 30), dt.time(19, 15))

    assert _get(salon)["opening_hours"] == [
        {"weekday": 0, "opens": "09:00", "closes": "18:00"},
        {"weekday": 2, "opens": "10:30", "closes": "19:15"},
        {"weekday": 6, "opens": "11:00", "closes": "16:45"},
    ]


# --- two salons -------------------------------------------------------------------


def test_profile_new_keys_return_each_salons_own_values(salon, other_salon):
    _update(
        salon,
        phone="+380440000000",
        instagram="bella.studio",
        address={"en": "1 Rustaveli Ave"},
        how_to_find_us={"en": "Yard entrance"},
        latitude="41.716667",
        longitude="44.783333",
    )
    _hours(salon, 0, dt.time(9, 0), dt.time(18, 0))
    _update(
        other_salon,
        phone="+995322000000",
        telegram="other_chat",
        address={"en": "2 Chavchavadze Ave"},
        how_to_find_us={"en": "Blue gate"},
        latitude="50.450001",
        longitude="30.523333",
    )
    _hours(other_salon, 1, dt.time(10, 0), dt.time(20, 0))
    _hours(other_salon, 5, dt.time(11, 0), dt.time(15, 0))

    a = _get(salon)
    b = _get(other_salon)

    assert {key: a[key] for key in ("contacts", "address", "how_to_find_us", "map")} == {
        "contacts": {
            "phone": {"value": "+380 44 000 0000", "url": "tel:+380440000000"},
            "whatsapp": None,
            "viber": None,
            "telegram": None,
            "instagram": {
                "value": "bella.studio",
                "url": "https://www.instagram.com/bella.studio/",
            },
            "facebook": None,
        },
        "address": "1 Rustaveli Ave",
        "how_to_find_us": "Yard entrance",
        "map": {
            "latitude": 41.716667,
            "longitude": 44.783333,
            "google_maps_url": (
                "https://www.google.com/maps/search/?api=1&query=41.716667%2C44.783333"
            ),
            "apple_maps_url": (
                "https://maps.apple.com/?ll=41.716667,44.783333&q=Bella%20Demo%20Salon"
            ),
        },
    }
    assert a["opening_hours"] == [{"weekday": 0, "opens": "09:00", "closes": "18:00"}]

    assert {key: b[key] for key in ("contacts", "address", "how_to_find_us", "map")} == {
        "contacts": {
            "phone": {"value": "+995 32 200 00 00", "url": "tel:+995322000000"},
            "whatsapp": None,
            "viber": None,
            "telegram": {"value": "other_chat", "url": "https://t.me/other_chat"},
            "instagram": None,
            "facebook": None,
        },
        "address": "2 Chavchavadze Ave",
        "how_to_find_us": "Blue gate",
        "map": {
            "latitude": 50.450001,
            "longitude": 30.523333,
            "google_maps_url": (
                "https://www.google.com/maps/search/?api=1&query=50.450001%2C30.523333"
            ),
            "apple_maps_url": "https://maps.apple.com/?ll=50.450001,30.523333&q=Other%20Salon",
        },
    }
    assert b["opening_hours"] == [
        {"weekday": 1, "opens": "10:00", "closes": "20:00"},
        {"weekday": 5, "opens": "11:00", "closes": "15:00"},
    ]
