"""The layout engine: measure, scale, flow, then place each line.

The engine only orchestrates the pure helpers. Left alignment shifts each
line's own ``x_min`` to the same edge, so left edges are equal on every line.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from ..geometry import Layout, PenStroke, PlacedLine, split_pen_strokes
from .align import x_offset
from .flow import check_fits, line_pitch, slot_tops
from .metrics import measure
from .scale import Box, FitWidest, ScalePolicy
from .spec import VAlign

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from ...handwriting.synthesizer import StrokeLine
    from .metrics import LineMetrics
    from .spec import LayoutSpec

_FIT_WIDEST = FitWidest()


def layout_card(
    lines: list[StrokeLine],
    spec: LayoutSpec,
    policy: ScalePolicy = _FIT_WIDEST,
) -> Layout:
    """Place stroke lines on the paper and return their geometry.

    Raises:
        CardOverflowError: when the estimated content is taller than the paper.
    """
    paper = spec.paper
    if not lines:
        return Layout(lines=[], width=paper.width, height=paper.height)

    metrics = [measure(line) for line in lines]
    box = Box(width=paper.width - paper.margin, height=paper.height - paper.margin)
    scale = policy.scale(metrics, box)
    if scale <= 0.0:
        return Layout(lines=[], width=paper.width, height=paper.height)

    spacings = [spec.line_spacing if line.text else spec.par_spacing for line in lines]
    pitch = line_pitch(_mean_ink_height(metrics, lines), scale)
    check_fits(pitch * sum(spacings) + paper.margin, paper)

    tops = slot_tops(spacings, pitch)
    origin_y = _origin_y(spec, pitch, tops)
    placed: list[PlacedLine] = []
    for line, item, top in zip(lines, metrics, tops, strict=True):
        if not line.text:
            continue
        offset = x_offset(item.width * scale, box.width, spec.align)
        midline = origin_y + top
        strokes = [
            PenStroke(
                points=_place_points(
                    stroke.points,
                    x_min=item.x_min,
                    scale=scale,
                    x_shift=offset + paper.margin / 2,
                    midline=midline,
                )
            )
            for stroke in split_pen_strokes(line.coords)
        ]
        placed.append(PlacedLine(strokes=strokes, width=item.width * scale))

    return Layout(lines=placed, width=paper.width, height=paper.height)


def _place_points(
    points: NDArray[np.floating],
    *,
    x_min: float,
    scale: float,
    x_shift: float,
    midline: float,
) -> NDArray[np.floating]:
    placed = np.array(points, dtype=float, copy=True)
    placed[:, 0] = (placed[:, 0] - x_min) * scale + x_shift
    placed[:, 1] = placed[:, 1] * scale + midline
    return placed


def _mean_ink_height(metrics: list[LineMetrics], lines: list[StrokeLine]) -> float:
    heights = [item.height for item, line in zip(metrics, lines, strict=True) if line.text]
    return float(np.mean(heights)) if heights else 0.0


def _origin_y(spec: LayoutSpec, pitch: float, tops: list[float]) -> float:
    """Return the y of the first line midline, after vertical alignment."""
    top_edge = spec.paper.margin / 2 + pitch / 2
    if spec.v_align is None or spec.v_align is VAlign.TOP:
        return top_edge
    content_top = top_edge - pitch / 2
    content_bottom = top_edge + tops[-1] + pitch / 2
    usable_top = spec.paper.margin / 2
    usable_bottom = spec.paper.height - spec.paper.margin / 2
    if spec.v_align is VAlign.CENTER:
        return top_edge + (usable_top + usable_bottom - content_top - content_bottom) / 2
    return top_edge + usable_bottom - content_bottom


__all__ = ["layout_card"]
