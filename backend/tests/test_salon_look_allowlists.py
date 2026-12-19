"""
Stage 19 block C: the backend's own salon look allowlists, drift-tested
against `shared/` (docs/DECISIONS.md § "Salon look", § Frontend › "Design
system").

The backend never reads `shared/` at runtime: the palette list and default
come from its checked-in copy `tenants/palettes.json`, which must stay
byte-identical to `shared/palettes.json`; the button shapes and heading fonts
are Python lists in `tenants/look.py`, compared in order (the order is the
admin dropdown order) with `shared/salon_look.json`.

`/shared` is a read-only test mount (docker-compose.yml). A missing mount
fails these tests, never skips them.

`tenants.look` is imported inside each test, so a missing or broken module
fails each test on its own instead of the whole file at collection.
"""

import importlib
import json
from pathlib import Path
from types import ModuleType
from typing import Any

SHARED_PALETTES = Path("/shared/palettes.json")
SHARED_SALON_LOOK = Path("/shared/salon_look.json")
BACKEND_PALETTES_COPY = Path(__file__).resolve().parent.parent / "tenants" / "palettes.json"


def _look() -> ModuleType:
    return importlib.import_module("tenants.look")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


# --- palettes: the backend copy ----------------------------------------------


def test_backend_palettes_copy_is_identical_to_shared_palettes_json():
    assert BACKEND_PALETTES_COPY.read_bytes() == SHARED_PALETTES.read_bytes()


def test_palettes_are_read_from_the_backend_copy():
    assert _look().PALETTES_FILE == BACKEND_PALETTES_COPY


def test_palettes_match_shared_palettes_json_in_order():
    shared = _read_json(SHARED_PALETTES)

    assert _look().PALETTES == tuple(shared["palettes"])


def test_default_palette_matches_shared_palettes_json():
    shared = _read_json(SHARED_PALETTES)

    assert _look().DEFAULT_PALETTE == shared["default"]


# --- button shapes and heading fonts: shared/salon_look.json ----------------


def test_button_shapes_match_shared_salon_look_json_in_order():
    shared = _read_json(SHARED_SALON_LOOK)

    assert _look().BUTTON_SHAPES == tuple(shared["button_shapes"]["values"])


def test_default_button_shape_matches_shared_salon_look_json():
    shared = _read_json(SHARED_SALON_LOOK)

    assert _look().DEFAULT_BUTTON_SHAPE == shared["button_shapes"]["default"]


def test_heading_fonts_match_shared_salon_look_json_in_order():
    shared = _read_json(SHARED_SALON_LOOK)

    assert _look().HEADING_FONTS == tuple(shared["heading_fonts"]["values"])


def test_default_heading_font_matches_shared_salon_look_json():
    shared = _read_json(SHARED_SALON_LOOK)

    assert _look().DEFAULT_HEADING_FONT == shared["heading_fonts"]["default"]


# --- each default is one of its own values ------------------------------------


def test_each_default_is_in_its_allowlist():
    look = _look()

    assert look.DEFAULT_PALETTE in look.PALETTES
    assert look.DEFAULT_BUTTON_SHAPE in look.BUTTON_SHAPES
    assert look.DEFAULT_HEADING_FONT in look.HEADING_FONTS
