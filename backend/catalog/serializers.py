"""
Catalog serializers (docs/ARCHITECTURE.md § 2, § 4; Stage 4 sub-step 3).
`salon` is always read-only on both — it comes from the URL's tenant
context (tenants.middleware.TenantResolutionMiddleware), never from client
input.
"""

from collections.abc import Mapping
from typing import Any

from rest_framework import serializers

from catalog.models import SERVICE_DESCRIPTION_MAX_LENGTH, Service, ServiceCategory
from core.serializers import resolve_for_request, validate_translatable
from core.validators import SERVICE_PRICE_MIN, validate_service_duration


def resolve_description(context: Mapping[str, Any], service: Service) -> str | None:
    """
    `Service.description` resolved for the request, or None when there is no
    text in the resolved language (after the main-language fallback): the
    frontend contract stays ``string | null`` (docs/DECISIONS.md §
    Localization (content), "Translatable"). Shared by ServiceReadSerializer
    and specialists' ServiceWithPricingSerializer.
    """
    return resolve_for_request(context, service, "description") or None


class ServiceCategoryWriteSerializer(serializers.ModelSerializer):
    """
    Write representation (docs/DECISIONS.md § Stage 11.5 "Read/write
    serializer split for catalog and specialists"): `name` is the full
    ``{lang_code: string}`` dict, echoed back as-is. Read requests use
    ServiceCategoryReadSerializer instead, which resolves `name` to a plain
    string.
    """

    class Meta:
        model = ServiceCategory
        fields = [
            "id",
            "salon",
            "name",
            "ordering",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "salon", "created_at", "updated_at"]

    def validate_name(self, value: dict[str, str]) -> dict[str, str]:
        """
        Two checks, both serializer-level (docs/DECISIONS.md § Stage 11.5):

        1. core.serializers.validate_translatable: the shape (every key a
           supported language code, rejected and never silently dropped,
           every value a string) and the completeness rule against the
           request's salon (docs/DECISIONS.md § Localization (content)).
        2. Per-language ``(salon, name)`` uniqueness: for each populated key,
           another category in this salon must not already use that exact
           string under that same key. The message is deliberately generic —
           it does not name the colliding language.

        DRF's automatic UniqueTogetherValidator is silently skipped for the
        ``(salon, name)`` constraint — `salon` is read-only with no default
        (docs/DECISIONS.md § Stage 4 decisions) — so this is the only
        serializer-level guard. It is check-then-write, not race-proof: the
        per-language DB UniqueConstraints (catalog/models.py, sub-step 1) are
        the real guarantee, and core.exceptions.exception_handler turns a
        concurrent violation into the same 400 shape.
        """
        value = validate_translatable(self.context, value)

        queryset = ServiceCategory.objects.all()
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        for lang, text in value.items():
            if not text:
                continue
            if queryset.filter(**{f"name__{lang}": text}).exists():
                raise serializers.ValidationError("A category with this name already exists.")
        return value


