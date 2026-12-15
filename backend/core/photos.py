"""
The shared photo pipeline (docs/DECISIONS.md § Salon onboarding, "Photo
storage and processing"): validate and process one uploaded photo.

process_photo() is pure: bytes in, re-encoded bytes out, no storage and no
database. Saving the result is the caller's job (set_photo, a later
sub-step). The original is never kept: the output is always a fresh encode
of the pixels only, so metadata (EXIF with GPS, XMP, text chunks) and the
colour profile never reach storage.

Order, and why:
1. Size: at most MAX_SOURCE_BYTES + 1 bytes are read, so an oversized file
   is refused before anything parses it.
2. Format and pixel count before any pixel is decoded: formats= keeps every
   other Pillow plugin from parsing the bytes, and the pixel limit is
   checked before load(). For JPEG and PNG, Image.open reads only the
   header. Pillow's WebP reader reads the whole file inside Image.open and
   lets libwebp set up its canvas there; Pillow itself refuses a WebP over
   twice its own pixel limit at that point, and our lower limit is checked
   right after, still before any decoding. Pillow's decompression-bomb
   error is mapped to the same error as ours. A file that starts with a
   JPEG, PNG or WebP signature but cannot be opened is a damaged file, not
   an unsupported format.
3. Animation: an animated PNG or WebP is refused. A JPEG with extra images
   (MPO, written by many phones and cameras) is not an animation: its first
   frame is the photo.
4. Decode, apply the EXIF orientation, convert to sRGB with the embedded ICC
   profile (a profile that cannot be applied is refused, not ignored), then
   normalise to RGB, or RGBA when the image has transparency (an alpha
   channel, or a palette or PNG colour-key transparency). The orientation
   is applied here from the Orientation tag alone: Pillow's
   ImageOps.exif_transpose also rewrites the EXIF, which fails on damaged
   EXIF, and the EXIF is dropped anyway. 16-bit sources are reduced to 8
   bits right after decoding, and a colour key is turned into alpha before
   that, so it is compared at 16 bits. A grey ICC profile is applied to the
   grey channel, alpha kept apart.
5. Downscale only (thumbnail never upscales and never crops), then encode:
   WebP for photos, PNG for the logo (transparency, email clients).

The input is untrusted, so any exception Pillow raises while opening,
decoding or transforming it means a damaged file: it becomes
InvalidPhotoError (a 400, never a 500) and is logged with its traceback:
at WARNING, or at ERROR when the exception was raised in this module itself
(our own bug). Encoding our own clean image is outside that net: a failure
there is a bug and surfaces as one.
"""

import hashlib
import io
import logging
import os
import traceback
from dataclasses import dataclass
from enum import StrEnum
from typing import IO, Literal

from PIL import ExifTags, Image, ImageChops, ImageCms, ImageFile, UnidentifiedImageError
from rest_framework import status

from core.exceptions import DomainError

logger = logging.getLogger(__name__)

# Both checked before the image is decoded.
MAX_SOURCE_BYTES = 15 * 1024 * 1024
MAX_SOURCE_PIXELS = 40_000_000

WEBP_QUALITY = 82
WEBP_METHOD = 4

# MPO files open through the JPEG plugin, so they need no entry here.
_ACCEPTED_FORMATS = ("JPEG", "PNG", "WEBP")

_JPEG_SIGNATURE = b"\xff\xd8\xff"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# EXIF Orientation -> the transpose that displays the image upright; the
# same table as Pillow's ImageOps.exif_transpose. 1 (upright) needs none.
_ORIENTATION_TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}

_SIXTEEN_BIT_GREY_MODES = ("I;16", "I;16B", "I;16L")

_SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))


class PhotoKind(StrEnum):
    COVER = "cover"
    LOGO = "logo"
    SPECIALIST = "specialist"


@dataclass(frozen=True)
class PhotoSpec:
    max_side: int
    image_format: Literal["WEBP", "PNG"]
    extension: str


PHOTO_SPECS: dict[PhotoKind, PhotoSpec] = {
    PhotoKind.COVER: PhotoSpec(max_side=2400, image_format="WEBP", extension="webp"),
    PhotoKind.SPECIALIST: PhotoSpec(max_side=800, image_format="WEBP", extension="webp"),
    PhotoKind.LOGO: PhotoSpec(max_side=512, image_format="PNG", extension="png"),
}


