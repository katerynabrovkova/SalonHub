"""
Stage 19 photo pipeline, sub-step 3: process_photo() (docs/DECISIONS.md
§ Salon onboarding, "Photo storage and processing"). Pure processing: no
storage, no database.

Every test image is generated here with Pillow; no stored fixture files.
Pillow can create only sRGB, LAB and XYZ ICC profiles, so two minimal
profiles are built with struct: an RGB one with the red and green colorants
swapped (converted to sRGB, its pure red becomes pure green) and a linear
grey one (grey 128 becomes about 188). The damaged-EXIF case is valid
Pillow-written EXIF with one count field overwritten.

The decided values (15 MiB, 40 megapixels, 2400/800/512 px, WebP 82 with
method 4, PNG for the logo, the error messages) are written out here, not
read from core.photos, so a changed constant fails a test. The 1600 px of the
gallery and "before" photos are in tests/test_gallery_item_photos.py.
"""

import hashlib
import io
import logging
import random
import struct
import zlib
from collections.abc import Callable

import pytest
from PIL import ExifTags, Image, ImageCms, ImageFile, ImageOps
from PIL.PngImagePlugin import PngInfo

from core import photos
from core.photos import (
    AnimatedPhotoError,
    InvalidPhotoError,
    PhotoError,
    PhotoKind,
    PhotoTooLargeError,
    PhotoTooManyPixelsError,
    ProcessedPhoto,
    UnsupportedPhotoFormatError,
    process_photo,
)

MIB = 1024 * 1024
RED = (220, 30, 30)
BLUE = (30, 30, 220)
EXPECTED_FORMAT = {
    PhotoKind.COVER: "WEBP",
    PhotoKind.SPECIALIST: "WEBP",
    PhotoKind.LOGO: "PNG",
    PhotoKind.GALLERY: "WEBP",
    PhotoKind.BEFORE: "WEBP",
}


# --- helpers ---------------------------------------------------------------------------


def _encode(image: Image.Image, fmt: str, **params: object) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, fmt, **params)
    return buffer.getvalue()


def _solid(fmt: str, size: tuple[int, int] = (40, 30), **params: object) -> bytes:
    return _encode(Image.new("RGB", size, RED), fmt, **params)


def _process(
    data: bytes, kind: PhotoKind = PhotoKind.SPECIALIST, name: str | None = None
) -> ProcessedPhoto:
    stream = io.BytesIO(data)
    if name is not None:
        stream.name = name  # type: ignore[attr-defined]
    return process_photo(stream, kind)


def _decode(result: ProcessedPhoto) -> Image.Image:
    image = Image.open(io.BytesIO(result.content))
    image.load()
    return image


def _close(actual: tuple[int, ...], expected: tuple[int, ...], tolerance: int = 40) -> bool:
    return all(abs(a - e) <= tolerance for a, e in zip(actual, expected, strict=True))


