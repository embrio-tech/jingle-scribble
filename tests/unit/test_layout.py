from __future__ import annotations

import numpy as np
import pytest

from jingle_scribble.domain import PaperSpec
from jingle_scribble.errors import CardOverflowError
from jingle_scribble.handwriting.synthesizer import StrokeLine
from jingle_scribble.render.geometry import Layout, PenStroke, PlacedLine, split_pen_strokes
from jingle_scribble.render.layout import Align, LayoutSpec, VAlign, layout_card
from jingle_scribble.render.layout.flow import slot_tops
from jingle_scribble.render.svg import render_svg

BOX_WIDTH = 105.0 - 16.0
LEFT = 16.0 / 2


def _stroke(
    text: str,
    *,
    width: float = 10.0,
    x_offset: float = 0.0,
    y_offset: float = 0.0,
) -> StrokeLine:
    coords = np.array(
        [
            [x_offset, y_offset, 0.0],
            [x_offset + width / 2.0, y_offset + 1.0, 0.0],
            [x_offset + width, y_offset, 1.0],
        ]
    )
    return StrokeLine(coords=coords, text=text)


def _spec(
    align: Align = Align.LEFT,
    *,
    paper: PaperSpec | None = None,
    v_align: VAlign | None = None,
) -> LayoutSpec:
    return LayoutSpec(
        paper=paper or PaperSpec(),
        align=align,
        line_spacing=1.0,
        par_spacing=0.5,
        v_align=v_align,
    )


def _points(layout: Layout, index: int = 0) -> np.ndarray:
    return np.vstack([stroke.points for stroke in layout.lines[index].strokes])


def _x_extent(layout: Layout, index: int = 0) -> tuple[float, float]:
    xs = _points(layout, index)[:, 0]
    return float(xs.min()), float(xs.max())


def _y_top(layout: Layout, index: int = 0) -> float:
    return float(_points(layout, index)[:, 1].min())


def test_layout_scales_widest_line_to_the_box() -> None:
    layout = layout_card([_stroke("hello")], _spec())
    assert layout.lines[0].width == pytest.approx(BOX_WIDTH)
    x_min, x_max = _x_extent(layout)
    assert x_min == pytest.approx(LEFT)
    assert x_max == pytest.approx(LEFT + BOX_WIDTH)


@pytest.mark.parametrize("align", list(Align))
def test_widest_line_occupies_the_full_box_in_every_mode(align: Align) -> None:
    layout = layout_card([_stroke("hello")], _spec(align))
    x_min, x_max = _x_extent(layout)
    assert x_min == pytest.approx(LEFT)
    assert x_max == pytest.approx(LEFT + BOX_WIDTH)


def test_left_alignment_puts_every_line_on_the_same_edge() -> None:
    layout = layout_card([_stroke("wide"), _stroke("narrow", width=4.0)], _spec(Align.LEFT))
    first_x_min, _ = _x_extent(layout, 0)
    second_x_min, _ = _x_extent(layout, 1)
    assert first_x_min == pytest.approx(LEFT)
    assert second_x_min == pytest.approx(LEFT)


def test_center_alignment_centers_shorter_lines() -> None:
    layout = layout_card([_stroke("wide"), _stroke("narrow", width=4.0)], _spec(Align.CENTER))
    scaled_width = 4.0 * BOX_WIDTH / 10.0
    second_x_min, second_x_max = _x_extent(layout, 1)
    assert second_x_min == pytest.approx(LEFT + (BOX_WIDTH - scaled_width) / 2.0)
    assert second_x_max == pytest.approx(LEFT + (BOX_WIDTH + scaled_width) / 2.0)


def test_right_alignment_puts_every_line_on_the_same_edge() -> None:
    layout = layout_card([_stroke("wide"), _stroke("narrow", width=4.0)], _spec(Align.RIGHT))
    _, first_x_max = _x_extent(layout, 0)
    _, second_x_max = _x_extent(layout, 1)
    assert first_x_max == pytest.approx(LEFT + BOX_WIDTH)
    assert second_x_max == pytest.approx(LEFT + BOX_WIDTH)


def test_blank_line_advances_y_by_the_paragraph_spacing() -> None:
    layout = layout_card([_stroke("one"), _stroke("", width=0.0), _stroke("two")], _spec())
    delta = _y_top(layout, 1) - _y_top(layout, 0)
    pitch = 1.0 * BOX_WIDTH / 10.0
    assert delta == pytest.approx(pitch * 1.5)


