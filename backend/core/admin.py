"""
Base ModelAdmin classes for the Django admin site (docs/ARCHITECTURE.md § 5).

This is a deliberate, blanket cross-tenant tool for platform operators
(Django is_staff/is_superuser — docs/ARCHITECTURE.md § 4's "Platform
superuser" role), not a per-salon back office — every salon's data is
visible together here by design. The real per-salon back office is the owner
dashboard (Stage 21 and after the pilot), built on the JWT + IsSalonStaff API
surface, not this.

Admin requests never bind tenant context: TenantResolutionMiddleware only
matches /api/v1/salons/<slug>/... paths, never /admin/.... So every
TenantScopedModel's default manager (`objects`) would raise
TenantContextMissingError the moment an admin page queried it. The fix is
`Model.unscoped_objects`, exactly as docs/ARCHITECTURE.md § 5 already names
it as the intended admin bypass.
"""

from collections.abc import Callable
from typing import Any, ClassVar

from django import forms
from django.contrib import admin
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db.models import ForeignKey, Model
from django.http import HttpRequest
from django.utils.html import format_html

from core.fields import PhotoField
from core.models import TenantScopedModel
from core.tenancy import tenant_context

PHOTO_PREVIEW_HTML = '<img src="{}" alt="" style="max-width:160px;max-height:160px">'
NO_PHOTO = "—"


def photo_preview_html(url: str) -> str:
    """The admin preview of one photo: an <img> of its storage URL, escaped by
    format_html, or "—" when there is no photo."""
    if not url:
        return NO_PHOTO
    return format_html(PHOTO_PREVIEW_HTML, url)


def _photo_fields(model: type[Model]) -> list[PhotoField]:
    return [field for field in model._meta.concrete_fields if isinstance(field, PhotoField)]


class PhotoPreviewAdminMixin(admin.ModelAdmin):
    """
    Shows every PhotoField of the model read-only (docs/DECISIONS.md § Salon
    onboarding, "Photo storage and processing"): photos change only through
    the photo pipeline, never through an admin form, where an upload through
    the field raises.

    The raw file field is left out of the form (no file input); in its place
    the page shows "<field>_preview". The field's focus point and source hash
    (the pipeline's "<field>_focus_x", "<field>_focus_y" and
    "<field>_source_sha256", where the model has them) are read-only.

    A ModelAdmin subclass rather than a bare mixin so its __init__ and the
    super() calls type-check; it goes first in the bases of the admin that
    uses it.
    """

    def __init__(self, model: type[Model], admin_site: Any) -> None:
        super().__init__(model, admin_site)
        for field in _photo_fields(model):
            setattr(self, f"{field.name}_preview", _preview_display(field))

    def get_exclude(self, request: HttpRequest, obj: Any = None) -> Any:
        exclude = super().get_exclude(request, obj) or ()
        return (*exclude, *(field.name for field in _photo_fields(self.model)))

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        readonly = super().get_readonly_fields(request, obj)
        model_fields = {field.name for field in self.model._meta.concrete_fields}
        photo_readonly: list[str] = []
        for field in _photo_fields(self.model):
            photo_readonly.append(f"{field.name}_preview")
            for suffix in ("focus_x", "focus_y", "source_sha256"):
                name = f"{field.name}_{suffix}"
                if name in model_fields:
                    photo_readonly.append(name)
        return (*readonly, *photo_readonly)


def _preview_display(field: PhotoField) -> Callable[[Model], str]:
    @admin.display(description=f"{field.verbose_name} preview")
    def preview(obj: Model) -> str:
        file = getattr(obj, field.name)
        return photo_preview_html(file.url if file else "")

    return preview