def _png_header_only(width: int, height: int) -> bytes:
    """A PNG whose IHDR claims width x height, with a tiny IDAT: opening it
    reads the claimed size, decoding it would need the full pixel buffer."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(b"\0" * 10))
        + chunk(b"IEND", b"")
    )


def _s15(value: float) -> bytes:
    return struct.pack(">i", round(value * 65536))


def _xyz_tag(x: float, y: float, z: float) -> bytes:
    return b"XYZ " + b"\0" * 4 + _s15(x) + _s15(y) + _s15(z)


def _curve_tag(gamma: float) -> bytes:
    return b"curv" + b"\0" * 4 + struct.pack(">IH", 1, round(gamma * 256)) + b"\0\0"


def _description_tag(text: str) -> bytes:
    ascii_text = text.encode() + b"\0"
    return b"desc" + b"\0" * 4 + struct.pack(">I", len(ascii_text)) + ascii_text + b"\0" * 78


D50_WHITE = (0.9642, 1.0, 0.8249)


def _icc_profile(colour_space: bytes, tags: list[tuple[bytes, bytes]]) -> bytes:
    """A minimal ICC v2 display profile ("mntr", PCS XYZ, D50) with the
    given 4-byte colour space and tags."""
    offset = 128 + 4 + 12 * len(tags)
    table, data = b"", b""
    for signature, body in tags:
        table += signature + struct.pack(">II", offset + len(data), len(body))
        data += body + b"\0" * (-len(body) % 4)
    body = struct.pack(">I", len(tags)) + table + data
    header = (
        struct.pack(">I", 128 + len(body))
        + b"\0" * 4
        + struct.pack(">I", 0x02100000)
        + b"mntr"
        + colour_space
        + b"XYZ "
        + b"\0" * 12
        + b"acsp"
        + b"\0" * 28
        + _s15(D50_WHITE[0])
        + _s15(D50_WHITE[1])
        + _s15(D50_WHITE[2])
        + b"\0" * 48
    )
    return header + body


def _swapped_red_green_profile() -> bytes:
    """A minimal ICC v2 RGB display profile (matrix/TRC, gamma 2.2) whose red
    colorant is sRGB's green and whose green colorant is sRGB's red."""
    srgb_red, srgb_green, srgb_blue = (
        (0.4361, 0.2225, 0.0139),
        (0.3851, 0.7169, 0.0971),
        (0.1431, 0.0606, 0.7141),
    )
    return _icc_profile(
        b"RGB ",
        [
            (b"desc", _description_tag("red and green swapped")),
            (b"wtpt", _xyz_tag(*D50_WHITE)),
            (b"rXYZ", _xyz_tag(*srgb_green)),
            (b"gXYZ", _xyz_tag(*srgb_red)),
            (b"bXYZ", _xyz_tag(*srgb_blue)),
            (b"rTRC", _curve_tag(2.2)),
            (b"gTRC", _curve_tag(2.2)),
            (b"bTRC", _curve_tag(2.2)),
        ],
    )


def _linear_grey_profile() -> bytes:
    """A grey display profile with a linear (gamma 1.0) tone curve: grey 128
    in it is about 188 in sRGB, so applying it is visible in the output."""
    return _icc_profile(
        b"GRAY",
        [
            (b"desc", _description_tag("linear grey")),
            (b"wtpt", _xyz_tag(*D50_WHITE)),
            (b"kTRC", _curve_tag(1.0)),
        ],
    )


def _exif_with_broken_gps_ifd() -> bytes:
    """Valid EXIF (Orientation 6, Make, Model, a GPS block) whose GPS IFD then
    claims 52994 entries instead of 2. Pillow still reads Orientation, but its
    ImageOps.exif_transpose fails when it writes this EXIF back. The exact tag
    set matters (without Model, Pillow survives the bad count), which is why
    the test first asserts that exif_transpose really fails on it."""
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    exif[ExifTags.Base.Make] = "Maker"
    exif[ExifTags.Base.Model] = "Model"
    exif[ExifTags.IFD.GPSInfo] = {
        ExifTags.GPS.GPSLatitudeRef: "N",
        ExifTags.GPS.GPSLatitude: (1.0, 2.0, 3.0),
    }
    raw = bytearray(exif.tobytes())
    tiff = 6  # after b"Exif\0\0"
    order = ">" if raw[tiff : tiff + 2] == b"MM" else "<"
    ifd0 = tiff + struct.unpack(order + "I", raw[tiff + 4 : tiff + 8])[0]
    gps_ifd = None
    for index in range(struct.unpack(order + "H", raw[ifd0 : ifd0 + 2])[0]):
        entry = ifd0 + 2 + 12 * index
        tag, _type, _count, value = struct.unpack(order + "HHII", raw[entry : entry + 12])
        if tag == ExifTags.IFD.GPSInfo:
            gps_ifd = tiff + value
    assert gps_ifd is not None
    raw[gps_ifd : gps_ifd + 2] = struct.pack(order + "H", 0xCF02)
    return bytes(raw)


# --- accepted input ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "fmt, params",
    [("JPEG", {"quality": 95}), ("PNG", {}), ("WEBP", {"lossless": True})],
    ids=["jpeg", "png", "webp"],
)
def test_accepts_supported_format_and_reencodes(fmt, params):
    source = _solid(fmt, **params)

    result = _process(source)
    output = _decode(result)

    assert output.format == "WEBP"
    assert result.extension == "webp"
    assert output.size == (40, 30)
    assert (result.width, result.height) == (40, 30)
    assert result.content != source


def test_accepts_mpo_using_first_frame():
    """Phone and camera JPEGs often carry extra images (MPO); they are JPEGs,
    not animations: the first frame is the photo."""
    first = Image.new("RGB", (40, 30), RED)
    second = Image.new("RGB", (20, 20), BLUE)
    source = _encode(first, "MPO", save_all=True, append_images=[second])
    assert Image.open(io.BytesIO(source)).n_frames == 2

    output = _decode(_process(source))

    assert output.format == "WEBP"
    assert output.size == (40, 30)
    assert _close(output.convert("RGB").getpixel((20, 15)), RED)


# --- rejected input -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "make_source, name",
    [
        (lambda: b"this is not an image\n" * 10, "photo.jpg"),
        (lambda: b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>', "logo.svg"),
        (lambda: _solid("GIF"), "photo.gif"),
        (lambda: b"", "photo.png"),
    ],
    ids=["text_renamed_jpg", "svg", "gif", "empty"],
)
def test_rejects_unsupported_input(make_source: Callable[[], bytes], name):
    with pytest.raises(UnsupportedPhotoFormatError) as excinfo:
        _process(make_source(), name=name)

    assert str(excinfo.value) == "Only JPEG, PNG and WebP images are accepted."


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"], ids=["apng", "animated_webp"])
def test_rejects_animated_image(fmt):
    frames = [Image.new("RGB", (10, 10), RED), Image.new("RGB", (10, 10), BLUE)]
    source = _encode(frames[0], fmt, save_all=True, append_images=frames[1:])

    with pytest.raises(AnimatedPhotoError) as excinfo:
        _process(source)

    assert str(excinfo.value) == "Animated images are not accepted."


def test_rejects_truncated_jpeg():
    noise = Image.effect_noise((200, 200), 64).convert("RGB")
    data = _encode(noise, "JPEG", quality=90)

    with pytest.raises(InvalidPhotoError) as excinfo:
        _process(data[: len(data) * 6 // 10])

    assert str(excinfo.value) == "The image is damaged and cannot be read."


# --- size and pixel limits, checked before decoding ----------------------------------


def test_rejects_source_over_15_mib_without_opening_it(monkeypatch):
    opened: list[object] = []
    real_open = Image.open

    def spy_open(*args, **kwargs):
        opened.append(args)
        return real_open(*args, **kwargs)

    monkeypatch.setattr(Image, "open", spy_open)

    with pytest.raises(PhotoTooLargeError) as excinfo:
        _process(b"\0" * (15 * MIB + 1))

    assert str(excinfo.value) == "The file is larger than 15 MB."
    assert opened == []


def test_accepts_source_of_exactly_15_mib():
    png = _solid("PNG")
    source = png + b"\0" * (15 * MIB - len(png))  # trailing bytes after IEND
    assert len(source) == 15 * MIB

    output = _decode(_process(source))

    assert output.format == "WEBP"
    assert output.size == (40, 30)


@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
@pytest.mark.parametrize(
    "side",
    [8000, 10000, 50000],
    ids=["over_our_limit", "pillow_bomb_warning_range", "pillow_bomb_error_range"],
)
def test_rejects_too_many_pixels_before_decoding(monkeypatch, side):
    """8000x8000 is over 40 MP but below Pillow's own limits; 10000x10000
    makes Pillow warn and 50000x50000 makes Image.open itself raise
    DecompressionBombError. All three are the same error, and no pixel data
    is ever decoded."""
    loads: list[object] = []
    real_load = ImageFile.ImageFile.load

    def spy_load(self):
        loads.append(self)
        return real_load(self)

    monkeypatch.setattr(ImageFile.ImageFile, "load", spy_load)

    with pytest.raises(PhotoTooManyPixelsError) as excinfo:
        _process(_png_header_only(side, side))

    assert str(excinfo.value) == "The image is larger than 40 megapixels."
    assert loads == []


def test_pixel_limit_accepts_exactly_the_limit(monkeypatch):
    monkeypatch.setattr(photos, "MAX_SOURCE_PIXELS", 100)

    output = _decode(_process(_solid("PNG", size=(10, 10))))

    assert output.format == "WEBP"
    assert output.size == (10, 10)


def test_pixel_limit_rejects_one_row_over(monkeypatch):
    monkeypatch.setattr(photos, "MAX_SOURCE_PIXELS", 100)

    with pytest.raises(PhotoTooManyPixelsError):
        _process(_solid("PNG", size=(10, 11)))


# --- orientation, colour and metadata ------------------------------------------------


def test_applies_exif_orientation():
    """Orientation 6 means "rotate 90° clockwise to display": the red left
    half ends up on top and the stored 40x20 becomes 20x40."""
    image = Image.new("RGB", (40, 20), RED)
    image.paste(BLUE, (20, 0, 40, 20))
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6

    output = _decode(_process(_encode(image, "JPEG", quality=95, exif=exif)))
    rgb = output.convert("RGB")

    assert output.size == (20, 40)
    assert _close(rgb.getpixel((10, 5)), RED)
    assert _close(rgb.getpixel((10, 34)), BLUE)
    assert ExifTags.Base.Orientation not in output.getexif()


def test_converts_icc_profile_to_srgb_and_drops_it():
    source = _encode(
        Image.new("RGB", (40, 30), (255, 0, 0)), "PNG", icc_profile=_swapped_red_green_profile()
    )

    output = _decode(_process(source))
    red, green, blue = output.convert("RGB").getpixel((20, 15))

    assert green > 200
    assert red < 60
    assert blue < 60
    assert "icc_profile" not in output.info


def test_strips_exif_and_gps_metadata():
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "PhoneMaker"
    exif[ExifTags.IFD.GPSInfo] = {
        ExifTags.GPS.GPSLatitudeRef: "N",
        ExifTags.GPS.GPSLatitude: (41.0, 38.0, 30.0),
    }
    source = _solid("JPEG", quality=95, exif=exif)
    assert Image.open(io.BytesIO(source)).getexif().get_ifd(ExifTags.IFD.GPSInfo)

    output = _decode(_process(source))

    assert "exif" not in output.info
    assert len(output.getexif()) == 0
    assert "xmp" not in output.info


def test_logo_is_png_with_transparency_and_no_metadata():
    image = Image.new("RGBA", (40, 30), (0, 0, 0, 0))
    image.paste((200, 30, 30, 255), (0, 0, 20, 30))
    text = PngInfo()
    text.add_text("Comment", "from the designer")
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    source = _encode(image, "PNG", pnginfo=text, icc_profile=srgb)

    result = _process(source, PhotoKind.LOGO)
    output = _decode(result)

    assert output.format == "PNG"
    assert result.extension == "png"
    assert output.mode == "RGBA"
    assert output.getpixel((5, 15))[3] == 255
    assert output.getpixel((35, 15))[3] == 0
    assert "icc_profile" not in output.info
    assert "Comment" not in output.info


@pytest.mark.parametrize(
    "make_profile",
    [
        lambda: b"not an icc profile at all",
        lambda: ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes(),
    ],
    ids=["unreadable_profile", "lab_profile_on_rgb_image"],
)
def test_rejects_icc_profile_that_cannot_be_applied(make_profile: Callable[[], bytes]):
    source = _encode(Image.new("RGB", (40, 30), RED), "PNG", icc_profile=make_profile())

    with pytest.raises(InvalidPhotoError) as excinfo:
        _process(source)

    assert str(excinfo.value) == "The image is damaged and cannot be read."


def _cmyk_jpeg() -> bytes:
    return _encode(Image.new("CMYK", (40, 30), (0, 255, 255, 0)), "JPEG", quality=95)


def _grey_jpeg() -> bytes:
    return _encode(Image.new("L", (40, 30), 128), "JPEG", quality=95)


def _palette_png_with_transparency() -> bytes:
    """Palette index 0 is transparent, index 1 red; the left 30 px are red."""
    image = Image.new("P", (40, 30), 0)
    image.putpalette([0, 0, 0, *RED])
    image.paste(1, (0, 0, 30, 30))
    return _encode(image, "PNG", transparency=0)


@pytest.mark.parametrize("kind", list(PhotoKind))
@pytest.mark.parametrize(
    "make_source, centre, has_alpha",
    [
        (_cmyk_jpeg, (255, 0, 0), False),
        (_grey_jpeg, (128, 128, 128), False),
        (_palette_png_with_transparency, RED, True),
    ],
    ids=["cmyk_jpeg", "grey_jpeg", "palette_png_transparent"],
)
def test_normalises_colour_modes(make_source: Callable[[], bytes], centre, has_alpha, kind):
    output = _decode(_process(make_source(), kind))

    assert output.format == EXPECTED_FORMAT[kind]
    assert output.mode == ("RGBA" if has_alpha else "RGB")
    assert _close(output.getpixel((15, 15))[:3], centre)
    if has_alpha:
        assert output.getpixel((35, 15))[3] == 0


# --- output size and encoding ---------------------------------------------------------


@pytest.mark.parametrize(
    "kind, max_side",
    [(PhotoKind.COVER, 2400), (PhotoKind.SPECIALIST, 800), (PhotoKind.LOGO, 512)],
)
def test_downscales_longest_side_to_kind_maximum(kind, max_side):
    source = _solid("PNG", size=(max_side * 2, max_side))

    result = _process(source, kind)
    output = _decode(result)

    assert output.format == EXPECTED_FORMAT[kind]
    assert output.size == (max_side, max_side // 2)
    assert (result.width, result.height) == output.size


@pytest.mark.parametrize("kind", list(PhotoKind))
def test_never_upscales(kind):
    source = _solid("JPEG", size=(100, 50), quality=95)

    output = _decode(_process(source, kind))

    assert output.format == EXPECTED_FORMAT[kind]
    assert output.size == (100, 50)


def test_photo_is_webp_quality_82_method_4(monkeypatch):
    source = _solid("JPEG", quality=95)
    saves: list[tuple[str | None, dict[str, object]]] = []
    real_save = Image.Image.save

    def spy_save(self, fp, format=None, **params):
        saves.append((format.upper() if format else None, params))
        return real_save(self, fp, format, **params)

    monkeypatch.setattr(Image.Image, "save", spy_save)

    _process(source, PhotoKind.SPECIALIST)

    webp_saves = [params for fmt, params in saves if fmt == "WEBP"]
    assert len(webp_saves) == 1
    assert webp_saves[0].get("quality") == 82
    assert webp_saves[0].get("method") == 4


def test_source_sha256_is_hash_of_source_bytes():
    source = _solid("PNG")

    result = _process(source)

    assert result.source_sha256 == hashlib.sha256(source).hexdigest()


# --- review fixes (fuzzing found these) -----------------------------------------------


def _quadrant_image() -> Image.Image:
    """12x8, six cells of different colours, so every flip and rotation of it
    is distinguishable."""
    colours = [RED, BLUE, (30, 200, 30), (240, 200, 20), (200, 30, 200), (20, 200, 200)]
    image = Image.new("RGB", (12, 8))
    for index, colour in enumerate(colours):
        left, top = (index % 3) * 4, (index // 3) * 4
        image.paste(colour, (left, top, left + 4, top + 4))
    return image


@pytest.mark.parametrize("orientation", range(1, 9))
def test_orientation_matches_pillow_exif_transpose(orientation):
    """All eight EXIF orientations, mirrored ones included, give exactly what
    Pillow's own ImageOps.exif_transpose gives for a valid file. The logo kind
    writes lossless PNG, so the pixels compare exactly."""
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = orientation
    source = _encode(_quadrant_image(), "PNG", exif=exif)
    expected = ImageOps.exif_transpose(Image.open(io.BytesIO(source))).convert("RGB")

    output = _decode(_process(source, PhotoKind.LOGO))

    assert output.size == expected.size
    assert output.convert("RGB").tobytes() == expected.tobytes()


@pytest.mark.filterwarnings("ignore::UserWarning")
def test_damaged_exif_still_applies_orientation():
    image = Image.new("RGB", (40, 20), RED)
    image.paste(BLUE, (20, 0, 40, 20))
    source = _encode(image, "JPEG", quality=95, exif=_exif_with_broken_gps_ifd())
    with pytest.raises((TypeError, struct.error)):
        ImageOps.exif_transpose(Image.open(io.BytesIO(source)))

    output = _decode(_process(source))
    rgb = output.convert("RGB")

    assert output.size == (20, 40)
    assert _close(rgb.getpixel((10, 5)), RED)
    assert _close(rgb.getpixel((10, 34)), BLUE)


@pytest.mark.parametrize("kind", list(PhotoKind))
def test_sixteen_bit_grey_is_scaled(kind):
    source = _encode(Image.new("I;16", (40, 30), 30000), "PNG")
    assert Image.open(io.BytesIO(source)).mode == "I;16"

    output = _decode(_process(source, kind))

    assert output.format == EXPECTED_FORMAT[kind]
    assert output.mode == "RGB"
    assert _close(output.getpixel((20, 15)), (117, 117, 117), tolerance=6)


@pytest.mark.parametrize(
    "mode, value, expected",
    [
        ("L", 128, (188, 188, 188)),
        ("LA", (128, 77), (188, 188, 188, 77)),
        ("I;16", 128 * 257, (188, 188, 188)),
    ],
    ids=["l", "la", "i16"],
)
def test_grey_icc_profile_applied_on_grey_channel(mode, value, expected):
    source = _encode(Image.new(mode, (40, 30), value), "PNG", icc_profile=_linear_grey_profile())

    output = _decode(_process(source, PhotoKind.LOGO))

    assert output.mode == ("RGBA" if len(expected) == 4 else "RGB")
    assert _close(output.getpixel((20, 15)), expected, tolerance=3)
    assert "icc_profile" not in output.info


def _grey_png_with_colour_key() -> bytes:
    image = Image.new("L", (40, 30), 0)
    image.paste(200, (0, 0, 30, 30))
    return _encode(image, "PNG", transparency=0)


def _rgb_png_with_colour_key() -> bytes:
    image = Image.new("RGB", (40, 30), (0, 0, 0))
    image.paste(RED, (0, 0, 30, 30))
    return _encode(image, "PNG", transparency=(0, 0, 0))


@pytest.mark.parametrize("kind", list(PhotoKind))
@pytest.mark.parametrize(
    "make_source, centre",
    [(_grey_png_with_colour_key, (200, 200, 200)), (_rgb_png_with_colour_key, RED)],
    ids=["grey_png", "rgb_png"],
)
def test_colour_key_transparency_kept(make_source: Callable[[], bytes], centre, kind):
    """A PNG tRNS colour key on an L or RGB image is transparency, like a
    palette's: the keyed colour becomes fully transparent."""
    output = _decode(_process(make_source(), kind))

    assert output.format == EXPECTED_FORMAT[kind]
    assert output.mode == "RGBA"
    assert _close(output.getpixel((15, 15)), (*centre, 255), tolerance=10)
    assert output.getpixel((35, 15))[3] == 0


