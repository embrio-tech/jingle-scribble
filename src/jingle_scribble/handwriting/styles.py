"""Load the handwriting style primitives from package assets."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
STYLES_NPZ = ASSETS_DIR / "styles.npz"
STYLES_JSON = ASSETS_DIR / "styles.json"

MAX_STYLE = 12


@dataclass(frozen=True)
class Style:
    """A priming sample: the strokes and the text that produced them."""

    strokes: np.ndarray
    chars: str


@cache
def load_styles() -> dict[int, Style]:
    """Load and cache every handwriting style primitive."""
    if not STYLES_NPZ.exists() or not STYLES_JSON.exists():
        raise FileNotFoundError(
            f"handwriting styles missing at {ASSETS_DIR}; "
            "run scripts/convert_checkpoint.py"
        )
    with np.load(STYLES_NPZ, allow_pickle=False) as data:
        chars = json.loads(STYLES_JSON.read_text(encoding="utf-8"))
        return {
            int(key): Style(strokes=data[key], chars=chars[key]) for key in data.files
        }


def get_style(index: int) -> Style:
    """Return the style for an index, raising when it is absent."""
    styles = load_styles()
    if index not in styles:
        raise KeyError(f"style {index} not available; valid styles: {sorted(styles)}")
    return styles[index]
