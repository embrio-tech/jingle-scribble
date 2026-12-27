from __future__ import annotations

import pytest

from jingle_scribble.text.align import Align
from jingle_scribble.text.size import MAX_SIZE, MIN_SIZE, split_markers


@pytest.mark.parametrize(
    ("line", "align", "size", "rest", "marker"),
    [
        ("^1.4^ hello", None, 1.4, "hello", "^1.4^"),
        ("^2^ hello", None, 2.0, "hello", "^2^"),
        ("   ^1.4^ indented", None, 1.4, "indented", "^1.4^"),
        ("\t^1.4^ tabbed", None, 1.4, "tabbed", "^1.4^"),
        ("^1.4^no space", None, 1.4, "no space", "^1.4^"),
        ("# hello", None, 1.5, "hello", "# "),
        ("#  spaced", None, 1.5, "spaced", "# "),
        ("^1.4^", None, 1.4, "", "^1.4^"),
        ("#", None, None, "#", ""),
        ("#1 fan", None, None, "#1 fan", ""),
        ("<> ^1.4^ title", Align.CENTER, 1.4, "title", "<>^1.4^"),
        ("^1.4^ <> title", Align.CENTER, 1.4, "title", "^1.4^<>"),
        ("> # title", Align.RIGHT, 1.5, "title", "># "),
        ("# > title", Align.RIGHT, 1.5, "title", "# >"),
    ],
)
def test_split_markers_reads_leading_markers(
    line: str,
    align: Align | None,
    size: float | None,
    rest: str,
    marker: str,
) -> None:
    assert split_markers(line) == (align, size, rest, marker)


@pytest.mark.parametrize("line", ["hello", "a ^ b", "mid ^1.4^ line", ""])
def test_split_markers_without_a_marker(line: str) -> None:
    assert split_markers(line) == (None, None, line, "")


def test_split_markers_clamps_high() -> None:
    assert split_markers("^9^ x")[1] == MAX_SIZE


def test_split_markers_clamps_low() -> None:
    assert split_markers("^0.1^ x")[1] == MIN_SIZE


def test_split_markers_uses_the_heading_scale() -> None:
    assert split_markers("# title", 2.0)[1] == 2.0


def test_split_markers_heading_scale_is_clamped() -> None:
    assert split_markers("# title", 9.0)[1] == MAX_SIZE


def test_split_markers_keeps_the_heading_form() -> None:
    assert split_markers("# title", 2.0)[3] == "# "


def test_first_size_marker_wins_and_the_rest_are_dropped() -> None:
    assert split_markers("^2^ ^3^ title", 1.5) == (None, 2.0, "title", "^2^")
    assert split_markers("# ^2^ title", 2.0) == (None, 2.0, "title", "# ")
    assert split_markers("^2^ # title", 2.0) == (None, 2.0, "title", "^2^")
