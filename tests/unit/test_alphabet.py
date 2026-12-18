from __future__ import annotations

import pytest

from jingle_scribble.handwriting.alphabet import (
    ALPHABET,
    ALPHABET_SIZE,
    MAX_CHAR_LEN,
    SymbolError,
    encode_ascii,
    ensure_supported,
    is_supported,
)


def test_alphabet_size_and_first_symbol() -> None:
    assert ALPHABET_SIZE == 73
    assert ALPHABET[0] == "\x00"


def test_encode_ascii_has_trailing_zero() -> None:
    encoded = encode_ascii("ab")
    assert encoded[-1] == 0
    assert len(encoded) == 3


def test_unknown_char_defaults_to_zero() -> None:
    assert encode_ascii("Q")[0] == 0


@pytest.mark.parametrize("char", ["a", "z", "q", "1", "!", " "])
def test_is_supported_for_ascii(char: str) -> None:
    assert is_supported(char) is True


@pytest.mark.parametrize("char", ["é", "€", "🤖", "Q", "X", "Z"])
def test_is_unsupported_for_non_ascii(char: str) -> None:
    assert is_supported(char) is False


def test_ensure_supported_accepts_valid_line() -> None:
    ensure_supported("hello world", 0)


def test_ensure_supported_rejects_long_line() -> None:
    with pytest.raises(SymbolError):
        ensure_supported("a" * (MAX_CHAR_LEN + 1), 0)


def test_ensure_supported_rejects_unknown_char() -> None:
    with pytest.raises(SymbolError):
        ensure_supported("café", 0)
