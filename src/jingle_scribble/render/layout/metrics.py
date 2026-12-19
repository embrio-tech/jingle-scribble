"""Pure line measurement for the layout engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from ...handwriting.synthesizer import StrokeLine


@dataclass(frozen=True)
class LineMetrics:
    """Ink extents of one line in millimeters."""

    x_min: float
    x_max: float
    width: float
    height: float


EMPTY_METRICS = LineMetrics(x_min=0.0, x_max=0.0, width=0.0, height=0.0)


def measure(line: StrokeLine) -> LineMetrics:
    """Measure one stroke line. An empty line has zero extents."""
    coords = np.asarray(line.coords)
    if coords.shape[0] == 0:
        return EMPTY_METRICS
    x_min = float(np.min(coords[:, 0]))
    x_max = float(np.max(coords[:, 0]))
    y_min = float(np.min(coords[:, 1]))
    y_max = float(np.max(coords[:, 1]))
    return LineMetrics(x_min=x_min, x_max=x_max, width=x_max - x_min, height=y_max - y_min)


__all__ = ["LineMetrics", "measure"]
