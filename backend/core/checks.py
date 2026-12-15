"""
Startup check of MEDIA_URL (docs/DECISIONS.md § Salon onboarding, "Photo
storage and processing"), registered in CoreConfig.ready().

The API returns photo URLs from the storage, and FileSystemStorage builds
them from MEDIA_URL. A relative MEDIA_URL would make those URLs depend on
whichever host requests them (Next.js server fetches use the internal
container host), so anything but an absolute http(s) URL with a host is an
error. The trailing slash is Django's own check (urls.E006).
"""

from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit

from django.apps import AppConfig
from django.conf import settings
from django.core.checks import Error


def check_media_url(app_configs: Sequence[AppConfig] | None, **kwargs: Any) -> list[Error]:
    media_url = settings.MEDIA_URL
    parts = urlsplit(media_url)
    if parts.scheme in ("http", "https") and parts.netloc:
        return []
    return [
        Error(
            f"MEDIA_URL must be an absolute http(s) URL with a host; got {media_url!r}.",
            hint="In development: http://localhost:<HOST_BACKEND_PORT>/media/",
            id="core.E001",
        )
    ]
