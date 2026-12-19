"""Length tokens for card text: parse ``[2cm]`` and resolve it to millimeters.

Absolute units convert to millimeters with a fixed factor. The ``%`` unit is a
share of the content box height. The ``ln`` unit is one text line pitch. The
last two units need the paper and the layout, so ``Length.to_mm`` receives
both.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

NUMBER = r"(?:\d+(?:[.,]\d+)?|[.,]\d+)"
UNIT_PATTERN = r"mm|cm|in|pt|pc|px|%|ln"

GAP_RE = re.compile(
    rf"\[\s*(?P<value>{NUMBER})\s*(?P<unit>{UNIT_PATTERN})\s*\]",
    re.IGNORECASE,
)

_INNER_RE = re.compile(
    rf"^\s*(?P<value>{NUMBER})\s*(?P<unit>{UNIT_PATTERN})\s*$",
    re.IGNORECASE,
)


class Unit(StrEnum):
    """A supported length unit."""

    MM = "mm"
    CM = "cm"
    IN = "in"
    PT = "pt"
    PC = "pc"
    PX = "px"
    PERCENT = "%"
    LINE = "ln"


MM_PER_UNIT: dict[Unit, float] = {
    Unit.MM: 1.0,
    Unit.CM: 10.0,
    Unit.IN: 25.4,
    Unit.PT: 25.4 / 72.0,
    Unit.PC: 25.4 / 6.0,
    Unit.PX: 25.4 / 96.0,
}


@dataclass(frozen=True)
class Length:
    """A parsed length before resolution against the paper."""

    value: float
    unit: Unit

    def to_mm(self, content_height_mm: float, line_pitch_mm: float) -> float:
        """Resolve the length to millimeters.

        ``content_height_mm`` is the content box height for ``%``.
        ``line_pitch_mm`` is one text line pitch for ``ln``.
        """
        if self.unit is Unit.PERCENT:
            return content_height_mm * self.value / 100.0
        if self.unit is Unit.LINE:
            return line_pitch_mm * self.value
        return self.value * MM_PER_UNIT[self.unit]


def parse_length(text: str) -> Length | None:
    """Parse a length token, with or without the square brackets.

    A number uses the dot or the comma as its decimal separator. The unit is
    case-insensitive. An invalid, signed, or unknown unit returns ``None``.
    """
    value = text.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    match = _INNER_RE.fullmatch(value)
    if match is None:
        return None
    number = match.group("value").replace(",", ".")
    return Length(value=float(number), unit=Unit(match.group("unit").lower()))


__all__ = ["GAP_RE", "MM_PER_UNIT", "Length", "Unit", "parse_length"]
