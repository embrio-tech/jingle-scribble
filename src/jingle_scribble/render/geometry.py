"""Pen stroke geometry shared by layout, SVG, and GCODE rendering.

The ``[time, 3]`` end-of-stroke flag format stops at this boundary.
``split_pen_strokes`` is the only place that reads the flag.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Iterator

    from numpy.typing import NDArray

EOS_COLUMN = 2


@dataclass(frozen=True)
class PenStroke:
    """One pen stroke as points in millimeters, shape ``[n, 2]``."""

    points: NDArray[np.floating]


@dataclass(frozen=True)
class PlacedLine:
    """One positioned text line: its strokes and the scaled ink width."""

    strokes: list[PenStroke]
    width: float


@dataclass
class Layout:
    """A laid out card at paper size in millimeters, with y pointing down."""

    lines: list[PlacedLine]
    width: float
    height: float

    def iter_strokes(self) -> Iterator[PenStroke]:
        """Yield every stroke in reading order."""
        for line in self.lines:
            yield from line.strokes


def split_pen_strokes(coords: NDArray[np.floating]) -> list[PenStroke]:
    """Split one ``[time, 3]`` stroke line into explicit pen strokes.

    A row with a set end-of-stroke flag closes the current stroke. A trailing
    stroke without a flag is kept. A single row is one one-point stroke.
    """
    points = np.asarray(coords)
    if points.shape[0] == 0:
        return []

    strokes: list[PenStroke] = []
    start = 0
    for index in range(points.shape[0]):
        if points[index, EOS_COLUMN] == 1:
            strokes.append(PenStroke(points=points[start : index + 1, :2]))
            start = index + 1
    if start < points.shape[0]:
        strokes.append(PenStroke(points=points[start:, :2]))
    return strokes


__all__ = ["Layout", "PenStroke", "PlacedLine", "split_pen_strokes"]
