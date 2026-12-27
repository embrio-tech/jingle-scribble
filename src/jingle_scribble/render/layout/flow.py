"""Vertical flow: line pitch, slot tops, and the overflow check."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...errors import CardOverflowError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ...domain import PaperSpec

# Slack in millimeters for the overflow comparison. It absorbs the float
# rounding between the scale policy height check and this check.
OVERFLOW_EPSILON = 1e-6


def line_pitch(mean_ink_height: float, scale: float) -> float:
    """Return the base vertical pitch for one spacing unit."""
    return mean_ink_height * scale


def item_tops(advances: Sequence[float]) -> list[float]:
    """Return each item's top offset for advances in millimeters."""
    tops: list[float] = []
    offset = 0.0
    for advance in advances:
        tops.append(offset)
        offset += advance
    return tops


def slot_tops(spacings: Sequence[float], pitch: float = 1.0) -> list[float]:
    """Return each line's top offset. A blank line advances by its spacing.

    Each entry is multiplied by ``pitch``. For mixed content, use
    ``item_tops`` with advances in millimeters.
    """
    return item_tops([pitch * spacing for spacing in spacings])


def check_fits(view_height: float, paper: PaperSpec) -> None:
    """Raise when the estimated content height is taller than the paper.

    The comparison allows ``OVERFLOW_EPSILON`` mm of slack. ``view_height`` and
    ``paper.height`` come from different float paths, so an exact boundary can
    differ by a rounding step. The slack is far below the output precision.
    """
    if view_height > paper.height + OVERFLOW_EPSILON:
        raise CardOverflowError(
            f"content is {view_height:.1f} mm tall; the paper is {paper.height:.1f} mm"
        )


__all__ = ["OVERFLOW_EPSILON", "check_fits", "item_tops", "line_pitch", "slot_tops"]
