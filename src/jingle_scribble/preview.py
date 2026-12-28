"""Preview one or more card SVG files.

The default is an HTML page that inlines the card SVG. A real SVG renderer
(the browser) draws it with anti-aliasing and at full display resolution, so
the preview matches the exported file. The page opens through
``webbrowser.open``.

When a browser does not open, the module falls back to a small tkinter window.
``tkinter`` imports lazily inside ``show``, so ``parse_svg`` and ``build_html``
stay importable where Tk is missing.

The TUI launches this module as a child process
(``python -m jingle_scribble.preview <svg>``).
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from .render.svg import DEFAULT_STYLE

_MARGIN = 16
_SURROUND = "#2b2b2b"
_DEFAULT_STROKE_WIDTH = DEFAULT_STYLE.stroke_width
_COMMAND = re.compile(r"([ML])([-\d.eE]+),([-\d.eE]+)")
_VIEWBOX = re.compile(r"[-\d.eE]+")
_VIEWBOX_ATTR = re.compile(r'viewBox="([^"]*)"')
_PATH_DATA = re.compile(r'd="([^"]*)"')
_NAMESPACE = re.compile(r'\s+xmlns(?::[\w.-]+)?="[^"]*"')
_FULL_SIZE = re.compile(r'\s+(?:width|height)="100%"')
_VIEWBOX_LENGTH = 4
_BEISER_DIVISOR = 6.0
_CURVE_POINTS = 3
_SPLINE_STEPS = 24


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
    min_x: float = 0.0
    min_y: float = 0.0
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
        scene.min_x = min_x
        scene.min_y = min_y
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


def _viewbox(text: str) -> tuple[float, float]:
    """Return the ``(width, height)`` of an SVG text, or ``(0, 0)``."""
    match = _VIEWBOX_ATTR.search(text)
    if match is None:
        return 0.0, 0.0
    _min_x, _min_y, width, height = _parse_viewbox(match.group(1))
    return width, height


def _bezier_control(
    point: tuple[float, float],
    neighbor: tuple[float, float],
    sign: float,
) -> tuple[float, float]:
    """Return one Catmull-Rom control point between a point and a neighbor."""
    return (
        point[0] + sign * (neighbor[0] - point[0]) / _BEISER_DIVISOR,
        point[1] + sign * (neighbor[1] - point[1]) / _BEISER_DIVISOR,
    )


def _catmull_rom(points: list[tuple[float, float]]) -> str:
    """Return cubic Bezier path data through ``points`` (preview smoothing)."""
    if not points:
        return ""
    parts = [f"M{points[0][0]},{points[0][1]} "]
    count = len(points)
    if count == 1:
        return "".join(parts)
    if count < _CURVE_POINTS:
        parts.append(f"L{points[1][0]},{points[1][1]} ")
        return "".join(parts)
    for index in range(count - 1):
        previous = points[max(index - 1, 0)]
        start = points[index]
        end = points[index + 1]
        following = points[min(index + 2, count - 1)]
        control_1 = _bezier_control(start, previous, -1.0)
        control_2 = _bezier_control(end, following, -1.0)
        parts.append(
            f"C{control_1[0]},{control_1[1]} {control_2[0]},{control_2[1]} {end[0]},{end[1]} "
        )
    return "".join(parts)


def smooth_path_data(data: str) -> str:
    """Convert straight ``M``/``L`` path data to Catmull-Rom Bezier data.

    This is a preview-only transform. A two-point stroke stays a line.
    """
    return "".join(_catmull_rom(stroke.points) for stroke in _parse_path_data(data))


def _smooth_svg(text: str) -> str:
    """Return ``text`` with every path data replaced by smooth Bezier data."""
    return _PATH_DATA.sub(lambda match: f'd="{smooth_path_data(match.group(1))}"', text)


def _inline_svg(text: str, *, smooth: bool) -> str:
    """Prepare one SVG text for embedding in the HTML page.

    The XML namespace attributes and the ``100%`` size are removed. An inline
    SVG in an HTML 5 document does not need them, and it keeps the page free
    of an external reference.
    """
    cleaned = _NAMESPACE.sub("", _FULL_SIZE.sub("", text))
    if smooth:
        cleaned = _smooth_svg(cleaned)
    return cleaned


def _card_block(path: Path, text: str, *, smooth: bool) -> str:
    """Return one figure element with the inlined card and its caption."""
    width, height = _viewbox(text)
    ratio = f"{width:g} / {height:g}" if width > 0.0 and height > 0.0 else "1 / 1"
    size = f"{width:g}mm" if width > 0.0 else "auto"
    return (
        _CARD.replace("__RATIO__", ratio)
        .replace("__SIZE__", size)
        .replace("__SVG__", _inline_svg(text, smooth=smooth))
        .replace("__CAPTION__", html.escape(path.name))
    )


def build_html(svg_paths: list[Path], *, smooth: bool = False) -> str:
    """Return a self-contained HTML page that inlines every card SVG.

    Each card is centered in a grid with its file name as a caption. The page
    uses no network resource and no external asset. A browser renders the SVG
    at full quality. The ``1`` key and a button toggle the real physical size.
    """
    cards = "\n".join(
        _card_block(path, path.read_text(encoding="utf-8"), smooth=smooth) for path in svg_paths
    )
    return _HTML.replace("<!--CARDS-->", cards)


def _fit_scale(scene: Scene, canvas_width: float, canvas_height: float) -> float:
    """Return the scale that fits the scene into the canvas with a margin."""
    usable_width = max(canvas_width - 2 * _MARGIN, 1.0)
    usable_height = max(canvas_height - 2 * _MARGIN, 1.0)
    if scene.width <= 0 or scene.height <= 0:
        return 1.0
    return min(usable_width / scene.width, usable_height / scene.height)


def show(path: Path, *, smooth: bool = False) -> None:  # pragma: no cover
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
        offset_x = (canvas_width - scene.width * scale) / 2 - scene.min_x * scale
        offset_y = (canvas_height - scene.height * scale) / 2 - scene.min_y * scale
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
            canvas.create_line(
                *coords,
                width=stroke.width * scale,
                capstyle="round",
                joinstyle="round",
                fill="black",
                smooth=smooth,
                splinesteps=_SPLINE_STEPS,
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


def _build_parser() -> argparse.ArgumentParser:
    """Build the preview argument parser."""
    parser = argparse.ArgumentParser(prog="jingle_scribble.preview")
    parser.add_argument("svg", nargs="+", type=Path, help="card SVG file or files")
    parser.add_argument(
        "--window",
        action="store_true",
        help="force the tkinter window instead of the browser",
    )
    parser.add_argument(
        "--smooth",
        action="store_true",
        help="smooth the strokes for a presentation view",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="write the HTML page and print its path, without opening it",
    )
    return parser


def run(args: argparse.Namespace) -> int:
    """Run the preview for parsed arguments. Return the exit code."""
    paths: list[Path] = list(args.svg)
    if args.window:
        show(paths[0], smooth=args.smooth)
        return 0
    page = paths[0].parent / "preview.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(build_html(paths, smooth=args.smooth), encoding="utf-8")
    if args.no_open:
        print(page)
        return 0
    if webbrowser.open(page.resolve().as_uri()):
        return 0
    try:
        show(paths[0], smooth=args.smooth)
    except Exception as error:
        print(f"no browser and no window available: {error}", file=sys.stderr)
        print(page, file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point: preview the SVG files given on the command line."""
    args = _build_parser().parse_args(argv)
    return run(args)


