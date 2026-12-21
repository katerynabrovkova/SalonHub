"""
Public salon profile endpoint (Stage 19, block C, C6; docs/DECISIONS.md §
"Salon look", "Salon APIs"): `GET /api/v1/salons/<slug>/profile/`, route
`tenants:salon-profile`, the page content that salon-info does not carry.

- Public (no authentication: an invalid access cookie is ignored), GET only.
  The salon is `request.salon`; an unknown or inactive slug is 404.
- Exactly: about, home_headline, cover, cover_focus, logo, show_reviews,
  show_gallery, show_team, headline_placement, empty_block_display,
  specialist_wording, contacts, address, how_to_find_us, map, opening_hours.
- `about` and `home_headline` resolve for `?lang=` like salon-info's `name`.
- `cover` and `logo` are absolute storage URLs (MEDIA_URL) or null;
  `cover_focus` is {"x", "y"}, null without a cover.
- No Cache-Control header.
"""

import datetime as dt
import logging
from typing import Any

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from tenants.models import OpeningHours, Salon
from tests.conftest import enable_uk

pytestmark = pytest.mark.django_db

PROFILE_KEYS = {
    "about",
    "home_headline",
    "cover",
    "cover_focus",
    "logo",
    "show_reviews",
    "show_gallery",
    "show_team",
    "headline_placement",
    "empty_block_display",
    "specialist_wording",
    "contacts",
    "address",
    "how_to_find_us",
    "map",
    "opening_hours",
}

# Stored photo names as the pipeline writes them (tests/test_salon_photos.py).
HEX32 = "3f2a9c4e" * 4
VALID_SHA256 = "0123456789abcdef" * 4


def _cover_name(salon: Salon) -> str:
    return f"salons/{salon.id}/cover/{HEX32}.webp"


def _logo_name(salon: Salon) -> str:
    return f"salons/{salon.id}/logo/{HEX32}.png"


def _profile_url(salon: Salon) -> str:
    return f"/api/v1/salons/{salon.slug}/profile/"


def _update(salon: Salon, **fields: Any) -> None:
    Salon.objects.filter(pk=salon.pk).update(**fields)


def _get(salon: Salon, params: dict[str, str] | None = None) -> dict[str, Any]:
    response = APIClient().get(_profile_url(salon), params or {})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def _i18n_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "core.i18n"]


# --- route and access ---------------------------------------------------------


def test_profile_route_name(salon):
    assert reverse("tenants:salon-profile", kwargs={"slug": salon.slug}) == _profile_url(salon)


def test_profile_is_public_and_ignores_a_garbage_access_cookie(salon):
    no_cookie = APIClient().get(_profile_url(salon))
    garbage_client = APIClient()
    garbage_client.cookies["access_token"] = "this-is-not-a-jwt"
    garbage = garbage_client.get(_profile_url(salon))

    assert no_cookie.status_code == 200
    assert garbage.status_code == 200
    assert garbage.json() == no_cookie.json()


def test_profile_404_for_unknown_slug(salon):
    response = APIClient().get("/api/v1/salons/no-such-salon/profile/")

    assert response.status_code == 404


def test_profile_404_for_inactive_salon(salon, other_salon):
    _update(salon, is_active=False)

    assert APIClient().get(_profile_url(salon)).status_code == 404
    assert APIClient().get(_profile_url(other_salon)).status_code == 200


def test_profile_post_is_405(salon):
    response = APIClient().post(_profile_url(salon), {}, format="json")

    assert response.status_code == 405


# --- shape ------------------------------------------------------------------------


def test_profile_exposes_exactly_the_profile_keys(salon):
    assert set(_get(salon).keys()) == PROFILE_KEYS


def test_profile_has_no_cache_control_header(salon):
    response = APIClient().get(_profile_url(salon))

    assert response.status_code == 200
    assert "Cache-Control" not in response.headers


# --- texts: resolved per ?lang= ---------------------------------------------------


@pytest.fixture
def bilingual_salon(salon):
    """Main language en, uk enabled, both texts in both languages."""
    enable_uk(salon)
    _update(
        salon,
        about={"en": "About us", "uk": "Про нас"},
        home_headline={"en": "Welcome", "uk": "Ласкаво просимо"},
    )
    return salon


def test_profile_texts_resolve_for_requested_lang(bilingual_salon):
    body = _get(bilingual_salon, {"lang": "uk"})

    assert body["about"] == "Про нас"
    assert body["home_headline"] == "Ласкаво просимо"


@pytest.mark.parametrize("params", [{}, {"lang": "ru"}], ids=["no_lang", "lang_not_enabled"])
def test_profile_texts_without_an_enabled_lang_are_the_main_language(
    bilingual_salon, caplog, params
):
    # `ru` is a supported language this salon has not enabled: answered as
    # the main language, which is not a fallback, so nothing is logged.
    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        body = _get(bilingual_salon, params)

    assert body["about"] == "About us"
    assert body["home_headline"] == "Welcome"
    assert _i18n_warnings(caplog) == []


