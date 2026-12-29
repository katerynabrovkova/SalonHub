# Original path: backend/ai_assistant/tools.py
# ...

NOT_FOUND: dict[str, Any] = {"error": "not_found"}

# ...


def _current_salon() -> Salon:
    """
    The bound tenant's Salon. Every tool calls this first, so a missing
    tenant context fails loudly here rather than depending on which query a
    tool happens to run first (Salon itself is not tenant-scoped).
    """
    salon_id = get_current_salon_id()
    if salon_id is None:
        raise TenantContextMissingError("Assistant tools need a bound tenant context.")
    return Salon.objects.get(pk=salon_id)


def _parse_id(value: int | str | None) -> int | None:
    """A positive integer id from model input, or None for anything else."""
    if isinstance(value, bool):
        return None
    parsed = parse_id_param(value) if isinstance(value, str) else value
    return parsed if isinstance(parsed, int) and parsed > 0 else None


# ...


def list_services(*, lang: str, reply_lang: object = None) -> dict[str, Any]:
    salon = _current_salon()
    format_lang = _format_lang(reply_lang, lang)
    services = Service.objects.filter(is_active=True).select_related("category")
    items = []
    for service in services:
        breakdown = compute_deposit_breakdown(
            price=service.price, percentage=salon.deposit_percentage
        )
        items.append(
            {
                "id": service.id,
                "name": _name(salon, service, lang=lang, reply_lang=reply_lang),
                "category": _name(salon, service.category, lang=lang, reply_lang=reply_lang),
                # The site language, like a specialist's bio; "" for none.
                "description": resolve_for_salon(salon, service, "description", lang),
                "duration_minutes": service.duration_minutes,
                # In the reply language's price format (_format_lang).
                "price": format_price(service.price, salon.currency, format_lang),
                "deposit": format_price(breakdown.deposit, salon.currency, format_lang),
                "due_at_visit": format_price(breakdown.due_at_visit, salon.currency, format_lang),
            }
        )
    return {"services": items}


# ...


def get_specialist_info(
    *, lang: str, reply_lang: object = None, specialist_id: int | str | None = None
) -> dict[str, Any]:
    salon = _current_salon()
    format_lang = _format_lang(reply_lang, lang)
    specialists = annotate_rating(
        Specialist.objects.filter(is_active=True).prefetch_related(
            Prefetch("services", queryset=Service.objects.filter(is_active=True)),
            Prefetch(
                "working_hours",
                queryset=WorkingHours.objects.order_by("day_of_week", "start_time"),
            ),
        )
    ).order_by("ordering", "id")
    if specialist_id is not None:
        parsed_id = _parse_id(specialist_id)
        if parsed_id is None:
            return NOT_FOUND
        specialists = specialists.filter(pk=parsed_id)
    items = [
        {
            "id": specialist.id,
            "name": _name(salon, specialist, lang=lang, reply_lang=reply_lang),
            # The site language, like the bio; "" for none.
            "role": resolve_for_salon(salon, specialist, "role", lang),
            "bio": resolve_for_salon(salon, specialist, "bio", lang),
            "services": [
                {"id": service.id, "name": _name(salon, service, lang=lang, reply_lang=reply_lang)}
                for service in specialist.services.all()
            ],
            "average_rating": specialist.average_rating,  # type: ignore[attr-defined]
            "review_count": specialist.review_count,  # type: ignore[attr-defined]
            "working_hours": _weekly_hours(specialist, format_lang),
        }
        for specialist in specialists
    ]
    if specialist_id is not None and not items:
        return NOT_FOUND
    return {"specialists": items}


# ...