@pytest.mark.parametrize(
    "fmt, length", [("JPEG", 90), ("PNG", 40), ("WEBP", 12)], ids=["jpeg", "png", "webp"]
)
def test_damaged_file_with_supported_signature_is_invalid(fmt, length):
    """Cut inside its header, a real JPEG, PNG or WebP is a damaged file, not
    an unsupported format: its signature says what it was meant to be."""
    with pytest.raises(InvalidPhotoError) as excinfo:
        _process(_solid(fmt)[:length])

    assert str(excinfo.value) == "The image is damaged and cannot be read."


def test_unexpected_decoder_exception_is_invalid_and_logged(monkeypatch, caplog):
    """Any exception from Pillow while decoding untrusted input means a damaged
    file: it becomes InvalidPhotoError (a 400), never a 500, and the original
    exception is logged with its traceback."""

    def broken_load(self):
        raise KeyError("decoder bug")

    monkeypatch.setattr(ImageFile.ImageFile, "load", broken_load)

    with caplog.at_level(logging.WARNING, logger="core.photos"):
        with pytest.raises(InvalidPhotoError):
            _process(_solid("PNG"))

    logged = [record for record in caplog.records if record.name == "core.photos"]
    assert len(logged) == 1
    assert logged[0].exc_info is not None
    assert logged[0].exc_info[0] is KeyError


