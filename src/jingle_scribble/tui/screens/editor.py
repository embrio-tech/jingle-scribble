"""The card editor screen."""

from __future__ import annotations

import webbrowser
from pathlib import Path

from textual import work
from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Footer, Header, TextArea

from ...domain import CardRequest
from ...errors import JingleScribbleError
from ..services import app_services


class EditorArea(TextArea):
    """The editable card text area."""


class CardEditor(Screen[None]):
    """Edit, draw, preview, and send one card."""

    BINDINGS = [
        ("escape", "close_editor", "Back"),
        ("ctrl+w", "regenerate", "Re-write card"),
        ("ctrl+s", "save_message", "Save card"),
        ("ctrl+g", "draw_card", "Draw card"),
        ("ctrl+p", "preview", "Preview SVG"),
        ("ctrl+t", "send_gcode", "Transfer GCODE"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._request: CardRequest | None = None
        self._row_id: int | None = None
        self._svg_path: Path | None = None
        self._gcode_path: Path | None = None

    def set_request(self, request: CardRequest, row_id: int | None = None) -> None:
        """Set the request and optional sheet row id for this card."""
        self._request = request
        self._row_id = row_id

    def compose(self) -> ComposeResult:
        yield Header()
        yield EditorArea(id="text")
        yield Footer()

    def on_screen_resume(self) -> None:
        if self._request is not None:
            self.action_regenerate()

    @property
    def _text_area(self) -> EditorArea:
        return self.query_one("#text", EditorArea)

    def action_regenerate(self) -> None:
        """Generate fresh card text in a worker."""
        if self._request is None:
            return
        self._generate_text(self._request)

    @work(exclusive=True, group="text")
    async def _generate_text(self, request: CardRequest) -> None:
        try:
            content = await app_services(self).pipeline.generate_text(request)
        except JingleScribbleError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        self._text_area.load_text(content.text)

    def action_draw_card(self) -> None:
        """Draw the current text into SVG and GCODE in a thread worker."""
        self._draw(self._text_area.text)

    @work(exclusive=True, thread=True, group="draw")
    def _draw(self, text: str) -> None:
        request = self._request
        try:
            result = app_services(self).pipeline.render_text(
                text,
                language=request.language if request else None,
                tone=request.tone if request else None,
            )
        except JingleScribbleError as error:
            self.app.call_from_thread(self.app.notify, str(error), severity="error")
            return
        self._svg_path = result.svg_path
        self._gcode_path = result.gcode_path
        self.app.call_from_thread(self.app.notify, "Card drawn.", timeout=5)

    def action_preview(self) -> None:
        """Open the drawn SVG in the default browser."""
        if self._svg_path is None or not self._svg_path.exists():
            self.app.notify("Draw the card first.", severity="error", timeout=10)
            return
        webbrowser.open(self._svg_path.absolute().as_uri())

    def action_send_gcode(self) -> None:
        """Send the drawn GCODE to the plotter in a worker."""
        if self._gcode_path is None or not self._gcode_path.exists():
            self.app.notify("Draw the card first.", severity="error", timeout=10)
            return
        self._send(self._gcode_path)

    @work(exclusive=True, group="send")
    async def _send(self, path: Path) -> None:
        try:
            gcode = await _read_text(path)
            await app_services(self).cnc.send(gcode)
        except JingleScribbleError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        self.app.notify("GCODE sent.", timeout=5)

    def action_save_message(self) -> None:
        """Save the text to the spreadsheet row, when one is set."""
        if self._row_id is None:
            self.app.notify("This card is not linked to a sheet row.", timeout=10)
            return
        self._save(self._row_id, self._text_area.text)

    @work(exclusive=True, group="save")
    async def _save(self, row_id: int, text: str) -> None:
        try:
            sheets = app_services(self).sheets_factory()
            await sheets.save_text(row_id, text)
        except JingleScribbleError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        self.app.notify("Card saved.", timeout=5)

    def action_close_editor(self) -> None:
        """Clear state and return to the previous screen."""
        self._request = None
        self._row_id = None
        self._svg_path = None
        self._gcode_path = None
        self.app.pop_screen()


async def _read_text(path: Path) -> str:
    import asyncio

    return await asyncio.to_thread(path.read_text, "utf-8")
