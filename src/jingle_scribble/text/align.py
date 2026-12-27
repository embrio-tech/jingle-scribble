"""Per-line alignment markers.

A marker at the start of a source line sets the horizontal alignment of that
line. ``<`` is left, ``<>`` is center, and ``>`` is right. The marker is
matched before the sanitizer runs, so ``unidecode`` never turns ``«`` or ``»``
into a marker. This module holds no rendering dependency, so both the text
layer and the layout layer can import ``Align``.
"""

from __future__ import annotations

import re
from enum import StrEnum


class Align(StrEnum):
    """Horizontal alignment inside the content box."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


ALIGN_MARKER_RE = re.compile(r"^[ \t]*(?P<marker><>|<|>)[ \t]*", re.MULTILINE)

MARKER_TO_ALIGN: dict[str, Align] = {
    "<": Align.LEFT,
    "<>": Align.CENTER,
    ">": Align.RIGHT,
}

# The canonical marker text, one per alignment.
ALIGN_TEXT: dict[Align, str] = {align: marker for marker, align in MARKER_TO_ALIGN.items()}


def split_marker(line: str) -> tuple[Align | None, str]:
    """Return the alignment a leading marker names, and the line without it.

    The marker is the first non-whitespace token of the line. Spaces or tabs
    that follow it are dropped. A line without a marker returns ``None`` and
    the line unchanged.
    """
    match = ALIGN_MARKER_RE.match(line)
    if match is None:
        return None, line
    return MARKER_TO_ALIGN[match.group("marker")], line[match.end() :]


__all__ = ["ALIGN_MARKER_RE", "ALIGN_TEXT", "MARKER_TO_ALIGN", "Align", "split_marker"]
