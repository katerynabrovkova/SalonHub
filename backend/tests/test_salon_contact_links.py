"""
Stage 19 block D, sub-step D4: the contact and map link builders in
tenants/contacts.py (docs/DECISIONS.md § "Salon look", "Contact fields on
`Salon`" and "Map location").

Pure functions of the stored values (no ORM, no settings), so these tests
need no database:

- `tel:<E.164>`, `https://wa.me/<digits>`,
  `viber://chat?number=<E.164, URL-encoded>`, `https://t.me/<name>`,
  `https://www.instagram.com/<name>/`, `https://www.facebook.com/<value>`.
- Google Maps `https://www.google.com/maps/search/?api=1&query=<lat>,<lng>`
  with the query encoded; Apple Maps
  `https://maps.apple.com/?ll=<lat>,<lng>&q=<label, encoded>`.
- An empty value gives None.
- Coordinates come from the Decimal with exactly 6 decimals, never through a
  float.
- Every value is encoded, even though the validators already restrict it.

The Apple Maps label is a plain string argument here; resolving the salon
name for ?lang= is the profile's job
(tests/test_salon_profile_contact_keys.py).
"""

from decimal import Decimal

import pytest

from tenants import contacts

LAT = Decimal("41.716667")
LNG = Decimal("44.783333")

CONTACT_LINKS = [
    ("phone_link", "+995555123456", "tel:+995555123456"),
    ("whatsapp_link", "+995555123456", "https://wa.me/995555123456"),
    ("viber_link", "+995555123456", "viber://chat?number=%2B995555123456"),
    ("telegram_link", "bella_demo", "https://t.me/bella_demo"),
    ("instagram_link", "bella.demo", "https://www.instagram.com/bella.demo/"),
    ("facebook_link", "BellaDemo", "https://www.facebook.com/BellaDemo"),
]
CONTACT_BUILDERS = [builder for builder, _value, _link in CONTACT_LINKS]


@pytest.mark.parametrize(("builder", "value", "link"), CONTACT_LINKS, ids=CONTACT_BUILDERS)
def test_contact_link(builder, value, link):
    assert getattr(contacts, builder)(value) == link


@pytest.mark.parametrize("builder", CONTACT_BUILDERS)
def test_empty_contact_gives_none(builder):
    assert getattr(contacts, builder)("") is None


# A value no validator lets through: a space, a slash and a question mark
# must not change the link's shape. Viber's encoding is already in
# test_contact_link (the `+` as %2B).
@pytest.mark.parametrize(
    ("builder", "value", "link"),
    [
        ("phone_link", "+1 2/3?", "tel:+1%202%2F3%3F"),
        ("whatsapp_link", "+1 2/3?", "https://wa.me/1%202%2F3%3F"),
        ("telegram_link", "a b/c?", "https://t.me/a%20b%2Fc%3F"),
        ("instagram_link", "a b/c?", "https://www.instagram.com/a%20b%2Fc%3F/"),
        ("facebook_link", "a b/c?", "https://www.facebook.com/a%20b%2Fc%3F"),
    ],
    ids=["phone_link", "whatsapp_link", "telegram_link", "instagram_link", "facebook_link"],
)
def test_contact_link_encodes_the_value(builder, value, link):
    assert getattr(contacts, builder)(value) == link


def test_google_maps_link():
    assert contacts.google_maps_link(LAT, LNG) == (
        "https://www.google.com/maps/search/?api=1&query=41.716667%2C44.783333"
    )


def test_apple_maps_link_encodes_the_label():
    # Cyrillic and Georgian letters, a space and an & (which would otherwise
    # start a new query parameter).
    assert contacts.apple_maps_link(LAT, LNG, "Белла & ბელა") == (
        "https://maps.apple.com/?ll=41.716667,44.783333"
        "&q=%D0%91%D0%B5%D0%BB%D0%BB%D0%B0%20%26%20%E1%83%91%E1%83%94%E1%83%9A%E1%83%90"
    )


# 0.000001 prints as 1e-06 through a float; -41.7 needs padding to 6 decimals.
@pytest.mark.parametrize(
    ("builder", "link"),
    [
        (
            "google_maps_link",
            "https://www.google.com/maps/search/?api=1&query=0.000001%2C-41.700000",
        ),
        ("apple_maps_link", "https://maps.apple.com/?ll=0.000001,-41.700000&q=Bella"),
    ],
    ids=["google_maps_link", "apple_maps_link"],
)
def test_map_link_formats_the_decimals_with_exactly_6_places(builder, link):
    args = (Decimal("0.000001"), Decimal("-41.7"))
    if builder == "apple_maps_link":
        args += ("Bella",)

    assert getattr(contacts, builder)(*args) == link


def test_map_links_without_coordinates_give_none():
    assert contacts.google_maps_link(None, None) is None
    assert contacts.apple_maps_link(None, None, "Bella") is None
