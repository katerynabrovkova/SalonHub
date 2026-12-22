"""
Gallery API views (docs/DECISIONS.md § "Salon look", "Gallery of works").
"""

from django.db.models import QuerySet
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.views import PublicEndpointMixin
from gallery.models import GalleryItem
from gallery.serializers import GalleryFilterOptionSerializer, GalleryWorkSerializer
from gallery.services import (
    filter_categories,
    filter_specialists,
    filter_works,
    home_works,
    visible_works,
)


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


class GalleryHomeView(PublicEndpointMixin, APIView):
    """
    Public works for the home page (`GET /api/v1/salons/<slug>/gallery/home/`):
    a plain list of 0 to 6 works, not paginated. Like the list, it answers
    even when `show_gallery` is off.
    """

    permission_classes = [AllowAny]

    def get(self, request: Request, *args: object, **kwargs: object) -> Response:
        serializer = GalleryWorkSerializer(home_works(), many=True, context={"request": request})
        return Response(serializer.data)


class GalleryFiltersView(PublicEndpointMixin, APIView):
    """
    Public filter options for the works page (`GET
    /api/v1/salons/<slug>/gallery/filters/`): the categories and specialists
    that find at least one work in the list. The two do not narrow each other.
    """

    permission_classes = [AllowAny]

    def get(self, request: Request, *args: object, **kwargs: object) -> Response:
        context = {"request": request}
        return Response(
            {
                "categories": GalleryFilterOptionSerializer(
                    filter_categories(), many=True, context=context
                ).data,
                "specialists": GalleryFilterOptionSerializer(
                    filter_specialists(), many=True, context=context
                ).data,
            }
        )
