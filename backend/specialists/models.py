from typing import ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Cast, Concat

from catalog.models import Service
from core.fields import PhotoField
from core.i18n import resolve_display_name

# DayOfWeek lives in core (tenants.OpeningHours uses it too); re-exported
# here so `from specialists.models import DayOfWeek` keeps working.
from core.models import DayOfWeek as DayOfWeek
from core.models import (
    TenantScopedModel,
    TimeStamped,
    import_key_constraints,
    max_length_per_language,
)
from core.photo_kinds import PHOTO_SPECS, PhotoKind
from core.translation_completeness import check_tenant_object
from core.validators import import_key_validator

SPECIALIST_ROLE_MAX_LENGTH = 60


class Specialist(TenantScopedModel, TimeStamped):
    # Translatable: {lang_code: string}. Empty dict is the "no translations
    # yet" state. Resolution for the API is a serializer concern
    # (core.serializers.resolve_for_request), not done here.
    name = models.JSONField(default=dict)
    # See catalog.ServiceCategory.import_key.
    import_key = models.CharField(
        max_length=64, blank=True, default="", validators=[import_key_validator]
    )
    bio = models.JSONField(default=dict, blank=True)
    # The role shown with the name (e.g. "стилістка, колористка"),
    # translatable like the bio: {} allowed here, to be required by the salon
    # import (block F); at most SPECIALIST_ROLE_MAX_LENGTH characters per language, the
    # specialist_role_max_length_60_per_language check below
    # (docs/DECISIONS.md § "Salon look", "Contacts and specialists on the site").
    role = models.JSONField(default=dict, blank=True)
    # Employment status only: True = currently employed, False = no longer
    # employed. Not a general availability/visibility flag — temporary
    # absence (vacation, sick leave, parental leave) is TimeOff rows, never
    # a status here (docs/DECISIONS.md § Stage 5 decisions).
    is_active = models.BooleanField(default=True)
    # The photo (docs/DECISIONS.md § Salon onboarding, "Photo storage and
    # processing"): written only by the photo pipeline, "" when there is
    # none. The focus point is in percent of the width and height; the hash
    # is the SHA-256 of the source file ("" without a photo), so a repeated
    # import can skip an unchanged photo. The hash is a text column with no
    # length limit: its shape (64 lowercase hex digits) is the check
    # constraint below, so a wrong length fails that check, not truncation.
    photo = PhotoField(kind=PhotoKind.SPECIALIST, blank=True, default="")
    photo_focus_x = models.SmallIntegerField(default=50)
    photo_focus_y = models.SmallIntegerField(default=50)
    photo_source_sha256 = models.TextField(blank=True, default="")

    services: "models.ManyToManyField[Service, SpecialistService]" = models.ManyToManyField(
        Service, through="SpecialistService", related_name="specialists"
    )

    # The completeness check's field list (core.translation_completeness).
    translatable_fields: ClassVar[tuple[str, ...]] = ("name", "bio", "role")

    class Meta(TenantScopedModel.Meta):
        abstract = False
        # `name` is a JSON dict now, not a scalar — it can't be a meaningful
        # ORDER BY key (was `["name", "id"]`). `id` stays as the deterministic
        # tiebreak, the same role it played before.
        ordering = ["created_at", "id"]
        constraints = [
            *TenantScopedModel.Meta.constraints,
            *import_key_constraints("specialist"),
            models.CheckConstraint(
                condition=models.Q(photo_focus_x__gte=0, photo_focus_x__lte=100),
                name="specialist_photo_focus_x_range",
            ),
            models.CheckConstraint(
                condition=models.Q(photo_focus_y__gte=0, photo_focus_y__lte=100),
                name="specialist_photo_focus_y_range",
            ),
            # A hash exactly when there is a photo, as hashlib's hexdigest()
            # writes it (lowercase).
            models.CheckConstraint(
                condition=(models.Q(photo="") & models.Q(photo_source_sha256=""))
                | (~models.Q(photo="") & models.Q(photo_source_sha256__regex=r"^[0-9a-f]{64}$")),
                name="specialist_photo_source_sha256_matches_photo",
            ),
            # A stored photo is exactly the pipeline's name in the row's own
            # salon folder for its kind: salons/<salon id>/specialist/, then
            # 32 lowercase hex digits and .webp. Nothing else is allowed after
            # the folder (no "..", no subfolder), and the slash after the id
            # keeps salon 5 out of salons/50/.
            models.CheckConstraint(
                condition=models.Q(photo="")
                | models.Q(
                    photo__regex=Concat(
                        models.Value("^salons/"),
                        Cast("salon_id", models.CharField()),
                        models.Value(
                            f"/{PhotoKind.SPECIALIST}/[0-9a-f]{{32}}"
                            f"\\.{PHOTO_SPECS[PhotoKind.SPECIALIST].extension}$"
                        ),
                        output_field=models.CharField(),
                    )
                ),
                name="specialist_photo_path_own_salon",
            ),
            models.CheckConstraint(
                condition=max_length_per_language("role", SPECIALIST_ROLE_MAX_LENGTH),
                name="specialist_role_max_length_60_per_language",
            ),
        ]

    def __str__(self) -> str:
        # Operator display order (docs/DECISIONS.md § Localization (content),
        # "Django admin display").
        return resolve_display_name(
            self.name, f"Specialist #{self.pk}", salon_main_language=self.salon_main_language
        )

    def clean(self) -> None:
        # Shape and completeness of `name`, `bio` and `role` against this row's
        # salon (docs/DECISIONS.md § Localization (content), "Completeness
        # rule").
        super().clean()
        errors = check_tenant_object(self)
        if errors:
            raise ValidationError(errors)


class SpecialistService(TenantScopedModel, TimeStamped):
    """
    Explicit Specialist<->Service through model, not a bare ManyToManyField —
    needed so the pairing itself can carry the composite cross-tenant FK
    protection on both sides (docs/ARCHITECTURE.md § 5).
    """

    specialist = models.ForeignKey(Specialist, on_delete=models.CASCADE)
    service = models.ForeignKey(Service, on_delete=models.CASCADE)

    class Meta(TenantScopedModel.Meta):
        abstract = False
        constraints = [
            *TenantScopedModel.Meta.constraints,
            models.UniqueConstraint(
                fields=["specialist", "service"], name="specialistservice_specialist_service_uniq"
            ),
        ]


class WorkingHours(TenantScopedModel, TimeStamped):
    """Recurring weekly template. Multiple rows per day are allowed (split shifts)."""

    specialist = models.ForeignKey(
        Specialist, on_delete=models.CASCADE, related_name="working_hours"
    )
    day_of_week = models.IntegerField(choices=DayOfWeek.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta(TenantScopedModel.Meta):
        abstract = False
        constraints = [
            *TenantScopedModel.Meta.constraints,
            models.CheckConstraint(
                condition=models.Q(start_time__lt=models.F("end_time")),
                name="workinghours_start_before_end",
            ),
        ]


class TimeOff(TenantScopedModel, TimeStamped):
    """Dated exception to WorkingHours (illness, vacation, ...)."""

    specialist = models.ForeignKey(Specialist, on_delete=models.CASCADE, related_name="time_off")
    start_datetime = models.DateTimeField()
    end_datetime = models.DateTimeField()
    reason = models.CharField(max_length=255, blank=True)

    class Meta(TenantScopedModel.Meta):
        abstract = False
        constraints = [
            *TenantScopedModel.Meta.constraints,
            models.CheckConstraint(
                condition=models.Q(start_datetime__lt=models.F("end_datetime")),
                name="timeoff_start_before_end",
            ),
        ]
