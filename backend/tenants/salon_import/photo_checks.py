"""
The photo checks of the salon import (docs/DECISIONS.md § Salon onboarding,
"Photo checks"): finds every photo the workbook names in the salon's folder,
the one the workbook lies in, and processes it. Saves nothing, no database
access.

Order, and why:
1. The folder is listed once. A name is looked up in that listing, never by
   opening it: a Windows folder ignores letter case, a Linux one does not.
2. The number and the total size of the named photos are checked before any of
   them is opened.
3. Only an ordinary file is opened, relative to the open folder and without
   following a link, so nothing outside the folder is ever read, also when the
   folder changes meanwhile.
4. process_photo() decides whether the photo can be used. Its PhotoError
   belongs to the cell; everything else it raises is a bug and is not caught.
"""

import io
import os
import re
import stat
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from openpyxl.utils import column_index_from_string

from core.fields import PhotoField
from core.photo_kinds import PHOTO_SPECS, PhotoKind
from core.photos import (
    MAX_SOURCE_BYTES,
    PhotoError,
    PhotoPipelineBugError,
    ProcessedPhoto,
    process_photo,
)
from gallery.models import GalleryItem
from specialists.models import Specialist
from tenants.models import Salon
from tenants.salon_import import salon_sheet
from tenants.salon_import.cells import InvalidValueError, cell_of, photo_name, text_of
from tenants.salon_import.content_sheets import SalonContent
from tenants.salon_import.salon_sheet import SalonSheet
from tenants.salon_import.tables import SalonTables
from tenants.salon_import.workbook import (
    WorkbookCell,
    WorkbookContents,
    WorkbookError,
    without_invisible,
)

MAX_PHOTOS = 300
MAX_TOTAL_BYTES = 1024 * 1024 * 1024
# Of the files no cell names; a wrong folder may hold thousands.
MAX_SHOWN_NAMES = 20

# Sheet -> its photo columns, which have the names of the model's fields, and
# their kinds.
_KINDS: dict[str, dict[str, PhotoKind]] = {
    sheet: {
        field.name: field.kind
        for field in model._meta.concrete_fields
        if isinstance(field, PhotoField)
    }
    for sheet, model in (
        (salon_sheet.SHEET_NAME, Salon),
        ("Specialists", Specialist),
        ("Gallery", GalleryItem),
    )
}

# Written by Windows and Excel; the names in lowercase. Every name with a dot
# at the start is skipped too: .DS_Store, ._photo.jpg, .~lock.salon.xlsx#.
_SYSTEM_FILES = frozenset({"thumbs.db", "desktop.ini"})
_SKIPPED_PREFIXES = (".", "~$")
# What macOS adds to a zip archive.
_SYSTEM_FOLDERS = frozenset({"__MACOSX"})

# Errors of the reader about a value in the wrong place, which may be the name
# of a photo that no photo cell holds.
_MISPLACED_VALUE = frozenset(
    {"value_outside_column_c", "data_without_code", "duplicate_code", "unknown_code"}
)


@dataclass(frozen=True)
class SalonPhotos:
    # File name and kind -> the photo, ready to be saved.
    processed: dict[tuple[str, PhotoKind], ProcessedPhoto]
    # This layer's errors only, in workbook order.
    errors: tuple[WorkbookError, ...]
    # Allowed, but worth a look; in the same order.
    warnings: tuple[WorkbookError, ...]
    # An error of the sheet checks about a photo name -> the same error, which
    # also names the file that was probably meant. Print it instead.
    clearer: dict[WorkbookError, WorkbookError]


