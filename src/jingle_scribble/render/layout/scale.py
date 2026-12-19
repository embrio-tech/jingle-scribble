"""The scale seam: how line metrics become one shared scale factor."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .metrics import LineMetrics


@dataclass(frozen=True)
class Box:
    """The content box in millimeters."""

    width: float
    height: float


class ScalePolicy(Protocol):
    """Choose the scale factor shared by every line."""

    def scale(self, metrics: Sequence[LineMetrics], box: Box) -> float:
        """Return the scale factor for ``metrics`` inside ``box``."""
        ...


@dataclass(frozen=True)
class FitWidest:
    """Scale so the widest line fills the box.

    Every line shares this factor, so alignment is visible only on shorter
    lines. A later policy such as ``FixedHeight`` is one more class.
    """

    def scale(self, metrics: Sequence[LineMetrics], box: Box) -> float:
        widest = max((item.width for item in metrics), default=0.0)
        if widest <= 0.0:
            return 0.0
        return box.width / widest


__all__ = ["Box", "FitWidest", "ScalePolicy"]