class ProtectedReasonAdminMixin(admin.ModelAdmin):
    """
    A delete refused because of protected rows names those rows. For admins
    whose objects are protected by rows with a read-only admin (a service by
    its appointments and gallery works): Django counts each such row as a
    missing permission and shows that message first, which hides the reason.

    Changes only the explanation: Django's delete page and bulk action delete
    nothing while any row is protected, whatever the permissions. When
    nothing is protected, Django's result is returned as it is.

    Not on SalonAdmin: it refuses every delete, so its delete page never
    shows.

    A ModelAdmin subclass for the same reason as PhotoPreviewAdminMixin; it
    goes before the admin's main base class.
    """

    def get_deleted_objects(
        self, objs: Any, request: HttpRequest
    ) -> tuple[list[Any], dict[Any, Any], set[Any], list[Any]]:
        to_delete, model_count, perms_needed, protected = super().get_deleted_objects(objs, request)
        if protected:
            perms_needed = set()
        return to_delete, model_count, perms_needed, protected


class ReadOnlyAdminMixin:
    """
    Blocks all mutation regardless of superuser status. Deliberately leaves
    has_view_permission untouched — Django's default already grants view
    access to anyone with view *or* change permission (superusers have
    both), so list/detail pages stay visible; only add/change/delete are
    forced closed.
    """

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


def _label_with_salon(obj: TenantScopedModel) -> str:
    """An add-form option: "<object> @ <salon>"."""
    return f"{obj} @ {obj.salon}"


