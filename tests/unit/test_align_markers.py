from __future__ import annotations

import pytest

from jingle_scribble.text.align import Align, split_marker


@pytest.mark.parametrize(
    ("line", "align", "rest"),
    [
        ("< hello", Align.LEFT, "hello"),
        ("<> hello", Align.CENTER, "hello"),
        ("> hello", Align.RIGHT, "hello"),
        ("   > indented", Align.RIGHT, "indented"),
        ("\t<> tabbed", Align.CENTER, "tabbed"),
        (">no space", Align.RIGHT, "no space"),
        ("<", Align.LEFT, ""),
        ("<>", Align.CENTER, ""),
    ],
)
def test_split_marker_reads_a_leading_marker(line: str, align: Align, rest: str) -> None:
    assert split_marker(line) == (align, rest)


@pytest.mark.parametrize("line", ["hello", "a > b", "x <> y", ""])
def test_split_marker_without_a_marker(line: str) -> None:
    assert split_marker(line) == (None, line)


def test_marker_matches_center_before_left_and_right() -> None:
    assert split_marker("<> hello") == (Align.CENTER, "hello")
    assert split_marker("< hello") == (Align.LEFT, "hello")