def _photo_log_records(caplog) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == "core.photos"]


def test_damaged_input_is_logged_at_warning(caplog):
    """A failure inside Pillow on untrusted bytes is an expected bad upload."""
    with caplog.at_level(logging.WARNING, logger="core.photos"):
        with pytest.raises(InvalidPhotoError):
            _process(_solid("PNG")[:40])

    logged = _photo_log_records(caplog)
    assert [record.levelno for record in logged] == [logging.WARNING]


def test_failure_in_own_code_is_logged_at_error(monkeypatch, caplog):
    """An exception raised in core/photos.py itself is our bug, not a damaged
    file: the user still gets the 400, but the log says ERROR so it is seen."""
    # `image.mode in None` raises TypeError inside core/photos.py.
    monkeypatch.setattr(photos, "_SIXTEEN_BIT_GREY_MODES", None)

    with caplog.at_level(logging.WARNING, logger="core.photos"):
        with pytest.raises(InvalidPhotoError):
            _process(_solid("PNG"))

    logged = _photo_log_records(caplog)
    assert [record.levelno for record in logged] == [logging.ERROR]
    assert logged[0].exc_info is not None
    assert logged[0].exc_info[0] is TypeError


# --- 16-bit colour keys: the key is compared at the source's 16-bit depth ---------------

