"""
The photo kinds and their output specs (docs/DECISIONS.md § Salon
onboarding, "Photo storage and processing").

Kept apart from core.photos so that models can import them: core.photos
pulls in DRF (through core.exceptions), whose settings import
accounts.models, which imports tenants.models; tenants.models importing
core.photos would close that cycle. This module imports nothing from the
project or Django. core.photos re-exports these names.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal


class PhotoKind(StrEnum):
    COVER = "cover"
    LOGO = "logo"
    SPECIALIST = "specialist"
    GALLERY = "gallery"
    BEFORE = "before"


@dataclass(frozen=True)
class PhotoSpec:
    max_side: int
    image_format: Literal["WEBP", "PNG"]
    extension: str


PHOTO_SPECS: dict[PhotoKind, PhotoSpec] = {
    PhotoKind.COVER: PhotoSpec(max_side=2400, image_format="WEBP", extension="webp"),
    PhotoKind.SPECIALIST: PhotoSpec(max_side=800, image_format="WEBP", extension="webp"),
    PhotoKind.LOGO: PhotoSpec(max_side=512, image_format="PNG", extension="png"),
    PhotoKind.GALLERY: PhotoSpec(max_side=1600, image_format="WEBP", extension="webp"),
    PhotoKind.BEFORE: PhotoSpec(max_side=1600, image_format="WEBP", extension="webp"),
}
