"""Pure layout: place synthesized strokes onto a paper view.

This is a port of ``Hand._draw`` from the original ``handwriting/main.py``.
The function is pure: it takes stroke coordinates and returns positioned
polylines plus the view height. SVG and GCODE rendering build on the result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from ..errors import CardOverflowError

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from ..domain import PaperSpec
    from ..handwriting.synthesizer import StrokeLine


@dataclass
class Polyline:
    """A positioned polyline with pen-up flags and a stroke width.

    ``points`` has shape ``[time, 3]``: columns 0 and 1 are x and y in
    millimeters, column 2 is the end-of-stroke flag.
    """

    points: NDArray[np.floating]
    stroke_width: float = 0.2


@dataclass
class Layout:
    """A laid out card, ready to render."""

    polylines: list[Polyline]
    width: float
    height: float


def layout_card(
    strokes: list[StrokeLine],
    paper: PaperSpec,
    stroke_width: float = 0.2,
) -> Layout:
    """Place stroke lines on the paper and return positioned polylines.

    Args:
        strokes: One ``StrokeLine`` per text line, in reading order.
        paper: Paper and spacing settings in millimeters.
        stroke_width: SVG stroke width for each line.

    Returns:
        A ``Layout`` with the polylines and the view height.

    Raises:
        CardOverflowError: when the content is taller than the paper.
    """
    if not strokes:
        return Layout(polylines=[], width=paper.width, height=paper.margin)

    line_spacings = [paper.line_spacing if stroke.text else paper.par_spacing for stroke in strokes]

    line_heights: list[float] = []
    line_widths: list[float] = []
    indentations: list[float] = []
    for stroke in strokes:
        coords = stroke.coords
        if coords.shape[0] == 0:
            line_heights.append(0.0)
            line_widths.append(0.0)
            indentations.append(0.0)
            continue
        x_min = float(np.min(coords[:, 0]))
        x_max = float(np.max(coords[:, 0]))
        y_min = float(np.min(coords[:, 1]))
        y_max = float(np.max(coords[:, 1]))
        line_widths.append(x_max - x_min)
        line_heights.append(y_max - y_min)
        indentations.append(x_min)

    max_line_width = max(line_widths) if line_widths else 0.0
    if max_line_width <= 0.0:
        return Layout(polylines=[], width=paper.width, height=paper.margin)

    scale_factor = (paper.width - paper.margin) / max_line_width
    nonempty_heights = [
        height for height, stroke in zip(line_heights, strokes, strict=True) if stroke.text
    ]
    mean_height = float(np.mean(nonempty_heights)) if nonempty_heights else 0.0
    line_height = mean_height * scale_factor
    view_height = line_height * sum(line_spacings) + paper.margin
    indentation = float(np.mean(indentations)) * scale_factor

    if view_height > paper.height:
        raise CardOverflowError(
            f"content is {view_height:.1f} mm tall; the paper is {paper.height:.1f} mm"
        )

    polylines: list[Polyline] = []
    initial_coord = np.array([0.0, -paper.margin / 2])
    for stroke, spacing in zip(strokes, line_spacings, strict=True):
        if not stroke.text or stroke.coords.shape[0] == 0:
            initial_coord[1] -= line_height * spacing
            continue
        coords = np.copy(stroke.coords)
        coords[:, :2] *= scale_factor
        coords[:, :2] -= coords[:, :2].min() + initial_coord
        coords[:, 0] += paper.margin / 2 - indentation
        polylines.append(Polyline(points=coords, stroke_width=stroke_width))
        initial_coord[1] -= line_height * spacing

    return Layout(polylines=polylines, width=paper.width, height=float(view_height))


def polyline_segments(points: NDArray[np.floating]) -> list[NDArray[np.floating]]:
    """Split a point array into per-stroke segments using the pen-up flag.

    The input is a ``[time, 3]`` array with an end-of-stroke flag in column 2.
    Returns a list of ``[count, 2]`` arrays.
    """
    segments: list[NDArray[np.floating]] = []
    start = 0
    for index in range(points.shape[0]):
        if points[index, 2] == 1:
            segments.append(points[start : index + 1, :2])
            start = index + 1
    if start < points.shape[0]:
        segments.append(points[start:, :2])
    return segments
