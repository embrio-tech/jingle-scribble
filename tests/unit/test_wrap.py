from __future__ import annotations

import pytest

from jingle_scribble.handwriting.alphabet import MAX_CHAR_LEN
from jingle_scribble.text.wrap import wrap_text


def test_wrap_short_text() -> None:
    assert wrap_text("hello world", 20) == ["hello world"]


def test_wrap_wraps_long_line() -> None:
    lines = wrap_text("aaaa bbbb cccc dddd", 10)
    assert all(len(line) <= 10 for line in lines)
    assert len(lines) == 2


def test_paragraph_break_is_empty_string() -> None:
    lines = wrap_text("one\n\ntwo", 20)
    assert lines == ["one", "", "two"]


def test_long_word_is_split() -> None:
    lines = wrap_text("a" * 80, 20)
    assert all(len(line) <= 20 for line in lines)
    assert "".join(lines) == "a" * 80


def test_width_above_max_rejected() -> None:
    with pytest.raises(ValueError, match="at most"):
        wrap_text("hello", MAX_CHAR_LEN + 1)


def test_width_below_min_rejected() -> None:
    with pytest.raises(ValueError, match="at least"):
        wrap_text("hello", 0)
