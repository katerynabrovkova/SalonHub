"""
Gallery service layer (docs/DECISIONS.md § "Salon look", "Gallery of works").
"""

from django.db.models import Q, QuerySet

from core.query_params import filter_by_id
from gallery.models import GalleryItem

HOME_WORKS_LIMIT = 6


def visible_works() -> QuerySet[GalleryItem]:
    """
    The works the API may show, newest first (the model's ordering), with the
    rows GalleryWorkSerializer reads: the bound salon's works that have their
    main photo. A work of an inactive service, category or specialist is
    still one of them.
    """
    return GalleryItem.objects.exclude(photo="").select_related("service", "specialist")


def home_works() -> list[GalleryItem]:
    """
    The works for the home page, newest first: the works flagged for it, or
    the newest ones when none is flagged; at most HOME_WORKS_LIMIT. One query:
    flagged works sort first, so if there is any, the first rows show it.
    """
    works = list(visible_works().order_by("-show_on_home", "-created_at", "-id")[:HOME_WORKS_LIMIT])
    return [work for work in works if work.show_on_home] or works


def filter_works(
    works: QuerySet[GalleryItem], *, category: str | None, specialist: str | None
) -> QuerySet[GalleryItem]:
    """
    `works` filtered by the raw `?category=` and `?specialist=` values. An
    inactive category or specialist matches nothing, like an unknown id, but
    only when that filter is used.
    """
    works = filter_by_id(
        works, "service__category_id", category, only=Q(service__category__is_active=True)
    )
    return filter_by_id(works, "specialist_id", specialist, only=Q(specialist__is_active=True))
