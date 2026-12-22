from django.contrib import admin

from core.admin import PhotoPreviewAdminMixin, ReadOnlySalonScopedAdmin
from gallery.models import GalleryItem


@admin.register(GalleryItem)
class GalleryItemAdmin(PhotoPreviewAdminMixin, ReadOnlySalonScopedAdmin):
    """
    Read-only, delete included (docs/DECISIONS.md § "Django admin"): works
    and their photos change only through the salon import, and a work
    deleted here would come back with the next one.
    """

    list_display = ("salon", "service", "specialist", "show_on_home", "created_at")
    # Named explicitly: Django's automatic join skips nullable foreign keys,
    # so `specialist` would cost a query per row. A name may also need its own
    # salon's main language, hence "__salon".
    list_select_related = ("salon", "service__salon", "specialist__salon")
