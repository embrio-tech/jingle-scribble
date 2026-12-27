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
from .align import ALIGN_MARKER_RE
from .lengths import GAP_RE
from .size import HEADING_MARKER_RE, SIZE_MARKER_RE, split_markers
from .tokens import EMBELLISH_RE

PLACEHOLDER_RE = re.compile(r"\[.*?\]")
WHITESPACE_RE = re.compile(r"[ \t]+")
TOKEN_RE = re.compile(rf"{GAP_RE.pattern}|{EMBELLISH_RE.pattern}", re.IGNORECASE)

# Letters the alphabet lacks, mapped to a supported replacement.
LETTER_REPLACEMENTS = {"Q": "q", "X": "x", "Z": "z"}


def _has_line_marker(text: str) -> bool:
    return (
        ALIGN_MARKER_RE.search(text) is not None
        or SIZE_MARKER_RE.search(text) is not None
        or HEADING_MARKER_RE.search(text) is not None
    )


def sanitize(text: str) -> str:
    """Return text limited to characters the handwriting model can draw.

    Gap and embellishment tokens are split out first and kept unchanged.
    The other steps run only on the text between the tokens.
    """
    if not _has_line_marker(text):
        return _sanitize_text_with_tokens(text)
    return "\n".join(_sanitize_line(line) for line in text.split("\n"))


def _sanitize_line(line: str) -> str:
    """Sanitize one source line, keeping a leading align or size marker.

    The marker is extracted before ``unidecode`` runs, so ``«`` or ``»`` never
    become a marker and ``^`` is never dropped. The canonical marker stays on
    the first line of the result. A ``# `` heading marker keeps its form, so
    ``parse_items`` can apply ``layout.heading_scale``.
    """
    _align, _size, rest, marker = split_markers(line)
    if marker == "":
        return _sanitize_text_with_tokens(line)
    body = _sanitize_text_with_tokens(rest)
    first, separator, tail = body.partition("\n")
    if not separator:
        return marker + first
    return marker + first + separator + tail


def _sanitize_text_with_tokens(text: str) -> str:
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
