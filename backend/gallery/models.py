from django.db import models

from catalog.models import Service
from core.models import TenantScopedModel, TimeStamped
from specialists.models import Specialist


class GalleryItem(TenantScopedModel, TimeStamped):
    """
    One finished work in the salon's gallery (docs/DECISIONS.md § "Salon
    look", "Gallery of works"). Its category comes from the service. Both
    foreign keys also have a composite FK with `salon` (the migration), so a
    work, its service and its specialist are always of one salon.
    """

    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="gallery_items")
    # SET_NULL empties only this column, never `salon`; PostgreSQL does not
    # check the composite FK while it is null.
    specialist = models.ForeignKey(
        Specialist, on_delete=models.SET_NULL, null=True, blank=True, related_name="gallery_items"
    )
    # At most 6 per salon, checked by the salon import (block F), not here.
    show_on_home = models.BooleanField(default=False)

    class Meta(TenantScopedModel.Meta):
        abstract = False
        # Newest first; `id` breaks ties.
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["salon", "-created_at", "-id"], name="galleryitem_newest_idx"),
        ]
