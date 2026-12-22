import re
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import admin
from django.http import HttpRequest
from django.http.response import HttpResponseBase
from django.urls import URLPattern, include, path, re_path
from django.views.static import serve


def _serve_media(request: HttpRequest, path: str) -> HttpResponseBase:
    # MEDIA_ROOT is read per request, not captured at import.
    return serve(request, path, document_root=settings.MEDIA_ROOT)


def _dev_media_urlpatterns() -> list[URLPattern]:
    """
    Django serves MEDIA_ROOT only when DEBUG (docs/DECISIONS.md § Salon
    onboarding, "Photo storage and processing"). Not
    django.conf.urls.static.static(): it returns no route at all when the
    prefix has a host, and MEDIA_URL is always absolute here. The route
    prefix is MEDIA_URL's path; a bare "/" path would make every URL a
    media URL, so it serves nothing.
    """
    if not settings.DEBUG:
        return []
    prefix = urlsplit(settings.MEDIA_URL).path.lstrip("/")
    if not prefix:
        return []
    return [re_path(rf"^{re.escape(prefix)}(?P<path>.*)$", _serve_media)]


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/webhooks/", include("payments.urls")),
    path("api/v1/salons/<slug:slug>/", include("accounts.salon_urls")),
    path("api/v1/salons/<slug:slug>/", include("tenants.urls")),
    path("api/v1/salons/<slug:slug>/", include("booking.urls")),
    path("api/v1/salons/<slug:slug>/", include("catalog.urls")),
    path("api/v1/salons/<slug:slug>/", include("specialists.urls")),
    path("api/v1/salons/<slug:slug>/", include("scheduling.urls")),
    path("api/v1/salons/<slug:slug>/", include("reviews.urls")),
    path("api/v1/salons/<slug:slug>/", include("gallery.urls")),
    path("api/v1/salons/<slug:slug>/", include("ai_assistant.urls")),
    *_dev_media_urlpatterns(),
]
