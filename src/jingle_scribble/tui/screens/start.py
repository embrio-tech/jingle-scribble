"""The start screen."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Footer, Header, Static

LANDING_TEXT = """:::::: [i]Welcome to[/i] ::::::

[b]EMBRIO.tech's[/b]
[b]Jingle Scribble[/b]

[green][yellow]*[/yellow]
 /.\\
 /[red]o[/red]..\\
 /..[red]o[/red]\\
 /.[red]o[/red]..[red]o[/red]\\
 /...[red]o[/red].\\
 /..[red]o[/red]....\\
 ^^^[sandy_brown][_][/sandy_brown]^^^
[/green]"""


class StartBody(Container):
    """The landing body with the hint."""

    BORDER_SUBTITLE = "Press ENTER to start"


class StartScreen(Screen[None]):
    """The landing screen."""

    BINDINGS = [
        ("enter", "start", "Start"),
        ("q", "quit_app", "Quit"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        yield StartBody(Static(LANDING_TEXT, classes="center"))
        yield Footer()

    def action_start(self) -> None:
        self.app.switch_screen("menu")

    def action_quit_app(self) -> None:
        """Quit the application."""
        self.app.exit()
