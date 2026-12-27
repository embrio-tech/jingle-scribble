"""Card text tokens: embellishment names, vertical gaps, and text segments.

A token is a block-level item. The text around it becomes wrapped text items,
so ``{star}`` never reaches the handwriting model and ``[2cm]`` never becomes
a text line.

A drawing token at the start or the end of a source line attaches to that
line. The layout puts the drawing beside the text. A token between two pieces
of text stays a block item and splits the line.

An alignment marker at the start of a source line (``<``, ``<>`` or ``>``)
sets the alignment of every item the line produces.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from .align import ALIGN_MARKER_RE, Align, split_marker
from .lengths import GAP_RE, Length, parse_length
from .wrap import wrap_text

if TYPE_CHECKING:
    from collections.abc import Iterator

NAME_PATTERN = r"[a-z0-9][a-z0-9_-]{0,31}"
EMBELLISH_RE = re.compile(rf"\{{({NAME_PATTERN})\}}")
LEADING_RE = re.compile(rf"^\s*\{{(?P<name>{NAME_PATTERN})\}}", re.IGNORECASE)
TRAILING_RE = re.compile(rf"\{{(?P<name>{NAME_PATTERN})\}}\s*$", re.IGNORECASE)
TOKEN_RE = re.compile(rf"{GAP_RE.pattern}|{EMBELLISH_RE.pattern}", re.IGNORECASE)


@dataclass(frozen=True)
class LineDecoration:
    """Drawings that belong to the start or the end of one wrapped line."""

    leading: str | None = None
    trailing: str | None = None


@dataclass(frozen=True)
class TextItem:
    """One text block: wrapped lines ready for synthesis.

    ``decorations`` aligns with ``lines``. An empty tuple means that no line
    has an inline drawing. ``TextItem(lines=[...])`` stays equal to a block
    without decorations.
    """

    lines: list[str]
    decorations: tuple[LineDecoration, ...] = ()
    align: Align | None = None


@dataclass(frozen=True)
class DrawingItem:
    """One hand-drawn embellishment by name."""

    name: str
    align: Align | None = None


@dataclass(frozen=True)
class GapItem:
    """One vertical gap with a unit that the layout resolves."""

    length: Length


CardItem = TextItem | DrawingItem | GapItem


def find_tokens(text: str) -> list[str]:
    """Return every gap and embellishment token in order."""
    return [match.group(0) for match in TOKEN_RE.finditer(text)]


def find_align_markers(text: str) -> list[str]:
    """Return every line-start alignment marker in order."""
    return [match.group("marker") for match in ALIGN_MARKER_RE.finditer(text)]


def parse_items(clean_text: str, width: int) -> list[CardItem]:
    """Split sanitized text into text blocks, drawings, and gaps.

    Text without a token goes through the line wrapper unchanged, so a
    text-only card keeps the legacy line list, including blank edge lines.
    With tokens, each source line is parsed on its own. A drawing token at a
    line edge attaches to the text line. An interior token stays a block item.
    A line-start alignment marker also forces the per-line parser.
    """
    if TOKEN_RE.search(clean_text) is None and ALIGN_MARKER_RE.search(clean_text) is None:
        return [TextItem(lines=wrap_text(clean_text, width))]

    items: list[CardItem] = []
    for line in clean_text.split("\n"):
        items.extend(_parse_line(line, width))
    return items


def text_lines(items: list[CardItem]) -> list[str]:
    """Return the flat text lines of every text item, in order."""
    return [line for item in items if isinstance(item, TextItem) for line in item.lines]


def iter_text_items(items: list[CardItem]) -> Iterator[TextItem]:
    """Yield every text item in order."""
    for item in items:
        if isinstance(item, TextItem):
            yield item


def _parse_line(line: str, width: int) -> list[CardItem]:
    align, line = split_marker(line)

    if not line.strip():
        return [TextItem(lines=[""])]

    text = line
    leading: str | None = None
    trailing: str | None = None
    leading_match = LEADING_RE.match(text)
    if leading_match is not None:
        leading = leading_match.group("name").lower()
        text = text[leading_match.end() :]
    trailing_match = TRAILING_RE.search(text)
    if trailing_match is not None:
        trailing = trailing_match.group("name").lower()
        text = text[: trailing_match.start()]
    text = text.strip()

    if TOKEN_RE.search(text):
        return _parse_block_items(line, width, align)

    if not text:
        drawings: list[CardItem] = []
        if leading is not None:
            drawings.append(DrawingItem(name=leading, align=align))
        if trailing is not None:
            drawings.append(DrawingItem(name=trailing, align=align))
        return drawings

    wrapped = wrap_text(text, width)
    if leading is None and trailing is None:
        return [TextItem(lines=wrapped, align=align)]
    decorations = [LineDecoration() for _ in wrapped]
    if leading is not None:
        decorations[0] = replace(decorations[0], leading=leading)
    if trailing is not None:
        decorations[-1] = replace(decorations[-1], trailing=trailing)
    return [TextItem(lines=wrapped, decorations=tuple(decorations), align=align)]


def _parse_block_items(text: str, width: int, align: Align | None = None) -> list[CardItem]:
    items: list[CardItem] = []
    position = 0
    for match in TOKEN_RE.finditer(text):
        _append_text(items, text[position : match.start()], width, align)
        token = match.group(0)
        length = parse_length(token)
        if length is not None:
            items.append(GapItem(length=length))
        else:
            name_match = EMBELLISH_RE.fullmatch(token.lower())
            if name_match is not None:
                items.append(DrawingItem(name=name_match.group(1), align=align))
        position = match.end()
    _append_text(items, text[position:], width, align)
    return items


def _append_text(
    items: list[CardItem],
    segment: str,
    width: int,
    align: Align | None = None,
) -> None:
    segment = segment.strip()
    if not segment:
        return
    lines = wrap_text(segment, width)
    if lines:
        items.append(TextItem(lines=lines, align=align))


__all__ = [
    "EMBELLISH_RE",
    "LEADING_RE",
    "TOKEN_RE",
    "TRAILING_RE",
    "CardItem",
    "DrawingItem",
    "GapItem",
    "LineDecoration",
    "TextItem",
    "find_align_markers",
    "find_tokens",
    "iter_text_items",
    "parse_items",
    "text_lines",
]
