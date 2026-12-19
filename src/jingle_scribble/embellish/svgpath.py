"""Parse single-line embellishment SVGs into polylines.

The parser accepts only ``svg``, ``g``, and ``path`` elements. It rejects
``transform`` and any drawing element other than ``path``, so a user file
cannot smuggle in a raster image, text, or a reused symbol.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from xml.etree import ElementTree

import numpy as np
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import parse as defused_parse
from svg.path import Close, Line, Move, parse_path

from ..errors import EmbellishmentError

if TYPE_CHECKING:
    from pathlib import Path

    from numpy.typing import NDArray

ALLOWED_TAGS = frozenset({"svg", "g", "path"})
REJECTED_TAGS = frozenset({"transform", "use", "image", "text"})
CURVE_SAMPLES = 32
MIN_CURVE_SAMPLES = 4
MAX_CURVE_SAMPLES = 128
MIN_STROKE_POINTS = 2
VIEWBOX_LENGTH = 4
Point = tuple[float, float]


@dataclass(frozen=True)
class SvgPaths:
    """Flattened subpaths and the source view box."""

    strokes: tuple[NDArray[np.floating], ...]
    view_box: tuple[float, float, float, float]


def load_svg(path: Path) -> SvgPaths:
    """Read one SVG file and flatten every path into polylines."""
    try:
        root = defused_parse(str(path)).getroot()
    except (ElementTree.ParseError, ValueError, DefusedXmlException, OSError) as error:
        raise EmbellishmentError(f"{path}: invalid SVG: {error}") from error
    if _local_name(root.tag) != "svg":
        raise EmbellishmentError(f"{path}: the root element is not svg")
    view_box = _view_box(root, path)
    strokes: list[NDArray[np.floating]] = []
    _walk(root, path, strokes)
    if not strokes:
        raise EmbellishmentError(f"{path}: the SVG has no path strokes")
    return SvgPaths(strokes=tuple(strokes), view_box=view_box)


def _walk(element: ElementTree.Element, path: Path, strokes: list[NDArray[np.floating]]) -> None:
    name = _local_name(element.tag)
    if name not in ALLOWED_TAGS:
        raise EmbellishmentError(f"{path}: unsupported SVG element {name!r}")
    if "transform" in element.attrib or name in REJECTED_TAGS:
        raise EmbellishmentError(f"{path}: transforms and embedded content are not supported")
    if name == "path":
        data = element.get("d")
        if data:
            strokes.extend(_flatten_path(data, path))
        return
    for child in element:
        _walk(child, path, strokes)


def _flatten_path(data: str, path: Path) -> list[NDArray[np.floating]]:
    try:
        parsed = parse_path(data)
    except (ValueError, TypeError) as error:
        raise EmbellishmentError(f"{path}: invalid path data: {error}") from error
    strokes: list[NDArray[np.floating]] = []
    current: list[Point] = []
    for segment in parsed:
        if isinstance(segment, Move):
            _append_stroke(strokes, current)
            current = [(segment.end.real, segment.end.imag)]
            continue
        if isinstance(segment, Close):
            current.append((segment.end.real, segment.end.imag))
            continue
        if not current:
            current = [(segment.start.real, segment.start.imag)]
        count = 1 if isinstance(segment, Line) else _curve_samples(segment)
        for index in range(1, count + 1):
            point = segment.point(index / count)
            current.append((point.real, point.imag))
    _append_stroke(strokes, current)
    return strokes


def _curve_samples(segment: Any) -> int:
    try:
        length = float(segment.length(error=1e-3))
    except (ValueError, TypeError):
        return CURVE_SAMPLES
    return max(MIN_CURVE_SAMPLES, min(MAX_CURVE_SAMPLES, int(length)))


def _append_stroke(strokes: list[NDArray[np.floating]], current: list[Point]) -> None:
    if len(current) >= MIN_STROKE_POINTS:
        strokes.append(np.asarray(current, dtype=float))


def _view_box(root: ElementTree.Element, path: Path) -> tuple[float, float, float, float]:
    raw = root.get("viewBox")
    if raw:
        parts = [part for part in raw.replace(",", " ").split() if part]
        if len(parts) != VIEWBOX_LENGTH:
            raise EmbellishmentError(f"{path}: invalid viewBox {raw!r}")
        try:
            values = tuple(float(part) for part in parts)
        except ValueError as error:
            raise EmbellishmentError(f"{path}: invalid viewBox {raw!r}") from error
        if values[2] <= 0.0 or values[3] <= 0.0:
            raise EmbellishmentError(f"{path}: the viewBox has no area")
        return values  # type: ignore[return-value]
    width = _dimension(root.get("width"))
    height = _dimension(root.get("height"))
    if width is None or height is None:
        raise EmbellishmentError(f"{path}: the SVG has no viewBox and no width and height")
    return 0.0, 0.0, width, height


def _dimension(raw: str | None) -> float | None:
    if not raw:
        return None
    number = raw.strip().removesuffix("px").removesuffix("mm")
    try:
        value = float(number)
    except ValueError:
        return None
    return value if value > 0.0 else None


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


__all__ = ["SvgPaths", "load_svg"]
