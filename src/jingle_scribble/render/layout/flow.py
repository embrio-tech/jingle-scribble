"""Vertical flow: line pitch, slot tops, and the overflow check."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...errors import CardOverflowError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ...domain import PaperSpec


def line_pitch(mean_ink_height: float, scale: float) -> float:
    """Return the base vertical pitch for one spacing unit."""
    return mean_ink_height * scale


def slot_tops(spacings: Sequence[float], pitch: float) -> list[float]:
    """Return each line's top offset. A blank line advances by its spacing."""
    tops: list[float] = []
    offset = 0.0
    for spacing in spacings:
        tops.append(offset)
        offset += pitch * spacing
    return tops


def check_fits(view_height: float, paper: PaperSpec) -> None:
    """Raise when the estimated content height is taller than the paper."""
    if view_height > paper.height:
        raise CardOverflowError(
            f"content is {view_height:.1f} mm tall; the paper is {paper.height:.1f} mm"
        )


__all__ = ["check_fits", "line_pitch", "slot_tops"]
