"""Typed domain errors for Jingle Scribble."""

from __future__ import annotations


class JingleScribbleError(Exception):
    """Base class for every Jingle Scribble error."""


class ConfigError(JingleScribbleError):
    """A required setting is missing or out of range."""


class StateError(JingleScribbleError):
    """Reading or writing local state failed."""


class CardTextError(JingleScribbleError):
    """The language model did not return usable card text."""


class CardOverflowError(JingleScribbleError):
    """The composed card does not fit on the paper."""


class EmbellishmentError(JingleScribbleError):
    """An embellishment asset is missing or invalid."""


class HandwritingError(JingleScribbleError):
    """Handwriting synthesis failed."""


class IntegrationError(JingleScribbleError):
    """A remote integration (CNC) failed."""