@dataclass(frozen=True)
class ProcessedPhoto:
    content: bytes
    extension: str
    # SHA-256 of the source bytes as received, so a repeated import can skip
    # an unchanged photo.
    source_sha256: str
    width: int
    height: int


class PhotoError(DomainError):
    code = "photo_error"
    status_code = status.HTTP_400_BAD_REQUEST
    default_message = "The photo cannot be used."


class PhotoTooLargeError(PhotoError):
    code = "photo_too_large"
    default_message = "The file is larger than 15 MB."


class PhotoTooManyPixelsError(PhotoError):
    code = "photo_too_many_pixels"
    default_message = "The image is larger than 40 megapixels."


class UnsupportedPhotoFormatError(PhotoError):
    code = "photo_format_unsupported"
    default_message = "Only JPEG, PNG and WebP images are accepted."


class AnimatedPhotoError(PhotoError):
    code = "photo_animated"
    default_message = "Animated images are not accepted."


class InvalidPhotoError(PhotoError):
    code = "photo_invalid"
    default_message = "The image is damaged and cannot be read."


def process_photo(source: IO[bytes], kind: PhotoKind) -> ProcessedPhoto:
    """Validate and process one photo of the given kind; raises a PhotoError
    subclass for any input that cannot be used.

    Known limitations:
    - A 2-bit or 4-bit grey PNG with a tRNS colour key other than 0 comes out
      opaque: Pillow scales its pixels to 8 bits but keeps the raw key, which
      then matches no pixel. No wrong pixel becomes transparent.
    - 16-bit grey is reduced to 8 bits by truncation, not rounding: at most
      one level darker.
    """
    spec = PHOTO_SPECS[kind]
    data = source.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise PhotoTooLargeError()

    image = _open_checked(data)
    try:
        rawmode = _png_rawmode(image)  # the tile is gone after load()
        image.load()
        icc_profile = image.info.get("icc_profile")
        image = _to_eight_bits(image, data, rawmode)
        image = _apply_orientation(image)
        image = _to_srgb(image, icc_profile)
        image.thumbnail((spec.max_side, spec.max_side), Image.Resampling.LANCZOS)
    except Exception as exc:
        raise _damaged(exc) from exc

    return ProcessedPhoto(
        content=_encode(image, spec),
        extension=spec.extension,
        source_sha256=hashlib.sha256(data).hexdigest(),
        width=image.width,
        height=image.height,
    )


def _damaged(exc: Exception) -> InvalidPhotoError:
    """Log the exception and return the 400 error. Raised inside Pillow, it is
    a damaged upload (WARNING); raised in this module itself, it is our own
    bug (ERROR), still answered with a 400 since the input is the trigger."""
    frames = traceback.extract_tb(exc.__traceback__)
    if frames and os.path.abspath(frames[-1].filename) == os.path.abspath(__file__):
        logger.error(
            "Photo rejected by a failure in core/photos.py itself: %s",
            type(exc).__name__,
            exc_info=exc,
        )
    else:
        logger.warning("Photo rejected as damaged: %s", type(exc).__name__, exc_info=exc)
    return InvalidPhotoError()


def _has_supported_signature(data: bytes) -> bool:
    return data.startswith((_JPEG_SIGNATURE, _PNG_SIGNATURE)) or (
        data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    )


def _open_checked(data: bytes) -> Image.Image:
    """Open without decoding pixels and run every check that needs none."""
    try:
        image = Image.open(io.BytesIO(data), formats=_ACCEPTED_FORMATS)
    except Image.DecompressionBombError as exc:
        raise PhotoTooManyPixelsError() from exc
    except UnidentifiedImageError as exc:
        if _has_supported_signature(data):
            raise _damaged(exc) from exc
        raise UnsupportedPhotoFormatError() from exc
    except Exception as exc:
        raise _damaged(exc) from exc

    # Also covers Pillow's warning range (it only warns there): our limit is
    # far below Pillow's own.
    if image.width * image.height > MAX_SOURCE_PIXELS:
        raise PhotoTooManyPixelsError()
    if image.format != "MPO" and getattr(image, "n_frames", 1) > 1:
        raise AnimatedPhotoError()
    return image


def _png_rawmode(image: Image.Image) -> str | None:
    """How the PNG decoder will read the pixels, e.g. "RGB;16B" for 16-bit RGB
    (which Pillow reduces to 8 bits while decoding)."""
    if not isinstance(image, ImageFile.ImageFile) or image.format != "PNG" or not image.tile:
        return None
    args = image.tile[0].args
    return args if isinstance(args, str) else None


