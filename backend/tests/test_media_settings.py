"""
Stage 19 photo pipeline, sub-step 1: Pillow, media settings and dev serving
(docs/DECISIONS.md § Salon onboarding, "Photo storage and processing").

- Pillow is built with WebP output and littlecms (ImageCms), which the
  photo pipeline needs.
- MEDIA_URL comes from the environment and has no default.
- The core.E001 system check refuses a MEDIA_URL that is not an absolute
  http(s) URL with a host: the API builds photo URLs from the storage,
  never from the request host. The trailing slash is Django's own check
  (urls.E006).
- /media/ is served by Django only when DEBUG.
"""

import importlib
import os
import subprocess
import sys

import pytest
from django.conf import settings as django_settings
from django.core.checks import Error
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import override_settings
from django.urls import clear_url_caches

import config.urls


def test_pillow_supports_webp_and_littlecms():
    from PIL import features

    assert features.check("webp") is True
    assert features.check("littlecms2") is True


# --- MEDIA_URL from the environment --------------------------------------------


def _import_base_settings(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Imports config.settings.base in a fresh interpreter with the given
    environment and prints its MEDIA_URL, so the running test process's
    settings are never touched."""
    return subprocess.run(
        [sys.executable, "-c", "from config.settings import base; print(base.MEDIA_URL)"],
        cwd=django_settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_media_url_is_read_from_env():
    env = {**os.environ, "MEDIA_URL": "http://env.test/files/"}

    result = _import_base_settings(env)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "http://env.test/files/"


def test_media_url_is_required():
    env = {key: value for key, value in os.environ.items() if key != "MEDIA_URL"}

    result = _import_base_settings(env)

    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert "MEDIA_URL" in result.stderr


# --- core.E001: MEDIA_URL must be absolute ----------------------------------------


@pytest.mark.parametrize(
    "media_url",
    ["/media/", "media/", "", "ftp://files.test/media/", "http:///media/"],
)
def test_media_url_check_rejects_non_absolute_url(settings, media_url):
    from core.checks import check_media_url

    settings.MEDIA_URL = media_url

    errors = check_media_url(None)

    assert [error.id for error in errors] == ["core.E001"]
    assert isinstance(errors[0], Error)


@pytest.mark.parametrize(
    "media_url", ["http://localhost:8001/media/", "https://cdn.salonhub.test/media/"]
)
def test_media_url_check_accepts_absolute_url(settings, media_url):
    from core.checks import check_media_url

    settings.MEDIA_URL = media_url

    assert check_media_url(None) == []


def test_media_url_check_is_registered(settings):
    settings.MEDIA_URL = "/media/"

    with pytest.raises(SystemCheckError) as excinfo:
        call_command("check")

    assert "core.E001" in str(excinfo.value)


# --- dev serving of /media/ ---------------------------------------------------------


@pytest.fixture
def reload_urlconf():
    """Rebuilds config.urls under the current settings (urlpatterns read
    DEBUG at import time); the teardown rebuilds it with DEBUG off."""

    def _reload() -> None:
        importlib.reload(config.urls)
        clear_url_caches()

    yield _reload
    with override_settings(DEBUG=False):
        _reload()


def _stored_file() -> str:
    return default_storage.save("salons/1/cover/test.webp", ContentFile(b"photo-bytes"))


def test_media_served_under_debug(client, settings, reload_urlconf):
    name = _stored_file()
    settings.DEBUG = True
    reload_urlconf()

    response = client.get(f"/media/{name}")

    assert response.status_code == 200
    assert b"".join(response.streaming_content) == b"photo-bytes"


def test_media_not_served_without_debug(client, settings, reload_urlconf):
    name = _stored_file()
    settings.DEBUG = False
    reload_urlconf()

    response = client.get(f"/media/{name}")

    assert response.status_code == 404
