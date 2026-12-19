from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from jingle_scribble.domain import PaperSpec
from jingle_scribble.handwriting.synthesizer import StrokeLine
from jingle_scribble.preview import Stroke, parse_svg
from jingle_scribble.render.layout import LayoutSpec, layout_card
from jingle_scribble.render.svg import SvgStyle, write_svg

if TYPE_CHECKING:
    from jingle_scribble.render.geometry import Layout


def _stroke(
    text: str,
    coords: list[list[float]],
    x_offset: float = 0.0,
) -> StrokeLine:
    array = np.array([[x + x_offset, y, eos] for x, y, eos in coords])
    return StrokeLine(coords=array, text=text)


def _layout(strokes: list[StrokeLine], paper: PaperSpec | None = None) -> Layout:
    return layout_card(strokes, LayoutSpec(paper=paper or PaperSpec()))


def _write(tmp_path: Path, layout: Layout, style: SvgStyle | None = None) -> Path:
    return write_svg(layout, tmp_path / "card.svg", style or SvgStyle())


def test_parse_svg_reads_viewbox_and_background(tmp_path: Path) -> None:
    paper = PaperSpec()
    layout = _layout([_stroke("hi", [[0.0, 0.0, 0.0], [5.0, 1.0, 1.0]])], paper)
    scene = parse_svg(_write(tmp_path, layout))
    # The scene is the full card, not the tight content band.
    assert scene.width == paper.width
    assert scene.height == paper.height
    assert scene.background == "white"


def test_parse_svg_reads_stroke_points_and_width(tmp_path: Path) -> None:
    points = [[0.0, 0.0, 0.0], [5.0, 1.0, 0.0], [10.0, 0.0, 1.0]]
    layout = _layout([_stroke("hi", points)])
    scene = parse_svg(_write(tmp_path, layout))
    assert len(scene.strokes) == 1
    assert len(scene.strokes[0].points) == 3
    assert scene.strokes[0].width == SvgStyle().stroke_width


def test_parse_svg_skips_the_leading_dot(tmp_path: Path) -> None:
    layout = _layout([_stroke("hi", [[0.0, 0.0, 0.0], [5.0, 1.0, 1.0]])])
    scene = parse_svg(_write(tmp_path, layout))
    # The "M0,0 M..." artefact must not become a stroke of its own.
    assert len(scene.strokes) == 1
    assert scene.strokes[0].points[0] != (0.0, 0.0)


def test_parse_svg_splits_on_the_pen_up_flag(tmp_path: Path) -> None:
    points = [[0.0, 0.0, 0.0], [5.0, 1.0, 1.0], [8.0, 0.0, 0.0], [13.0, 1.0, 1.0]]
    layout = _layout([_stroke("hi", points)])
    scene = parse_svg(_write(tmp_path, layout))
    assert len(scene.strokes) == 2
    assert len(scene.strokes[0].points) == 2
    assert len(scene.strokes[1].points) == 2


def test_parse_svg_empty_layout_has_no_strokes(tmp_path: Path) -> None:
    paper = PaperSpec()
    scene = parse_svg(_write(tmp_path, _layout([], paper)))
    assert scene.strokes == []
    assert scene.background == "white"
    assert scene.width == paper.width
    assert scene.height == paper.height


def test_parse_svg_background_color(tmp_path: Path) -> None:
    layout = _layout([_stroke("hi", [[0.0, 0.0, 0.0], [5.0, 1.0, 1.0]])])
    path = _write(tmp_path, layout, SvgStyle(background="ivory"))
    assert parse_svg(path).background == "ivory"


def test_stroke_default_width() -> None:
    assert Stroke().width == SvgStyle().stroke_width
