from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from jingle_scribble.render.gcode import GcodeProfile, render_gcode
from jingle_scribble.render.geometry import Layout, PenStroke, PlacedLine
from jingle_scribble.settings import PlotterSettings

GOLDEN = Path(__file__).resolve().parent / "sample.gcode"

# Provenance: ``sample.gcode`` was produced once by the legacy
# ``svg-to-gcode`` pipeline (CustomInterface, cutting_speed=2000,
# movement_speed=-1, pass_depth=0) on the equivalent SVG subpaths, then
# stored here. The legacy dependency is gone, so this fixture freezes that
# reviewed output. It checks for regressions, not for a live legacy run.


def _stroke(*points: tuple[float, float]) -> PenStroke:
    return PenStroke(points=np.array(points, dtype=float))


def _layout() -> Layout:
    return Layout(
        lines=[
            PlacedLine(
                strokes=[
                    _stroke((10, 20), (15, 22), (20, 20)),
                    _stroke((25, 18), (30, 19)),
                ],
                width=20.0,
            ),
            PlacedLine(strokes=[_stroke((12, 30), (18, 31))], width=6.0),
        ],
        width=105.0,
        height=140.0,
    )


def _single_stroke(*points: tuple[float, float]) -> Layout:
    return Layout(
        lines=[PlacedLine(strokes=[_stroke(*points)], width=1.0)],
        width=105.0,
        height=140.0,
    )


def _feed_values(text: str) -> list[int]:
    return [int(match) for match in re.findall(r"F(\d+)", text)]


@pytest.mark.golden
def test_gcode_matches_old_pipeline() -> None:
    assert GOLDEN.exists(), "golden sample.gcode missing"
    expected = GOLDEN.read_text()
    assert render_gcode(_layout()) == expected


def test_gcode_grammar_and_flip() -> None:
    text = render_gcode(_layout())
    lines = text.splitlines()
    assert lines[0] == "G90;"
    assert lines[-1] == "G0 X0 Y0 Z0;"
    assert "G1 F2000 X15.000000 Y-22.000000;" in text
    assert "G0 Z5;" in text
    assert "G0 Z0;" in text


def test_empty_layout_only_header_and_footer() -> None:
    text = render_gcode(Layout(lines=[], width=105.0, height=140.0))
    assert text == "G90;\nG0 Z0;\nG0 Z0;\nG0 X0 Y0 Z0;\n"


def test_profile_from_settings_uses_the_pen_down_coordinate() -> None:
    profile = GcodeProfile.from_settings(PlotterSettings(pen_down=7.5))
    text = render_gcode(_single_stroke((0, 0), (3, 4)), profile)
    assert "G0 Z7.5;" in text
    assert "G0 Z0;" in text


def test_profile_overrides_commands_and_speed() -> None:
    profile = GcodeProfile(
        pen_up="M5;",
        pen_down="M3;",
        min_feed_rate=1500,
        max_feed_rate=1500,
    )
    text = render_gcode(_layout(), profile)
    assert "M5;" in text
    assert "M3;" in text
    assert "G1 F1500 X15.000000 Y-22.000000;" in text


def test_profile_can_keep_the_source_y_axis() -> None:
    text = render_gcode(_layout(), GcodeProfile(flip_y=False))
    assert "G1 F2000 X15.000000 Y22.000000;" in text


def test_profile_precision_changes_coordinates() -> None:
    text = render_gcode(_layout(), GcodeProfile(precision=2))
    assert "G1 F2000 X15.00 Y-22.00;" in text


def test_distance_maps_to_feedrate_at_custom_scale() -> None:
    profile = GcodeProfile(feed_scale=100.0, min_feed_rate=1, max_feed_rate=10_000)
    text = render_gcode(_single_stroke((0, 0), (3, 4)), profile)
    assert "G1 F500 X3.000000 Y-4.000000;" in text


def test_repeated_feedrate_omits_repeated_f() -> None:
    profile = GcodeProfile(feed_scale=100.0, min_feed_rate=1, max_feed_rate=10_000)
    text = render_gcode(_single_stroke((0, 0), (3, 4), (6, 8)), profile)
    assert "G1 F500 X3.000000 Y-4.000000;" in text
    assert "G1 X6.000000 Y-8.000000;" in text
    assert _feed_values(text) == [500]


def test_changed_feedrate_emits_f() -> None:
    profile = GcodeProfile(feed_scale=100.0, min_feed_rate=1, max_feed_rate=10_000)
    text = render_gcode(_single_stroke((0, 0), (3, 4), (6, 9)), profile)
    assert _feed_values(text) == [500, 583]


def test_minimum_feedrate_clamp() -> None:
    profile = GcodeProfile(feed_scale=100.0, min_feed_rate=100, max_feed_rate=10_000)
    text = render_gcode(_single_stroke((0, 0), (0.001, 0)), profile)
    assert _feed_values(text) == [100]


def test_maximum_feedrate_clamp() -> None:
    profile = GcodeProfile(feed_scale=100.0, min_feed_rate=100, max_feed_rate=400)
    text = render_gcode(_single_stroke((0, 0), (3, 4)), profile)
    assert _feed_values(text) == [400]


def test_zero_length_segment_uses_minimum() -> None:
    profile = GcodeProfile(feed_scale=100.0, min_feed_rate=100, max_feed_rate=10_000)
    text = render_gcode(_single_stroke((0, 0), (0, 0)), profile)
    assert _feed_values(text) == [100]


def test_one_point_stroke_has_no_draw_move() -> None:
    text = render_gcode(_single_stroke((5, 5)), GcodeProfile())
    assert "G1 " not in text


def test_each_stroke_starts_with_f() -> None:
    layout = Layout(
        lines=[
            PlacedLine(
                strokes=[_stroke((0, 0), (3, 4)), _stroke((10, 10), (13, 14))],
                width=20.0,
            )
        ],
        width=105.0,
        height=140.0,
    )
    profile = GcodeProfile(feed_scale=100.0, min_feed_rate=1, max_feed_rate=10_000)
    assert _feed_values(render_gcode(layout, profile)) == [500, 500]


def test_flip_y_does_not_change_feedrates() -> None:
    flipped = render_gcode(_single_stroke((0, 0), (3, 4)), GcodeProfile(feed_scale=100.0))
    source = render_gcode(
        _single_stroke((0, 0), (3, 4)),
        GcodeProfile(feed_scale=100.0, flip_y=False),
    )
    assert _feed_values(flipped) == _feed_values(source)


def test_precision_does_not_change_feedrates() -> None:
    precise = render_gcode(_single_stroke((0, 0), (3, 4)), GcodeProfile(feed_scale=100.0))
    coarse = render_gcode(
        _single_stroke((0, 0), (3, 4)),
        GcodeProfile(feed_scale=100.0, precision=2),
    )
    assert _feed_values(precise) == _feed_values(coarse)
    assert "G1 F500 X3.00 Y-4.00;" in coarse


@pytest.mark.parametrize(
    "values",
    [
        {"feed_scale": 0.0},
        {"feed_scale": -1.0},
        {"feed_scale": float("inf")},
        {"min_feed_rate": 0},
        {"min_feed_rate": 500, "max_feed_rate": 100},
    ],
)
def test_profile_rejects_invalid_feed_settings(values: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        GcodeProfile(**values)
