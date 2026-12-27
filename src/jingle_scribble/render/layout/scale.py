"""The scale seam: how line metrics become one shared scale factor."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from .flow import OVERFLOW_EPSILON

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from .metrics import LineMetrics

_BISECTION_STEPS = 40


@dataclass(frozen=True)
class Box:
    """The content box in millimeters."""

    width: float
    height: float


class ScalePolicy(Protocol):
    """Choose the scale factor shared by every line."""

    def scale(
        self,
        metrics: Sequence[LineMetrics],
        box: Box,
        content_height: Callable[[float], float],
    ) -> float:
        """Return the scale factor for ``metrics`` inside ``box``.

        ``content_height`` returns the total content height in millimeters at a
        scale, excluding the margin. It is compared against ``box.height``.
        """
        ...


@dataclass(frozen=True)
class FitWidest:
    """Scale so the widest line fills the box.

    Every line shares this factor, so alignment is visible only on shorter
    lines. Height is ignored, so a tall card can overflow.
    """

    def scale(
        self,
        metrics: Sequence[LineMetrics],
        box: Box,
        content_height: Callable[[float], float],
    ) -> float:
        del content_height
        widest = max((item.width for item in metrics), default=0.0)
        if widest <= 0.0:
            return 0.0
        return box.width / widest


@dataclass(frozen=True)
class FitBox:
    """Scale so the content fits both the width and the height.

    The scale is the smallest of the width-bound factor, the height-bound
    factor, and an optional line-height cap. When the fixed content alone is
    taller than the box, the width scale is returned so the engine raises
    ``CardOverflowError``.
    """

    max_line_height_mm: float = 0.0

    def scale(
        self,
        metrics: Sequence[LineMetrics],
        box: Box,
        content_height: Callable[[float], float],
    ) -> float:
        widest = max((item.width for item in metrics), default=0.0)
        if widest <= 0.0:
            return 0.0
        width_scale = box.width / widest
        mean_ink = _mean_ink_height(metrics)
        if self.max_line_height_mm > 0.0 and mean_ink > 0.0:
            width_scale = min(width_scale, self.max_line_height_mm / mean_ink)
        limit = box.height - OVERFLOW_EPSILON
        if content_height(width_scale) <= limit:
            return width_scale
        if content_height(0.0) > limit:
            return width_scale
        return _bisect(content_height, limit, width_scale)


class ScaleMode(StrEnum):
    """The scale policy chosen in the settings."""

    FIT_WIDTH = "fit_width"
    FIT_BOX = "fit_box"


def make_policy(mode: ScaleMode, max_line_height_mm: float = 0.0) -> ScalePolicy:
    """Return the scale policy for a mode and a maximum line height."""
    if mode is ScaleMode.FIT_WIDTH:
        return FitWidest()
    return FitBox(max_line_height_mm=max_line_height_mm)


def _mean_ink_height(metrics: Sequence[LineMetrics]) -> float:
    heights = [item.height for item in metrics]
    if not heights:
        return 0.0
    return sum(heights) / len(heights)


def _bisect(
    content_height: Callable[[float], float],
    box_height: float,
    hi: float,
) -> float:
    """Return the largest feasible scale in ``[0, hi]`` by bisection.

    ``box_height`` already holds the overflow slack, so the returned scale
    always passes ``check_fits``.
    """
    lo = 0.0
    for _ in range(_BISECTION_STEPS):
        mid = (lo + hi) / 2.0
        if content_height(mid) <= box_height:
            lo = mid
        else:
            hi = mid
    return lo


__all__ = [
    "Box",
    "FitBox",
    "FitWidest",
    "ScaleMode",
    "ScalePolicy",
    "make_policy",
]
