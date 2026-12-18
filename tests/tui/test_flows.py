from __future__ import annotations

from pathlib import Path

import numpy as np
from textual.widgets import Button, Input

from jingle_scribble.domain import CardRequest, Language, Tone
from jingle_scribble.handwriting.synthesizer import HandwritingSpec, StrokeLine
from jingle_scribble.integrations.sheets import RecipientRow
from jingle_scribble.pipeline import CardPipeline
from jingle_scribble.settings import Settings
from jingle_scribble.tui.app import JingleScribbleApp
from jingle_scribble.tui.services import Services


class FakeGenerator:
    async def generate(self, request: CardRequest) -> str:
        del request
        return "Merry Christmas and a happy new year"


class FakeSynthesizer:
    def synthesize(self, lines: list[str], spec: HandwritingSpec) -> list[StrokeLine]:
        del spec
        strokes = []
        for line in lines:
            if not line:
                strokes.append(StrokeLine(coords=np.zeros((0, 3)), text=""))
                continue
            coords = np.array([[0.0, 0.0, 0.0], [5.0, 1.0, 0.0], [10.0, 0.0, 1.0]], dtype=float)
            strokes.append(StrokeLine(coords=coords, text=line))
        return strokes


class FakeAuth:
    def __init__(self, has: bool = True) -> None:
        self._has = has

    def has_credentials(self) -> bool:
        return self._has

    def get_credentials(self) -> object:
        return object() if self._has else None

    def authorize(self) -> object:
        self._has = True
        return object()


class FakeCnc:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send(self, gcode: str) -> dict[str, object]:
        self.sent.append(gcode)
        return {"ok": True}

    async def aclose(self) -> None:
        return None


class FakeSheets:
    def __init__(self, rows: list[list[str]]) -> None:
        self._rows = rows
        self.saved: list[tuple[int, str]] = []

    async def list_recipients(self) -> list[list[str]]:
        return self._rows

    async def get_recipient(self, row_id: int) -> RecipientRow:
        return RecipientRow(
            row_id=row_id,
            first_name="Anna",
            last_name="Muster",
            context="A friend",
            language=Language.ENGLISH,
            tone=Tone.INFORMAL,
            text=None,
        )

    async def save_text(self, row_id: int, text: str) -> None:
        self.saved.append((row_id, text))


def build_services(tmp_path: Path, has_auth: bool = True) -> tuple[Services, FakeSheets, FakeCnc]:
    settings = Settings(output_dir=tmp_path)
    pipeline = CardPipeline(
        settings=settings,
        generator=FakeGenerator(),
        synthesizer=FakeSynthesizer(),  # type: ignore[arg-type]
    )
    sheets = FakeSheets([["First", "Last", "X", "Context", "Language", "Tone", "Text"]])
    cnc = FakeCnc()
    services = Services(
        settings=settings,
        pipeline=pipeline,
        auth=FakeAuth(has_auth),  # type: ignore[arg-type]
        cnc=cnc,
        sheets_factory=lambda: sheets,
    )
    return services, sheets, cnc


async def test_start_then_menu(tmp_path: Path) -> None:
    services, _, _ = build_services(tmp_path)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        assert type(app.screen).__name__ == "StartScreen"
        await pilot.press("enter")
        await pilot.pause()
        assert type(app.screen).__name__ == "MenuScreen"


async def test_menu_to_form(tmp_path: Path) -> None:
    services, _, _ = build_services(tmp_path)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#single_card")
        await pilot.pause()
        assert type(app.screen).__name__ == "CardForm"


async def test_form_generates_and_draws(tmp_path: Path) -> None:
    services, _, _ = build_services(tmp_path)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#single_card")
        await pilot.pause()
        app.screen.query_one("#recipient", Input).value = "Anna"
        app.screen.query_one("#generate_card", Button).press()
        await pilot.pause()
        await pilot.pause()
        assert type(app.screen).__name__ == "CardEditor"


async def test_table_requires_login(tmp_path: Path) -> None:
    services, _, _ = build_services(tmp_path, has_auth=False)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#google_cards")
        await pilot.pause()
        await pilot.pause()
        assert type(app.screen).__name__ == "LoginScreen"


async def test_table_loads_with_auth(tmp_path: Path) -> None:
    services, _, _ = build_services(tmp_path, has_auth=True)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#google_cards")
        await pilot.pause()
        await pilot.pause()
        assert type(app.screen).__name__ == "CardTable"
        table = app.screen.query_one("#recipients")
        assert table is not None
