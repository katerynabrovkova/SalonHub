"""
The photo file field (docs/DECISIONS.md § Salon onboarding, "Photo storage
and processing").

A PhotoField stores the storage name of one processed photo, "" when there
is none (FileField's own empty value; the column is never null). Files are
written only by the shared photo pipeline, which saves the processed bytes
to storage itself and then sets the stored name: the field's upload_to
raises, so FileField.save() (and a form upload through the field) fails
before anything reaches storage.
"""

from typing import Any

from django.db import models

from core.photo_kinds import PhotoKind


class PhotoWriteOutsidePipelineError(RuntimeError):
    """Raised when a file is written through the field (FileField.save)
    instead of the shared photo pipeline."""


def refuse_upload(instance: models.Model, filename: str) -> str:
    """The upload_to of every PhotoField: a file written through the field
    bypasses the pipeline (validation, re-encoding, the random name)."""
    raise PhotoWriteOutsidePipelineError(
        f"{type(instance).__name__}: photos are written only through the photo "
        "pipeline, never through FileField.save()."
    )


class PhotoField(models.FileField):
    def __init__(self, *args: Any, kind: PhotoKind | str, **kwargs: Any) -> None:
        if "upload_to" in kwargs:
            raise TypeError("PhotoField sets its own upload_to.")
        self.kind = PhotoKind(kind)
        kwargs["upload_to"] = refuse_upload
        super().__init__(*args, **kwargs)

    def deconstruct(self) -> Any:
        name, path, args, kwargs = super().deconstruct()
        # upload_to is fixed by __init__; kind is kept as its plain value so
        # migrations do not depend on the enum.
        del kwargs["upload_to"]
        kwargs["kind"] = self.kind.value
        return name, path, args, kwargs