def _to_eight_bits(image: Image.Image, data: bytes, rawmode: str | None) -> Image.Image:
    """Reduce 16-bit sources to 8 bits, turning a tRNS colour key into an alpha
    channel first: the key is a 16-bit value and must be compared with the
    16-bit pixels, not with the reduced ones."""
    if image.mode in _SIXTEEN_BIT_GREY_MODES:
        # Pillow's own I;16 -> RGBA conversion compares the key at 16 bits.
        alpha = _alpha_channel(image)
        # convert("L") would clip 16-bit values, not scale them.
        grey = image.convert("I").point(lambda value: value * (1 / 257)).convert("L")
        return grey if alpha is None else Image.merge("LA", (grey, alpha))
    if rawmode == "RGB;16B" and "transparency" in image.info:
        alpha = _sixteen_bit_rgb_key_alpha(image, data)
        del image.info["transparency"]
        image.putalpha(alpha)
    return image


def _sixteen_bit_rgb_key_alpha(image: Image.Image, data: bytes) -> Image.Image:
    """Alpha for a 16-bit RGB PNG's colour key. Pillow decodes such a file to
    the high byte of each sample, so a second decode of the same data with
    rawmode "RGB;16L" (which reads the other byte of each big-endian sample)
    gives the low bytes; a pixel is transparent only when both bytes of all
    three channels equal the key."""
    key = image.info["transparency"]
    low_bytes = Image.open(io.BytesIO(data), formats=("PNG",))
    low_bytes.tile = [low_bytes.tile[0]._replace(args="RGB;16L")]
    low_bytes.load()
    matches = Image.new("L", image.size, 255)
    for high_band, low_band, key_value in zip(image.split(), low_bytes.split(), key, strict=True):
        matches = ImageChops.multiply(matches, _equals(high_band, key_value >> 8))
        matches = ImageChops.multiply(matches, _equals(low_band, key_value & 0xFF))
    return ImageChops.invert(matches)


def _equals(band: Image.Image, value: int) -> Image.Image:
    """255 where the 8-bit band equals value, 0 elsewhere."""
    return band.point([255 if level == value else 0 for level in range(256)])


def _apply_orientation(image: Image.Image) -> Image.Image:
    """Display the image upright according to its EXIF Orientation tag,
    without rewriting the EXIF (see the module docstring)."""
    orientation = image.getexif().get(ExifTags.Base.Orientation)
    transpose = _ORIENTATION_TRANSPOSE.get(orientation) if isinstance(orientation, int) else None
    return image.transpose(transpose) if transpose is not None else image


def _to_srgb(image: Image.Image, icc_profile: bytes | None) -> Image.Image:
    """sRGB pixels in RGB, or RGBA when the image has transparency. The
    colour channels (grey, RGB or CMYK) go through the ICC profile; the
    transparency is kept apart and put back afterwards."""
    alpha = _alpha_channel(image)
    colour = _colour_channels(image)
    if icc_profile:
        source_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc_profile))
        converted = ImageCms.profileToProfile(colour, source_profile, _SRGB, outputMode="RGB")
        assert converted is not None  # inPlace=False always returns the image
        colour = converted
    rgb = colour.convert("RGB")
    if alpha is not None:
        rgb.putalpha(alpha)
    return rgb


def _alpha_channel(image: Image.Image) -> Image.Image | None:
    """The transparency as an alpha channel: an alpha band, or a palette or
    PNG colour-key ("transparency" in info, also on L and RGB images)."""
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        return image.convert("RGBA").getchannel("A")
    return None


def _colour_channels(image: Image.Image) -> Image.Image:
    """Grey stays grey (a grey ICC profile applies to it), RGB and CMYK stay
    as they are; anything else (RGBA, palette) becomes RGB."""
    if image.mode in ("L", "LA", "1"):
        return image.convert("L")
    if image.mode in ("RGB", "CMYK"):
        return image
    return image.convert("RGB")


def _encode(image: Image.Image, spec: PhotoSpec) -> bytes:
    # Pixels only: Pillow's encoders can fall back to image.info (the PNG
    # writer takes info["icc_profile"]), so no source metadata is left there.
    image.info.clear()
    buffer = io.BytesIO()
    if spec.image_format == "WEBP":
        image.save(buffer, "WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)
    else:
        image.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()