_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jingle Scribble preview</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    background: #2b2b2b;
    color: #d0d0d0;
    font-family: system-ui, sans-serif;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 24px;
    align-items: start;
    padding: 24px;
  }
  figure {
    margin: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
  }
  .card {
    width: min(100%, 70vh);
    aspect-ratio: var(--ratio);
    background: #ffffff;
    border: 1px solid #d8d2c4;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.45);
    overflow: hidden;
  }
  body.real .card {
    width: var(--size);
    max-width: none;
  }
  .card svg { display: block; width: 100%; height: 100%; }
  figcaption { font-size: 12px; color: #9a9a9a; word-break: break-all; }
  #toggle {
    position: fixed;
    top: 12px;
    right: 12px;
    padding: 6px 12px;
    font: inherit;
    color: #d0d0d0;
    background: #3a3a3a;
    border: 1px solid #555;
    border-radius: 6px;
    cursor: pointer;
  }
</style>
</head>
<body>
<button id="toggle" type="button">Real size (1)</button>
<div class="grid">
<!--CARDS-->
</div>
<script>
  var toggle = document.getElementById("toggle");
  function flip() { document.body.classList.toggle("real"); }
  toggle.addEventListener("click", flip);
  document.addEventListener("keydown", function (event) {
    if (event.key === "1") { flip(); }
  });
</script>
</body>
</html>
"""

_CARD = """  <figure>
    <div class="card" style="--ratio: __RATIO__; --size: __SIZE__">
__SVG__
    </div>
    <figcaption>__CAPTION__</figcaption>
  </figure>"""


if __name__ == "__main__":
    raise SystemExit(main())
