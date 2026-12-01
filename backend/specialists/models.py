from typing import ClassVar

from django.core.exceptions import ValidationError
from django.db import models

from catalog.models import Service
from core.i18n import resolve_display_name
from core.models import TenantScopedModel, TimeStamped
from core.translation_completeness import check_tenant_object


class Specialist(TenantScopedModel, TimeStamped):
    # Translatable: {lang_code: string}. Empty dict is the "no translations
    # yet" state. Resolution for the API is a serializer concern
    # (core.serializers.resolve_for_request), not done here.
    name = models.JSONField(default=dict)
    bio = models.JSONField(default=dict, blank=True)
    # Employment status only: True = currently employed, False = no longer
    # employed. Not a general availability/visibility flag — temporary
    # absence (vacation, sick leave, parental leave) is TimeOff rows, never
    # a status here (docs/DECISIONS.md § Stage 5 decisions).
    is_active = models.BooleanField(default=True)
    photo = models.CharField(max_length=1024, null=True, blank=True)

    services: "models.ManyToManyField[Service, SpecialistService]" = models.ManyToManyField(
        Service, through="SpecialistService", related_name="specialists"
    )

    # The completeness check's field list (core.translation_completeness).
    translatable_fields: ClassVar[tuple[str, ...]] = ("name", "bio")

    class Meta(TenantScopedModel.Meta):
        abstract = False
        # `name` is a JSON dict now, not a scalar — it can't be a meaningful
        # ORDER BY key (was `["name", "id"]`). `id` stays as the deterministic
        # tiebreak, the same role it played before.
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        # Operator display order (docs/DECISIONS.md § Localization (content),
        # "Django admin display").
        return resolve_display_name(
            self.name, f"Specialist #{self.pk}", salon_main_language=self.salon_main_language
        )

    def clean(self) -> None:
        # Shape and completeness of `name` and `bio` against this row's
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


class DayOfWeek(models.IntegerChoices):
    MONDAY = 0, "Monday"
    TUESDAY = 1, "Tuesday"
    WEDNESDAY = 2, "Wednesday"
    THURSDAY = 3, "Thursday"
    FRIDAY = 4, "Friday"
    SATURDAY = 5, "Saturday"
    SUNDAY = 6, "Sunday"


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
