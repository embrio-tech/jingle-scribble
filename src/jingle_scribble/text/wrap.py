"""Paragraph-aware line wrapping for card text."""

from __future__ import annotations

import textwrap

from ..handwriting.alphabet import MAX_CHAR_LEN

MIN_WIDTH = 1


def wrap_text(text: str, width: int) -> list[str]:
    """Wrap text into lines of at most ``width`` characters.

    Paragraph breaks (blank lines) become empty strings in the result, so the
    encoder can keep the paragraph spacing. A word longer than ``width`` is
    split with ``textwrap`` so no line exceeds the model maximum.
    """
    if width < MIN_WIDTH:
        raise ValueError(f"width must be at least {MIN_WIDTH}")
    if width > MAX_CHAR_LEN:
        raise ValueError(f"width must be at most {MAX_CHAR_LEN}")

    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            lines.append("")
            continue
        wrapped = textwrap.wrap(
            paragraph,
            width=width,
            break_long_words=True,
            break_on_hyphens=False,
            replace_whitespace=True,
            drop_whitespace=True,
        )
        lines.extend(wrapped)
    return lines
