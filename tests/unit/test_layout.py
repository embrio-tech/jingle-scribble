from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from jingle_scribble.domain import PaperSpec
from jingle_scribble.errors import CardOverflowError
from jingle_scribble.handwriting.synthesizer import StrokeLine
from jingle_scribble.render.geometry import Layout, PenStroke, PlacedLine, split_pen_strokes
from jingle_scribble.render.layout import (
    AdornedText,
    Align,
    Drawing,
    Gap,
    LayoutItem,
    LayoutSpec,
    VAlign,
    layout_card,
)
from jingle_scribble.render.layout.flow import check_fits, item_tops, slot_tops
from jingle_scribble.render.layout.scale import FitWidest
from jingle_scribble.render.svg import render_svg
from jingle_scribble.text.lengths import Length, Unit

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


def _y_extent(layout: Layout, index: int = 0) -> tuple[float, float]:
    ys = _points(layout, index)[:, 1]
    return float(ys.min()), float(ys.max())


def _centered_stroke(text: str, *, width: float = 10.0) -> StrokeLine:
    coords = np.array(
        [[0.0, -0.5, 0.0], [width / 2.0, 0.5, 0.0], [width, -0.5, 1.0]]
    )
    return StrokeLine(coords=coords, text=text)


def _raised_stroke(text: str, *, width: float = 10.0, height: float = 1.0) -> StrokeLine:
    """A centered line whose ink is ``height`` tall, for overlap checks."""
    top = -height / 2.0
    bottom = height / 2.0
    coords = np.array(
        [[0.0, top, 0.0], [width / 2.0, bottom, 0.0], [width, top, 1.0]]
    )
    return StrokeLine(coords=coords, text=text)


def test_tall_lines_do_not_overlap_their_neighbors() -> None:
    paper = PaperSpec(width=105.0, height=300.0)
    items = [
        _raised_stroke("one", height=1.0),
        _raised_stroke("two", height=3.0),
        _raised_stroke("three", height=1.0),
        _raised_stroke("four", height=2.0),
    ]
    layout = layout_card(items, _spec(paper=paper))
    bottoms = [_y_extent(layout, index)[1] for index in range(4)]
    tops = [_y_extent(layout, index)[0] for index in range(4)]
    for index in range(1, 4):
        assert tops[index] >= bottoms[index - 1] - 1e-9


def test_a_taller_line_pushes_the_pitch_for_every_line() -> None:
    paper = PaperSpec(width=105.0, height=300.0)
    short = [_centered_stroke(letter) for letter in ("a", "b", "c")]
    with_tall = [
        _centered_stroke("a"),
        _raised_stroke("b", height=3.0),
        _centered_stroke("c"),
    ]
    short_gap = _y_top(layout_card(short, _spec(paper=paper)), 2) - _y_top(
        layout_card(short, _spec(paper=paper)), 1
    )
    tall_gap = _y_top(layout_card(with_tall, _spec(paper=paper)), 2) - _y_top(
        layout_card(with_tall, _spec(paper=paper)), 1
    )
    assert tall_gap > short_gap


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


def _drawing(width: float = 1.0) -> Drawing:
    points = np.array([[-width / 2, -0.5], [0.0, 0.0], [width / 2, 0.5]])
    return Drawing(strokes=(PenStroke(points=points),), width=width)


def _gap(value: float, unit: Unit) -> Gap:
    return Gap(length=Length(value=value, unit=unit))


def test_gap_adds_the_physical_length_on_top_of_the_line_advance() -> None:
    layout = layout_card(
        [_stroke("one"), _gap(2.0, Unit.CM), _stroke("two")],
        _spec(),
    )
    pitch = 1.0 * BOX_WIDTH / 10.0
    delta = _y_top(layout, 1) - _y_top(layout, 0)
    assert delta == pytest.approx(pitch + 20.0)


def test_inch_gap_adds_25_4_mm() -> None:
    layout = layout_card(
        [_stroke("one"), _gap(1.0, Unit.IN), _stroke("two")],
        _spec(),
    )
    pitch = 1.0 * BOX_WIDTH / 10.0
    assert _y_top(layout, 1) - _y_top(layout, 0) == pytest.approx(pitch + 25.4)