class ServiceCategoryReadSerializer(serializers.ModelSerializer):
    """
    Read representation: `name` resolved to a plain string for the request's
    ``?lang=`` (docs/DECISIONS.md § Stage 11.5 "API language contract"),
    never the raw dict.
    """

    name = serializers.SerializerMethodField()

    class Meta:
        model = ServiceCategory
        fields = [
            "id",
            "salon",
            "name",
            "ordering",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_name(self, obj: ServiceCategory) -> str:
        return resolve_for_request(self.context, obj, "name")


class ServiceCategoryMiniSerializer(serializers.ModelSerializer):
    """
    Nested read-only summary of a Service's category (see
    ServiceReadSerializer). `name` resolves per the request's ``?lang=`` just
    like ServiceCategoryReadSerializer.get_name — a nested serializer
    inherits `self.context` from its parent when instantiated the normal
    declarative way, so the request reaches this `get_name` too.
    """

    name = serializers.SerializerMethodField()

    class Meta:
        model = ServiceCategory
        fields = ["id", "name"]
        read_only_fields = fields

    def get_name(self, obj: ServiceCategory) -> str:
        return resolve_for_request(self.context, obj, "name")


class ServiceWriteSerializer(serializers.ModelSerializer):
    """
    Write representation (docs/DECISIONS.md § Stage 11.5 "Read/write
    serializer split for catalog and specialists"): `name` is the full
    ``{lang_code: string}`` dict, echoed back as-is; `category_id` is the
    writable FK. Read requests use ServiceReadSerializer instead.

    `category_id`'s real queryset can't be built at class-body/import time —
    TenantScopedManager.get_queryset() raises immediately if no tenant is
    bound, and nothing is bound at module import — so the class body wires
    it to a harmless, always-empty placeholder
    (`ServiceCategory.unscoped_objects.none()`, a plain non-tenant-scoped
    manager, so building it doesn't touch tenant context at all), and
    __init__ rebinds it to the real tenant-scoped queryset once a request is
    actually being served, after the tenant-resolution middleware has bound
    one. A `category_id` for another salon is then simply absent from that
    scoped queryset — PrimaryKeyRelatedField.to_internal_value() does
    `self.get_queryset().get(pk=data)`, that lookup misses, and DRF raises
    its ordinary "does not exist" ValidationError, the same 400 as any other
    invalid id, not a cross-tenant leak.
    """

    category = ServiceCategoryMiniSerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        source="category", queryset=ServiceCategory.unscoped_objects.none()
    )
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=SERVICE_PRICE_MIN)
    duration_minutes = serializers.IntegerField(validators=[validate_service_duration])

    class Meta:
        model = Service
        fields = [
            "id",
            "salon",
            "category",
            "category_id",
            "name",
            "description",
            "duration_minutes",
            "price",
            "buffer_minutes",
            "ordering",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "salon", "created_at", "updated_at"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["category_id"].queryset = ServiceCategory.objects.all()

    def validate_name(self, value: dict[str, str]) -> dict[str, str]:
        """Mirrors ServiceCategoryWriteSerializer.validate_name exactly: shape
        and completeness (core.serializers.validate_translatable), then
        per-language ``(salon, name)`` uniqueness against the tenant-scoped
        manager. The message is deliberately generic — it does not name the
        colliding language (docs/DECISIONS.md § Stage 11.5)."""
        value = validate_translatable(self.context, value)

        queryset = Service.objects.all()
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        for lang, text in value.items():
            if not text:
                continue
            if queryset.filter(**{f"name__{lang}": text}).exists():
                raise serializers.ValidationError("A service with this name already exists.")
        return value

    def validate_description(self, value: dict[str, str]) -> dict[str, str]:
        """Like `name`: shape and completeness (validate_translatable); `{}`
        clears it, `null` is rejected by the field itself. Then at most
        SERVICE_DESCRIPTION_MAX_LENGTH characters per language, here for a
        field-level 400: the DB CheckConstraint is the guarantee, but a
        CheckViolation reaching the exception handler would be a 500."""
        value = validate_translatable(self.context, value)
        if any(len(text) > SERVICE_DESCRIPTION_MAX_LENGTH for text in value.values()):
            raise serializers.ValidationError(
                f"Ensure each text has at most {SERVICE_DESCRIPTION_MAX_LENGTH} characters."
            )
        return value


class ServiceReadSerializer(serializers.ModelSerializer):
    """
    Read representation: `name` resolved to a plain string for the request's
    ``?lang=`` (docs/DECISIONS.md § Stage 11.5), `description` to a string or
    null (resolve_description), and the nested `category`
    (ServiceCategoryMiniSerializer) resolves its own `name` the same way.
    The writable `category_id` is absent here — read shows the nested object.
    """

    category = ServiceCategoryMiniSerializer(read_only=True)
    name = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()

    class Meta:
        model = Service
        fields = [
            "id",
            "salon",
            "category",
            "name",
            "description",
            "duration_minutes",
            "price",
            "buffer_minutes",
            "ordering",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_name(self, obj: Service) -> str:
        return resolve_for_request(self.context, obj, "name")

    def get_description(self, obj: Service) -> str | None:
        return resolve_description(self.context, obj)
