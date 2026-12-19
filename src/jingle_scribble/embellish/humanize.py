"""Small seeded variations that make a drawing look hand-drawn.

The transform is deterministic for a fixed seed. It uses a small rotation, a
small scale change, and low-frequency noise, then the same smoothing the
handwriting strokes use.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import numpy as np

from ..handwriting.strokes import denoise
from ..render.geometry import PenStroke

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from ..render.layout.items import Drawing

ROTATION_DEGREES = 3.0
SCALE_PERCENT = 0.03
NOISE_HEIGHT = 0.01
NOISE_CONTROLS = 4
MIN_POINTS = 2


def humanize(drawing: Drawing, seed: int | None, index: int = 0) -> Drawing:
    """Return a seeded hand-drawn variant of ``drawing``."""
    actual_seed = None if seed is None else seed + index
    rng = np.random.default_rng(actual_seed)
    angle = np.deg2rad(rng.uniform(-ROTATION_DEGREES, ROTATION_DEGREES))
    factor = 1.0 + rng.uniform(-SCALE_PERCENT, SCALE_PERCENT)
    rotation = np.array(
        [[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]],
        dtype=float,
    )
    transformed: list[NDArray[np.floating]] = []
    for stroke in drawing.strokes:
        values = np.asarray(stroke.points, dtype=float) * factor
        values = values @ rotation.T
        values = values + _low_frequency_noise(values.shape[0], rng)
        transformed.append(values)
    smoothed = _smooth(transformed)
    centered = _center(smoothed)
    width = _width(centered)
    return replace(
        drawing,
        strokes=tuple(PenStroke(points=points) for points in centered),
        width=width,
    )


def _low_frequency_noise(count: int, rng: np.random.Generator) -> NDArray[np.floating]:
    controls = max(2, min(NOISE_CONTROLS, count))
    grid = np.linspace(0.0, 1.0, count)
    nodes = np.linspace(0.0, 1.0, controls)
    values = rng.normal(0.0, NOISE_HEIGHT, size=(controls, 2))
    return np.column_stack(
        [np.interp(grid, nodes, values[:, 0]), np.interp(grid, nodes, values[:, 1])]
    )


def _smooth(strokes: list[NDArray[np.floating]]) -> list[NDArray[np.floating]]:
    smoothed: list[NDArray[np.floating]] = []
    for points in strokes:
        if points.shape[0] < MIN_POINTS:
            smoothed.append(points)
            continue
        flags = np.zeros((points.shape[0], 1))
        flags[-1, 0] = 1.0
        coords = np.concatenate([points, flags], axis=1)
        smoothed.append(denoise(coords)[:, :2])
    return smoothed


def _center(strokes: list[NDArray[np.floating]]) -> list[NDArray[np.floating]]:
    if not strokes:
        return []
    all_points = np.vstack(strokes)
    center = (all_points.min(axis=0) + all_points.max(axis=0)) / 2.0
    return [points - center for points in strokes]


def _width(strokes: list[NDArray[np.floating]]) -> float:
    if not strokes:
        return 0.0
    xs = np.concatenate([points[:, 0] for points in strokes])
    return float(xs.max() - xs.min())


__all__ = ["humanize"]
