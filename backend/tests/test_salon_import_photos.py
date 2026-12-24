"""
Stage 19, block F, sub-step F9: the photos the workbook names (docs/DECISIONS.md
§ Salon onboarding, "Untrusted file" and "Photo storage and processing"). No
database, nothing is saved.

What process_photo accepts is proved in test_photo_processing.py; here only
that its answer reaches the right cell. Texts and codes are written out, not
read from the code. Results are compared as a whole, so an extra error or
warning fails a test too.
"""

import hashlib
import io
import os
import unicodedata
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import IO

import pytest
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from PIL import Image

from core import photos
from core.photos import PhotoKind, PhotoPipelineBugError, ProcessedPhoto, process_photo
from tenants.salon_import import photo_checks
from tenants.salon_import.content_sheets import CONTENT_CODES, CONTENT_SHEET_SPECS, parse_content
from tenants.salon_import.photo_checks import SalonPhotos, check_photos
from tenants.salon_import.salon_sheet import SALON_CODES, SALON_SHEET_SPEC, parse_salon_sheet
from tenants.salon_import.tables import TABLE_CODES, TABLE_SHEET_SPECS, parse_tables
from tenants.salon_import.workbook import (
    WorkbookCell,
    WorkbookContents,
    WorkbookError,
    read_workbook,
    without_invisible,
)

type Row = dict[str, object]

SALON_LINES = {code.code: line for line, code in enumerate(SALON_CODES, start=1)}
CODES = {
    sheet: [code.code for code in codes] for sheet, codes in (TABLE_CODES | CONTENT_CODES).items()
}

# A cell the reader has already refused.
REFUSED = object()

DAMAGED = ("photo_invalid", "The image is damaged and cannot be read.")
NOT_A_FILE = (
    "photo_not_a_file",
    '"red.jpg" is a link, a folder or something else that is not an ordinary file. '
    "Put the photo itself next to the workbook.",
)
PHOTO_TYPE = "The photo must be a .jpg, .jpeg, .png or .webp file."
PHOTO_PATH = "Enter only the file name, without a folder. The photo lies next to the workbook."
PHOTO_INVISIBLE = (
    "The file name holds an invisible character. Empty the cell and type the name again."
)

SHORT_I = "\u0439.jpg"  # one character
SHORT_I_DECOMPOSED = unicodedata.normalize("NFD", SHORT_I)  # what an old Mac writes


# --- helpers ---------------------------------------------------------------------------


def _image(name: str, size: tuple[int, int] = (1200, 30)) -> bytes:
    """A real image whose colour, and so its content, depends on ``name``; by
    default large enough for every place."""
    red, green, blue = hashlib.sha256(os.fsencode(name)).digest()[:3]
    buffer = io.BytesIO()
    Image.new("RGB", size, (red, green, blue)).save(buffer, "PNG")
    return buffer.getvalue()


def _put(folder: Path, *names: str, size: tuple[int, int] = (1200, 30)) -> None:
    for name in names:
        (folder / name).write_bytes(_image(name, size))


def _line(codes: Sequence[str], row: Row, number: int) -> dict[str, WorkbookCell]:
    assert set(row) <= set(codes)
    return {
        code: WorkbookCell(
            None if row.get(code) is REFUSED else row.get(code),  # type: ignore[arg-type]
            number,
            get_column_letter(position),
            row.get(code) is REFUSED,
        )
        for position, code in enumerate(codes, start=1)
    }


def _contents(
    salon: Row, specialists: Sequence[Row], works: Sequence[Row], gallery_codes: Sequence[str]
) -> WorkbookContents:
    """What the reader returns; data from row 3 on, the Salon values in column C."""
    assert set(salon) <= set(SALON_LINES)
    fields = {
        code: WorkbookCell(salon.get(code), line, "C")  # type: ignore[arg-type]
        for code, line in SALON_LINES.items()
    }
    tables = {
        "Specialists": (CODES["Specialists"], specialists),
        "Gallery": (gallery_codes, works),
    }
    return WorkbookContents(
        {"Salon": (fields,)}
        | {
            sheet: tuple(_line(codes, row, number) for number, row in enumerate(rows, start=3))
            for sheet, (codes, rows) in tables.items()
        },
        (),
    )


