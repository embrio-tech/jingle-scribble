"""Stroke post-processing ported from the original ``drawing.py``.

Only the functions the inference pipeline uses are kept:
``offsets_to_coords``, ``denoise``, and ``align``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from scipy.signal import savgol_filter

if TYPE_CHECKING:
    from numpy.typing import NDArray

SAVGOL_WINDOW = 7
SAVGOL_ORDER = 3


def offsets_to_coords(offsets: NDArray[np.floating]) -> NDArray[np.floating]:
    """Convert pen offsets to absolute coordinates.

    The input has shape ``[time, 3]`` (dx, dy, end-of-stroke). The output has
    the same shape with the first two columns replaced by cumulative sums.
    """
    return np.concatenate([np.cumsum(offsets[:, :2], axis=0), offsets[:, 2:3]], axis=1)


def denoise(coords: NDArray[np.floating]) -> NDArray[np.floating]:
    """Smooth each stroke with a Savitzky-Golay filter.

    Strokes are split on the end-of-stroke flag. Short strokes that the filter
    cannot process are kept unchanged.
    """
    segments = np.split(coords, np.where(coords[:, 2] == 1)[0] + 1, axis=0)
    processed: list[NDArray[np.floating]] = []
    for stroke in segments:
        if len(stroke) == 0:
            continue
        if len(stroke) < SAVGOL_WINDOW:
            processed.append(stroke)
            continue
        x_new = savgol_filter(stroke[:, 0], SAVGOL_WINDOW, SAVGOL_ORDER, mode="nearest")
        y_new = savgol_filter(stroke[:, 1], SAVGOL_WINDOW, SAVGOL_ORDER, mode="nearest")
        xy = np.column_stack([x_new, y_new])
        processed.append(np.concatenate([xy, stroke[:, 2].reshape(-1, 1)], axis=1))
    if not processed:
        return coords
    return np.vstack(processed)


def align(coords: NDArray[np.floating]) -> NDArray[np.floating]:
    """Correct the global slant and offset of handwriting strokes."""
    coords = np.copy(coords)
    x = coords[:, 0].reshape(-1, 1)
    y = coords[:, 1].reshape(-1, 1)
    x = np.concatenate([np.ones([x.shape[0], 1]), x], axis=1)
    offset, slope = np.linalg.inv(x.T.dot(x)).dot(x.T).dot(y).squeeze()
    theta = np.arctan(slope)
    rotation_matrix = np.array([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
    coords[:, :2] = np.dot(coords[:, :2], rotation_matrix) - offset
    return coords


def process_stroke(offsets: NDArray[np.floating]) -> NDArray[np.floating]:
    """Run the full post-processing chain on one raw stroke sample."""
    coords = offsets_to_coords(offsets)
    coords = denoise(coords)
    coords[:, :2] = align(coords[:, :2])
    coords[:, 1] *= -1
    return coords
