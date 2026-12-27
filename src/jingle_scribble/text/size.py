"""Per-line size markers.

A marker at the start of a source line sets the size of that line. ``^N^`` is
an explicit multiplier, for example ``^1.4^``. ``# `` is a heading preset that
uses ``layout.heading_scale``. The markers combine with the alignment marker
in either order. The marker is matched before the sanitizer runs, so ``^``
never reaches the alphabet.

This module holds no rendering dependency, so both the text layer and the
layout layer can import the marker helpers.
"""

from __future__ import annotations

import re

from .align import ALIGN_TEXT, Align, split_marker

MIN_SIZE = 0.25
MAX_SIZE = 4.0

SIZE_MARKER_RE = re.compile(r"^[ \t]*\^(?P<size>\d+(?:\.\d+)?)\^[ \t]*", re.MULTILINE)
HEADING_MARKER_RE = re.compile(r"^[ \t]*#[ \t]+(?=\S)", re.MULTILINE)


def _clamp(value: float) -> float:
    return max(MIN_SIZE, min(MAX_SIZE, value))


def split_markers(
    line: str,
    heading_scale: float = 1.5,
) -> tuple[Align | None, float | None, str, str]:
    """Return the leading align and size markers, and the line without them.

    The align and the size marker can come in either order. A marker alone on a
    line leaves an empty rest. A line without a marker returns ``(None, None,
    line, "")``. The size is clamped to ``MIN_SIZE`` to ``MAX_SIZE``.

    The first size marker on the line wins. Any further size marker is
    consumed and dropped, so it never reaches the drawn text.

    The fourth value is the canonical marker text, in source order: the align
    marker, then the numeric size marker, then the ``# `` heading preset.
    ``sanitize`` re-emits it, so a heading keeps its ``# `` form and
    ``parse_items`` can apply ``layout.heading_scale`` later.
    """
    align: Align | None = None
    size: float | None = None
    canonical: list[str] = []
    rest = line
    changed = True
    while changed:
        changed = False
        align_marker, candidate = split_marker(rest)
        if align_marker is not None and align is None:
            align = align_marker
            canonical.append(ALIGN_TEXT[align_marker])
            rest = candidate
            changed = True
            continue
        size_match = SIZE_MARKER_RE.match(rest)
        if size_match is not None:
            if size is None:
                size = _clamp(float(size_match.group("size")))
                canonical.append(f"^{_format_size(size)}^")
            rest = rest[size_match.end() :]
            changed = True
            continue
        heading_match = HEADING_MARKER_RE.match(rest)
        if heading_match is not None:
            if size is None:
                size = _clamp(heading_scale)
                canonical.append("# ")
            rest = rest[heading_match.end() :]
            changed = True
    if align is None and size is None:
        return None, None, line, ""
    return align, size, rest, "".join(canonical)


def _format_size(size: float) -> str:
    return f"{size:g}"


__all__ = [
    "HEADING_MARKER_RE",
    "MAX_SIZE",
    "MIN_SIZE",
    "SIZE_MARKER_RE",
    "split_markers",
]
