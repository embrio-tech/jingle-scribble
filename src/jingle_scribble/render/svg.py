"""SVG rendering of a laid out card."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import svgwrite

from .layout import Layout, Polyline

if TYPE_CHECKING:
    from numpy.typing import NDArray


def _path_data(points: NDArray[np.floating]) -> str:
    """Build the SVG path data string for one polyline."""
    array = np.asarray(points)
    parts = ["M0,0 "]
    prev_eos = 1.0
    for x, y, eos in array:
        command = "M" if prev_eos == 1.0 else "L"
        parts.append(f"{command}{x},{y} ")
        prev_eos = eos
    return "".join(parts)


def render_svg(layout: Layout, background: str = "white") -> str:
    """Render a layout to an SVG string."""
    if not layout.polylines:
        drawing = svgwrite.Drawing()
        drawing.viewbox(width=layout.width, height=layout.height)
        drawing.add(
            drawing.rect(insert=(0, 0), size=(layout.width, layout.height), fill=background)
        )
        return str(drawing.tostring())

    drawing = svgwrite.Drawing()
    drawing.viewbox(width=layout.width, height=layout.height)
    drawing.add(drawing.rect(insert=(0, 0), size=(layout.width, layout.height), fill=background))
    for polyline in layout.polylines:
        path = svgwrite.path.Path(_path_data(polyline.points))
        path = path.stroke(color="black", width=polyline.stroke_width, linecap="round").fill("none")
        drawing.add(path)
    return str(drawing.tostring())


def write_svg(layout: Layout, path: Path, background: str = "white") -> Path:
    """Render a layout and write the SVG to a file. Returns the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_svg(layout, background=background), encoding="utf-8")
    return path


__all__ = ["Polyline", "render_svg", "write_svg"]
