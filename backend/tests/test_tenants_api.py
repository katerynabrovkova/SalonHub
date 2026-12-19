"""
Tenants API tests (docs/DECISIONS.md § "Resolution: frontend price display
shows no currency unit", part (B)).
"""

import pytest
from rest_framework.test import APIClient

from tenants.models import Salon
from tests.conftest import enable_uk

pytestmark = pytest.mark.django_db


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def _salon_detail_url(salon) -> str:
    return f"/api/v1/salons/{salon.slug}/"


# --- public read: returns the requested salon's own currency ---------------


def test_get_salon_info_returns_currency(client, salon):
    response = client.get(_salon_detail_url(salon))

    assert response.status_code == 200
    assert response.json() == {
        "name": "Bella Demo Salon",
        "currency": "UAH",
        "assistant_enabled": False,
        "assistant_starters": [],
        "main_language": "en",
        "enabled_languages": ["en"],
        "palette": "bordo-cream",
        "button_shape": "round",
        "heading_font": "yeseva-one",
    }


def test_get_salon_info_returns_the_requesting_salons_own_currency(client, salon):
    other_currency_salon = Salon.objects.create(
        name={"en": "Dollar Salon"},
        slug="dollar-salon",
        currency="USD",
        contact_email="owner@dollar-salon.example",
    )

    bella_response = client.get(_salon_detail_url(salon))
    other_response = client.get(_salon_detail_url(other_currency_salon))

    assert bella_response.status_code == 200
    assert bella_response.json()["currency"] == "UAH"
    assert other_response.status_code == 200
    assert other_response.json()["currency"] == "USD"


# --- unknown slug: 404 -------------------------------------------------------


def test_get_salon_info_404_for_unknown_slug(client):
    response = client.get("/api/v1/salons/no-such-salon/")

    assert response.status_code == 404


# --- public read: no auth required -------------------------------------------


def test_get_salon_info_is_public(client, salon):
    response = client.get(_salon_detail_url(salon))

    assert response.status_code == 200


# --- narrow response shape: allowlisted keys only, nothing else ------------


def test_get_salon_info_only_exposes_allowlisted_fields(client, salon):
    response = client.get(_salon_detail_url(salon))

    assert response.status_code == 200
    assert set(response.json().keys()) == {
        "name",
        "currency",
        "assistant_enabled",
        "assistant_starters",
        "main_language",
        "enabled_languages",
        "palette",
        "button_shape",
        "heading_font",
    }


def test_get_salon_info_does_not_expose_contacts(client, salon):
    salon.phone = "+380 44 000 0000"
    salon.address = "1 Demo Street, Kyiv"
    salon.instagram_url = "https://instagram.com/bella-demo"
    salon.save(update_fields=["phone", "address", "instagram_url"])

    response = client.get(_salon_detail_url(salon))

    assert response.status_code == 200
    body = response.json()
    assert "phone" not in body
    assert "address" not in body
    assert "instagram_url" not in body


# --- assistant starters: resolved per ?lang=, empty items dropped -----------


def test_get_salon_info_resolves_starters_for_requested_lang(client, salon):
    enable_uk(salon)
    salon.assistant_starters = [
        {"en": "Book a manicure", "uk": "Записатися на манікюр"},
        {"en": "What are your prices?", "uk": "Які у вас ціни?"},
    ]
    salon.save(update_fields=["assistant_starters"])

    response = client.get(_salon_detail_url(salon), {"lang": "uk"})

    assert response.status_code == 200
    assert response.json().get("assistant_starters") == [
        "Записатися на манікюр",
        "Які у вас ціни?",
    ]


def test_get_salon_info_starters_fall_back_and_drop_empty_items(client, salon):
    # `uk` enabled, so the first item falls back to the main language (en).
    enable_uk(salon)
    salon.assistant_starters = [
        {"en": "Book a manicure"},
        {"en": "", "uk": ""},
        {"en": "What are your prices?", "uk": "Які у вас ціни?"},
    ]
    salon.save(update_fields=["assistant_starters"])

    response = client.get(_salon_detail_url(salon), {"lang": "uk"})

    assert response.status_code == 200
    assert response.json().get("assistant_starters") == [
        "Book a manicure",
        "Які у вас ціни?",
    ]


def test_get_salon_info_returns_each_salons_own_assistant_settings(client, salon, other_salon):
    salon.assistant_enabled = True
    salon.assistant_starters = [{"en": "Book a manicure"}]
    salon.save(update_fields=["assistant_enabled", "assistant_starters"])
    other_salon.assistant_starters = [{"en": "Book a pedicure"}]
    other_salon.save(update_fields=["assistant_starters"])

    salon_response = client.get(_salon_detail_url(salon))
    other_response = client.get(_salon_detail_url(other_salon))

    assert salon_response.status_code == 200
    assert salon_response.json() == {
        "name": "Bella Demo Salon",
        "currency": "UAH",
        "assistant_enabled": True,
        "assistant_starters": ["Book a manicure"],
        "main_language": "en",
        "enabled_languages": ["en"],
        "palette": "bordo-cream",
        "button_shape": "round",
        "heading_font": "yeseva-one",
    }
    assert other_response.status_code == 200
    assert other_response.json() == {
        "name": "Other Salon",
        "currency": "UAH",
        "assistant_enabled": False,
        "assistant_starters": ["Book a pedicure"],
        "main_language": "en",
        "enabled_languages": ["en"],
        "palette": "bordo-cream",
        "button_shape": "round",
        "heading_font": "yeseva-one",
    }


