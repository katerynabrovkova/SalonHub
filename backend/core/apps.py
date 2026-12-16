from django.apps import AppConfig
from django.core import checks


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self) -> None:
        from core.checks import check_media_url
        from core.photos import connect_photo_cleanup

        checks.register(check_media_url)
        # Deleting a row with a photo deletes its files after commit.
        connect_photo_cleanup()
