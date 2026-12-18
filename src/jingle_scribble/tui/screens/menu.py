"""The main menu screen."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Label


class MenuBody(Container):
    """The menu body with the entry points."""

    BORDER_TITLE = "MENU"

    def compose(self) -> ComposeResult:
        yield Label("Hey, what are we doing today?")
        yield Button("Write a single card", variant="success", id="single_card")
        yield Button("Print cards from Google Sheets", variant="success", id="google_cards")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "single_card":
            await self.app.push_screen("form")
        elif event.button.id == "google_cards":
            await self.app.push_screen("table")


class MenuScreen(Screen[None]):
    """The menu screen."""

    BINDINGS = [("q", "quit_app", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield MenuBody()
        yield Footer()

    def action_quit_app(self) -> None:
        self.app.exit()