def test_slot_tops_multiply_each_spacing_by_the_pitch() -> None:
    tops = slot_tops([1.0, 0.5, 1.0], 10.0)
    assert tops == [0.0, 10.0, 15.0]


@pytest.mark.parametrize("v_align", [None, VAlign.TOP, VAlign.CENTER, VAlign.BOTTOM])
def test_vertical_alignment_moves_the_content(v_align: VAlign | None) -> None:
    paper = PaperSpec(width=105.0, height=300.0)
    layout = layout_card([_stroke("line")], _spec(paper=paper, v_align=v_align))
    top = _y_top(layout)
    if v_align in (None, VAlign.TOP):
        assert top == pytest.approx(16.0 / 2 + BOX_WIDTH / 10.0 / 2.0)
    elif v_align is VAlign.CENTER:
        assert top > 100.0
    else:
        assert top > 250.0


def test_empty_lines_do_not_create_placed_lines() -> None:
    layout = layout_card(
        [_stroke("a"), StrokeLine(coords=np.zeros((0, 3)), text=""), _stroke("b")],
        _spec(),
    )
    assert len(layout.lines) == 2


def test_overflow_raises() -> None:
    lines = [_stroke("a")]
    with pytest.raises(CardOverflowError):
        layout_card(lines, _spec(paper=PaperSpec(height=5.0)))


def test_no_strokes_returns_empty_layout() -> None:
    layout = layout_card([], _spec())
    assert layout.lines == []


def test_zero_width_content_returns_empty_layout() -> None:
    layout = layout_card([_stroke("zero", width=0.0)], _spec())
    assert layout.lines == []


def test_layout_is_the_full_paper_size() -> None:
    paper = PaperSpec(width=105.0, height=140.0)
    layout = layout_card([_stroke("hello")], _spec(paper=paper))
    assert layout.width == paper.width
    assert layout.height == paper.height


def test_empty_layout_is_the_full_paper_size() -> None:
    paper = PaperSpec(width=105.0, height=140.0)
    layout = layout_card([], _spec(paper=paper))
    assert layout.width == paper.width
    assert layout.height == paper.height


def test_svg_contains_one_path_per_line() -> None:
    layout = layout_card([_stroke("a"), _stroke("b")], _spec())
    svg = render_svg(layout)
    assert svg.startswith("<svg")
    assert svg.count("<path") == 2


def test_svg_has_no_stray_origin_and_one_move_per_stroke() -> None:
    points = np.array([[0.0, 0.0, 0.0], [5.0, 1.0, 1.0], [8.0, 0.0, 0.0], [13.0, 1.0, 1.0]])
    line = StrokeLine(coords=points, text="hi")
    layout = layout_card([line], _spec())
    svg = render_svg(layout)
    assert "M0,0" not in svg
    assert svg.count("M") == 2


def test_svg_empty_layout_has_no_path() -> None:
    svg = render_svg(layout_card([], _spec()))
    assert "<path" not in svg


def test_split_pen_strokes_splits_on_eos() -> None:
    coords = np.array([[0, 0, 0], [1, 1, 1], [2, 2, 0], [3, 3, 1]], float)
    strokes = split_pen_strokes(coords)
    assert len(strokes) == 2
    assert strokes[0].points.shape == (2, 2)
    assert strokes[1].points.shape == (2, 2)


def test_split_pen_strokes_keeps_a_trailing_open_stroke() -> None:
    coords = np.array([[0, 0, 0], [1, 1, 1], [2, 2, 0], [3, 3, 0]], float)
    strokes = split_pen_strokes(coords)
    assert len(strokes) == 2
    assert strokes[1].points.shape == (2, 2)


def test_split_pen_strokes_single_point() -> None:
    coords = np.array([[4, 5, 1]], float)
    strokes = split_pen_strokes(coords)
    assert len(strokes) == 1
    assert strokes[0].points.tolist() == [[4.0, 5.0]]


def test_split_pen_strokes_empty() -> None:
    assert split_pen_strokes(np.zeros((0, 3))) == []


def test_iter_strokes_yields_every_stroke() -> None:
    points = np.array([[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [2.0, 2.0, 0.0], [3.0, 3.0, 1.0]])
    layout = Layout(
        lines=[PlacedLine(strokes=[PenStroke(points=points[:2, :2])], width=1.0)],
        width=10.0,
        height=10.0,
    )
    assert len(list(layout.iter_strokes())) == 1
