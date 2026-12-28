"""SVG rendering of a laid out card."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import svgwrite

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .geometry import Layout, PenStroke


@dataclass(frozen=True)
class SvgStyle:
    """Every SVG presentation value in one place."""

    stroke_width: float = 0.2
    color: str = "black"
    background: str = "white"
    linecap: str = "round"
    linejoin: str = "round"


DEFAULT_STYLE = SvgStyle()


def _path_data(strokes: Sequence[PenStroke]) -> str:
    """Build the path data for one line: one ``M`` start per stroke."""
    parts: list[str] = []
    for stroke in strokes:
        points = stroke.points
        if points.shape[0] == 0:
            continue
        parts.append(f"M{points[0, 0]},{points[0, 1]} ")
        for x, y in points[1:, :2]:
            parts.append(f"L{x},{y} ")
    return "".join(parts)


def render_svg(layout: Layout, style: SvgStyle = DEFAULT_STYLE) -> str:
    """Render a layout to an SVG string. An empty layout draws no paths."""
    drawing = svgwrite.Drawing()
    drawing.viewbox(width=layout.width, height=layout.height)
    drawing.add(
        drawing.rect(
            insert=(0, 0),
            size=(layout.width, layout.height),
            fill=style.background,
        )
    )
    for line in layout.lines:
        data = _path_data(line.strokes)
        if not data:
            continue
        path = svgwrite.path.Path(data)
        path = path.stroke(
            color=style.color,
            width=style.stroke_width,
            linecap=style.linecap,
            linejoin=style.linejoin,
        ).fill("none")
        drawing.add(path)
    return str(drawing.tostring())


def write_svg(layout: Layout, path: Path, style: SvgStyle = DEFAULT_STYLE) -> Path:
    """Render a layout and write the SVG to a file. Returns the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_svg(layout, style), encoding="utf-8")
    return path


__all__ = ["DEFAULT_STYLE", "SvgStyle", "render_svg", "write_svg"]