# Four vertical 10 px stripes; the probes sample their centres.
_STRIPE_PROBES = [(5, 15), (15, 15), (25, 15), (35, 15)]


def _stripes(mode: str, values: list) -> Image.Image:
    # Pasting images, not values: paste(200, box) on an I;16 image stores
    # 51400 (Pillow byte-swaps the colour), while Image.new stores 200.
    image = Image.new(mode, (40, 30))
    for index, value in enumerate(values):
        image.paste(Image.new(mode, (10, 30), value), (index * 10, 0))
    return image


def _png_chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def _sixteen_bit_rgb_png(stripes: list[tuple[int, int, int]], key: tuple[int, int, int]) -> bytes:
    """A 40x30 16-bit RGB PNG with a tRNS colour key, built with struct and
    zlib: Pillow cannot write 16-bit RGB."""
    row = b"\0" + b"".join(struct.pack(">HHH", *colour) * 10 for colour in stripes)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 40, 30, 16, 2, 0, 0, 0))
        + _png_chunk(b"tRNS", struct.pack(">HHH", *key))
        + _png_chunk(b"IDAT", zlib.compress(row * 30))
        + _png_chunk(b"IEND", b"")
    )


@pytest.mark.parametrize("kind", list(PhotoKind))
def test_sixteen_bit_grey_colour_key_applies_to_keyed_value(kind):
    """Key 200 on 16-bit grey: only the pixels whose 16-bit value is 200 become
    transparent, not the light grey that scales to 200 in 8 bits."""
    stripes = _stripes("I;16", [200, 51400, 65535, 0])
    assert [stripes.getpixel(probe) for probe in _STRIPE_PROBES] == [200, 51400, 65535, 0]
    source = _encode(stripes, "PNG", transparency=200)
    assert Image.open(io.BytesIO(source)).mode == "I;16"

    output = _decode(_process(source, kind))

    assert output.format == EXPECTED_FORMAT[kind]
    assert output.mode == "RGBA"
    alphas = [output.getpixel(probe)[3] for probe in _STRIPE_PROBES]
    assert alphas == [0, 255, 255, 255]
    assert _close(output.getpixel(_STRIPE_PROBES[1]), (200, 200, 200, 255), tolerance=6)


