from __future__ import annotations

import numpy as np

from jingle_scribble.handwriting.strokes import (
    align,
    denoise,
    offsets_to_coords,
    process_stroke,
)


def test_offsets_to_coords_cumulative() -> None:
    offsets = np.array([[1.0, 2.0, 0.0], [1.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    coords = offsets_to_coords(offsets)
    np.testing.assert_allclose(coords[:, 0], [1.0, 2.0, 2.0])
    np.testing.assert_allclose(coords[:, 1], [2.0, 3.0, 3.0])
    np.testing.assert_allclose(coords[:, 2], [0.0, 0.0, 1.0])


def test_denoise_preserves_shape_and_eos() -> None:
    rng = np.random.default_rng(0)
    offsets = rng.normal(size=(30, 2))
    eos = np.zeros((30, 1))
    eos[20] = 1.0
    eos[29] = 1.0
    coords = offsets_to_coords(np.concatenate([offsets, eos], axis=1))
    smoothed = denoise(coords)
    assert smoothed.shape == coords.shape
    assert smoothed[20, 2] == 1.0
    assert smoothed[29, 2] == 1.0


def test_denoise_keeps_short_strokes() -> None:
    coords = np.array([[0.0, 0.0, 1.0], [1.0, 1.0, 1.0]])
    smoothed = denoise(coords)
    np.testing.assert_allclose(smoothed, coords)


def test_align_removes_linear_slant() -> None:
    x = np.linspace(0, 10, 20)
    coords = np.column_stack([x, 2 * x + 3])
    aligned = align(coords)
    assert abs(float(np.polyfit(aligned[:, 0], aligned[:, 1], 1)[0])) < 1e-6


def test_process_stroke_flips_y_and_aligns() -> None:
    offsets = np.zeros((10, 3))
    offsets[:, 0] = 1.0
    offsets[:, 2] = 0.0
    offsets[-1, 2] = 1.0
    coords = process_stroke(offsets)
    assert coords.shape == (10, 3)
    assert coords[-1, 2] == 1.0