def test_percent_gap_follows_the_content_box() -> None:
    paper = PaperSpec(width=105.0, height=140.0, margin=16.0)
    items: list[LayoutItem] = [_stroke("one"), _gap(10.0, Unit.PERCENT), _stroke("two")]
    layout = layout_card(items, _spec(paper=paper))
    pitch = 1.0 * BOX_WIDTH / 10.0
    assert _y_top(layout, 1) - _y_top(layout, 0) == pytest.approx(pitch + 12.4)


def test_line_gap_uses_the_line_pitch() -> None:
    layout = layout_card([_stroke("one"), _gap(1.0, Unit.LINE), _stroke("two")], _spec())
    pitch = 1.0 * BOX_WIDTH / 10.0
    assert _y_top(layout, 1) - _y_top(layout, 0) == pytest.approx(pitch * 2.0)


def test_gap_only_card_lays_out_without_text() -> None:
    layout = layout_card([_gap(2.0, Unit.CM)], _spec())
    assert layout.lines == []
    assert layout.width == 105.0
    assert layout.height == 140.0


def test_drawing_only_card_is_placed() -> None:
    layout = layout_card([_drawing(width=0.5)], _spec())
    assert len(layout.lines) == 1
    points = _points(layout)
    assert points[:, 0].min() == pytest.approx(LEFT)
    assert points[:, 0].max() == pytest.approx(LEFT + 6.0)
    assert points[:, 1].min() == pytest.approx(8.0)
    assert points[:, 1].max() == pytest.approx(20.0)


def test_drawing_is_not_scaled_by_the_text_policy() -> None:
    layout = layout_card([_stroke("wide", width=100.0), _drawing(width=0.5)], _spec())
    assert layout.lines[1].width == pytest.approx(6.0)


def test_drawing_follows_center_alignment() -> None:
    layout = layout_card([_drawing(width=0.5)], _spec(Align.CENTER))
    x_min, x_max = _x_extent(layout)
    assert (x_min + x_max) / 2.0 == pytest.approx(LEFT + BOX_WIDTH / 2.0)


def test_drawing_follows_right_alignment() -> None:
    layout = layout_card([_drawing(width=0.5)], _spec(Align.RIGHT))
    _, x_max = _x_extent(layout)
    assert x_max == pytest.approx(LEFT + BOX_WIDTH)


def test_overflow_with_gap_raises() -> None:
    with pytest.raises(CardOverflowError):
        layout_card([_gap(40.0, Unit.CM)], _spec(paper=PaperSpec(height=30.0)))


def test_embellishment_height_controls_the_drawing_size() -> None:
    spec = LayoutSpec(paper=PaperSpec(), embellishment_height=20.0)
    layout = layout_card([_drawing(width=0.5)], spec)
    assert layout.lines[0].width == pytest.approx(10.0)
    assert float(_points(layout)[:, 1].max() - _points(layout)[:, 1].min()) == pytest.approx(20.0)


def test_item_tops_accumulates_advances_in_mm() -> None:
    assert item_tops([10.0, 2.5, 0.0]) == [0.0, 10.0, 12.5]


def test_check_fits_allows_a_rounding_step_over_the_boundary() -> None:
    paper = PaperSpec(height=23.3)
    check_fits(23.3 + 1e-9, paper)


def test_check_fits_still_raises_beyond_the_slack() -> None:
    paper = PaperSpec(height=23.3)
    with pytest.raises(CardOverflowError):
        check_fits(23.4, paper)


def test_zero_scale_text_is_skipped_when_a_drawing_exists() -> None:
    zero = StrokeLine(coords=np.array([[5.0, 0.0, 1.0]]), text="x")
    layout = layout_card([zero, _drawing()], _spec())
    assert len(layout.lines) == 1


def test_text_after_a_drawing_starts_below_the_drawing() -> None:
    items: list[LayoutItem] = [
        _centered_stroke("one"),
        _drawing(),
        _centered_stroke("two"),
    ]
    layout = layout_card(items, _spec())
    first_bottom = _y_extent(layout, 0)[1]
    drawing_top, drawing_bottom = _y_extent(layout, 1)
    last_top = _y_extent(layout, 2)[0]
    assert first_bottom <= drawing_top
    assert drawing_bottom <= last_top + 1e-9


def test_drawing_bbox_is_scaled_to_the_embellishment_height() -> None:
    drawing = Drawing(
        strokes=(PenStroke(points=np.array([[0.0, -0.4], [1.0, 0.6]])),),
        width=1.0,
    )
    layout = layout_card([drawing], _spec())
    top, bottom = _y_extent(layout)
    assert bottom - top == pytest.approx(12.0)


