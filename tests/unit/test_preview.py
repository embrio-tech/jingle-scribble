from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from jingle_scribble.domain import PaperSpec
from jingle_scribble.handwriting.synthesizer import StrokeLine
from jingle_scribble.preview import (
    Stroke,
    build_html,
    main,
    parse_svg,
    smooth_path_data,
)
from jingle_scribble.render.layout import LayoutSpec, layout_card
from jingle_scribble.render.svg import SvgStyle, render_svg, write_svg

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


def test_render_svg_sets_a_round_linejoin() -> None:
    layout = _layout([_stroke("hi", [[0.0, 0.0, 0.0], [5.0, 1.0, 1.0]])])
    assert 'stroke-linejoin="round"' in render_svg(layout)


def _card(tmp_path: Path, name: str = "card.svg") -> Path:
    layout = _layout([_stroke("hi", [[0.0, 0.0, 0.0], [5.0, 1.0, 1.0]])])
    return write_svg(layout, tmp_path / name)


def test_build_html_inlines_every_card_with_a_caption(tmp_path: Path) -> None:
    first = _card(tmp_path, "one.svg")
    second = _card(tmp_path, "two.svg")
    page = build_html([first, second])
    assert '<path d="M' in page
    assert "<figcaption>one.svg</figcaption>" in page
    assert "<figcaption>two.svg</figcaption>" in page


def test_build_html_uses_the_viewbox_aspect_ratio(tmp_path: Path) -> None:
    paper = PaperSpec(width=105.0, height=140.0)
    layout = _layout([_stroke("hi", [[0.0, 0.0, 0.0], [5.0, 1.0, 1.0]])], paper)
    path = write_svg(layout, tmp_path / "card.svg")
    assert "105 / 140" in build_html([path])


def test_build_html_escapes_file_names(tmp_path: Path) -> None:
    path = _card(tmp_path, "we<ird&name>.svg")
    assert "we&lt;ird&amp;name&gt;.svg" in build_html([path])


def test_build_html_has_no_external_reference(tmp_path: Path) -> None:
    page = build_html([_card(tmp_path)])
    assert "http" not in page.lower()


def test_smooth_path_data_adds_bezier_curves() -> None:
    data = smooth_path_data("M0,0 L5,5 L10,0")
    assert data.startswith("M0.0,0.0")
    assert "C" in data
    assert data.endswith("10.0,0.0 ")


def test_smooth_path_data_keeps_a_two_point_line() -> None:
    data = smooth_path_data("M0,0 L5,5")
    assert data == "M0.0,0.0 L5.0,5.0 "


def test_smooth_path_data_handles_a_single_point() -> None:
    assert smooth_path_data("M3,4") == "M3.0,4.0 "


def test_main_writes_the_page_with_no_open(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    path = _card(tmp_path)
    assert main([str(path), "--no-open"]) == 0
    page = path.parent / "preview.html"
    assert page.exists()
    assert str(page) in capsys.readouterr().out


def test_main_opens_the_page(monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    opened: list[str] = []

    def _fake_open(uri: str) -> bool:
        opened.append(uri)
        return True

    monkeypatch.setattr("jingle_scribble.preview.webbrowser.open", _fake_open)
    assert main([str(_card(tmp_path))]) == 0
    assert opened and opened[0].startswith("file://")


def test_main_falls_back_to_the_window(monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    shown: list[Path] = []
    monkeypatch.setattr("jingle_scribble.preview.webbrowser.open", lambda uri: False)
    monkeypatch.setattr("jingle_scribble.preview.show", lambda path, **kwargs: shown.append(path))
    assert main([str(_card(tmp_path))]) == 0
    assert len(shown) == 1
