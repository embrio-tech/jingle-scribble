"""Services injected into the TUI so screens hold no global state."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from ..integrations.google_auth import GoogleAuth
from ..pipeline import CardPipeline
from ..settings import Settings

if TYPE_CHECKING:
    from ..integrations.sheets import RecipientRow


class CncSender(Protocol):
    """Protocol for sending GCODE to the plotter."""

    async def send(self, gcode: str) -> dict[str, object]: ...

    async def aclose(self) -> None: ...


class SheetsReader(Protocol):
    """Protocol for reading and writing recipient rows."""

    async def list_recipients(self) -> list[list[str]]: ...

    async def get_recipient(self, row_id: int) -> RecipientRow: ...

    async def save_text(self, row_id: int, text: str) -> None: ...


class SheetsFactory(Protocol):
    """Build a sheets client once credentials exist."""

    def __call__(self) -> SheetsReader: ...


@dataclass
class Services:
    """The collaborators a screen may use."""

    settings: Settings
    pipeline: CardPipeline
    auth: GoogleAuth
    cnc: CncSender
    sheets_factory: SheetsFactory


def app_services(screen: object) -> Services:
    """Return the services of the app that owns a screen.

    Textual types ``Screen.app`` as a generic ``App``, so this helper narrows
    it to the concrete application that carries a ``Services`` instance.
    """
    from .app import JingleScribbleApp

    app = getattr(screen, "app", None)
    if not isinstance(app, JingleScribbleApp):
        raise TypeError("screen is not attached to a JingleScribbleApp")
    return app.services


__all__ = ["CncSender", "Services", "SheetsFactory", "SheetsReader", "app_services"]
