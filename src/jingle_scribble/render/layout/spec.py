"""The layout input model: paper, alignment, and spacing."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from ...domain import PaperSpec  # noqa: TC001


class Align(StrEnum):
    """Horizontal alignment inside the content box."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class VAlign(StrEnum):
    """Vertical placement of the content block on the paper."""

    TOP = "top"
    CENTER = "center"
    BOTTOM = "bottom"


class LayoutSpec(BaseModel):
    """Everything the layout engine needs, validated and frozen."""

    model_config = ConfigDict(frozen=True)

    paper: PaperSpec
    align: Align = Align.LEFT
    line_spacing: float = Field(default=1.0, gt=0.0)
    par_spacing: float = Field(default=0.5, gt=0.0)
    embellishment_height: float = Field(default=12.0, gt=0.0)
    v_align: VAlign | None = None


__all__ = ["Align", "LayoutSpec", "VAlign"]