def test_profile_texts_fall_back_to_main_language_with_warning(salon, caplog):
    enable_uk(salon)
    _update(salon, about={"en": "About us"}, home_headline={"en": "Welcome"})

    with caplog.at_level(logging.WARNING, logger="core.i18n"):
        body = _get(salon, {"lang": "uk"})

    assert body["about"] == "About us"
    assert body["home_headline"] == "Welcome"
    warnings = _i18n_warnings(caplog)
    for field in ("about", "home_headline"):
        assert (
            "translation fell back to the main language: "
            f"salon_id={salon.id} model=tenants.Salon field={field} requested=uk main=en"
        ) in warnings


def test_profile_empty_texts_are_empty_strings(salon):
    # The fixture salon has neither text: {} for both.
    body = _get(salon)

    assert body["about"] == ""
    assert body["home_headline"] == ""


# --- photos -----------------------------------------------------------------------


def test_profile_photos_are_absolute_storage_urls(settings, salon):
    settings.MEDIA_URL = "https://cdn.salonhub.test/files/"
    _update(
        salon,
        cover=_cover_name(salon),
        cover_source_sha256=VALID_SHA256,
        cover_focus_x=30,
        cover_focus_y=70,
        logo=_logo_name(salon),
        logo_source_sha256=VALID_SHA256,
    )

    body = _get(salon)

    assert body["cover"] == f"https://cdn.salonhub.test/files/{_cover_name(salon)}"
    assert body["logo"] == f"https://cdn.salonhub.test/files/{_logo_name(salon)}"
    assert f"salons/{salon.id}/" in body["cover"]
    assert f"salons/{salon.id}/" in body["logo"]
    assert body["cover_focus"] == {"x": 30, "y": 70}


def test_profile_photos_are_null_without_photos(salon):
    # A stored focus point without a cover is not exposed.
    _update(salon, cover_focus_x=30, cover_focus_y=70)

    body = _get(salon)

    assert body["cover"] is None
    assert body["cover_focus"] is None
    assert body["logo"] is None


# --- two salons -------------------------------------------------------------------


def test_profile_returns_each_salons_own_values(salon, other_salon):
    _update(
        salon,
        about={"en": "Bella about"},
        home_headline={"en": "Bella headline"},
        show_reviews=False,
        show_gallery=True,
        show_team=False,
        headline_placement="cover",
        empty_block_display="caption",
        specialist_wording="general",
    )
    _update(
        other_salon,
        about={"en": "Other about"},
        home_headline={"en": "Other headline"},
        show_reviews=True,
        show_gallery=False,
        show_team=True,
        headline_placement="card",
        empty_block_display="hidden",
        specialist_wording="feminine",
    )

    assert _get(salon) == {
        "about": "Bella about",
        "home_headline": "Bella headline",
        "cover": None,
        "cover_focus": None,
        "logo": None,
        "show_reviews": False,
        "show_gallery": True,
        "show_team": False,
        "headline_placement": "cover",
        "empty_block_display": "caption",
        "specialist_wording": "general",
        "contacts": dict.fromkeys(
            ("phone", "whatsapp", "viber", "telegram", "instagram", "facebook")
        ),
        "address": "",
        "how_to_find_us": "",
        "map": None,
        "opening_hours": None,
    }
    assert _get(other_salon) == {
        "about": "Other about",
        "home_headline": "Other headline",
        "cover": None,
        "cover_focus": None,
        "logo": None,
        "show_reviews": True,
        "show_gallery": False,
        "show_team": True,
        "headline_placement": "card",
        "empty_block_display": "hidden",
        "specialist_wording": "feminine",
        "contacts": dict.fromkeys(
            ("phone", "whatsapp", "viber", "telegram", "instagram", "facebook")
        ),
        "address": "",
        "how_to_find_us": "",
        "map": None,
        "opening_hours": None,
    }


# --- query count ------------------------------------------------------------------


def test_profile_query_count(bilingual_salon, django_assert_num_queries):
    _update(
        bilingual_salon,
        cover=_cover_name(bilingual_salon),
        cover_source_sha256=VALID_SHA256,
        logo=_logo_name(bilingual_salon),
        logo_source_sha256=VALID_SHA256,
    )
    for weekday in (0, 1):
        OpeningHours.unscoped_objects.create(
            salon=bilingual_salon, weekday=weekday, opens=dt.time(9, 0), closes=dt.time(18, 0)
        )

    # 2 queries: the Salon lookup in TenantResolutionMiddleware, which loads
    # the whole row, and one read of the opening hours (two rows, still one
    # query). Every other key is a column of that row: the texts resolve from
    # it (languages from request.salon), the photo URLs are built from the
    # stored names with no storage or DB access, and the view is public (no
    # account or session query).
    with django_assert_num_queries(2):
        response = APIClient().get(_profile_url(bilingual_salon), {"lang": "uk"})
    assert response.status_code == 200