@pytest.mark.parametrize("kind", list(PhotoKind))
@pytest.mark.parametrize(
    "stripes, key",
    [
        ([(0x0100, 0, 0), (0x01FF, 0, 0), (0, 0, 0), (0xFFFF, 0, 0)], (0x0100, 0, 0)),
        (
            [(0x8080,) * 3, (0x8000,) * 3, (0x80FF,) * 3, (0xFFFF, 0, 0)],
            (0x8080, 0x8080, 0x8080),
        ),
    ],
    ids=["key_above_255", "grey_key"],
)
def test_sixteen_bit_rgb_colour_key_matches_all_16_bits(stripes, key, kind):
    """Only the stripe equal to the key in all 16 bits of every channel becomes
    transparent: not the stripes sharing its high byte (the same 8-bit
    colour) nor black, which shares its low bytes."""
    output = _decode(_process(_sixteen_bit_rgb_png(stripes, key), kind))

    assert output.format == EXPECTED_FORMAT[kind]
    assert output.mode == "RGBA"
    alphas = [output.getpixel(probe)[3] for probe in _STRIPE_PROBES]
    assert alphas == [0, 255, 255, 255]
    assert _close(output.getpixel(_STRIPE_PROBES[3]), (255, 0, 0, 255))


FUZZ_SEED = 20261215
FUZZ_VARIANTS = 400