def _check_contents(folder: Path, contents: WorkbookContents) -> SalonPhotos:
    salon = parse_salon_sheet(contents)
    tables = parse_tables(contents, salon)
    content = parse_content(contents, salon, tables)
    return check_photos(folder / "salon.xlsx", contents, salon, tables, content)


def _check(
    folder: Path,
    *,
    salon: Row | None = None,
    specialists: Sequence[Row] = (),
    works: Sequence[Row] = (),
    gallery_codes: Sequence[str] = CODES["Gallery"],
) -> SalonPhotos:
    """The other cells of these rows are empty: their errors belong to the sheet checks."""
    (folder / "salon.xlsx").touch()
    return _check_contents(folder, _contents(salon or {}, specialists, works, gallery_codes))


def _problem(
    code: str, message: str, sheet: str = "Gallery", row: int = 3, on: str = "photo"
) -> WorkbookError:
    if sheet == "Salon":
        return WorkbookError(code, message, sheet, SALON_LINES[on], "C")
    return WorkbookError(code, message, sheet, row, get_column_letter(CODES[sheet].index(on) + 1))


def _unused(names: str, count: int, *more: str) -> WorkbookError:
    """``more``: the sentences that follow."""
    message = (
        f"Files next to the workbook that no cell names ({count}): {names}. "
        "Enter their names in the workbook, or delete them if they are not needed."
    )
    return WorkbookError("unused_files", " ".join((message, *more)))


def _names(result: SalonPhotos) -> set[tuple[str, PhotoKind]]:
    return set(result.processed)


# --- the whole workbook ----------------------------------------------------------------


def test_every_place_gets_its_own_kind_from_a_real_file(tmp_path: Path) -> None:
    sheets: dict[str, Row] = {
        "Specialists": {"key": "anna", "photo": "anna.jpg"},
        "Gallery": {"key": "red", "photo": "red.jpg", "before_photo": "red before.JPG"},
    }
    book = Workbook()
    page = book.worksheets[0]
    page.title = "Salon"
    for code in SALON_LINES:
        page.append([code, None, {"cover": "cover.png", "logo": "logo.png"}.get(code)])
    for sheet, codes in CODES.items():
        page = book.create_sheet(sheet)
        page.append(codes)
        page.append(["# What it is"] * len(codes))
        if sheet in sheets:
            page.append([sheets[sheet].get(code) for code in codes])
    book.save(tmp_path / "salon.xlsx")
    _put(tmp_path, "cover.png", "logo.png", "anna.jpg", "red.jpg", "red before.JPG")

    contents = read_workbook(
        tmp_path / "salon.xlsx", (SALON_SHEET_SPEC, *TABLE_SHEET_SPECS, *CONTENT_SHEET_SPECS)
    )
    result = _check_contents(tmp_path, contents)

    assert contents.errors == ()
    assert result == SalonPhotos(
        processed={
            (name, kind): process_photo(io.BytesIO(_image(name)), kind)
            for name, kind in (
                ("cover.png", PhotoKind.COVER),
                ("logo.png", PhotoKind.LOGO),
                ("anna.jpg", PhotoKind.SPECIALIST),
                ("red.jpg", PhotoKind.GALLERY),
                ("red before.JPG", PhotoKind.BEFORE),
            )
        },
        errors=(),
        warnings=(),
        clearer={},
    )


def test_no_photos_at_all(tmp_path: Path) -> None:
    """A salon without works, and a specialist without a photo."""
    result = _check(tmp_path, specialists=[{"key": "anna"}])

    assert result == SalonPhotos(processed={}, errors=(), warnings=(), clearer={})


