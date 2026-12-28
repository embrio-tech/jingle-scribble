"""The layout engine: measure, scale, flow, then place each item.

The engine only orchestrates the pure helpers. Left alignment shifts each
line's own ``x_min`` to the same edge, so left edges are equal on every line.
A drawing is placed at ``embellishment_height`` and is never scaled by the
text policy. A gap is a physical paper length and is never scaled either.

An ``AdornedText`` line holds its drawing on the same midline. The text scale
shrinks when a drawing would push the line past the content box.

A text line can carry a ``size`` multiplier. The line draws at ``scale * size``
and takes ``pitch * size`` of vertical room. A drawing and a gap are not
scaled by a size marker.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from ..geometry import Layout, PenStroke, PlacedLine, split_pen_strokes
from .align import x_offset
from .flow import check_fits, item_tops, line_pitch
from .items import AdornedText, Drawing, Gap
from .metrics import LineMetrics, measure
from .scale import Box, FitBox, ScalePolicy
from .spec import VAlign

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from numpy.typing import NDArray

    from ...handwriting.synthesizer import StrokeLine
    from .items import LayoutItem
    from .spec import LayoutSpec

INLINE_GAP_MM = 2.0


@dataclass(frozen=True)
class _TextFlow:
    scale: float
    pitch: float


@dataclass(frozen=True)
class _Frame:
    """The paper spec and the content box, passed as one argument."""

    spec: LayoutSpec
    box: Box


def layout_card(
    items: Sequence[LayoutItem],
    spec: LayoutSpec,
    policy: ScalePolicy | None = None,
) -> Layout:
    """Place text lines, drawings, and gaps on the paper.

    Raises:
        CardOverflowError: when the estimated content is taller than the paper.
    """
    paper = spec.paper
    if not items:
        return _empty_layout(spec)

    if policy is None:
        policy = FitBox()

    text_lines = [
        line for item in items for line in [_line_of(item)] if line is not None and line.text
    ]
    raw_metrics = [measure(line) for line in text_lines]
    sizes = [line.size for line in text_lines]
    metrics = [
        _scaled_metrics(item, size) for item, size in zip(raw_metrics, sizes, strict=True)
    ]
    has_block = any(
        isinstance(item, (Drawing, Gap))
        or (isinstance(item, AdornedText) and item.leading is not None)
        or (isinstance(item, AdornedText) and item.trailing is not None)
        for item in items
    )

    box = Box(width=paper.width - paper.margin, height=paper.height - paper.margin)
    base_ink = _max_ink_height(raw_metrics)
    advances_at = _advances_at(items, spec, base_ink)
    scale = policy.scale(metrics, box, lambda s: sum(advances_at(s))) if metrics else 1.0
    scale = _inline_scale_limit(items, spec, box, scale)
    if scale <= 0.0:
        if not has_block:
            return _empty_layout(spec)
        scale = 0.0

    advances = advances_at(scale)
    check_fits(sum(advances) + paper.margin, paper)

    tops = item_tops(advances)
    origin_y = _origin_y(spec, line_pitch(base_ink, scale), tops, items, advances)
    placed: list[PlacedLine] = []
    for item, top in zip(items, tops, strict=True):
        y = origin_y + top
        if isinstance(item, Drawing):
            placed.append(_place_drawing(item, spec, box, y))
            continue
        if isinstance(item, AdornedText):
            pitch = _item_pitch(item, line_pitch(base_ink, scale))
            placed.extend(
                _place_adorned(
                    item,
                    _Frame(spec, box),
                    pitch,
                    y,
                    text_scale=scale * item.line.size,
                )
            )
            continue
        if isinstance(item, Gap) or not item.text or scale <= 0.0:
            continue
        placed.append(_place_text(item, spec, box, scale, y))

    return Layout(lines=placed, width=paper.width, height=paper.height)


def _line_of(item: LayoutItem) -> StrokeLine | None:
    if isinstance(item, AdornedText):
        return item.line
    if isinstance(item, (Drawing, Gap)):
        return None
    return item


def _scaled_metrics(item: LineMetrics, size: float) -> LineMetrics:
    """Return metrics with the width scaled by ``size``. Height stays raw."""
    if size == 1.0:
        return item
    return LineMetrics(
        x_min=item.x_min,
        x_max=item.x_max,
        width=item.width * size,
        height=item.height,
    )


def _item_pitch(item: LayoutItem, base_pitch: float) -> float:
    """Return the pitch of one item. A text line scales by its ``size``."""
    if isinstance(item, Gap):
        return base_pitch
    if isinstance(item, Drawing):
        return base_pitch
    if isinstance(item, AdornedText):
        return base_pitch * item.line.size
    if not item.text:
        return base_pitch
    return base_pitch * item.size


def _advances_at(
    items: Sequence[LayoutItem],
    spec: LayoutSpec,
    base_ink: float,
) -> Callable[[float], list[float]]:
    def advances(scale: float) -> list[float]:
        base_pitch = line_pitch(base_ink, scale)
        return [
            _advance(
                item,
                spec,
                _item_pitch(item, base_pitch),
                base_pitch,
                items[index + 1] if index + 1 < len(items) else None,
            )
            for index, item in enumerate(items)
        ]

    return advances


def _inline_scale_limit(
    items: Sequence[LayoutItem],
    spec: LayoutSpec,
    box: Box,
    scale: float,
) -> float:
    """Reduce the text scale when an inline drawing takes horizontal room."""
    height = spec.embellishment_height
    for item in items:
        if not isinstance(item, AdornedText):
            continue
        gaps = int(item.leading is not None) + int(item.trailing is not None)
        if gaps == 0:
            continue
        drawings_width = gaps * INLINE_GAP_MM
        if item.leading is not None:
            drawings_width += _drawing_width(item.leading, height)
        if item.trailing is not None:
            drawings_width += _drawing_width(item.trailing, height)
        metrics = measure(item.line)
        effective = metrics.width * item.line.size
        if effective <= 0.0:
            continue
        allowed = box.width - drawings_width
        scale = min(scale, max(0.0, allowed / effective))
    return scale


def _advance(
    item: LayoutItem,
    spec: LayoutSpec,
    pitch: float,
    base_pitch: float,
    following: LayoutItem | None,
) -> float:
    if isinstance(item, Gap):
        content_height = spec.paper.height - spec.paper.margin
        return item.length.to_mm(content_height, base_pitch)
    if isinstance(item, Drawing):
        return spec.embellishment_height + _following_ascent(following, base_pitch)
    if isinstance(item, AdornedText):
        return _adorned_height(spec, pitch) + _following_ascent(following, base_pitch)
    spacing = spec.line_spacing if item.text else spec.par_spacing
    return pitch * spacing


def _adorned_height(spec: LayoutSpec, pitch: float) -> float:
    return max(spec.embellishment_height, pitch * spec.line_spacing)


def _following_ascent(following: LayoutItem | None, base_pitch: float) -> float:
    """Return the space a following text line needs above its midline.

    A text slot anchors at the line midline. Its ink can rise half a line above
    that anchor. Without this padding, the next line covers the drawing.
    """
    if base_pitch <= 0.0 or following is None:
        return 0.0
    if isinstance(following, (AdornedText, Drawing, Gap)) or not following.text:
        return 0.0
    return base_pitch * following.size / 2


def _place_text(
    line: StrokeLine,
    spec: LayoutSpec,
    box: Box,
    scale: float,
    midline: float,
) -> PlacedLine:
    item = measure(line)
    effective = scale * line.size
    offset = x_offset(item.width * effective, box.width, line.align or spec.align)
    return _place_text_at(
        line, item, effective, offset + spec.paper.margin / 2, midline
    )


def _place_text_at(
    line: StrokeLine,
    item: LineMetrics,
    scale: float,
    x_shift: float,
    midline: float,
) -> PlacedLine:
    strokes = [
        PenStroke(
            points=_place_points(
                stroke.points,
                x_min=item.x_min,
                scale=scale,
                x_shift=x_shift,
                midline=midline,
            )
        )
        for stroke in split_pen_strokes(line.coords)
    ]
    return PlacedLine(strokes=strokes, width=item.width * scale)


def _place_drawing(
    drawing: Drawing,
    spec: LayoutSpec,
    box: Box,
    top: float,
) -> PlacedLine:
    width = _drawing_width(drawing, spec.embellishment_height)
    offset = x_offset(width, box.width, drawing.align or spec.align)
    return _drawing_at(drawing, spec, offset + spec.paper.margin / 2, top)


def _place_adorned(
    item: AdornedText,
    frame: _Frame,
    pitch: float,
    top: float,
    *,
    text_scale: float,
) -> list[PlacedLine]:
    spec = frame.spec
    box = frame.box
    height = spec.embellishment_height
    line_height = _adorned_height(spec, pitch)
    midline = top + line_height / 2
    metrics = measure(item.line)
    text_width = metrics.width * text_scale
    leading_width = _drawing_width(item.leading, height) if item.leading else 0.0
    trailing_width = _drawing_width(item.trailing, height) if item.trailing else 0.0
    gaps = int(item.leading is not None) + int(item.trailing is not None)
    composite = leading_width + trailing_width + text_width + gaps * INLINE_GAP_MM
    offset = x_offset(composite, box.width, item.align or spec.align)
    left = spec.paper.margin / 2 + offset

    placed: list[PlacedLine] = []
    if item.leading is not None:
        placed.append(_drawing_at(item.leading, spec, left, midline - height / 2))
        left += leading_width + INLINE_GAP_MM
    if item.line.text and text_scale > 0.0:
        placed.append(_place_text_at(item.line, metrics, text_scale, left, midline))
        left += text_width
    if item.trailing is not None:
        placed.append(
            _drawing_at(item.trailing, spec, left + INLINE_GAP_MM, midline - height / 2)
        )
    return placed


def _drawing_width(drawing: Drawing, height: float) -> float:
    bounds = _drawing_bounds(drawing)
    if bounds is None:
        return 0.0
    x_min, x_max, y_min, y_max = bounds
    norm_height = y_max - y_min
    if norm_height <= 0.0:
        return 0.0
    return (x_max - x_min) * height / norm_height


def _drawing_at(
    drawing: Drawing,
    spec: LayoutSpec,
    left: float,
    top: float,
) -> PlacedLine:
    bounds = _drawing_bounds(drawing)
    if bounds is None:
        return PlacedLine(strokes=[], width=0.0)
    x_min, x_max, y_min, y_max = bounds
    norm_height = y_max - y_min
    if norm_height <= 0.0:
        return PlacedLine(strokes=[], width=0.0)
    scale = spec.embellishment_height / norm_height
    width = (x_max - x_min) * scale
    x_shift = left - x_min * scale
    y_shift = top - y_min * scale
    strokes = [
        PenStroke(points=_scale_points(stroke.points, scale, x_shift, y_shift))
        for stroke in drawing.strokes
    ]
    return PlacedLine(strokes=strokes, width=width)


def _drawing_bounds(
    drawing: Drawing,
) -> tuple[float, float, float, float] | None:
    """Return the normalized drawing bounds: x min, x max, y min, y max."""
    if not drawing.strokes:
        return None
    all_points = np.vstack(
        [np.asarray(stroke.points, dtype=float) for stroke in drawing.strokes]
    )
    if all_points.size == 0:
        return None
    minimum = all_points.min(axis=0)
    maximum = all_points.max(axis=0)
    return float(minimum[0]), float(maximum[0]), float(minimum[1]), float(maximum[1])


def _scale_points(
    points: NDArray[np.floating],
    scale: float,
    x_shift: float,
    y_shift: float,
) -> NDArray[np.floating]:
    placed = np.array(points, dtype=float, copy=True)
    placed[:, 0] = placed[:, 0] * scale + x_shift
    placed[:, 1] = placed[:, 1] * scale + y_shift
    return placed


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


def _max_ink_height(metrics: list[LineMetrics]) -> float:
    """Return the tallest raw ink height.

    The pitch uses the maximum, not the mean, so a line with ascenders,
    descenders, or a size marker never overlaps the next line.
    """
    heights = [item.height for item in metrics]
    return float(max(heights)) if heights else 0.0


def _origin_y(
    spec: LayoutSpec,
    base_pitch: float,
    tops: list[float],
    items: Sequence[LayoutItem],
    advances: list[float],
) -> float:
    """Return the y of the first item's flow position, after vertical alignment."""
    first_pitch = _item_pitch(items[0], base_pitch)
    last_pitch = _item_pitch(items[-1], base_pitch)
    top_edge = spec.paper.margin / 2 + first_pitch / 2
    if spec.v_align is None or spec.v_align is VAlign.TOP:
        return top_edge
    content_top = top_edge
    if not isinstance(items[0], (AdornedText, Drawing, Gap)):
        content_top = top_edge - first_pitch / 2
    content_bottom = top_edge + tops[-1] + _bottom_pad(items[-1], advances[-1], last_pitch)
    usable_top = spec.paper.margin / 2
    usable_bottom = spec.paper.height - spec.paper.margin / 2
    if spec.v_align is VAlign.CENTER:
        return top_edge + (usable_top + usable_bottom - content_top - content_bottom) / 2
    return top_edge + usable_bottom - content_bottom


def _bottom_pad(item: LayoutItem, advance: float, pitch: float) -> float:
    if isinstance(item, (AdornedText, Drawing, Gap)):
        return advance
    return pitch / 2


def _empty_layout(spec: LayoutSpec) -> Layout:
    return Layout(lines=[], width=spec.paper.width, height=spec.paper.height)


__all__ = ["layout_card"]
