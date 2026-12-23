from typing import TypeVar

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import models
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Length
from django.db.models.lookups import LessThanOrEqual

from core.i18n import SUPPORTED_LANGUAGES
from core.tenancy import TenantContextMissingError, get_current_salon_id
from core.validators import IMPORT_KEY_PATTERN

_M = TypeVar("_M", bound="TenantScopedModel")

SALON_MISMATCH_MESSAGE = "This {field} belongs to a different salon than the one selected."


# Enumerated per-language length checks for a translatable `{lang: text}`
# dict (`Salon.about`, `Salon.home_headline`, `Salon.address`,
# `Salon.how_to_find_us`, `Specialist.role`;
# docs/DECISIONS.md § Localization (content), "Storage"). A dict of arbitrary
# keys can't be length-checked as a whole at the DB level, so each supported
# language key is checked individually as `length(<field> ->> '<lang>') <= N`
# (KeyTextTransform is the `->>` text extraction; Postgres `length` counts
# characters, not bytes). A missing key makes `<field> ->> '<lang>'` SQL NULL,
# so `LENGTH(NULL) <= N` is NULL — not false — and an untranslated language
# passes the constraint. Built from SUPPORTED_LANGUAGES, so adding a language
# changes these checks and needs a migration
# (tests/test_per_language_db_constraints.py for `about`,
# tests/test_salon_home_headline.py for `home_headline`,
# tests/test_salon_address_how_to_find_us.py for `address` and `how_to_find_us`,
# tests/test_specialist_role.py for `role`). catalog keeps its own inline
# copy for `Service.description`.
def max_length_per_language(field: str, max_length: int) -> models.Q:
    return models.Q(
        *(
            LessThanOrEqual(
                Length(KeyTextTransform(lang, field)),
                models.Value(max_length),
            )
            for lang in SUPPORTED_LANGUAGES
        )
    )


def import_key_constraints(prefix: str) -> list[models.BaseConstraint]:
    """
    The two rules of a model's `import_key` (docs/DECISIONS.md § Salon
    onboarding, "Stable keys"): the format, and unique per salon. Both skip
    "", the key of a row the import has not named. `prefix` is the lowercase
    model name.
    """
    empty = models.Q(import_key="")
    return [
        models.CheckConstraint(
            condition=empty | models.Q(import_key__regex=IMPORT_KEY_PATTERN),
            name=f"{prefix}_import_key_format",
        ),
        models.UniqueConstraint(
            fields=["salon", "import_key"],
            condition=~empty,
            name=f"{prefix}_salon_import_key_uniq",
            violation_error_message="Another row of this salon already has this import key.",
        ),
    ]


class DayOfWeek(models.IntegerChoices):
    """Weekday numbers as `datetime.date.weekday()` gives them (0 = Monday).
    Shared by specialists.WorkingHours and tenants.OpeningHours; here in core
    so tenants, the root app, needn't import from specialists (which
    re-exports it)."""

    MONDAY = 0, "Monday"
    TUESDAY = 1, "Tuesday"
    WEDNESDAY = 2, "Wednesday"
    THURSDAY = 3, "Thursday"
    FRIDAY = 4, "Friday"
    SATURDAY = 5, "Saturday"
    SUNDAY = 6, "Sunday"


class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantScopedQuerySet(models.QuerySet[_M]):
    pass


class TenantScopedManager(models.Manager[_M]):
    """
    Default manager for every tenant-owned model. Auto-filters to the
    currently bound tenant (core.tenancy) and raises if none is bound —
    there is no silent "all tenants" fallback. Deliberate bypass is
    `Model.unscoped_objects`, a differently named plain manager (see
    docs/ARCHITECTURE.md § 5).

    Generic over `_M` (not hardcoded to `TenantScopedModel`) so django-stubs
    resolves `SomeConcreteModel.objects.filter(...)` against that concrete
    model's own fields, not just the abstract base's — otherwise every
    subclass's manager would type-check as if it only had `salon`/`id`.
    """

    def get_queryset(self) -> TenantScopedQuerySet[_M]:
        salon_id = get_current_salon_id()
        if salon_id is None:
            raise TenantContextMissingError(
                f"{self.model.__name__}.objects used with no tenant bound. "
                "Bind one with core.tenancy.tenant_context(salon_id), or use "
                f"{self.model.__name__}.unscoped_objects if this access is "
                "deliberately cross-tenant."
            )
        return TenantScopedQuerySet(self.model, using=self._db).filter(salon_id=salon_id)


class TenantScopedModel(models.Model):
    """
    Abstract base for every tenant-owned model. See docs/ARCHITECTURE.md § 5.
    """

    salon = models.ForeignKey(
        "tenants.Salon",
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
    )

    objects = TenantScopedManager()
    # ruff (DJ012) misreads this as "manager after field" because it doesn't
    # recognize TenantScopedManager as a manager until it's seen a plain
    # models.Manager() first. Do not reorder these two: Django treats the
    # *first* manager declared as the model's default manager regardless of
    # its name, so putting unscoped_objects first would make the unfiltered
    # manager the one Django uses internally (reverse relations, admin,
    # etc.), silently defeating tenant isolation.
    unscoped_objects = models.Manager()  # noqa: DJ012

    class Meta:
        abstract = True
        constraints = [
            models.UniqueConstraint(
                fields=["id", "salon"],
                name="%(app_label)s_%(class)s_id_salon_uniq",
            ),
        ]

    def clean(self) -> None:
        """
        The one-salon check (docs/DECISIONS.md § Django admin): every foreign
        key to another tenant-scoped row must point at a row of this row's
        own salon. Null keys are skipped. Run by full_clean(), so Django
        admin and the salon import share it; the composite FK stays the
        database's guarantee. A subclass whose clean() does not reach super()
        (Account, through AbstractBaseUser.clean()) does not get it.

        The errors are keyed on the foreign key's field. A ModelForm that
        does not include that field (read-only or excluded) cannot show such
        an error and fails with ValueError, so an admin that shows a
        tenant-owned key read-only must keep it in the object's salon.
        """
        super().clean()
        if self.salon_id is None:
            return
        errors: dict[str, str] = {}
        for field in self._meta.concrete_fields:
            related_model = field.related_model
            if (
                not isinstance(field, models.ForeignKey)
                or field.name == "salon"
                or not isinstance(related_model, type)
                or not issubclass(related_model, TenantScopedModel)
                or getattr(self, field.attname) is None
            ):
                continue
            # A form or the import has already set the related object, so
            # this reads the cached instance; otherwise Django fetches it
            # through the plain base manager (no tenant context needed).
            try:
                target = getattr(self, field.name)
            except ObjectDoesNotExist:
                # A key to a missing row: clean_fields() has already put
                # "does not exist" on this field, so there is nothing to add.
                continue
            if target.salon_id != self.salon_id:
                errors[field.name] = SALON_MISMATCH_MESSAGE.format(field=field.verbose_name)
        if errors:
            raise ValidationError(errors)

    def salon_main_language(self) -> str | None:
        """
        The main language of this row's own salon, the last step of the admin
        display order (core.i18n.resolve_display_name, called from __str__ and
        the admin name columns). None while no salon is set (an unsaved row).
        Reads `self.salon`: the admin pages join it (changelists automatically,
        form dropdowns in core.admin.SalonScopedAdmin), so it costs no query
        per row there.
        """
        return self.salon.main_language if self.salon_id is not None else None
