from typing import ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Func, TextField, Value
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Length
from django.db.models.lookups import Exact, LessThanOrEqual

from core.i18n import SUPPORTED_LANGUAGES, resolve_display_name
from core.models import TenantScopedModel, TimeStamped, import_key_constraints
from core.translation_completeness import check_tenant_object
from core.validators import (
    SERVICE_DURATION_MIN_MINUTES,
    SERVICE_DURATION_MULTIPLE_MINUTES,
    import_key_validator,
    validate_service_duration,
)

# Per language (docs/DECISIONS.md § Localization (content), "Translatable"):
# the write serializer checks it for a field-level 400, the
# service_description_max_length_600_per_language CheckConstraint holds it on
# every write path.
SERVICE_DESCRIPTION_MAX_LENGTH = 600


def _description_length_condition() -> models.Q:
    """
    ``length(description ->> '<lang>') <= 600`` for each language in
    SUPPORTED_LANGUAGES, the same shape as tenants.models'
    `Salon.about` check: an absent key is SQL NULL, so it passes. Built from
    the list, so adding a language needs a migration
    (tests/test_per_language_db_constraints.py::test_no_missing_migrations).
    """
    return models.Q(
        *(
            LessThanOrEqual(
                Length(KeyTextTransform(lang, "description")),
                Value(SERVICE_DESCRIPTION_MAX_LENGTH),
            )
            for lang in SUPPORTED_LANGUAGES
        )
    )


class NullIf(Func):
    """
    ``NULLIF(<expr>, <expr>)``. Used below to fold an absent or empty JSON
    language value (``name ->> '<lang>'`` returning NULL or ``''``) to SQL
    NULL, so it drops out of the per-language functional unique index:
    Postgres treats NULLs as distinct, so any number of rows still lacking a
    translation for that language never collide with each other
    (docs/DECISIONS.md § Stage 11.5 sub-step 1).
    """

    function = "NULLIF"
    arity = 2


def _name_uniq_per_language(prefix: str) -> list[models.UniqueConstraint]:
    """
    One ``(salon, name ->> '<lang>')`` unique constraint per language in
    SUPPORTED_LANGUAGES, named ``<prefix>_salon_name_<lang>_uniq``
    (docs/DECISIONS.md § Localization (content), "Storage"). Built from the
    list, so adding a language changes the models and needs a migration
    (tests/test_per_language_db_constraints.py::test_no_missing_migrations).
    """
    return [
        models.UniqueConstraint(
            "salon",
            NullIf(KeyTextTransform(lang, "name"), Value(""), output_field=TextField()),
            name=f"{prefix}_salon_name_{lang}_uniq",
        )
        for lang in SUPPORTED_LANGUAGES
    ]


class ServiceCategory(TenantScopedModel, TimeStamped):
    # Translatable: {lang_code: string}, e.g. {"en": "Nails", "uk": "Нігті"}.
    # Empty dict is the "no translations yet" state. Resolution for the API is
    # a serializer concern (core.serializers.resolve_for_request), not done
    # here.
    name = models.JSONField(default=dict)
    # The salon import matches rows by it; internal, never in the API
    # (docs/DECISIONS.md § Salon onboarding, "Stable keys"). The column is
    # wider than the format allows, so an over-long key reaches the named
    # check. The same field is on Service, Specialist and GalleryItem.
    import_key = models.CharField(
        max_length=64, blank=True, default="", validators=[import_key_validator]
    )
    ordering = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    # No photo: the approved design shows categories as text pills only
    # (docs/DECISIONS.md § Salon onboarding, "Photo storage and processing").

    # The completeness check's field list (core.translation_completeness).
    translatable_fields: ClassVar[tuple[str, ...]] = ("name",)

    class Meta(TenantScopedModel.Meta):
        abstract = False
        constraints = [
            *TenantScopedModel.Meta.constraints,
            # (salon, name) uniqueness is enforced per populated language key,
            # not against one canonical language (docs/DECISIONS.md
            # § Stage 11.5 "Uniqueness on (salon, name) translatable fields").
            # One constraint per supported language; a new language means a
            # new one in a migration.
            *_name_uniq_per_language("servicecategory"),
            *import_key_constraints("servicecategory"),
        ]
        # `name` is a JSON dict now, not a scalar — it can't be a meaningful
        # ORDER BY key. `id` is the deterministic tiebreak (was `name`).
        ordering = ["ordering", "id"]

    def __str__(self) -> str:
        # Operator display order (docs/DECISIONS.md § Localization (content),
        # "Django admin display").
        return resolve_display_name(
            self.name, f"ServiceCategory #{self.pk}", salon_main_language=self.salon_main_language
        )

    def clean(self) -> None:
        # Shape and completeness of the translatable fields against this
        # row's salon (docs/DECISIONS.md § Localization (content),
        # "Completeness rule").
        super().clean()
        errors = check_tenant_object(self)
        if errors:
            raise ValidationError(errors)


class Service(TenantScopedModel, TimeStamped):
    """
    docs/ARCHITECTURE.md § 2. `buffer_minutes` blocks the calendar after the
    appointment but is never itself a bookable start (§ 6-7).
    """

    category = models.ForeignKey(ServiceCategory, on_delete=models.PROTECT, related_name="services")
    # Translatable: {lang_code: string} — see ServiceCategory.name.
    name = models.JSONField(default=dict)
    # See ServiceCategory.import_key.
    import_key = models.CharField(
        max_length=64, blank=True, default="", validators=[import_key_validator]
    )
    duration_minutes = models.PositiveIntegerField(validators=[validate_service_duration])
    price = models.DecimalField(max_digits=10, decimal_places=2)
    buffer_minutes = models.PositiveIntegerField(default=0)
    ordering = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    # Translatable and optional: {lang_code: string}, {} for no description.
    # At most SERVICE_DESCRIPTION_MAX_LENGTH characters per language.
    description = models.JSONField(default=dict, blank=True)

    # The completeness check's field list (core.translation_completeness).
    translatable_fields: ClassVar[tuple[str, ...]] = ("name", "description")

    class Meta(TenantScopedModel.Meta):
        abstract = False
        constraints = [
            *TenantScopedModel.Meta.constraints,
            *_name_uniq_per_language("service"),
            *import_key_constraints("service"),
            models.CheckConstraint(
                condition=_description_length_condition(),
                name="service_description_max_length_600_per_language",
            ),
            models.CheckConstraint(
                condition=models.Q(duration_minutes__gte=SERVICE_DURATION_MIN_MINUTES)
                & models.Q(
                    Exact(models.F("duration_minutes") % SERVICE_DURATION_MULTIPLE_MINUTES, 0)
                ),
                name="service_duration_minutes_min_5_multiple_of_5",
            ),
        ]
        ordering = ["ordering", "id"]

    def __str__(self) -> str:
        return resolve_display_name(
            self.name, f"Service #{self.pk}", salon_main_language=self.salon_main_language
        )

    def clean(self) -> None:
        # See ServiceCategory.clean().
        super().clean()
        errors = check_tenant_object(self)
        if errors:
            raise ValidationError(errors)
