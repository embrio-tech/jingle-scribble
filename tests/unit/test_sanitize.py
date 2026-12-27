from __future__ import annotations

import pytest

from jingle_scribble.handwriting.alphabet import is_supported
from jingle_scribble.text.sanitize import sanitize


def test_all_output_chars_supported() -> None:
    result = sanitize("Café №5 — “Quotes” €10 🤖")
    assert all(is_supported(char) or char == "\n" for char in result)


def test_qxz_mapped_to_lowercase() -> None:
    assert sanitize("QUIZ") == "qUIz"


def test_placeholder_becomes_newline() -> None:
    assert sanitize("Hello [name]!") == "Hello\n!"


def test_emoji_dropped() -> None:
    assert sanitize("hi 🤖 there") == "hi there"


def test_accented_transliterated() -> None:
    assert sanitize("Zürich") == "zurich"


def test_collapses_horizontal_whitespace() -> None:
    assert sanitize("a    b") == "a b"


def test_strips_lines() -> None:
    assert sanitize("  a  \n  b  ") == "a\nb"


def test_gap_token_is_preserved_and_lowercased() -> None:
    assert sanitize("above[2CM]below") == "above[2cm]below"


def test_embellishment_token_is_preserved() -> None:
    assert sanitize("Hello {star}!") == "Hello{star}!"


def test_legacy_placeholder_still_becomes_newline() -> None:
    assert sanitize("Hello [friend]!") == "Hello\n!"


def test_invalid_embellishment_name_drops_the_braces() -> None:
    assert sanitize("{Bad Name}") == "Bad Name"


def test_gap_token_inside_text_is_not_transliterated() -> None:
    assert sanitize("[1,5cm]") == "[1,5cm]"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("> hello", ">hello"),
        ("<> hello", "<>hello"),
        ("<   hello", "<hello"),
        ("> a\n< b", ">a\n<b"),
        ("<> {star} hi", "<>{star}hi"),
    ],
)
def test_alignment_marker_survives(source: str, expected: str) -> None:
    assert sanitize(source) == expected


def test_guillemets_do_not_become_a_marker() -> None:
    assert sanitize("«quoted»") == "quoted"


def test_marker_with_placeholder_stays_on_the_first_line() -> None:
    assert sanitize("> [name] hello") == ">\nhello"


def test_marker_free_multiline_output_is_unchanged() -> None:
    source = "a  b\n  c [2cm] d\n\n{star} e"
    assert sanitize(source) == "a b\nc[2cm]d\n\n{star}e"


def test_size_marker_survives_and_stays_canonical() -> None:
    assert sanitize("^1.4^ Hello") == "^1.4^Hello"


def test_heading_marker_keeps_its_form() -> None:
    assert sanitize("# Hello") == "# Hello"


def test_size_and_align_markers_both_survive() -> None:
    assert sanitize("<> ^2^ hi") == "<>^2^hi"


def test_align_and_heading_markers_both_survive() -> None:
    assert sanitize("<> # Hello") == "<># Hello"


def test_caret_mid_line_is_dropped() -> None:
    assert sanitize("a ^ b") == "a b"