def _adorned(
    text: str = "hello",
    *,
    leading: Drawing | None = None,
    trailing: Drawing | None = None,
) -> AdornedText:
    return AdornedText(
        line=_centered_stroke(text),
        leading=leading,
        trailing=trailing,
    )


def test_leading_drawing_sits_before_the_text() -> None:
    layout = layout_card([_adorned(leading=_drawing(width=1.0))], _spec())
    assert len(layout.lines) == 2
    drawing_x = _x_extent(layout, 0)
    text_x = _x_extent(layout, 1)
    assert drawing_x[0] == pytest.approx(LEFT)
    assert text_x[0] == pytest.approx(drawing_x[1] + 2.0)


def test_trailing_drawing_sits_after_the_text() -> None:
    layout = layout_card([_adorned(trailing=_drawing(width=1.0))], _spec())
    assert len(layout.lines) == 2
    text_x = _x_extent(layout, 0)
    drawing_x = _x_extent(layout, 1)
    assert drawing_x[0] == pytest.approx(text_x[1] + 2.0)
    assert drawing_x[1] == pytest.approx(LEFT + BOX_WIDTH)


def test_inline_drawing_shares_the_text_midline() -> None:
    layout = layout_card([_adorned(leading=_drawing(width=1.0))], _spec())
    drawing_top, drawing_bottom = _y_extent(layout, 0)
    text_top, text_bottom = _y_extent(layout, 1)
    assert drawing_top <= text_top
    assert text_bottom <= drawing_bottom


def test_line_after_an_adorned_line_starts_below_the_drawing() -> None:
    items: list[LayoutItem] = [
        _adorned(leading=_drawing(width=1.0)),
        _centered_stroke("after"),
    ]
    layout = layout_card(items, _spec())
    _, drawing_bottom = _y_extent(layout, 0)
    text_top = _y_extent(layout, 2)[0]
    assert drawing_bottom <= text_top + 1e-9


def test_inline_drawings_and_text_fit_the_content_box() -> None:
    layout = layout_card(
        [_adorned(leading=_drawing(), trailing=_drawing())],
        _spec(),
    )
    left, _right = _x_extent(layout, 0)
    assert left == pytest.approx(LEFT)
    text_extent = _x_extent(layout, 1)
    trailing_extent = _x_extent(layout, 2)
    assert text_extent[0] > left
    assert trailing_extent[1] == pytest.approx(LEFT + BOX_WIDTH)


def test_line_marker_overrides_global_left_with_center() -> None:
    marked = replace(_stroke("narrow", width=4.0), align=Align.CENTER)
    layout = layout_card([_stroke("wide"), marked], _spec(Align.LEFT))
    scaled_width = 4.0 * BOX_WIDTH / 10.0
    x_min, x_max = _x_extent(layout, 1)
    assert x_min == pytest.approx(LEFT + (BOX_WIDTH - scaled_width) / 2.0)
    assert x_max == pytest.approx(LEFT + (BOX_WIDTH + scaled_width) / 2.0)


def test_line_marker_forces_left_under_a_global_right() -> None:
    marked = replace(_stroke("narrow", width=4.0), align=Align.LEFT)
    layout = layout_card([_stroke("wide"), marked], _spec(Align.RIGHT))
    x_min, _x_max = _x_extent(layout, 1)
    assert x_min == pytest.approx(LEFT)


def test_line_marker_right_under_global_left() -> None:
    marked = replace(_stroke("narrow", width=4.0), align=Align.RIGHT)
    layout = layout_card([_stroke("wide"), marked], _spec(Align.LEFT))
    _x_min, x_max = _x_extent(layout, 1)
    assert x_max == pytest.approx(LEFT + BOX_WIDTH)


def test_drawing_marker_overrides_global_alignment() -> None:
    drawing = replace(_drawing(width=0.5), align=Align.CENTER)
    layout = layout_card([drawing], _spec(Align.LEFT))
    x_min, x_max = _x_extent(layout)
    assert (x_min + x_max) / 2.0 == pytest.approx(LEFT + BOX_WIDTH / 2.0)


def test_adorned_text_marker_overrides_global_alignment() -> None:
    adorned = replace(_adorned(trailing=_drawing(width=1.0)), align=Align.LEFT)
    layout = layout_card([adorned], _spec(Align.RIGHT))
    left, _right = _x_extent(layout, 0)
    assert left == pytest.approx(LEFT)


