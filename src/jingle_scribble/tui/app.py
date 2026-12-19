"""The Jingle Scribble Textual application."""

from __future__ import annotations

from textual.app import App

from ..runtime import AppRuntime
from .screens.editor import CardEditor
from .screens.menu import MenuScreen
from .screens.settings import SettingsScreen
from .screens.start import StartScreen


class JingleScribbleApp(App[None]):
    """Textual application for generating handwritten cards."""

    TITLE = "Jingle Scribble"
    SUB_TITLE = "powered by EMBRIO.tech"
    ENABLE_COMMAND_PALETTE = False
    CSS_PATH = "app.tcss"

    def __init__(self, runtime: AppRuntime) -> None:
        super().__init__()
        self.runtime = runtime

    def on_mount(self) -> None:
        self.install_screen(StartScreen(), name="start")
        self.install_screen(MenuScreen(), name="menu")
        self.install_screen(CardEditor(), name="editor")
        self.install_screen(SettingsScreen(), name="settings")
        self.push_screen("start")

    async def on_unmount(self) -> None:
        """Release integration clients when the app closes."""
        await self.runtime.aclose()


__all__ = ["JingleScribbleApp"]
