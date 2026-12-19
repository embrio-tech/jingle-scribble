"""Typed domain models shared by the pipeline and the TUI."""

from __future__ import annotations

from pydantic import BaseModel, Field

from .handwriting.alphabet import MAX_CHAR_LEN
from .text.tokens import CardItem  # noqa: TC001


class CardContent(BaseModel):
    """Card text with the lines and block items ready to draw."""

    text: str
    lines: list[str]
    items: list[CardItem] = Field(default_factory=list)

    @property
    def word_count(self) -> int:
        """Return the number of words in the text."""
        return len(self.text.split())


class PaperSpec(BaseModel):
    """Physical paper settings in millimeters."""

    width: float = Field(default=105.0, gt=0.0)
    height: float = Field(default=140.0, gt=0.0)
    margin: float = Field(default=16.0, ge=0.0)
    chars_per_line: int = Field(default=50, ge=1, le=MAX_CHAR_LEN)


__all__ = ["CardContent", "PaperSpec"]
