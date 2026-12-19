"""
The backend's own allowlists for the salon look (docs/DECISIONS.md § "Salon
look", § Frontend › "Design system"): palette, button shape and heading font,
each with its default. The order is the admin dropdown order.

Nothing here reads `shared/` at runtime. The palettes and the default palette
come from `palettes.json` next to this module, a checked-in copy of
`shared/palettes.json` (the Stage 20 HTML emails read the same copy); the
button shapes and heading fonts are kept here by hand. Both are drift-tested
against `shared/` (tests/test_salon_look_allowlists.py): the copy must be
byte-identical to `shared/palettes.json`, and the lists below must equal
`shared/salon_look.json` in order.
"""

import json
from pathlib import Path
from typing import Final

PALETTES_FILE: Final = Path(__file__).resolve().parent / "palettes.json"


def _load_palettes() -> tuple[tuple[str, ...], str]:
    data = json.loads(PALETTES_FILE.read_text(encoding="utf-8"))
    return tuple(data["palettes"]), data["default"]


PALETTES, DEFAULT_PALETTE = _load_palettes()

BUTTON_SHAPES: Final[tuple[str, ...]] = ("round", "soft")
DEFAULT_BUTTON_SHAPE: Final = "round"

HEADING_FONTS: Final[tuple[str, ...]] = (
    "yeseva-one",
    "playfair-display",
    "cormorant-garamond",
    "prata",
    "lora",
    "forum",
    "montserrat",
    "raleway",
)
DEFAULT_HEADING_FONT: Final = "yeseva-one"