def _fuzz_bases() -> list[bytes]:
    noise = Image.effect_noise((32, 24), 50).convert("RGB")
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    exif[ExifTags.Base.Make] = "PhoneMaker"
    exif[ExifTags.IFD.GPSInfo] = {ExifTags.GPS.GPSLatitudeRef: "N"}
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    return [
        _encode(noise, "JPEG", exif=exif, icc_profile=srgb),
        _encode(noise, "PNG", exif=exif, icc_profile=srgb),
        _encode(noise, "WEBP", exif=exif, icc_profile=srgb),
        _encode(noise.convert("P"), "PNG", transparency=3),
    ]


def _corrupt(data: bytes, rng: random.Random) -> bytes:
    """1 to 8 random edits (overwrite, delete or insert bytes); half of them
    aimed at the first 256 bytes, where headers and metadata are parsed."""
    result = bytearray(data)
    for _ in range(rng.randint(1, 8)):
        limit = min(256, len(result)) if rng.random() < 0.5 else len(result)
        position = rng.randrange(max(limit, 1))
        operation = rng.random()
        if operation < 0.7 and result:
            result[position % len(result)] = rng.randrange(256)
        elif operation < 0.85:
            del result[position : position + rng.randint(1, 50)]
        else:
            result[position:position] = bytes(rng.randrange(256) for _ in range(rng.randint(1, 20)))
    return bytes(result)


@pytest.mark.filterwarnings("ignore::UserWarning")
@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
def test_fuzzed_inputs_only_succeed_or_raise_photo_error():
    """The reviewer's fuzzing, kept as a deterministic test: a fixed seed and
    a few hundred corrupted variants of small valid JPEG, PNG and WebP files.
    Each must either be processed or raise a PhotoError, nothing else."""
    rng = random.Random(FUZZ_SEED)
    bases = _fuzz_bases()
    kinds = list(PhotoKind)
    escaped = []
    for index in range(FUZZ_VARIANTS):
        data = _corrupt(rng.choice(bases), rng)
        try:
            process_photo(io.BytesIO(data), kinds[index % len(kinds)])
        except PhotoError:
            pass
        except Exception as exc:  # anything but a PhotoError is the failure
            escaped.append(f"variant {index}: {type(exc).__name__}: {exc}")

    assert escaped == []
