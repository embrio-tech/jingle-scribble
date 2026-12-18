"""Load the converted handwriting weights from package assets."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import torch
from safetensors.torch import load_file

from .model import LSTMAttentionCell, load_state_dict

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
WEIGHTS_PATH = ASSETS_DIR / "model.safetensors"


@cache
def load_model() -> LSTMAttentionCell:
    """Load and cache the handwriting model on the CPU."""
    if not WEIGHTS_PATH.exists():
        raise FileNotFoundError(
            f"handwriting weights missing at {WEIGHTS_PATH}; "
            "run scripts/convert_checkpoint.py"
        )
    model = LSTMAttentionCell()
    load_state_dict(dict(load_file(str(WEIGHTS_PATH))), model)
    model.eval()
    return model
