from __future__ import annotations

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