# --- the name --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cell", "file", "message"),
    [
        pytest.param(
            "Red.jpg",
            "red.JPG",
            'There is no file "Red.jpg" next to the workbook, but there is "red.JPG". '
            "The two names must be exactly the same, letter case included.",
            id="letter_case",
        ),
        pytest.param(
            "red.jpg",
            "red.png",
            'There is no file "red.jpg" next to the workbook, but there is "red.png". '
            "The two names must be exactly the same, letter case included.",
            id="other_ending",
        ),
        pytest.param(
            # Windows hides the second ending.
            "red.jpg",
            "red.jpg.jpg",
            'There is no file "red.jpg" next to the workbook, but there is "red.jpg.jpg". '
            "The two names must be exactly the same, letter case included.",
            id="ending_twice",
        ),
        pytest.param(
            SHORT_I,
            SHORT_I_DECOMPOSED,
            f'There is no file "{SHORT_I}" next to the workbook, but there is '
            f'"{SHORT_I_DECOMPOSED}", which looks the same but is written with other characters. '
            "Copy one of the two names over the other.",
            id="unicode_form",
        ),
        pytest.param(
            "r\u200bed.jpg",
            "red.jpg",
            'There is no file "r\\u200bed.jpg" next to the workbook, but there is "red.jpg", '
            "which looks the same but is written with other characters. "
            "Copy one of the two names over the other.",
            id="invisible_character_in_the_cell",
        ),
        pytest.param(
            # macOS puts such a space into the names of screenshots.
            "red 9.41 PM.png",
            "red 9.41\u202fPM.png",
            'There is no file "red 9.41 PM.png" next to the workbook, but there is '
            '"red 9.41\\u202fPM.png", which looks the same but is written with other characters. '
            "Copy one of the two names over the other.",
            id="other_space_in_the_file_name",
        ),
        pytest.param(
            "red.jpg.jpg",
            "red.jpg",
            'There is no file "red.jpg.jpg" next to the workbook, but there is "red.jpg". '
            "The two names must be exactly the same, letter case included.",
            id="ending_twice_in_the_cell",
        ),
        pytest.param(
            # The reader trims cells, so copying the name would change nothing.
            "red.jpg",
            " red.jpg",
            'There is no file "red.jpg" next to the workbook, but there is " red.jpg", with a '
            "space at the start or end of its name. A cell cannot hold that space, "
            "so rename the file.",
            id="space_before_the_file_name",
        ),
        pytest.param(
            "Red.jpg",
            "red.jpg ",
            'There is no file "Red.jpg" next to the workbook, but there is "red.jpg ", with a '
            "space at the start or end of its name. A cell cannot hold that space, "
            "so rename the file.",
            id="space_after_the_file_name_and_letter_case",
        ),
    ],
)
def test_near_match_is_an_error_that_names_the_file(
    tmp_path: Path, cell: str, file: str, message: str
) -> None:
    """The file it names is not reported a second time, as a forgotten one."""
    _put(tmp_path, file)

    result = _check(tmp_path, works=[{"photo": cell}])

    assert result == SalonPhotos(
        processed={}, errors=(_problem("photo_not_found", message),), warnings=(), clearer={}
    )


def test_missing_file_without_a_near_match(tmp_path: Path) -> None:
    _put(tmp_path, "blue.jpg")

    result = _check(tmp_path, works=[{"photo": "red.jpg"}])

    assert result.errors == (
        _problem("photo_not_found", 'There is no file "red.jpg" next to the workbook.'),
    )
    assert result.warnings == (_unused('"blue.jpg"', 1),)


