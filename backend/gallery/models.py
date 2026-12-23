from django.db import models
from django.db.models.functions import Cast, Concat

from catalog.models import Service
from core.fields import PhotoField
from core.models import TenantScopedModel, TimeStamped, import_key_constraints
from core.photo_kinds import PHOTO_SPECS, PhotoKind
from core.validators import import_key_validator
from specialists.models import Specialist


def _photo_checks(field: str, kind: PhotoKind) -> list[models.CheckConstraint]:
    """
    The four database checks of one photo (docs/DECISIONS.md § Salon
    onboarding, "Photo storage and processing"):
    - each focus value is a percent, 0 to 100;
    - a source hash exactly when there is a photo, as hashlib's hexdigest()
      writes it (64 lowercase hex digits);
    - a stored photo is exactly the pipeline's name in the row's own salon
      folder for this kind. Nothing else is allowed after the folder (no
      "..", no subfolder), and the slash after the id keeps salon 5 out of
      salons/50/.
    """
    focus_x, focus_y = f"{field}_focus_x", f"{field}_focus_y"
    source_hash = f"{field}_source_sha256"
    empty = models.Q(**{field: ""})
    own_path = Concat(
        models.Value("^salons/"),
        Cast("salon_id", models.CharField()),
        models.Value(f"/{kind}/[0-9a-f]{{32}}\\.{PHOTO_SPECS[kind].extension}$"),
        output_field=models.CharField(),
    )
    return [
        models.CheckConstraint(
            condition=models.Q(**{f"{focus_x}__gte": 0, f"{focus_x}__lte": 100}),
            name=f"galleryitem_{focus_x}_range",
        ),
        models.CheckConstraint(
            condition=models.Q(**{f"{focus_y}__gte": 0, f"{focus_y}__lte": 100}),
            name=f"galleryitem_{focus_y}_range",
        ),
        models.CheckConstraint(
            condition=(empty & models.Q(**{source_hash: ""}))
            | (~empty & models.Q(**{f"{source_hash}__regex": r"^[0-9a-f]{64}$"})),
            name=f"galleryitem_{source_hash}_matches_{field}",
        ),
        models.CheckConstraint(
            condition=empty | models.Q(**{f"{field}__regex": own_path}),
            name=f"galleryitem_{field}_path_own_salon",
        ),
    ]


class GalleryItem(TenantScopedModel, TimeStamped):
    """
    One finished work in the salon's gallery (docs/DECISIONS.md § "Salon
    look", "Gallery of works"). Its category comes from the service. Both
    foreign keys also have a composite FK with `salon` (the migration), so a
    work, its service and its specialist are always of one salon.

    Both photos are written only by the photo pipeline (core.photos), which
    needs a saved row, so `photo` may be "" here. Requiring it is left to the
    salon import (block F), and leaving such works out to the API.
    """

    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="gallery_items")
    # SET_NULL empties only this column, never `salon`; PostgreSQL does not
    # check the composite FK while it is null.
    specialist = models.ForeignKey(
        Specialist, on_delete=models.SET_NULL, null=True, blank=True, related_name="gallery_items"
    )
    # See catalog.ServiceCategory.import_key.
    import_key = models.CharField(
        max_length=64, blank=True, default="", validators=[import_key_validator]
    )
    # At most 6 per salon, checked by the salon import (block F), not here.
    show_on_home = models.BooleanField(default=False)

    # Each photo has its focus point in percent and the SHA-256 of its source
    # file, "" without a photo; the checks are _photo_checks.
    photo = PhotoField(kind=PhotoKind.GALLERY, blank=True, default="")
    photo_focus_x = models.SmallIntegerField(default=50)
    photo_focus_y = models.SmallIntegerField(default=50)
    photo_source_sha256 = models.TextField(blank=True, default="")
    # Optional: the same work before it was done.
    before_photo = PhotoField(kind=PhotoKind.BEFORE, blank=True, default="")
    before_photo_focus_x = models.SmallIntegerField(default=50)
    before_photo_focus_y = models.SmallIntegerField(default=50)
    before_photo_source_sha256 = models.TextField(blank=True, default="")

    class Meta(TenantScopedModel.Meta):
        abstract = False
        # Newest first; `id` breaks ties.
        ordering = ["-created_at", "-id"]
        constraints = [
            *TenantScopedModel.Meta.constraints,
            *import_key_constraints("galleryitem"),
            *_photo_checks("photo", PhotoKind.GALLERY),
            *_photo_checks("before_photo", PhotoKind.BEFORE),
        ]
        indexes = [
            models.Index(fields=["salon", "-created_at", "-id"], name="galleryitem_newest_idx"),
        ]

    def __str__(self) -> str:
        # The id only: naming the service would cost a query.
        return f"Work {self.pk}"
