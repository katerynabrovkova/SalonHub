"""
A stored photo is served with its real type (docs/DECISIONS.md § Salon
onboarding, "Photo storage and processing"). Python 3.12's own table has no
WebP, and with `nosniff` a browser downloads an application/octet-stream file
instead of showing it.

When /media/ is served at all is in tests/test_media_settings.py.
"""

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from config.urls import _dev_media_urlpatterns


def test_a_stored_webp_is_served_as_image_webp(settings, rf):
    name = default_storage.save("salons/1/gallery/test.webp", ContentFile(b"photo-bytes"))
    # The dev server's own route: it exists only under DEBUG.
    settings.DEBUG = True
    [route] = _dev_media_urlpatterns()
    match = route.resolve(f"media/{name}")

    response = match.func(rf.get(f"/media/{name}"), *match.args, **match.kwargs)

    assert response.status_code == 200
    assert b"".join(response.streaming_content) == b"photo-bytes"
    assert response.headers["Content-Type"] == "image/webp"
