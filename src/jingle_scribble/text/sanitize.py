"""Text-to-alphabet sanitizing.

The handwriting model has a fixed alphabet of 73 symbols with no uppercase
``Q``, ``X``, or ``Z``. This module maps or drops unsupported characters and
returns text that the model can draw.

Unsupported letters are mapped to a supported replacement (``Q`` to ``q``,
``X`` to ``x``, ``Z`` to ``z``) or dropped when no replacement fits. Emoji
and symbols are removed. A square-bracket placeholder such as ``[name]`` is
replaced by a newline, keeping the old behavior. A gap token such as ``[2cm]``
and an embellishment token such as ``{star}`` are kept for the token parser.
"""

from __future__ import annotations

import re

from unidecode import unidecode

from ..handwriting.alphabet import is_supported
from .lengths import GAP_RE
from .tokens import EMBELLISH_RE

PLACEHOLDER_RE = re.compile(r"\[.*?\]")
WHITESPACE_RE = re.compile(r"[ \t]+")
TOKEN_RE = re.compile(rf"{GAP_RE.pattern}|{EMBELLISH_RE.pattern}", re.IGNORECASE)

# Letters the alphabet lacks, mapped to a supported replacement.
LETTER_REPLACEMENTS = {"Q": "q", "X": "x", "Z": "z"}


def sanitize(text: str) -> str:
    """Return text limited to characters the handwriting model can draw.

    Gap and embellishment tokens are split out first and kept unchanged.
    The other steps run only on the text between the tokens.
    """
    matches = list(TOKEN_RE.finditer(text))
    if not matches:
        return _sanitize_text(text)

    parts: list[str] = []
    position = 0
    for match in matches:
        parts.append(_sanitize_text(text[position : match.start()]))
        parts.append(match.group(0).lower())
        position = match.end()
    parts.append(_sanitize_text(text[position:]))
    return "".join(parts)


def _sanitize_text(text: str) -> str:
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
