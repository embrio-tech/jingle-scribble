"""Plain native SVG preview window, drawn on a tkinter canvas.

The module is a small standalone program. The TUI launches it as a child
process (``python -m jingle_scribble.preview <svg>``) so that Tk owns the
main thread. ``tkinter`` imports lazily inside ``show`` so that ``parse_svg``
stays importable where Tk is missing.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from .render.svg import DEFAULT_STYLE

_MARGIN = 16
_SURROUND = "#2b2b2b"
_DEFAULT_STROKE_WIDTH = DEFAULT_STYLE.stroke_width
_COMMAND = re.compile(r"([ML])([-\d.eE]+),([-\d.eE]+)")
_VIEWBOX = re.compile(r"[-\d.eE]+")
_VIEWBOX_LENGTH = 4
_EXPECTED_ARGV = 2


@dataclass
class Stroke:
    """One pen stroke: a list of ``(x, y)`` points and a width."""

    points: list[tuple[float, float]] = field(default_factory=list)
    width: float = _DEFAULT_STROKE_WIDTH


@dataclass
class Scene:
    """A parsed SVG scene, ready to draw."""

    width: float
    height: float
    background: str = "white"
    strokes: list[Stroke] = field(default_factory=list)


def _local_name(tag: str) -> str:
    """Strip an XML namespace from an element tag."""
    return tag.rsplit("}", 1)[-1]


def _parse_viewbox(value: str) -> tuple[float, float, float, float]:
    """Return ``(min_x, min_y, width, height)`` from a ``viewBox`` attribute."""
    numbers = [float(number) for number in _VIEWBOX.findall(value)]
    if len(numbers) != _VIEWBOX_LENGTH:
        raise ValueError(f"bad viewBox: {value!r}")
    return numbers[0], numbers[1], numbers[2], numbers[3]


def _parse_path_data(data: str) -> list[Stroke]:
    """Split path data into subpaths. Each ``M`` starts one stroke."""
    strokes: list[Stroke] = []
    current: list[tuple[float, float]] = []
    for command, x_raw, y_raw in _COMMAND.findall(data):
        point = (float(x_raw), float(y_raw))
        if command == "M":
            if current:
                strokes.append(Stroke(points=current))
            current = [point]
        elif current:
            current.append(point)
        else:
            current = [point]
    if current:
        strokes.append(Stroke(points=current))
    return strokes


def parse_svg(path: Path) -> Scene:
    """Parse one of our own SVG files into a drawable ``Scene``.

    The input is the output of ``render_svg``: one background ``<rect>`` and
    ``<path>`` elements that use only ``M`` and ``L`` commands.
    """
    root = ElementTree.parse(str(path)).getroot()  # noqa: S314
    scene = Scene(width=0.0, height=0.0)
    if root.get("viewBox") is not None:
        min_x, min_y, width, height = _parse_viewbox(root.get("viewBox", ""))
        del min_x, min_y
        scene.width = width
        scene.height = height
    for element in root:
        name = _local_name(element.tag)
        if name == "rect" and element.get("fill") is not None:
            scene.background = element.get("fill", "white")
        elif name == "path":
            width_raw = element.get("stroke-width", str(_DEFAULT_STROKE_WIDTH))
            for stroke in _parse_path_data(element.get("d", "")):
                stroke.width = float(width_raw)
                scene.strokes.append(stroke)
    return scene


def _fit_scale(scene: Scene, canvas_width: float, canvas_height: float) -> float:
    """Return the scale that fits the scene into the canvas with a margin."""
    usable_width = max(canvas_width - 2 * _MARGIN, 1.0)
    usable_height = max(canvas_height - 2 * _MARGIN, 1.0)
    if scene.width <= 0 or scene.height <= 0:
        return 1.0
    return min(usable_width / scene.width, usable_height / scene.height)


def show(path: Path) -> None:  # pragma: no cover
    """Open a window that draws the SVG at ``path``. Blocks until it closes."""
    import tkinter as tk  # noqa: PLC0415

    scene = parse_svg(path)
    root = tk.Tk()
    root.title("Jingle Scribble preview")
    root.configure(background=_SURROUND)
    canvas = tk.Canvas(root, background=_SURROUND, highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    def redraw(_event: object = None) -> None:
        canvas.delete("all")
        canvas_width = float(canvas.winfo_width())
        canvas_height = float(canvas.winfo_height())
        scale = _fit_scale(scene, canvas_width, canvas_height)
        offset_x = (canvas_width - scene.width * scale) / 2
        offset_y = (canvas_height - scene.height * scale) / 2
        canvas.create_rectangle(
            offset_x,
            offset_y,
            offset_x + scene.width * scale,
            offset_y + scene.height * scale,
            fill=scene.background,
            width=0,
        )
        for stroke in scene.strokes:
            if not stroke.points:
                continue
            if len(stroke.points) == 1:
                x, y = stroke.points[0]
                radius = max(stroke.width * scale / 2, 0.5)
                center_x = offset_x + x * scale
                center_y = offset_y + y * scale
                canvas.create_oval(
                    center_x - radius,
                    center_y - radius,
                    center_x + radius,
                    center_y + radius,
                    fill="black",
                    width=0,
                )
                continue
            coords: list[float] = []
            for x, y in stroke.points:
                coords.append(offset_x + x * scale)
                coords.append(offset_y + y * scale)
            line_width = max(stroke.width * scale, 1.0)
            canvas.create_line(
                *coords,
                width=line_width,
                capstyle="round",
                joinstyle="round",
                fill="black",
            )

    canvas.bind("<Configure>", redraw)
    root.bind("<Escape>", lambda _event: root.destroy())
    root.bind("q", lambda _event: root.destroy())
    root.bind("<Command-w>", lambda _event: root.destroy())

    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    scale = _fit_scale(scene, screen_width * 0.8, screen_height * 0.8)
    window_width = int(scene.width * scale) + 2 * _MARGIN
    window_height = int(scene.height * scale) + 2 * _MARGIN
    x_position = max((screen_width - window_width) // 2, 0)
    y_position = max((screen_height - window_height) // 2, 0)
    root.geometry(f"{window_width}x{window_height}+{x_position}+{y_position}")

    root.lift()
    root.attributes("-topmost", True)
    root.after_idle(lambda: root.attributes("-topmost", False))
    root.mainloop()


def main() -> None:
    """Entry point: draw the SVG given on the command line."""
    if len(sys.argv) != _EXPECTED_ARGV:
        print("usage: python -m jingle_scribble.preview <svg>", file=sys.stderr)
        raise SystemExit(2)
    show(Path(sys.argv[1]))


if __name__ == "__main__":
    main()
