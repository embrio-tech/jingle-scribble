"""The recipient table screen."""

from __future__ import annotations

from textual import work
from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import DataTable, Footer, Header

from ...domain import CardRequest
from ...errors import IntegrationError, JingleScribbleError
from ..services import app_services
from .editor import CardEditor


class RecipientTable(DataTable[object]):
    """Table of recipients read from the spreadsheet."""

    def on_mount(self) -> None:
        self.zebra_stripes = True
        self.cursor_type = "row"


class CardTable(Screen[None]):
    """Show the recipient list and open one card."""

    BINDINGS = [("escape", "go_back", "Back to menu")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield RecipientTable(id="recipients")
        yield Footer()

    def on_screen_resume(self) -> None:
        services = app_services(self)
        if not services.auth.has_credentials():
            self.app.push_screen("login")
            return
        self._load()

    @work(exclusive=True)
    async def _load(self) -> None:
        services = app_services(self)
        try:
            credentials = services.auth.get_credentials()
            if credentials is None:
                self.app.push_screen("login")
                return
            sheets = services.sheets_factory()
            rows = await sheets.list_recipients()
        except JingleScribbleError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        self._fill(rows)

    def _fill(self, rows: list[list[str]]) -> None:
        table = self.query_one("#recipients", RecipientTable)
        table.clear(columns=True)
        if not rows:
            return
        header, *data = rows
        table.add_columns(*header)
        table.add_rows(data)

    async def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        row_id = event.cursor_row + 2
        self._open_row(row_id)

    @work(exclusive=True)
    async def _open_row(self, row_id: int) -> None:
        services = app_services(self)
        try:
            sheets = services.sheets_factory()
            recipient = await sheets.get_recipient(row_id)
        except IntegrationError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        request = CardRequest(
            recipient=recipient.recipient,
            context=recipient.context,
            language=recipient.language,
            tone=recipient.tone,
        )
        editor = self.app.get_screen("editor")
        assert isinstance(editor, CardEditor)
        editor.set_request(request, row_id=row_id)
        await self.app.push_screen("editor")

    async def action_go_back(self) -> None:
        await self.app.pop_screen()