def _sized_stroke(text: str, size: float, *, width: float = 10.0) -> StrokeLine:
    return replace(_centered_stroke(text, width=width), size=size)


def test_default_policy_shrinks_a_tall_card_to_fit() -> None:
    paper = PaperSpec(width=105.0, height=40.0)
    items = [_stroke(letter) for letter in ("a", "b", "c", "d", "e")]
    layout = layout_card(items, _spec(paper=paper))
    assert len(layout.lines) == 5
    bottoms = [_y_extent(layout, index)[1] for index in range(5)]
    assert max(bottoms) <= paper.height


def test_fit_widest_still_overflows_a_tall_card() -> None:
    paper = PaperSpec(width=105.0, height=40.0)
    items = [_stroke(letter) for letter in ("a", "b", "c", "d", "e")]
    with pytest.raises(CardOverflowError):
        layout_card(items, _spec(paper=paper), FitWidest())


def test_overflow_raises_under_the_default_policy() -> None:
    lines = [_stroke("a")]
    with pytest.raises(CardOverflowError):
        layout_card(lines, _spec(paper=PaperSpec(height=5.0)))


def test_size_one_keeps_the_legacy_layout() -> None:
    items = [_centered_stroke("one"), _centered_stroke("two")]
    legacy = layout_card(items, _spec(), FitWidest())
    sized = layout_card([_sized_stroke("one", 1.0), _sized_stroke("two", 1.0)], _spec())
    for index in range(2):
        assert _x_extent(legacy, index) == pytest.approx(_x_extent(sized, index))
        assert _y_extent(legacy, index) == pytest.approx(_y_extent(sized, index))


def test_a_larger_line_is_taller_and_wider() -> None:
    paper = PaperSpec(width=105.0, height=300.0)
    wide = _centered_stroke("wide", width=40.0)
    small = _sized_stroke("sm", 1.0, width=5.0)
    big = _sized_stroke("sm", 2.0, width=5.0)
    plain_layout = layout_card([wide, small], _spec(paper=paper))
    big_layout = layout_card([wide, big], _spec(paper=paper))
    plain_height = _y_extent(plain_layout, 1)[1] - _y_extent(plain_layout, 1)[0]
    big_height = _y_extent(big_layout, 1)[1] - _y_extent(big_layout, 1)[0]
    assert big_height == pytest.approx(plain_height * 2.0)
    assert big_layout.lines[1].width == pytest.approx(plain_layout.lines[1].width * 2.0)


def test_a_larger_line_pushes_the_next_line_further_down() -> None:
    paper = PaperSpec(width=105.0, height=300.0)

    def second_top(middle_size: float) -> float:
        items = [
            _sized_stroke("one", 1.0, width=40.0),
            _sized_stroke("two", middle_size, width=5.0),
            _sized_stroke("three", 1.0, width=5.0),
        ]
        layout = layout_card(items, _spec(paper=paper))
        return _y_top(layout, 2)

    plain = second_top(1.0)
    large = second_top(2.0)
    assert large > plain


def test_heading_line_is_taller_than_the_body() -> None:
    paper = PaperSpec(width=105.0, height=300.0)
    wide = _centered_stroke("wide", width=40.0)
    title = _sized_stroke("title", 1.5, width=5.0)
    layout = layout_card([wide, title], _spec(paper=paper))
    body_height = _y_extent(layout, 0)[1] - _y_extent(layout, 0)[0]
    title_height = _y_extent(layout, 1)[1] - _y_extent(layout, 1)[0]
    assert title_height > body_height


def test_adorned_text_with_a_size_is_taller() -> None:
    paper = PaperSpec(width=105.0, height=300.0)
    wide = _centered_stroke("wide", width=40.0)
    plain = AdornedText(line=_centered_stroke("hi", width=5.0), leading=_drawing(width=0.1))
    big = AdornedText(
        line=replace(_centered_stroke("hi", width=5.0), size=2.0),
        leading=_drawing(width=0.1),
    )
    plain_layout = layout_card([wide, plain], _spec(paper=paper))
    big_layout = layout_card([wide, big], _spec(paper=paper))
    plain_text = _y_extent(plain_layout, 2)
    big_text = _y_extent(big_layout, 2)
    plain_ink = plain_text[1] - plain_text[0]
    big_ink = big_text[1] - big_text[0]
    assert big_ink == pytest.approx(plain_ink * 2.0)
