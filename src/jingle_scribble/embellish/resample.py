"""Arc-length resampling for embellishment polylines.

The plotter feed rate follows the distance between points. A sparse polyline
plots too fast and a dense one too slow, so every stroke is resampled to about
``0.5 mm`` per segment at the drawing height.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from numpy.typing import NDArray

RESAMPLE_MM = 0.5
MIN_POINTS = 2


def resample_stroke(points: NDArray[np.floating], step: float) -> NDArray[np.floating]:
    """Resample one polyline to segments of about ``step``."""
    if step <= 0.0:
        raise ValueError("step must be positive")
    values = np.asarray(points, dtype=float)
    if values.shape[0] < MIN_POINTS:
        return values
    deltas = np.diff(values, axis=0)
    lengths = np.hypot(deltas[:, 0], deltas[:, 1])
    cumulative = np.concatenate([[0.0], np.cumsum(lengths)])
    total = float(cumulative[-1])
    if total <= 0.0:
        return values[:1]
    count = max(1, round(total / step))
    targets = np.linspace(0.0, total, count + 1)
    x = np.interp(targets, cumulative, values[:, 0])
    y = np.interp(targets, cumulative, values[:, 1])
    return np.column_stack([x, y])


def resample_drawing(
    strokes: tuple[NDArray[np.floating], ...],
    step: float,
) -> tuple[tuple[NDArray[np.floating], ...], int]:
    """Resample every stroke and return the strokes plus the point count."""
    resampled = tuple(resample_stroke(points, step) for points in strokes)
    total = sum(points.shape[0] for points in resampled)
    return resampled, total


__all__ = ["RESAMPLE_MM", "resample_drawing", "resample_stroke"]