def test_many_missing_names_in_a_large_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file names are prepared once, not again for every missing name."""
    for number in range(40):
        (tmp_path / f"file {number}.jpg").touch()
    prepared = []

    def spy(text: str) -> str:
        prepared.append(text)
        return without_invisible(text)

    monkeypatch.setattr(photo_checks, "without_invisible", spy)

    result = _check(tmp_path, works=[{"photo": f"lost {number}.jpg"} for number in range(40)])

    assert [error.code for error in result.errors] == ["photo_not_found"] * 40
    # 40 x 40 would be 1600.
    assert len(prepared) < 400


def test_only_the_nearest_files_are_named(tmp_path: Path) -> None:
    """Two that differ in letter case only, before one with another ending."""
    _put(tmp_path, "RED.jpg", "red.JPG", "red.png")

    result = _check(tmp_path, works=[{"photo": "Red.jpg"}])

    assert result.errors == (
        _problem(
            "photo_not_found",
            'There is no file "Red.jpg" next to the workbook, but there is "RED.jpg" or '
            '"red.JPG". The two names must be exactly the same, letter case included.',
        ),
    )
    assert result.warnings == (_unused('"red.png"', 1),)


@pytest.mark.parametrize(
    ("cell", "message"),
    [
        ("red", PHOTO_TYPE),
        ("photos/red.jpg", PHOTO_PATH),
        ("red.jp\u200bg", PHOTO_INVISIBLE),
    ],
    ids=["no_ending", "with_a_folder", "invisible_character_in_the_ending"],
)
def test_error_of_the_sheet_check_also_names_the_file(
    tmp_path: Path, cell: str, message: str
) -> None:
    """Still one error: the clearer one is printed in place of the first."""
    _put(tmp_path, "red.jpg")

    result = _check(tmp_path, works=[{"photo": cell}])

    before = _problem("invalid_photo", message)
    after = _problem("invalid_photo", f'{message} Next to the workbook there is "red.jpg".')
    assert result == SalonPhotos(processed={}, errors=(), warnings=(), clearer={before: after})


def test_file_of_a_refused_type_is_named_by_its_cell(tmp_path: Path) -> None:
    """Its cell has an error already, so the file was not forgotten."""
    _put(tmp_path, "red.heic")

    result = _check(tmp_path, works=[{"photo": "red.heic"}])

    assert result == SalonPhotos(processed={}, errors=(), warnings=(), clearer={})


# --- only ordinary files of the folder -------------------------------------------------


def _link_to_outside(path: Path) -> None:
    _put(path.parent.parent, "outside.jpg")
    path.symlink_to(path.parent.parent / "outside.jpg")


def _link_to_inside(path: Path) -> None:
    (path.parent / ".hidden.jpg").write_bytes(_image("red"))
    path.symlink_to(".hidden.jpg")


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(_link_to_outside, id="link_to_outside"),
        pytest.param(_link_to_inside, id="link_to_inside"),
        pytest.param(Path.mkdir, id="folder"),
        # Opening it would wait forever.
        pytest.param(os.mkfifo, id="named_pipe"),
    ],
)
def test_not_an_ordinary_file(tmp_path: Path, make: Callable[[Path], None]) -> None:
    folder = tmp_path / "salon"
    folder.mkdir()
    make(folder / "red.jpg")

    result = _check(folder, works=[{"photo": "red.jpg"}])

    assert result == SalonPhotos(
        processed={}, errors=(_problem(*NOT_A_FILE),), warnings=(), clearer={}
    )


def test_file_replaced_by_a_link_after_the_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file is opened without following a link, not only checked beforehand."""
    folder = tmp_path / "salon"
    folder.mkdir()
    _put(folder, "first.jpg", "red.jpg")

    def swap(source: IO[bytes], kind: PhotoKind) -> ProcessedPhoto:
        if not (folder / "red.jpg").is_symlink():
            (folder / "red.jpg").unlink()
            _link_to_outside(folder / "red.jpg")
        return process_photo(source, kind)

    monkeypatch.setattr(photo_checks, "process_photo", swap)

    result = _check(folder, works=[{"photo": "first.jpg"}, {"photo": "red.jpg"}])

    assert _names(result) == {("first.jpg", PhotoKind.GALLERY)}
    assert [(error.row, error.code) for error in result.errors] == [(4, "photo_not_a_file")]


def test_file_that_cannot_be_opened(tmp_path: Path) -> None:
    _put(tmp_path, "red.jpg")
    (tmp_path / "red.jpg").chmod(0)

    result = _check(tmp_path, works=[{"photo": "red.jpg"}])

    assert result.errors == (
        _problem(
            "photo_unreadable",
            'The file "red.jpg" cannot be opened. Check its permissions, '
            "or copy it next to the workbook again.",
        ),
    )


def test_folder_that_cannot_be_listed_is_one_error(tmp_path: Path) -> None:
    folder = tmp_path / "salon"
    folder.mkdir()
    _put(folder, "red.jpg")
    contents = _contents({}, [], [{"photo": "red.jpg"}, {"photo": "blue.jpg"}], CODES["Gallery"])
    folder.chmod(0o300)
    try:
        result = _check_contents(folder, contents)
    finally:
        folder.chmod(0o700)

    message = "The folder of the workbook cannot be read, so its photos were not checked."
    assert result == SalonPhotos(
        processed={},
        errors=(WorkbookError("folder_unreadable", message),),
        warnings=(),
        clearer={},
    )


