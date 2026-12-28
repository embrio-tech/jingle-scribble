"""GCODE emission from a laid out card.

The default profile reproduces the original ``svg-to-gcode`` frame: an
absolute-mode header, pen up as ``G0 Z0;``, pen down as ``G0 Z5;``, a fast move
as ``G0``, and a draw move as ``G1``. Coordinates use six decimals and Y is
flipped. The footer is fixed. Feedrates come from the distance between
consecutive points of each stroke.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..settings import PlotterSettings
    from .geometry import Layout, PenStroke

# Calibrated with seed=7 on the sample lines "Merry Christmas", "and a happy",
# and "New Year": median scaled segment 0.631352 mm, so 1000 / 0.631352 = 1584.
DEFAULT_FEED_SCALE = 1584.0
DEFAULT_MIN_FEED_RATE = 100
DEFAULT_MAX_FEED_RATE = 2000
DEFAULT_PRECISION = 6
MIN_SEGMENT_POINTS = 2
DEFAULT_HEADER = ("G90;", "G0 Z0;")
DEFAULT_PEN_UP = "G0 Z0;"
DEFAULT_PEN_DOWN = "G0 Z5;"
DEFAULT_FOOTER = ("G0 Z0;", "G0 X0 Y0 Z0;")


@dataclass(frozen=True)
class GcodeProfile:
    """The plotter dialect: pen commands, feed model, precision, and frame."""

    pen_up: str = DEFAULT_PEN_UP
    pen_down: str = DEFAULT_PEN_DOWN
    feed_scale: float = DEFAULT_FEED_SCALE
    min_feed_rate: int = DEFAULT_MIN_FEED_RATE
    max_feed_rate: int = DEFAULT_MAX_FEED_RATE
    precision: int = DEFAULT_PRECISION
    header: tuple[str, ...] = DEFAULT_HEADER
    footer: tuple[str, ...] = DEFAULT_FOOTER
    flip_y: bool = True

    def __post_init__(self) -> None:
        if not math.isfinite(self.feed_scale) or self.feed_scale <= 0.0:
            raise ValueError("feed_scale must be a finite positive number")
        if not 1 <= self.min_feed_rate <= self.max_feed_rate:
            raise ValueError("feed limits must satisfy 1 <= min_feed_rate <= max_feed_rate")

    @classmethod
    def from_settings(cls, plotter: PlotterSettings) -> GcodeProfile:
        """Build a profile from the plotter settings, keeping the grammar."""
        return cls(
            pen_up=_pen_command(plotter.pen_up),
            pen_down=_pen_command(plotter.pen_down),
            feed_scale=plotter.feed_scale,
            min_feed_rate=plotter.min_feed_rate,
            max_feed_rate=plotter.max_feed_rate,
        )


DEFAULT_PROFILE = GcodeProfile()


def _pen_command(z: float) -> str:
    """Return the pen Z command for one coordinate."""
    return f"G0 Z{z:g};"


def _fmt(value: float, precision: int) -> str:
    return f"{value:.{precision}f}"


def _x(point: tuple[float, float], profile: GcodeProfile) -> str:
    return _fmt(point[0], profile.precision)


def _y(point: tuple[float, float], profile: GcodeProfile) -> str:
    y = -point[1] if profile.flip_y else point[1]
    return _fmt(y, profile.precision)


def _travel(stroke: PenStroke, profile: GcodeProfile) -> list[str]:
    start = (float(stroke.points[0, 0]), float(stroke.points[0, 1]))
    return [
        profile.pen_up,
        f"G0 X{_x(start, profile)} Y{_y(start, profile)};",
        profile.pen_down,
    ]


def feed_rate(distance_mm: float, profile: GcodeProfile) -> int:
    """Return the clamped feedrate for one segment in millimeters per minute."""
    raw = distance_mm * profile.feed_scale
    return min(max(round(raw), profile.min_feed_rate), profile.max_feed_rate)


def _draw(stroke: PenStroke, profile: GcodeProfile) -> list[str]:
    commands: list[str] = []
    points = stroke.points
    if points.shape[0] < MIN_SEGMENT_POINTS:
        return commands
    previous = (float(points[0, 0]), float(points[0, 1]))
    previous_feed: int | None = None
    for x, y in points[1:, :2]:
        point = (float(x), float(y))
        distance = math.hypot(point[0] - previous[0], point[1] - previous[1])
        feed = feed_rate(distance, profile)
        if feed != previous_feed:
            commands.append(f"G1 F{feed} X{_x(point, profile)} Y{_y(point, profile)};")
            previous_feed = feed
        else:
            commands.append(f"G1 X{_x(point, profile)} Y{_y(point, profile)};")
        previous = point
    return commands


def render_gcode(layout: Layout, profile: GcodeProfile = DEFAULT_PROFILE) -> str:
    """Render a layout to a GCODE string.

    Each stroke begins with a pen-up, a fast move to its start point, a
    pen-down, and then draw moves. The first draw move carries ``F<feed>``.
    A later draw move carries ``F`` only when the feedrate changes.
    """
    commands: list[str] = list(profile.header)
    for stroke in layout.iter_strokes():
        if stroke.points.shape[0] == 0:
            continue
        commands.extend(_travel(stroke, profile))
        commands.extend(_draw(stroke, profile))
    commands.extend(profile.footer)
    return "\n".join(commands) + "\n"


def write_gcode(
    layout: Layout,
    path: Path,
    profile: GcodeProfile = DEFAULT_PROFILE,
) -> Path:
    """Render a layout and write GCODE to a file. Returns the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_gcode(layout, profile), encoding="utf-8")
    return path


__all__ = [
    "DEFAULT_PROFILE",
    "GcodeProfile",
    "feed_rate",
    "render_gcode",
    "write_gcode",
]
