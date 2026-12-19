"""The main menu screen."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static

from ...runtime import app_runtime
from ..navigation import ArrowFocusMixin


class MenuBody(Container):
    """The menu body with the entry points and the status line."""

    BORDER_TITLE = "MENU"

    def compose(self) -> ComposeResult:
        yield Static("", id="status", classes="center")
        yield Button("Write a card", variant="success", id="write_card")
        yield Button("Settings", id="settings")
        yield Button("Quit", variant="error", id="quit")

    def refresh_status(self) -> None:
        """Update the OpenRouter status line."""
        runtime = app_runtime(self)
        configured = runtime.settings.openrouter.enabled
        label = "configured" if configured else "not configured (Improve off)"
        self.query_one("#status", Static).update(f"OpenRouter: {label}")


class MenuScreen(ArrowFocusMixin, Screen[None]):
    """The menu screen."""

    BINDINGS = [
        ("up", "focus_previous_button", "Previous"),
        ("down", "focus_next_button", "Next"),
        ("w", "write_card", "Write a card"),
        ("s", "settings", "Settings"),
        ("q", "quit_app", "Quit"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        yield MenuBody()
        yield Footer()

    def on_mount(self) -> None:
        self.query_one(MenuBody).refresh_status()

    def on_screen_resume(self) -> None:
        """Refresh the status line when the menu returns."""
        bodies = self.query(MenuBody)
        if not bodies:
            return
        body = bodies.first(MenuBody)
        body.refresh_status()
        buttons = body.query(Button)
        if buttons:
            buttons.first(Button).focus()

    @on(Button.Pressed, "#write_card")
    async def _press_write_card(self) -> None:
        await self.run_action("write_card")

    @on(Button.Pressed, "#settings")
    async def _press_settings(self) -> None:
        await self.run_action("settings")

    @on(Button.Pressed, "#quit")
    async def _press_quit(self) -> None:
        await self.run_action("quit_app")

    def action_write_card(self) -> None:
        """Open the card editor."""
        self.app.push_screen("editor")

    def action_settings(self) -> None:
        """Open the settings screen."""
        self.app.push_screen("settings")

    def action_quit_app(self) -> None:
        """Quit the application."""
        self.app.exit()


__all__ = ["MenuBody", "MenuScreen"]