# --- the photo pipeline ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "code", "message"),
    [
        (b"GIF89a", "photo_format_unsupported", "Only JPEG, PNG and WebP images are accepted."),
        # One byte more than the limit, so the import must not cut it off.
        (bytes(15 * 1024 * 1024 + 1), "photo_too_large", "The file is larger than 15 MB."),
    ],
    ids=["format", "size"],
)
def test_error_of_the_pipeline_is_the_error_of_the_cell(
    tmp_path: Path, data: bytes, code: str, message: str
) -> None:
    (tmp_path / "red.jpg").write_bytes(data)

    result = _check(tmp_path, works=[{"photo": "red.jpg"}])

    assert result == SalonPhotos(
        processed={}, errors=(_problem(code, message),), warnings=(), clearer={}
    )


def test_damaged_photo_in_several_cells(tmp_path: Path) -> None:
    """An error for every cell, in the order of the sheets, rows and columns."""
    (tmp_path / "red.jpg").write_bytes(_image("red.jpg")[:40])
    # "before_photo" now stands left of "photo".
    codes = list(reversed(CODES["Gallery"]))

    result = _check(
        tmp_path,
        works=[{"photo": "red.jpg"}, {"photo": "lost.jpg", "before_photo": "red.jpg"}],
        specialists=[{"photo": "red.jpg"}],
        salon={"logo": "red.jpg", "cover": "red.jpg"},
        gallery_codes=codes,
    )

    def column(code: str) -> str:
        return get_column_letter(codes.index(code) + 1)

    lost = ("photo_not_found", 'There is no file "lost.jpg" next to the workbook.')
    assert result == SalonPhotos(
        processed={},
        errors=(
            _problem(*DAMAGED, sheet="Salon", on="cover"),
            _problem(*DAMAGED, sheet="Salon", on="logo"),
            _problem(*DAMAGED, sheet="Specialists"),
            WorkbookError(*DAMAGED, "Gallery", 3, column("photo")),
            WorkbookError(*DAMAGED, "Gallery", 4, column("before_photo")),
            WorkbookError(*lost, "Gallery", 4, column("photo")),
        ),
        warnings=(),
        clearer={},
    )


@pytest.mark.parametrize("damaged", [False, True], ids=["good", "damaged"])
def test_file_is_processed_once_per_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damaged: bool
) -> None:
    (tmp_path / "red.jpg").write_bytes(_image("red.jpg")[: 40 if damaged else None])
    kinds = []

    def spy(source: IO[bytes], kind: PhotoKind) -> ProcessedPhoto:
        kinds.append(kind)
        return process_photo(source, kind)

    monkeypatch.setattr(photo_checks, "process_photo", spy)

    _check(
        tmp_path,
        salon={"cover": "red.jpg"},
        works=[{"photo": "red.jpg"}, {"photo": "red.jpg"}, {"photo": "red.jpg"}],
    )

    assert sorted(kinds) == [PhotoKind.COVER, PhotoKind.GALLERY]


def test_bug_in_the_pipeline_is_not_a_damaged_photo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """process_photo answers its own bug like a damaged file, so that an upload
    gets a 400; the import has to stop with the traceback of the bug."""
    _put(tmp_path, "red.jpg")
    # `image.mode in None` raises TypeError inside core/photos.py.
    monkeypatch.setattr(photos, "_SIXTEEN_BIT_GREY_MODES", None)

    with pytest.raises(PhotoPipelineBugError) as caught:
        _check(tmp_path, works=[{"photo": "red.jpg"}])

    assert isinstance(caught.value.__cause__, TypeError)
    # The API answer stays as it was.
    assert (caught.value.status_code, caught.value.code, caught.value.message) == (400, *DAMAGED)