# --- salon name: resolved to a plain string per ?lang= ---------------------


def test_get_salon_info_resolves_name_for_requested_lang(client, salon):
    enable_uk(salon)
    salon.name = {"en": "Bella", "uk": "Белла"}
    salon.save(update_fields=["name"])

    response = client.get(_salon_detail_url(salon), {"lang": "uk"})

    assert response.status_code == 200
    assert response.json().get("name") == "Белла"


def test_get_salon_info_name_falls_back_to_main_language(client, salon):
    enable_uk(salon)
    salon.name = {"en": "Bella"}
    salon.save(update_fields=["name"])

    response = client.get(_salon_detail_url(salon), {"lang": "uk"})

    assert response.status_code == 200
    assert response.json().get("name") == "Bella"


def test_get_salon_info_name_not_in_the_main_language_is_empty_without_lang(client, salon):
    # Main language `en`, name only in `uk`: no "first filled language"
    # step any more (docs/DECISIONS.md § Localization (content), "Fallback
    # per field").
    salon.name = {"uk": "Белла"}
    salon.save(update_fields=["name"])

    response = client.get(_salon_detail_url(salon))

    assert response.status_code == 200
    assert response.json().get("name") == ""


# --- languages: raw codes, each salon's own, never resolved by ?lang= -------


def test_get_salon_info_returns_each_salons_own_languages(client):
    uk_main_salon = Salon.objects.create(
        name={"uk": "Белла"},
        slug="uk-main-salon",
        currency="UAH",
        contact_email="owner@uk-main-salon.example",
        main_language="uk",
        enabled_languages=["uk", "en"],
    )
    en_only_salon = Salon.objects.create(
        name={"en": "Bella"},
        slug="en-only-salon",
        currency="UAH",
        contact_email="owner@en-only-salon.example",
        main_language="en",
        enabled_languages=["en"],
    )

    for params in ({}, {"lang": "en"}):
        uk_body = client.get(_salon_detail_url(uk_main_salon), params).json()
        en_body = client.get(_salon_detail_url(en_only_salon), params).json()

        assert uk_body["main_language"] == "uk"
        assert uk_body["enabled_languages"] == ["uk", "en"]
        assert en_body["main_language"] == "en"
        assert en_body["enabled_languages"] == ["en"]


# --- look: palette, button shape, heading font as raw keys ------------------


def _set_look(salon: Salon, palette: str, button_shape: str, heading_font: str) -> None:
    salon.palette = palette
    salon.button_shape = button_shape
    salon.heading_font = heading_font
    salon.save(update_fields=["palette", "button_shape", "heading_font"])


def test_get_salon_info_returns_each_salons_own_look(client, salon, other_salon):
    _set_look(salon, palette="olive-linen", button_shape="soft", heading_font="lora")
    _set_look(other_salon, palette="wine-ivory", button_shape="round", heading_font="montserrat")

    salon_body = client.get(_salon_detail_url(salon)).json()
    other_body = client.get(_salon_detail_url(other_salon)).json()

    assert (salon_body["palette"], salon_body["button_shape"], salon_body["heading_font"]) == (
        "olive-linen",
        "soft",
        "lora",
    )
    assert (other_body["palette"], other_body["button_shape"], other_body["heading_font"]) == (
        "wine-ivory",
        "round",
        "montserrat",
    )


def test_get_salon_info_look_is_raw_keys_whatever_the_lang(client, salon):
    enable_uk(salon)
    salon.name = {"en": "Bella", "uk": "Белла"}
    salon.save(update_fields=["name"])
    _set_look(salon, palette="mocha-powder", button_shape="soft", heading_font="playfair-display")

    for params in ({}, {"lang": "en"}, {"lang": "uk"}):
        body = client.get(_salon_detail_url(salon), params).json()

        assert (body["palette"], body["button_shape"], body["heading_font"]) == (
            "mocha-powder",
            "soft",
            "playfair-display",
        )
    # `?lang=` did take effect on the translated field of the same response.
    assert client.get(_salon_detail_url(salon), {"lang": "uk"}).json()["name"] == "Белла"


def test_get_salon_info_query_count(client, salon, django_assert_num_queries):
    # 1 query: the Salon lookup in TenantResolutionMiddleware, which loads the
    # whole row (no .only()/.defer()), so the view serializes request.salon
    # with no second fetch and reading the look fields costs nothing extra.
    # The view is public (no authentication, so no account or session query).
    with django_assert_num_queries(1):
        response = client.get(_salon_detail_url(salon))
    assert response.status_code == 200