class TenantBoundModelForm(forms.ModelForm):
    """
    Binds tenant context from the submitted (or existing) `salon` field for
    the duration of `_post_clean`, so model constraint validation — which
    runs through the tenant-scoped `_default_manager` regardless of what
    queryset the enclosing ModelAdmin uses for display (e.g. Account's
    `(salon, email)` UniqueConstraint, or every TenantScopedModel's base
    `(id, salon)` UniqueConstraint) — does not raise
    TenantContextMissingError inside an admin request, which never binds a
    tenant (TenantResolutionMiddleware only matches /api/v1/salons/<slug>/...
    paths, never /admin/...). The DB constraint stays the real guarantee;
    this just lets the form-level check run correctly scoped instead of
    blowing up.

    Shared base for every SalonScopedAdmin subclass (docs/DECISIONS.md §
    "Fix: TenantContextMissingError on admin save for TenantScopedModel") —
    originally local to accounts/admin.py's Account-only fix, promoted here
    once the same bug surfaced for ServiceCategory/Service/Specialist too.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Dropdowns of tenant-owned rows (docs/DECISIONS.md § Django admin):
        # on a change form only the object's own salon's rows; on an add form
        # every row, labelled with its salon, with the one-salon check in
        # TenantScopedModel.clean() on save. The querysets come from
        # SalonScopedAdmin.formfield_for_foreignkey with `salon` joined;
        # filtering keeps the join, so neither the narrowed list nor the
        # labels cost a query per option.
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field, forms.ModelChoiceField):
                continue
            queryset = field.queryset
            if queryset is None or not issubclass(queryset.model, TenantScopedModel):
                continue
            if self.instance.pk is not None:
                field.queryset = queryset.filter(salon_id=self.instance.salon_id)
            else:
                field.label_from_instance = _label_with_salon  # type: ignore[method-assign]

    def _get_validation_exclusions(self) -> set[str]:
        # A change form shows `salon` read-only, so it is not a form field,
        # and Django skips every constraint that uses such a field: a repeated
        # (salon, name) or (salon, import_key) would be the database's
        # IntegrityError (500), not a form error. The object's salon is
        # already set, so it is validated with the rest.
        exclude: set[str] = super()._get_validation_exclusions()  # type: ignore[misc]  # private Django API, untyped in stubs
        if self.instance.pk is not None and "salon" not in self.fields:
            exclude.discard("salon")
        return exclude

    def _update_errors(self, errors: ValidationError) -> None:
        # An error on `salon` itself (its row is gone, or a model rule reports
        # on it) goes to the top of a form without that field: Django raises
        # ValueError for an error on a field the form does not have.
        by_field = getattr(errors, "error_dict", {})
        if "salon" in by_field and "salon" not in self.fields:
            moved = {name: list(messages) for name, messages in by_field.items()}
            moved.setdefault(NON_FIELD_ERRORS, []).extend(moved.pop("salon"))
            errors = ValidationError(moved)
        super()._update_errors(errors)  # type: ignore[misc]  # private Django API, untyped in stubs

    def _post_clean(self) -> None:
        salon = self.cleaned_data.get("salon")
        salon_id = salon.id if salon is not None else self.instance.salon_id
        if salon_id is not None:
            with tenant_context(salon_id):
                super()._post_clean()  # type: ignore[misc]  # private Django API, untyped in stubs
        else:
            super()._post_clean()  # type: ignore[misc]  # private Django API, untyped in stubs


class SalonScopedAdmin(admin.ModelAdmin):
    """
    Not generic over the model (unlike core.models.TenantScopedManager):
    admin.ModelAdmin has no runtime __class_getitem__, unlike Django's own
    QuerySet/Manager — subscripting it (ModelAdmin[SomeModel]) blows up at
    import time during admin autodiscovery. self.model is therefore typed
    loosely by django-stubs; the two unscoped_objects accesses below are
    the only lines that need a narrow ignore for it.
    """

    list_filter: ClassVar[tuple[str, ...]] = ("salon",)
    form = TenantBoundModelForm

    def get_queryset(self, request: HttpRequest) -> Any:
        # unscoped_objects, not objects — see module docstring. Mirrors
        # ModelAdmin.get_queryset's own ordering-preservation logic, just
        # swapping which manager the queryset comes from.
        qs = self.model.unscoped_objects.get_queryset()  # type: ignore[attr-defined]
        ordering = self.get_ordering(request)
        if ordering:
            qs = qs.order_by(*ordering)
        return qs

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        # `salon` is read-only on every change form: rows never move between
        # salons (docs/DECISIONS.md § Django admin).
        readonly = super().get_readonly_fields(request, obj)
        if obj is None:
            return readonly
        return (*readonly, "salon")

    def formfield_for_foreignkey(
        self, db_field: ForeignKey, request: HttpRequest, **kwargs: Any
    ) -> Any:
        # Without this, opening the add/change form for any editable model
        # with a FK to another TenantScopedModel (e.g. Service -> Category)
        # 500s immediately: Django populates the dropdown widget from the
        # related model's default manager (objects), which raises with no
        # tenant bound — same root cause as get_queryset above, but for a
        # different model than the one being administered.
        related_model = db_field.related_model
        if (
            isinstance(related_model, type)
            and issubclass(related_model, TenantScopedModel)
            and "queryset" not in kwargs
        ):
            # select_related("salon"): each option is rendered with __str__,
            # whose last display step reads the option's own salon's main
            # language (docs/DECISIONS.md § Localization (content), "Django
            # admin display"); joined here, it costs no query per option.
            kwargs["queryset"] = related_model.unscoped_objects.select_related("salon")  # type: ignore[attr-defined]
            # Setting kwargs["queryset"] above isn't sufficient on its own:
            # Django's ForeignKey.formfield() unconditionally evaluates
            # `related_model._default_manager.using(...)` while building
            # its *own* defaults dict, before it ever applies our
            # kwargs["queryset"] override — so the tenant-scoped manager
            # still gets touched, and still raises, regardless of what we
            # pass in. The salon id here is a throwaway sentinel: that
            # eagerly-computed queryset is immediately discarded in favor
            # of ours and never executed, so which id we bind doesn't
            # matter — only that *some* tenant is bound so the manager
            # doesn't raise.
            with tenant_context(-1):
                return super().formfield_for_foreignkey(db_field, request, **kwargs)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class ReadOnlySalonScopedAdmin(ReadOnlyAdminMixin, SalonScopedAdmin):
    pass