def test_other_exception_of_the_pipeline_is_not_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An OSError too, which is what Pillow raises when it cannot encode."""
    _put(tmp_path, "red.jpg")

    def broken(source: IO[bytes], kind: PhotoKind) -> ProcessedPhoto:
        raise OSError("encoder error")

    monkeypatch.setattr(photo_checks, "process_photo", broken)

    with pytest.raises(OSError, match="encoder error"):
        _check(tmp_path, works=[{"photo": "red.jpg"}])


# --- how many, how large, how small ----------------------------------------------------


def _works(names: Sequence[str]) -> list[Row]:
    return [{"photo": name} for name in names]


def test_300_different_photos_are_accepted(tmp_path: Path) -> None:
    """Different ones: a photo in two cells counts once."""
    names = [f"{number}.png" for number in range(300)]
    _put(tmp_path, *names, size=(800, 1))

    result = _check(tmp_path, works=_works([*names, names[0]]))

    assert _names(result) == {(name, PhotoKind.GALLERY) for name in names}
    assert result.errors == ()


def test_more_than_300_photos_are_one_error(tmp_path: Path) -> None:
    """No photo is opened: these ones cannot be. Their names are still checked."""
    names = [f"{number}.png" for number in range(301)]
    for name in names[1:]:
        (tmp_path / name).touch(mode=0)

    result = _check(tmp_path, works=_works(names))

    assert result == SalonPhotos(
        processed={},
        errors=(
            WorkbookError(
                "too_many_photos",
                "The workbook names 301 different photos; at most 300 are allowed.",
            ),
            _problem("photo_not_found", 'There is no file "0.png" next to the workbook.'),
        ),
        warnings=(),
        clearer={},
    )


@pytest.mark.parametrize("extra", [0, 1], ids=["exactly", "one_byte_more"])
def test_photos_of_1_gb_together(tmp_path: Path, extra: int) -> None:
    """68 files of 15 MB, a cover used twice and 4 MB more. A larger file has an
    error of its own, so only the part that would be read counts."""
    mib = 1024 * 1024
    sizes = {f"{number}.png": 15 * mib for number in range(67)}
    sizes |= {"huge.png": 2 * 1024 * mib, "rest.png": 4 * mib - 1 + extra}
    for name, size in sizes.items():
        with (tmp_path / name).open("wb") as file:
            file.truncate(size)  # takes no space on the disk
        if extra:
            (tmp_path / name).chmod(0)

    result = _check(tmp_path, salon={"cover": "0.png"}, works=_works(list(sizes)))

    codes = [error.code for error in result.errors]
    if extra:
        assert result.errors == (
            WorkbookError(
                "photos_too_large_together",
                "The photos named in the workbook take more than 1 GB together. "
                "Save the largest ones in a smaller size.",
            ),
        )
    else:
        assert codes == [
            *["photo_format_unsupported"] * 68,
            "photo_too_large",
            "photo_format_unsupported",
        ]


@pytest.mark.parametrize("missing", [0, 1], ids=["large_enough", "one_pixel_less"])
def test_small_photo_is_a_warning(tmp_path: Path, missing: int) -> None:
    """By its longest side. One warning for a photo used twice in one kind of place."""
    sides = {"cover": 1200, "logo": 256, "photo": 400, "work": 800, "before": 800}
    for name, side in sides.items():
        size = (20, side - missing) if name == "photo" else (side - missing, 20)
        _put(tmp_path, f"{name}.png", size=size)

    result = _check(
        tmp_path,
        salon={"cover": "cover.png", "logo": "logo.png"},
        specialists=[{"photo": "photo.png"}],
        works=[{"photo": "work.png", "before_photo": "before.png"}, {"photo": "work.png"}],
    )

    def small(size: str, side: int, sheet: str, on: str) -> WorkbookError:
        message = (
            f"This photo is only {size} pixels and may look blurry on the site. "
            f"Use one whose longest side is at least {side} pixels."
        )
        return _problem("small_photo", message, sheet=sheet, on=on)

    assert (len(result.processed), result.errors) == (5, ())
    assert result.warnings == (
        (
            small("1199x20", 1200, "Salon", "cover"),
            small("255x20", 256, "Salon", "logo"),
            small("20x399", 400, "Specialists", "photo"),
            small("799x20", 800, "Gallery", "photo"),
            small("799x20", 800, "Gallery", "before_photo"),
        )
        if missing
        else ()
    )


# --- files no cell names ---------------------------------------------------------------


def test_forgotten_files_are_one_warning(tmp_path: Path) -> None:
    """All of them, whatever their type; not the workbook, nor what the system made."""
    _put(tmp_path, "red.jpg", "b.jpg", "a.heic", "C.txt")
    system = ["Thumbs.db", "desktop.ini", ".DS_Store", "._red.jpg", "~$salon.xlsx"]
    for name in [*system, ".~lock.salon.xlsx#"]:
        (tmp_path / name).touch()

    result = _check(tmp_path, works=[{"photo": "red.jpg"}])

    assert result.errors == ()
    assert result.warnings == (_unused('"C.txt", "a.heic", "b.jpg"', 3),)


@pytest.mark.parametrize(("count", "end"), [(20, ""), (23, " and 3 more that are not shown here")])
def test_at_most_20_forgotten_files_are_shown(tmp_path: Path, count: int, end: str) -> None:
    for number in range(count):
        (tmp_path / f"{number:02}.jpg").touch()

    result = _check(tmp_path)

    shown = ", ".join(f'"{number:02}.jpg"' for number in range(20))
    assert result.warnings == (_unused(f"{shown}{end}", count),)


@pytest.mark.parametrize("with_file", [False, True], ids=["only_links", "with_a_file"])
def test_forgotten_links_have_their_own_advice(tmp_path: Path, with_file: bool) -> None:
    """Their names must not be entered in the workbook: a link is refused there."""
    folder = tmp_path / "salon"
    folder.mkdir()
    _link_to_outside(folder / "lost.jpg")
    (folder / "works").symlink_to(tmp_path)
    (folder / ".hidden").symlink_to(tmp_path)
    os.mkfifo(folder / "pipe")
    if with_file:
        _put(folder, "red.jpg")

    result = _check(folder)

    links = (
        'Links and special files next to the workbook that no cell names (3): "lost.jpg", '
        '"pipe", "works". They cannot be used: put the photo itself there instead, '
        "or delete them if they are not needed."
    )
    assert result.errors == ()
    assert result.warnings == (
        _unused('"red.jpg"', 1, links) if with_file else WorkbookError("unused_files", links),
    )


def test_forgotten_folders_are_in_the_same_warning(tmp_path: Path) -> None:
    """Not a hidden one, nor what macOS adds to an archive."""
    _put(tmp_path, "red.jpg")
    for name in ("works", ".git", "__MACOSX"):
        (tmp_path / name).mkdir()
        _put(tmp_path / name, "inside.jpg")

    result = _check(tmp_path)

    advice = "Photos inside a folder are not found: move them next to the workbook."
    assert result.errors == ()
    # The folder first, so that a long list never hides it.
    assert result.warnings == (_unused('"works/", "red.jpg"', 2, advice),)


def test_file_names_are_printed_safely(tmp_path: Path) -> None:
    """A terminal would obey the first name and could not print the second."""
    _put(tmp_path, "a\x1b[2J\n.jpg", os.fsdecode(b"b\xff.jpg"))

    result = _check(tmp_path)

    assert result.warnings == (_unused('"a\\x1b[2J\\n.jpg", "b\\udcff.jpg"', 2),)


@pytest.mark.parametrize("unread", ["cell", "column", "Salon", "Specialists", "Gallery"])
def test_nothing_is_called_forgotten_while_a_photo_cell_is_unread(
    tmp_path: Path, unread: str
) -> None:
    """The cell that the reader refused, or never saw, may name that very file."""
    _put(tmp_path, "blue.jpg")
    codes = [code for code in CODES["Gallery"] if unread != "column" or code != "photo"]
    works: dict[str, list[Row]] = {"cell": [{"photo": REFUSED}], "column": [{"key": "red"}]}
    contents = _contents({}, [], works.get(unread, []), codes)
    contents.sheets.pop(unread, None)

    result = _check_contents(tmp_path, contents)

    assert result == SalonPhotos(processed={}, errors=(), warnings=(), clearer={})


def _read_with(folder: Path, sheet: str, *cells: tuple[str, str]) -> WorkbookContents:
    """What the reader makes of a real workbook with these extra ``cells`` on one sheet."""
    book = Workbook()
    page = book.worksheets[0]
    page.title = "Salon"
    for code in SALON_LINES:
        page.append([code])
    for name, codes in CODES.items():
        page = book.create_sheet(name)
        page.append(codes)
        page.append(["# What it is"] * len(codes))
    for place, value in cells:
        book[sheet][place] = value
    book.save(folder / "salon.xlsx")
    return read_workbook(
        folder / "salon.xlsx", (SALON_SHEET_SPEC, *TABLE_SHEET_SPECS, *CONTENT_SHEET_SPECS)
    )


@pytest.mark.parametrize(
    ("sheet", "cells", "code"),
    [
        ("Salon", [(f"D{SALON_LINES['cover']}", "red.jpg")], "value_outside_column_c"),
        ("Gallery", [("Z3", "red.jpg")], "data_without_code"),
        ("Gallery", [("Z1", "photo"), ("Z3", "red.jpg")], "duplicate_code"),
        ("Specialists", [("AZ1", "foto"), ("AZ3", "red.jpg")], "unknown_code"),
    ],
    ids=["column_d", "no_heading", "second_heading", "unknown_heading"],
)
def test_nothing_is_called_forgotten_while_a_value_is_in_the_wrong_place(
    tmp_path: Path, sheet: str, cells: list[tuple[str, str]], code: str
) -> None:
    """The value may be the name of that file. Once it is gone, the file is reported."""
    _put(tmp_path, "red.jpg")

    contents = _read_with(tmp_path, sheet, *cells)
    fixed = _read_with(tmp_path, sheet)

    assert [error.code for error in contents.errors] == [code]
    assert _check_contents(tmp_path, contents).warnings == ()
    assert fixed.errors == ()
    assert _check_contents(tmp_path, fixed).warnings == (_unused('"red.jpg"', 1),)


@pytest.mark.parametrize(
    ("sheet", "cells", "code"),
    [
        ("FAQ", [("Z3", "text")], "data_without_code"),
        ("Gallery", [("A3", "=1")], "formula"),
    ],
    ids=["sheet_without_photos", "other_error"],
)
def test_other_reader_errors_do_not_hide_forgotten_files(
    tmp_path: Path, sheet: str, cells: list[tuple[str, str]], code: str
) -> None:
    _put(tmp_path, "red.jpg")

    contents = _read_with(tmp_path, sheet, *cells)

    assert [error.code for error in contents.errors] == [code]
    assert _check_contents(tmp_path, contents).warnings == (_unused('"red.jpg"', 1),)


# --- the same content under two names --------------------------------------------------


def test_two_names_with_the_same_content(tmp_path: Path) -> None:
    """One warning, on the first cell of the second name; the same name in
    several cells is not a matter of its content."""
    for name in ("red.jpg", "copy.jpg"):
        (tmp_path / name).write_bytes(_image("red"))

    result = _check(
        tmp_path,
        specialists=[{"photo": "red.jpg"}],
        works=[{"photo": "red.jpg"}, {"photo": "copy.jpg"}, {"before_photo": "copy.jpg"}],
    )

    assert result.errors == ()
    assert result.warnings == (
        _problem(
            "same_content",
            'This file has exactly the same content as "red.jpg" (Specialists sheet, row 3).',
            row=4,
        ),
    )


def test_same_content_as_main_and_before_photo_of_one_work(tmp_path: Path) -> None:
    """An error, like the same file name there, and no warning about the same two files."""
    for name in ("red.jpg", "copy.jpg"):
        (tmp_path / name).write_bytes(_image("red"))

    result = _check(
        tmp_path,
        works=[{"photo": "copy.jpg"}, {"photo": "red.jpg", "before_photo": "copy.jpg"}],
    )

    assert result.errors == (
        _problem(
            "same_photo",
            'The main photo and the "before" photo of this work have exactly the same content. '
            "They must be two different photos.",
            row=4,
            on="before_photo",
        ),
    )
    assert result.warnings == ()
