"""The Jingle Scribble Textual application."""

from __future__ import annotations

from textual.app import App

from .screens.editor import CardEditor
from .screens.form import CardForm
from .screens.login import LoginScreen
from .screens.menu import MenuScreen
from .screens.start import StartScreen
from .screens.table import CardTable
from .services import Services


class JingleScribbleApp(App[None]):
    """Textual application for generating handwritten cards."""

    TITLE = "Jingle Scribble"
    SUB_TITLE = "powered by EMBRIO.tech"
    ENABLE_COMMAND_PALETTE = False
    CSS_PATH = "app.tcss"

    def __init__(self, services: Services) -> None:
        super().__init__()
        self.services = services

    def on_mount(self) -> None:
        self.install_screen(StartScreen(), name="start")
        self.install_screen(MenuScreen(), name="menu")
        self.install_screen(CardForm(), name="form")
        self.install_screen(CardEditor(), name="editor")
        self.install_screen(CardTable(), name="table")
        self.install_screen(LoginScreen(), name="login")
        self.push_screen("start")

    def notify_error(self, message: str) -> None:
        """Show an error notification with a consistent style."""
        self.notify(message, severity="error", timeout=10)


__all__ = ["JingleScribbleApp"]
