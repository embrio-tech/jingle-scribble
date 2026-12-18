"""High-level handwriting synthesis entry point."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache
from typing import TYPE_CHECKING

import numpy as np
import torch

from .alphabet import MAX_CHAR_LEN, SymbolError, ensure_supported
from .sampler import DEFAULT_BIAS, SampleRequest, sample
from .strokes import process_stroke
from .styles import Style, get_style
from .weights import load_model

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from .model import LSTMAttentionCell

DEVICES = ("auto", "cpu", "mps", "cuda")


class HandwritingError(Exception):
    """Raised when handwriting synthesis cannot proceed."""


@dataclass
class HandwritingSpec:
    """Sampling options for one synthesis call."""

    style: int = 5
    bias: float = DEFAULT_BIAS
    seed: int | None = None


@dataclass
class StrokeLine:
    """One synthesized line as raw coordinates ``[time, 3]``."""

    coords: NDArray[np.floating]
    text: str

    @property
    def written_coords(self) -> NDArray[np.floating]:
        """Coordinates of the written points, excluding pen-up segments."""
        return self.coords[self.coords[:, 2] == 0, :2]


def resolve_device(name: str) -> torch.device:
    """Resolve a device name to a ``torch.device``."""
    if name == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")
    if name == "cuda" and not torch.cuda.is_available():
        return torch.device("cpu")
    if name == "mps" and not torch.backends.mps.is_available():
        return torch.device("cpu")
    return torch.device(name)


@dataclass
class HandwritingSynthesizer:
    """Synthesizes handwriting strokes for lines of text."""

    device: torch.device = field(default_factory=lambda: torch.device("cpu"))
    _model: LSTMAttentionCell = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._model = load_model().to(self.device)

    def synthesize(
        self,
        lines: list[str],
        spec: HandwritingSpec,
    ) -> list[StrokeLine]:
        """Synthesize one ``StrokeLine`` per input line.

        Empty lines produce an empty coordinate array. Each non-empty line is
        validated against the model alphabet and the maximum length.
        """
        if not lines:
            return []
        for index, line in enumerate(lines):
            ensure_supported(line, index)

        requests: list[SampleRequest] = []
        styles: list[Style | None] = []
        for line in lines:
            if line:
                style = get_style(spec.style)
                styles.append(style)
                requests.append(SampleRequest(text=line, style=style, bias=spec.bias))
            else:
                styles.append(None)
                requests.append(SampleRequest(text="", style=None, bias=spec.bias))

        generator = None
        if spec.seed is not None:
            generator = torch.Generator(device="cpu")
            generator.manual_seed(spec.seed)

        raw = sample(
            self._model,
            requests,
            prime=any(style is not None for style in styles),
            generator=generator,
        )
        results: list[StrokeLine] = []
        for line, sample_offsets in zip(lines, raw, strict=True):
            if not line or sample_offsets.size == 0:
                results.append(StrokeLine(coords=np.zeros((0, 3)), text=line))
                continue
            coords = process_stroke(sample_offsets)
            results.append(StrokeLine(coords=coords, text=line))
        return results


@cache
def get_synthesizer(device: str = "cpu") -> HandwritingSynthesizer:
    """Return a cached synthesizer for a device name."""
    return HandwritingSynthesizer(device=resolve_device(device))


__all__ = [
    "MAX_CHAR_LEN",
    "HandwritingError",
    "HandwritingSpec",
    "HandwritingSynthesizer",
    "StrokeLine",
    "SymbolError",
    "get_synthesizer",
    "resolve_device",
]
