"""
Specialist serializers (docs/ARCHITECTURE.md § 2, § 4; Stage 5 sub-step 4,
Stage 11.5 sub-step 2 step 6).

`salon` is always read-only — it comes from the URL's tenant context
(tenants.middleware.TenantResolutionMiddleware), never from client input, same
convention as catalog/serializers.py.

Read/write split (docs/DECISIONS.md § Stage 11.5 "Read/write serializer split
for catalog and specialists"): `SpecialistReadSerializer` resolves the
translatable `name`/`bio`/`role` to a plain string for the request's ``?lang=``;
`SpecialistWriteSerializer` takes/echoes the full ``{lang_code: string}`` dict
and validates its shape and completeness through
`core.serializers.validate_translatable`. Unlike
catalog, `Specialist` has no ``(salon, name)`` uniqueness constraint, so there
is no per-language uniqueness check here.
"""

from typing import Any

from rest_framework import serializers

from catalog.models import Service
from catalog.serializers import resolve_description
from core.serializers import PhotoURLField, resolve_for_request, validate_translatable
from specialists.models import SPECIALIST_ROLE_MAX_LENGTH, Specialist


class SpecialistWriteSerializer(serializers.ModelSerializer):
    """
    Write representation: `name`/`bio`/`role` are the full
    ``{lang_code: string}`` dicts, echoed back as-is; `services` is the
    writable M2M link. Read
    requests use SpecialistReadSerializer instead.

    `services` is the M2M link to catalog.Service, through SpecialistService
    (specialists/models.py). Its real queryset can't be built at
    class-body/import time — TenantScopedManager.get_queryset() raises
    immediately if no tenant is bound, and nothing is bound at module import —
    so the class body wires it to a harmless, always-empty placeholder
    (Service.unscoped_objects.none(), a plain non-tenant-scoped manager, so
    building it doesn't touch tenant context at all), and __init__ rebinds it
    to the real tenant-scoped queryset once a request is actually being
    served — on `.child_relation`, not on the field itself (many=True wraps
    the declared PrimaryKeyRelatedField in a ManyRelatedField that has no
    `queryset` of its own; see the comment in __init__ below). A service id
    belonging to another salon is then simply absent from that scoped
    queryset — PrimaryKeyRelatedField.to_internal_value() (called once per
    item by the ManyRelatedField wrapper) does self.get_queryset().get(pk=data),
    that lookup misses, and DRF raises its ordinary "does not exist"
    ValidationError under the "services" key: a 400 with a field-specific
    error, not a cross-tenant leak and not a 500. The
    composite tenant FK on SpecialistService
    (specialists/migrations/0001_initial.py) is the actual guarantee
    underneath this — this check only turns that DB-level rejection into a
    clean error message instead of an IntegrityError surfacing as a 500.

    SpecialistService also carries a required `salon` field with no default,
    so the M2M can't be saved via the plain ModelSerializer default
    (instance.services.set(value)) — that omits through_defaults entirely and
    would hit SpecialistService's NOT NULL constraint on salon. create()/
    update() are overridden below to supply through_defaults={"salon_id":
    instance.salon_id} explicitly.
    """

    services = serializers.PrimaryKeyRelatedField(
        many=True, required=False, queryset=Service.unscoped_objects.none()
    )

    class Meta:
        model = Specialist
        fields = [
            "id",
            "salon",
            "name",
            "bio",
            "role",
            "is_active",
            "services",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "salon", "created_at", "updated_at"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # many=True wraps the declared PrimaryKeyRelatedField in a
        # ManyRelatedField (relations.py's many_init()); the wrapper itself
        # has no `queryset` attribute at all — the real one lives on
        # `.child_relation`, the actual PrimaryKeyRelatedField instance that
        # to_internal_value() delegates to per item. Rebinding the wrapper's
        # own (nonexistent) `.queryset` here would silently set an unused
        # attribute and leave validation running against the empty
        # class-body placeholder — caught by
        # test_attaching_a_service_from_the_same_salon_succeeds failing red.
        self.fields["services"].child_relation.queryset = Service.objects.all()

    # Shape and completeness, the same helper as catalog's write serializers
    # (docs/DECISIONS.md § Localization (content), "Completeness rule").
    def validate_name(self, value: dict[str, str]) -> dict[str, str]:
        return validate_translatable(self.context, value)

    def validate_bio(self, value: dict[str, str]) -> dict[str, str]:
        return validate_translatable(self.context, value)

    def validate_role(self, value: dict[str, str]) -> dict[str, str]:
        """Like `bio`, then at most SPECIALIST_ROLE_MAX_LENGTH characters per
        language, here for a field-level 400: the DB CheckConstraint is the
        guarantee, but a CheckViolation reaching the exception handler would
        be a 500 (as catalog's validate_description)."""
        value = validate_translatable(self.context, value)
        if any(len(text) > SPECIALIST_ROLE_MAX_LENGTH for text in value.values()):
            raise serializers.ValidationError(
                f"Ensure each text has at most {SPECIALIST_ROLE_MAX_LENGTH} characters."
            )
        return value

    def create(self, validated_data: dict[str, Any]) -> Specialist:
        services = validated_data.pop("services", [])
        instance = Specialist.objects.create(**validated_data)
        if services:
            instance.services.set(services, through_defaults={"salon_id": instance.salon_id})
        return instance

    def update(self, instance: Specialist, validated_data: dict[str, Any]) -> Specialist:
        services = validated_data.pop("services", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if services is not None:
            instance.services.set(services, through_defaults={"salon_id": instance.salon_id})
        return instance


class ServiceMiniSerializer(serializers.ModelSerializer):
    """
    Nested read-only summary of a Service on a Specialist's `services` list
    (docs/DECISIONS.md § Stage 13 amendment "/specialists page: serializer
    and card scope"). `name` resolves per the request's ``?lang=`` through
    core.serializers.resolve_for_request, like every API read — a nested
    serializer inherits
    `self.context` from its parent when instantiated the normal declarative
    way, so the request reaches this `get_name` too.
    """

    name = serializers.SerializerMethodField()

    class Meta:
        model = Service
        fields = ["id", "name"]
        read_only_fields = fields

    def get_name(self, obj: Service) -> str:
        return resolve_for_request(self.context, obj, "name")


class ServiceWithPricingSerializer(serializers.ModelSerializer):
    """
    Nested read-only summary of a Service on a Specialist's `services_detail`
    list (docs/DECISIONS.md § Stage 14 implementation decisions). Same
    ``?lang=`` name resolution as `ServiceMiniSerializer`, plus
    `duration_minutes`/`price`/`description` — the shape booking step 2 needs
    for `entry=specialist`. Deliberately a separate serializer rather than an
    extension of `ServiceMiniSerializer`, which stays id/name-only.

    `description` resolves like catalog's ServiceReadSerializer: a string, or
    null when there is none in the resolved language (Stage 18 sub-step 5).
    """

    name = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()

    class Meta:
        model = Service
        fields = ["id", "name", "description", "duration_minutes", "price"]
        read_only_fields = fields

    def get_name(self, obj: Service) -> str:
        return resolve_for_request(self.context, obj, "name")

    def get_description(self, obj: Service) -> str | None:
        return resolve_description(self.context, obj)


class SpecialistReadSerializer(serializers.ModelSerializer):
    """
    Read representation: `name`/`bio`/`role` resolved to a plain string for
    the request's ``?lang=`` (docs/DECISIONS.md § Stage 11.5), never the raw
    dict; "" when there is no text.
    `photo` is the absolute storage URL or null (core.serializers.PhotoURLField).
    `services` is a nested, read-only list of {id, name} (docs/DECISIONS.md
    § Stage 13 amendment "/specialists page: serializer and card scope").

    `average_rating` / `review_count` are plain read-only fields, not
    SerializerMethodFields — they are sourced from the view's queryset-level
    `annotate()` (SpecialistListCreateView.get_queryset), never computed here,
    to avoid N+1 across a paginated list of specialists. A specialist with no
    reviews reads as `average_rating=None`, `review_count=0` (Avg over zero
    rows is NULL; Count over zero rows is 0) — deliberately not omitted from
    the list, unlike the /reviews endpoint's grouping.
    """

    name = serializers.SerializerMethodField()
    bio = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()
    photo = PhotoURLField()
    services = ServiceMiniSerializer(many=True, read_only=True)
    average_rating = serializers.FloatField(read_only=True)
    review_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Specialist
        fields = [
            "id",
            "salon",
            "name",
            "bio",
            "role",
            "photo",
            "is_active",
            "services",
            "average_rating",
            "review_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_name(self, obj: Specialist) -> str:
        return resolve_for_request(self.context, obj, "name")

    def get_bio(self, obj: Specialist) -> str:
        return resolve_for_request(self.context, obj, "bio")

    def get_role(self, obj: Specialist) -> str:
        return resolve_for_request(self.context, obj, "role")


class SpecialistDetailReadSerializer(SpecialistReadSerializer):
    """
    Detail-view-only extension of `SpecialistReadSerializer`
    (docs/DECISIONS.md § Stage 14 implementation decisions): adds
    `services_detail`, the services-with-pricing shape booking step 2 needs
    for `entry=specialist`, sourced from the same prefetched `services`
    relation the existing `services` field already reads (`source="services"`
    — no new query). `SpecialistListCreateView` keeps using the parent
    `SpecialistReadSerializer` unchanged, so `services_detail` never appears
    on list rows; only `SpecialistDetailView`'s GET returns this subclass.
    """

    services_detail = ServiceWithPricingSerializer(source="services", many=True, read_only=True)

    class Meta(SpecialistReadSerializer.Meta):
        fields = [*SpecialistReadSerializer.Meta.fields, "services_detail"]
        read_only_fields = fields
