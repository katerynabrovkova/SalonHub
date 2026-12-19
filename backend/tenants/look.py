"""
The backend's own allowlists for the salon look (docs/DECISIONS.md § "Salon
look", § Frontend › "Design system"), each with its default; the order is the
admin dropdown order. `Salon`'s look fields take their choices, defaults and
DB check constraints from here.

Nothing here reads `shared/` at runtime. The palettes and the default palette
come from `palettes.json` next to this module, a checked-in copy of
`shared/palettes.json` (the Stage 20 HTML emails read the same copy); the
button shapes and heading fonts are kept here by hand. Both are drift-tested
against `shared/` (tests/test_salon_look_allowlists.py): the copy must be
byte-identical to `shared/palettes.json`, and the lists below must equal
`shared/salon_look.json` in order.

The headline placement, empty block display and specialist wording lists are
backend-only (the frontend gets the stored value from the salon profile
endpoint) and are checked against the agreed values in
tests/test_salon_look_fields.py.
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

# Home page headline: `card`, the first line in the glass card on the cover
# (A in docs/DECISIONS.md), or `cover`, large heading font on the cover above
# the card (B).
HEADLINE_PLACEMENTS: Final[tuple[str, ...]] = ("card", "cover")
DEFAULT_HEADLINE_PLACEMENT: Final = "card"

# A works or reviews block with nothing in it: hidden, or a caption card.
EMPTY_BLOCK_DISPLAYS: Final[tuple[str, ...]] = ("hidden", "caption")
DEFAULT_EMPTY_BLOCK_DISPLAY: Final = "hidden"

# How specialists are called in languages with grammatical gender (uk, ru).
SPECIALIST_WORDINGS: Final[tuple[str, ...]] = ("feminine", "general")
DEFAULT_SPECIALIST_WORDING: Final = "feminine"
