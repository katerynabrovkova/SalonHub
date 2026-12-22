"""
Gallery API views (docs/DECISIONS.md § "Salon look", "Gallery of works").
"""

from django.db.models import QuerySet
from rest_framework import generics
from rest_framework.permissions import AllowAny

from accounts.views import PublicEndpointMixin
from gallery.models import GalleryItem
from gallery.serializers import GalleryWorkSerializer
from gallery.services import filter_works, visible_works


class GalleryListView(PublicEndpointMixin, generics.ListAPIView):
    """
    Public list of the salon's works (`GET /api/v1/salons/<slug>/gallery/`),
    filtered by `?category=` and `?specialist=`. It answers even when the
    salon's `show_gallery` is off: that flag is a display setting.
    """

    permission_classes = [AllowAny]
    serializer_class = GalleryWorkSerializer

    def get_queryset(self) -> QuerySet[GalleryItem]:
        params = self.request.query_params
        return filter_works(
            visible_works(), category=params.get("category"), specialist=params.get("specialist")
        )
