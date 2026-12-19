from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from jingle_scribble.render.gcode import GcodeProfile, render_gcode
from jingle_scribble.render.geometry import Layout, PenStroke, PlacedLine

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


def test_profile_overrides_commands_and_speed() -> None:
    profile = GcodeProfile(pen_up="M5;", pen_down="M3;", draw_speed=1500)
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
