from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from jingle_scribble.render.gcode import render_gcode
from jingle_scribble.render.layout import Layout, Polyline

GOLDEN = Path(__file__).resolve().parent / "sample.gcode"

# Provenance: ``sample.gcode`` was produced once by the legacy
# ``svg-to-gcode`` pipeline (CustomInterface, cutting_speed=2000,
# movement_speed=-1, pass_depth=0) on the equivalent SVG subpaths, then
# stored here. The legacy dependency is gone, so this fixture freezes that
# reviewed output. It checks for regressions, not for a live legacy run.


def _layout() -> Layout:
    first = np.array([[10, 20, 0], [15, 22, 0], [20, 20, 1], [25, 18, 0], [30, 19, 1]], float)
    second = np.array([[12, 30, 0], [18, 31, 1]], float)
    return Layout(
        polylines=[Polyline(points=first), Polyline(points=second)],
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
    text = render_gcode(Layout(polylines=[], width=105.0, height=140.0))
    assert text == "G90;\nG0 Z0;\nG0 Z0;\nG0 X0 Y0 Z0;\n"
