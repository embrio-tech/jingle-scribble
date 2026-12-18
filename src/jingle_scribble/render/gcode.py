"""GCODE emission directly from positioned stroke polylines.

Reproduces the semantics of the original ``svg-to-gcode`` pipeline: an
absolute-mode header, pen up as ``G0 Z0;``, pen down as ``G0 Z5;``, a fast
move as ``G0``, and a draw move as ``G1`` that carries ``F<speed>`` on its
first move only. Coordinates use six decimals and Y is flipped. The footer is
fixed.

The command grammar, pen sequence, and values match the old pipeline for the
same polylines. See ``tests/golden/test_gcode_parity.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from .layout import Layout

PRECISION = 6
DRAW_SPEED = 2000
HEADER = ("G90;", "G0 Z0;")
PEN_UP = "G0 Z0;"
PEN_DOWN = "G0 Z5;"
FOOTER = ("G0 Z0;", "G0 X0 Y0 Z0;")


def _fmt(value: float) -> str:
    return f"{value:.{PRECISION}f}"


def _segments(points: np.ndarray) -> list[np.ndarray]:
    """Split a point array into strokes on the end-of-stroke flag."""
    segments: list[np.ndarray] = []
    start = 0
    for index in range(points.shape[0]):
        if points[index, 2] == 1.0:
            segments.append(points[start : index + 1])
            start = index + 1
    if start < points.shape[0]:
        segments.append(points[start:])
    return segments


def render_gcode(layout: Layout, draw_speed: int = DRAW_SPEED) -> str:
    """Render a layout to a GCODE string.

    Each stroke begins with a pen-up, a fast move to its start point, a
    pen-down, and then draw moves. The first draw move carries ``F<speed>``.
    """
    commands: list[str] = list(HEADER)
    for polyline in layout.polylines:
        points = np.asarray(polyline.points)
        for segment in _segments(points):
            if segment.shape[0] == 0:
                continue
            start_x = float(segment[0, 0])
            start_y = -float(segment[0, 1])
            commands.append(PEN_UP)
            commands.append(f"G0 X{_fmt(start_x)} Y{_fmt(start_y)};")
            commands.append(PEN_DOWN)
            first_draw = True
            for index in range(1, segment.shape[0]):
                x = float(segment[index, 0])
                y = -float(segment[index, 1])
                if first_draw:
                    commands.append(f"G1 F{draw_speed} X{_fmt(x)} Y{_fmt(y)};")
                    first_draw = False
                else:
                    commands.append(f"G1 X{_fmt(x)} Y{_fmt(y)};")
    commands.extend(FOOTER)
    return "\n".join(commands) + "\n"


def write_gcode(layout: Layout, path: Path, draw_speed: int = DRAW_SPEED) -> Path:
    """Render a layout and write GCODE to a file. Returns the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_gcode(layout, draw_speed=draw_speed), encoding="utf-8")
    return path
