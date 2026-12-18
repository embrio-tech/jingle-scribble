"""Text-to-alphabet sanitizing.

The handwriting model has a fixed alphabet of 73 symbols with no uppercase
``Q``, ``X``, or ``Z``. This module maps or drops unsupported characters and
returns text that the model can draw.

Unsupported letters are mapped to a supported replacement (``Q`` to ``q``,
``X`` to ``x``, ``Z`` to ``z``) or dropped when no replacement fits. Emoji
and symbols are removed. A square-bracket placeholder such as ``[name]`` is
replaced by a newline, keeping the old behavior.
"""

from __future__ import annotations

import re

from unidecode import unidecode

from ..handwriting.alphabet import is_supported

PLACEHOLDER_RE = re.compile(r"\[.*?\]")
WHITESPACE_RE = re.compile(r"[ \t]+")

# Letters the alphabet lacks, mapped to a supported replacement.
LETTER_REPLACEMENTS = {"Q": "q", "X": "x", "Z": "z"}


def sanitize(text: str) -> str:
    """Return text limited to characters the handwriting model can draw.

    The steps are: transliterate to ASCII, apply letter replacements, replace
    placeholders with newlines, drop remaining unsupported characters, and
    collapse horizontal whitespace.
    """
    text = unidecode(text)
    for source, target in LETTER_REPLACEMENTS.items():
        text = text.replace(source, target)
    text = PLACEHOLDER_RE.sub("\n", text)
    text = _drop_unsupported(text)
    text = WHITESPACE_RE.sub(" ", text)
    return "\n".join(line.strip() for line in text.split("\n"))


def _drop_unsupported(text: str) -> str:
    kept: list[str] = []
    for char in text:
        if char == "\n" or is_supported(char):
            kept.append(char)
    return "".join(kept)
