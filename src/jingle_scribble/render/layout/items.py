"""Layout items that are not synthesized text.

A ``Drawing`` is an embellishment with y pointing down. The engine fits its
bounding box to ``LayoutSpec.embellishment_height``, so a drawing does not
need unit normalization. A ``Gap`` keeps its parsed ``Length`` so the engine
resolves ``%`` and ``ln`` where the paper and the pitch are known.
``AdornedText`` puts one drawing at the start or the end of a text line.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ...handwriting.synthesizer import StrokeLine

if TYPE_CHECKING:
    from ...text.align import Align
    from ...text.lengths import Length
    from ..geometry import PenStroke


@dataclass(frozen=True)
class Drawing:
    """One normalized embellishment: unit height, centered, y down."""

    strokes: tuple[PenStroke, ...]
    width: float
    align: Align | None = None


@dataclass(frozen=True)
class Gap:
    """One vertical gap resolved at layout time."""

    length: Length


@dataclass(frozen=True)
class AdornedText:
    """One text line with an optional drawing at its start or its end."""

    line: StrokeLine
    leading: Drawing | None = None
    trailing: Drawing | None = None
    align: Align | None = None


LayoutItem = StrokeLine | AdornedText | Drawing | Gap

__all__ = ["AdornedText", "Drawing", "Gap", "LayoutItem"]
