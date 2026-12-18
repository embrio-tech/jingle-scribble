"""The character alphabet of the handwriting model.

The model was trained on this fixed 73 symbol set. ``alpha_to_num`` maps an
unknown character to index 0, so callers must sanitize text before sampling.
"""

from __future__ import annotations

from collections import defaultdict

from ..errors import JingleScribbleError

ALPHABET: tuple[str, ...] = (
    "\x00",
    " ",
    "!",
    '"',
    "#",
    "'",
    "(",
    ")",
    ",",
    "-",
    ".",
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    ":",
    ";",
    "?",
    "A",
    "B",
    "C",
    "D",
    "E",
    "F",
    "G",
    "H",
    "I",
    "J",
    "K",
    "L",
    "M",
    "N",
    "O",
    "P",
    "R",
    "S",
    "T",
    "U",
    "V",
    "W",
    "Y",
    "a",
    "b",
    "c",
    "d",
    "e",
    "f",
    "g",
    "h",
    "i",
    "j",
    "k",
    "l",
    "m",
    "n",
    "o",
    "p",
    "q",
    "r",
    "s",
    "t",
    "u",
    "v",
    "w",
    "x",
    "y",
    "z",
)

ALPHABET_SIZE = len(ALPHABET)
MAX_CHAR_LEN = 75
MAX_STROKE_LEN = 1200

ALPHA_TO_NUM: dict[str, int] = defaultdict(int)
for _index, _char in enumerate(ALPHABET):
    ALPHA_TO_NUM[_char] = _index


def encode_ascii(text: str) -> list[int]:
    """Encode a string to the model character indices.

    The result has a trailing zero, as the original code did.
    """
    return [ALPHA_TO_NUM[char] for char in text] + [0]


def is_supported(char: str) -> bool:
    """Return True when the character is in the training alphabet."""
    return char in ALPHABET


class SymbolError(JingleScribbleError, ValueError):
    """Raised when a line contains a character the model cannot draw."""


def ensure_supported(line: str, line_index: int = 0) -> None:
    """Validate a line against the maximum length and the alphabet."""
    if len(line) > MAX_CHAR_LEN:
        raise SymbolError(
            f"line {line_index} has {len(line)} characters; the maximum is {MAX_CHAR_LEN}"
        )
    for char in line:
        if char not in ALPHABET:
            raise SymbolError(
                f"invalid character {char!r} in line {line_index}; "
                "sanitize the text before synthesis"
            )
