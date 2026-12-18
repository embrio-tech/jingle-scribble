from __future__ import annotations

import numpy as np
import pytest

from jingle_scribble.domain import PaperSpec
from jingle_scribble.errors import CardOverflowError
from jingle_scribble.handwriting.synthesizer import StrokeLine
from jingle_scribble.render.layout import layout_card, polyline_segments
from jingle_scribble.render.svg import render_svg


def _stroke(text: str, x_offset: float = 0.0, y_offset: float = 0.0) -> StrokeLine:
    coords = np.array(
        [
            [x_offset + 0.0, y_offset + 0.0, 0.0],
            [x_offset + 5.0, y_offset + 1.0, 0.0],
            [x_offset + 10.0, y_offset + 0.0, 1.0],
        ]
    )
    return StrokeLine(coords=coords, text=text)


def test_layout_scales_to_paper_width() -> None:
    paper = PaperSpec(width=105.0, margin=16.0)
    layout = layout_card([_stroke("hello")], paper)
    assert len(layout.polylines) == 1
    xs = layout.polylines[0].points[:, 0]
    assert float(xs.max()) - float(xs.min()) <= paper.width - paper.margin + 1e-6


def test_empty_lines_do_not_create_polylines() -> None:
    layout = layout_card(
        [_stroke("a"), StrokeLine(coords=np.zeros((0, 3)), text=""), _stroke("b")], PaperSpec()
    )
    assert len(layout.polylines) == 2


def test_overflow_raises() -> None:
    lines = [_stroke("a", y_offset=0.0)]
    tall_paper = PaperSpec(height=5.0)
    with pytest.raises(CardOverflowError):
        layout_card(lines, tall_paper)


def test_no_strokes_returns_empty_layout() -> None:
    layout = layout_card([], PaperSpec())
    assert layout.polylines == []


def test_svg_contains_path() -> None:
    paper = PaperSpec()
    layout = layout_card([_stroke("hello")], paper)
    svg = render_svg(layout)
    assert svg.startswith("<svg")
    assert "<path" in svg


def test_svg_empty_layout_has_no_path() -> None:
    layout = layout_card([], PaperSpec())
    svg = render_svg(layout)
    assert "<path" not in svg


def test_polyline_segments_splits_on_eos() -> None:
    points = np.array([[0, 0, 0], [1, 1, 1], [2, 2, 0], [3, 3, 1]], float)
    segments = polyline_segments(points)
    assert len(segments) == 2
    assert segments[0].shape == (2, 2)
    assert segments[1].shape == (2, 2)
