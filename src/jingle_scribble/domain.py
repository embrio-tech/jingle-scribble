"""Typed domain models shared by the pipeline, TUI, and integrations."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class Language(StrEnum):
    """Supported card languages."""

    ENGLISH = "english"
    GERMAN = "german"
    ITALIAN = "italian"
    FRENCH = "french"

    @classmethod
    def from_sheet(cls, value: str) -> Language:
        """Parse a sheet or form value, such as ``english`` or ``English``."""
        normalized = value.strip().lower()
        for member in cls:
            if member.value == normalized:
                return member
        raise ValueError(f"unknown language {value!r}")

    @property
    def display_name(self) -> str:
        """Return the human readable language name."""
        return self.value.capitalize()


class Tone(StrEnum):
    """Supported card tones."""

    INFORMAL = "informal"
    FORMAL = "formal"

    @classmethod
    def from_sheet(cls, value: str) -> Tone:
        """Parse a sheet or form value, such as ``informal`` or ``Informal``."""
        normalized = value.strip().lower()
        for member in cls:
            if member.value == normalized:
                return member
        raise ValueError(f"unknown tone {value!r}")

    @property
    def display_name(self) -> str:
        """Return the human readable tone name."""
        return self.value.capitalize()


class CardRequest(BaseModel):
    """A request to write one card."""

    recipient: str = Field(min_length=1)
    context: str = ""
    language: Language = Language.ENGLISH
    tone: Tone = Tone.INFORMAL

    @field_validator("recipient", "context", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class CardContent(BaseModel):
    """Generated card text with the lines ready to draw."""

    text: str
    lines: list[str]
    language: Language
    tone: Tone

    @property
    def word_count(self) -> int:
        """Return the number of words in the text."""
        return len(self.text.split())


class PaperSpec(BaseModel):
    """Paper and layout dimensions in millimeters."""

    width: float = 105.0
    height: float = 140.0
    margin: float = 16.0
    chars_per_line: int = 50
    line_spacing: float = 1.0
    par_spacing: float = 0.5


__all__ = ["CardContent", "CardRequest", "Language", "PaperSpec", "Tone"]
