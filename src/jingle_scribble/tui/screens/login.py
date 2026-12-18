"""The Google sign-in screen."""

from __future__ import annotations

from textual import work
from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Button, Footer, Header

from ...errors import JingleScribbleError
from ..services import app_services


class LoginBody(Container):
    """The login body with the sign-in button."""

    BORDER_TITLE = "LOGIN"

    def compose(self) -> ComposeResult:
        yield Button("Sign in with Google", variant="success", id="google_login")


class LoginScreen(Screen[None]):
    """Sign in to Google and return when done."""

    BINDINGS = [("escape", "go_back", "Back")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield LoginBody()
        yield Footer()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id != "google_login":
            return
        self._authenticate()

    @work(exclusive=True, thread=True)
    def _authenticate(self) -> None:
        services = app_services(self)
        if services.auth.has_credentials():
            self.app.call_from_thread(self.app.pop_screen)
            return
        try:
            services.auth.authorize()
        except JingleScribbleError as error:
            self.app.call_from_thread(self.app.notify, str(error), severity="error")
            return
        self.app.call_from_thread(self.app.pop_screen)

    async def action_go_back(self) -> None:
        await self.app.pop_screen()
