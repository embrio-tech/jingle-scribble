"""Horizontal alignment: turn a line width and a box into an x offset.

Each policy is a small pure function in one table. A new policy such as
``justify`` or ``indent`` is one more entry.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .spec import Align

if TYPE_CHECKING:
    from collections.abc import Callable


def _left(line_width: float, box_width: float) -> float:
    del line_width, box_width
    return 0.0


def _center(line_width: float, box_width: float) -> float:
    return (box_width - line_width) / 2.0


def _right(line_width: float, box_width: float) -> float:
    return box_width - line_width


_OFFSETS: dict[Align, Callable[[float, float], float]] = {
    Align.LEFT: _left,
    Align.CENTER: _center,
    Align.RIGHT: _right,
}


def x_offset(line_width: float, box_width: float, align: Align) -> float:
    """Return the offset that aligns ``line_width`` inside ``box_width``."""
    return _OFFSETS[align](line_width, box_width)


__all__ = ["x_offset"]