def check_photos(
    workbook: Path,
    contents: WorkbookContents,
    salon: SalonSheet,
    tables: SalonTables,
    content: SalonContent,
) -> SalonPhotos:
    """Every problem of the photos is in the result; an exception is a bug of ours."""
    try:
        folder = os.open(workbook.parent, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return _folder_unreadable()
    try:
        try:
            listing = _Listing.read(folder, workbook.name)
        except OSError:
            return _folder_unreadable()
        cells = list(_photo_cells(contents, salon, tables, content))
        checker = _Checker(folder, listing, cells)
        checker.check((*salon.errors, *tables.errors, *content.errors))
        misplaced = any(
            error.sheet in _KINDS and error.code in _MISPLACED_VALUE for error in contents.errors
        )
        if not misplaced and all(sheet in contents.sheets for sheet in _KINDS):
            checker.warn_about_forgotten()
        return checker.result()
    finally:
        os.close(folder)


def _folder_unreadable() -> SalonPhotos:
    message = "The folder of the workbook cannot be read, so its photos were not checked."
    return SalonPhotos({}, (WorkbookError("folder_unreadable", message),), (), {})


# --- the cells that name photos ----------------------------------------------------------


@dataclass(frozen=True)
class _PhotoCell:
    sheet: str
    cell: WorkbookCell
    kind: PhotoKind
    # None for an empty cell and for one with an error.
    name: str | None

    def problem(self, code: str, message: str) -> WorkbookError:
        return WorkbookError(code, message, self.sheet, self.cell.row, self.cell.column)


def _photo_cells(
    contents: WorkbookContents, salon: SalonSheet, tables: SalonTables, content: SalonContent
) -> Iterator[_PhotoCell]:
    """Every photo cell, in workbook order."""
    rows = {("Specialists", row.row): row.photos for row in tables.specialists}
    rows |= {("Gallery", row.row): row.photos for row in content.gallery}
    for sheet, lines in contents.sheets.items():
        for line in lines if sheet in _KINDS else ():
            found = []
            for code, kind in _KINDS[sheet].items():
                cell = cell_of(line, code)
                if sheet == salon_sheet.SHEET_NAME:
                    photos = salon.photos
                else:
                    photos = rows.get((sheet, cell.row), {})
                found.append(_PhotoCell(sheet, cell, kind, photos.get(code) or None))
            yield from sorted(found, key=_position)


def _position(one: _PhotoCell) -> tuple[int, int]:
    column = column_index_from_string(one.cell.column) if one.cell.column else 0
    return one.cell.row, column


# --- names -------------------------------------------------------------------------------


def _shown(name: str) -> str:
    """Safe to print: a file name can hold control characters and broken UTF-8.
    Also makes invisible characters visible."""
    return "".join(
        character if character.isprintable() else character.encode("unicode_escape").decode()
        for character in name
    )


def _quoted(names: Sequence[str], separator: str) -> str:
    return separator.join(f'"{_shown(name)}"' for name in names)


def _counted(names: Sequence[str]) -> str:
    """How many there are, and the first ones."""
    text = f"({len(names)}): {_quoted(names[:MAX_SHOWN_NAMES], ', ')}"
    hidden = len(names) - MAX_SHOWN_NAMES
    return f"{text} and {hidden} more that are not shown here" if hidden > 0 else text


@dataclass(frozen=True)
class _Look:
    """A name prepared for comparing."""

    # Equal for two names that look the same: one Unicode form, ordinary
    # spaces, no invisible characters.
    text: str
    # The same in any letter case.
    folded: str
    # And without the last ending.
    stem: str

    @classmethod
    def of(cls, name: str) -> "_Look":
        text = unicodedata.normalize("NFKC", without_invisible(name)).strip()
        folded = text.casefold()
        return cls(text, folded, folded.rpartition(".")[0])


def _distance(name: _Look, file: _Look) -> int | None:
    """How far ``file`` is from the ``name`` in a cell, 0 when they look the
    same; None when it was hardly meant."""
    if name.text == file.text:
        return 0
    if name.folded == file.folded:
        return 1
    # An ending is missing on one side, or there twice on the other: Windows
    # hides the last one.
    if name.folded == file.stem or name.stem == file.folded:
        return 2
    if name.stem == file.stem:
        return 3
    return None


def _is_photo_name(name: str) -> bool:
    try:
        photo_name(without_invisible(name))
    except InvalidValueError:
        return False
    return True


# --- the folder --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Listing:
    # Every name in the folder -> whether it is an ordinary file.
    names: dict[str, bool]
    # Ordinary files and folders that a cell may have meant or forgotten:
    # without the workbook and what the system wrote.
    files: tuple[str, ...]
    folders: tuple[str, ...]
    # Links, pipes and the like, which no cell may name.
    others: tuple[str, ...]
    # The ones of ``files`` with the name of a photo. Prepared once: every
    # missing name is compared with all of them.
    photos: dict[str, _Look]

    @classmethod
    def read(cls, folder: int, workbook: str) -> "_Listing":
        with os.scandir(folder) as entries:
            found = [
                (
                    entry.name,
                    entry.is_file(follow_symlinks=False),
                    entry.is_dir(follow_symlinks=False),
                )
                for entry in entries
            ]
        found.sort()
        own = _Look.of(workbook).folded
        looks = {
            name: _Look.of(name)
            for name, is_file, _ in found
            if is_file
            and not name.startswith(_SKIPPED_PREFIXES)
            and name.lower() not in _SYSTEM_FILES
        }
        files = tuple(name for name, look in looks.items() if look.folded != own)
        return cls(
            names={name: is_file for name, is_file, _ in found},
            files=files,
            folders=tuple(
                name
                for name, _, is_folder in found
                if is_folder and not name.startswith(".") and name not in _SYSTEM_FOLDERS
            ),
            others=tuple(
                name
                for name, is_file, is_folder in found
                if not is_file and not is_folder and not name.startswith(".")
            ),
            photos={name: looks[name] for name in files if _is_photo_name(name)},
        )

    def nearest(self, name: str) -> tuple[int | None, list[str]]:
        """The photo files nearest to ``name`` and their distance."""
        wanted = _Look.of(name)
        distances = {
            file: distance
            for file, look in self.photos.items()
            if (distance := _distance(wanted, look)) is not None
        }
        if not distances:
            return None, []
        best = min(distances.values())
        return best, [file for file, distance in distances.items() if distance == best]


class _FileProblem(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _not_a_file(name: str) -> _FileProblem:
    return _FileProblem(
        "photo_not_a_file",
        f'"{_shown(name)}" is a link, a folder or something else that is not an ordinary file. '
        "Put the photo itself next to the workbook.",
    )


def _read_photo(folder: int, name: str) -> bytes:
    """One byte more than allowed at most, for process_photo to refuse."""
    try:
        # O_NONBLOCK: opening a named pipe would wait forever.
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        descriptor = os.open(name, flags, dir_fd=folder)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise _not_a_file(name)
            with open(descriptor, "rb", closefd=False) as file:
                return file.read(MAX_SOURCE_BYTES + 1)
        finally:
            os.close(descriptor)
    except OSError as error:
        if _is_link(folder, name):
            raise _not_a_file(name) from error
        raise _FileProblem(
            "photo_unreadable",
            f'The file "{_shown(name)}" cannot be opened. Check its permissions, '
            "or copy it next to the workbook again.",
        ) from error


def _is_link(folder: int, name: str) -> bool:
    try:
        return stat.S_ISLNK(os.stat(name, dir_fd=folder, follow_symlinks=False).st_mode)
    except OSError:
        return False


# --- the checks --------------------------------------------------------------------------


class _Checker:
    def __init__(self, folder: int, listing: _Listing, cells: list[_PhotoCell]) -> None:
        self._folder = folder
        self._listing = listing
        self._cells = cells
        # Names in cells and the files probably meant by them.
        self._named: set[str] = set()
        self._photos: dict[tuple[str, PhotoKind], ProcessedPhoto | _FileProblem] = {}
        # With the position of the cell in _cells, -1 for the whole workbook.
        self._errors: list[tuple[int, WorkbookError]] = []
        self._warnings: list[tuple[int, WorkbookError]] = []
        self._clearer: dict[WorkbookError, WorkbookError] = {}

    def result(self) -> SalonPhotos:
        return SalonPhotos(
            processed={
                key: photo
                for key, photo in self._photos.items()
                if isinstance(photo, ProcessedPhoto)
            },
            errors=self._in_order(self._errors),
            warnings=self._in_order(self._warnings),
            clearer=self._clearer,
        )

    @staticmethod
    def _in_order(problems: list[tuple[int, WorkbookError]]) -> tuple[WorkbookError, ...]:
        return tuple(problem for _, problem in sorted(problems, key=lambda found: found[0]))

    def check(self, sheet_errors: Sequence[WorkbookError]) -> None:
        # Position in _cells -> the name, for the photos that are there.
        found: dict[int, str] = {}
        for position, one in enumerate(self._cells):
            if one.cell.value is not None:
                self._named.add(text_of(one.cell.value))
            if one.name is None:
                self._name_the_file(one, sheet_errors)
            elif one.name in self._listing.names:
                found[position] = one.name
            else:
                self._add_not_found(position, one, one.name)
        if not self._within_limits(set(found.values())):
            return
        usable: dict[int, ProcessedPhoto] = {}
        for position, name in found.items():
            one = self._cells[position]
            photo = self._process(name, one.kind)
            if isinstance(photo, _FileProblem):
                self._errors.append((position, one.problem(photo.code, photo.message)))
            else:
                usable[position] = photo
        self._warn_about_size(usable)
        self._compare_contents(usable)

    # Names

    def _name_the_file(self, one: _PhotoCell, sheet_errors: Sequence[WorkbookError]) -> None:
        """Adds the file probably meant to the error the sheet check gave this cell."""
        if one.cell.value is None:
            return
        name = re.split(r"[/\\:]", text_of(one.cell.value))[-1]
        _, near = self._listing.nearest(name)
        self._named.update(near)
        for error in sheet_errors:
            if near and error == one.problem("invalid_photo", error.message):
                hint = f"Next to the workbook there is {_quoted(near, ' or ')}."
                self._clearer[error] = replace(error, message=f"{error.message} {hint}")

    def _add_not_found(self, position: int, one: _PhotoCell, name: str) -> None:
        distance, near = self._listing.nearest(name)
        self._named.update(near)
        message = f'There is no file "{_shown(name)}" next to the workbook'
        if near:
            message += f", but there is {_quoted(near, ' or ')}"
        if near and all(file != file.strip() for file in near):
            # The reader trims cells, so copying the name would change nothing.
            message += (
                ", with a space at the start or end of its name. "
                "A cell cannot hold that space, so rename the file."
            )
        elif distance == 0:
            message += (
                ", which looks the same but is written with other characters. "
                "Copy one of the two names over the other."
            )
        elif near:
            message += ". The two names must be exactly the same, letter case included."
        else:
            message += "."
        self._errors.append((position, one.problem("photo_not_found", message)))

    # Limits

    def _within_limits(self, found: set[str]) -> bool:
        """One error for the whole workbook, before any photo is opened."""
        count = len({one.name for one in self._cells if one.name is not None})
        if count > MAX_PHOTOS:
            message = (
                f"The workbook names {count} different photos; at most {MAX_PHOTOS} are allowed."
            )
            self._errors.append((-1, WorkbookError("too_many_photos", message)))
            return False
        if sum(self._bytes_to_read(name) for name in found) > MAX_TOTAL_BYTES:
            message = (
                "The photos named in the workbook take more than 1 GB together. "
                "Save the largest ones in a smaller size."
            )
            self._errors.append((-1, WorkbookError("photos_too_large_together", message)))
            return False
        return True

    def _bytes_to_read(self, name: str) -> int:
        """What _read_photo reads: a file that is too large has an error of its own."""
        if not self._listing.names[name]:
            return 0
        try:
            size = os.stat(name, dir_fd=self._folder, follow_symlinks=False).st_size
        except OSError:
            return 0  # reported when it is opened
        return min(size, MAX_SOURCE_BYTES + 1)

    # Photos

    def _process(self, name: str, kind: PhotoKind) -> ProcessedPhoto | _FileProblem:
        """Once per file and kind, also when the photo cannot be used."""
        key = (name, kind)
        if key not in self._photos:
            self._photos[key] = self._read_and_process(name, kind)
        return self._photos[key]

    def _read_and_process(self, name: str, kind: PhotoKind) -> ProcessedPhoto | _FileProblem:
        if not self._listing.names[name]:
            return _not_a_file(name)
        try:
            data = _read_photo(self._folder, name)
        except _FileProblem as problem:
            return problem
        try:
            return process_photo(io.BytesIO(data), kind)
        except PhotoPipelineBugError:
            raise
        except PhotoError as error:
            return _FileProblem(error.code, error.message)

    def _warn_about_size(self, usable: dict[int, ProcessedPhoto]) -> None:
        """A photo below half of the stored size, once per kind."""
        warned: set[tuple[str | None, PhotoKind]] = set()
        for position, photo in usable.items():
            one = self._cells[position]
            smallest = PHOTO_SPECS[one.kind].max_side // 2
            # Such a photo was not scaled down, so this is its own size.
            if max(photo.width, photo.height) >= smallest or (one.name, one.kind) in warned:
                continue
            warned.add((one.name, one.kind))
            message = (
                f"This photo is only {photo.width}x{photo.height} pixels and may look blurry on "
                f"the site. Use one whose longest side is at least {smallest} pixels."
            )
            self._warnings.append((position, one.problem("small_photo", message)))

    def _compare_contents(self, usable: dict[int, ProcessedPhoto]) -> None:
        """Different files with the same content: an error within one work,
        otherwise a warning on the first cell of the second name."""
        # Two files already reported by the error are not reported again.
        reported = self._same_in_one_work(usable)
        # Hash of the source -> the first cell with that content.
        first: dict[str, _PhotoCell] = {}
        seen: set[str | None] = set()
        for position, photo in usable.items():
            one = self._cells[position]
            other = first.setdefault(photo.source_sha256, one)
            if one.name in seen:
                continue
            seen.add(one.name)
            if one.name == other.name or frozenset((one.name, other.name)) in reported:
                continue
            message = (
                f'This file has exactly the same content as "{_shown(other.name or "")}" '
                f"({other.sheet} sheet, row {other.cell.row})."
            )
            self._warnings.append((position, one.problem("same_content", message)))

    def _same_in_one_work(self, usable: dict[int, ProcessedPhoto]) -> set[frozenset[str | None]]:
        """The pairs of names it reports."""
        # Row of the work -> the content and name of its main photo.
        main = {
            self._cells[position].cell.row: (photo.source_sha256, self._cells[position].name)
            for position, photo in usable.items()
            if self._cells[position].kind == PhotoKind.GALLERY
        }
        pairs = set()
        for position, photo in usable.items():
            one = self._cells[position]
            if one.kind != PhotoKind.BEFORE or one.cell.row not in main:
                continue
            content, name = main[one.cell.row]
            if content == photo.source_sha256:
                pairs.add(frozenset((one.name, name)))
                message = (
                    'The main photo and the "before" photo of this work have exactly the same '
                    "content. They must be two different photos."
                )
                self._errors.append((position, one.problem("same_photo", message)))
        return pairs

    # Files no cell names

    def warn_about_forgotten(self) -> None:
        if any(one.cell.refused for one in self._cells):
            return  # it may name one of them
        folders = [f"{name}/" for name in self._listing.folders if name not in self._named]
        files = [name for name in self._listing.files if name not in self._named]
        others = [name for name in self._listing.others if name not in self._named]
        sentences = []
        if folders or files:
            sentences.append(
                "Files next to the workbook that no cell names "
                # The folders first, so that a long list never hides them.
                f"{_counted([*folders, *files])}. "
                "Enter their names in the workbook, or delete them if they are not needed."
            )
        if folders:
            sentences.append(
                "Photos inside a folder are not found: move them next to the workbook."
            )
        if others:
            sentences.append(
                "Links and special files next to the workbook that no cell names "
                f"{_counted(others)}. They cannot be used: put the photo itself there instead, "
                "or delete them if they are not needed."
            )
        if sentences:
            warning = WorkbookError("unused_files", " ".join(sentences))
            self._warnings.append((len(self._cells), warning))
