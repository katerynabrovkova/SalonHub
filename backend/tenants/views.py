"""
Tenants API views (docs/DECISIONS.md § "Resolution: frontend price display
shows no currency unit", part (B)).
"""

from rest_framework import generics
from rest_framework.permissions import AllowAny

from accounts.views import PublicEndpointMixin
from tenants.models import Salon
from tenants.serializers import SalonInfoSerializer, SalonProfileSerializer


class SalonInfoDetailView(PublicEndpointMixin, generics.RetrieveAPIView):
    """
    Public read of the current request's own salon (`GET
    /api/v1/salons/<slug>/`), same read-access posture as catalog's public
    reads (AllowAny). `Salon` isn't a TenantScopedModel — it's the tenant
    root, with no tenant-scoped manager to filter through the way catalog's
    views do — so the target row is `request.salon`, the whole row
    `TenantResolutionMiddleware` already loaded for this request (an unknown
    or inactive slug never reaches the view), never fetched again and never
    resolved from a URL kwarg — this view's URL carries no further segment
    after the shared `<slug>` prefix.
    """

    permission_classes = [AllowAny]
    serializer_class = SalonInfoSerializer

    def get_object(self) -> Salon:
        salon: Salon = self.request.salon  # type: ignore[attr-defined]
        return salon


class SalonProfileDetailView(PublicEndpointMixin, generics.RetrieveAPIView):
    """
    Public read of the current request's own salon profile (`GET
    /api/v1/salons/<slug>/profile/`): the page content (docs/DECISIONS.md §
    "Salon look", "Salon APIs"). Same access and the same target row as
    SalonInfoDetailView: AllowAny with no authentication, and
    `request.salon`, never fetched again and never resolved from a URL kwarg.
    """

    permission_classes = [AllowAny]
    serializer_class = SalonProfileSerializer

    def get_object(self) -> Salon:
        salon: Salon = self.request.salon  # type: ignore[attr-defined]
        return salon
