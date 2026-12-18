from __future__ import annotations

from pathlib import Path

import pytest
from textual.widgets import Button, Input

from jingle_scribble.tui.app import JingleScribbleApp
from jingle_scribble.tui.screens.editor import CardEditor

from .test_flows import build_services


async def _open_editor(pilot) -> None:  # type: ignore[no-untyped-def]
    await pilot.press("enter")
    await pilot.pause()
    pilot.app.screen.query_one("#single_card", Button).press()
    await pilot.pause()
    pilot.app.screen.query_one("#recipient", Input).value = "Anna"
    pilot.app.screen.query_one("#generate_card", Button).press()
    await pilot.pause()
    await pilot.pause()


def _editor(app: JingleScribbleApp) -> CardEditor:
    screen = app.screen
    assert isinstance(screen, CardEditor)
    return screen


async def test_editor_preview_before_draw(tmp_path: Path) -> None:
    services, _, _ = build_services(tmp_path)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        editor = _editor(app)
        editor.action_preview()
        editor.action_send_gcode()
        editor.action_save_message()
        await pilot.pause()


async def test_editor_draw_and_send(tmp_path: Path) -> None:
    services, _, cnc = build_services(tmp_path)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        editor = _editor(app)
        editor.action_draw_card()
        for _ in range(6):
            await pilot.pause()
        editor.action_send_gcode()
        for _ in range(4):
            await pilot.pause()
        assert cnc.sent


async def test_editor_close_returns(tmp_path: Path) -> None:
    services, _, _ = build_services(tmp_path)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        _editor(app).action_close_editor()
        await pilot.pause()
        assert type(app.screen).__name__ == "CardForm"


async def test_login_button_authorizes(tmp_path: Path) -> None:
    services, _, _ = build_services(tmp_path, has_auth=False)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        app.screen.query_one("#google_cards", Button).press()
        await pilot.pause()
        await pilot.pause()
        assert type(app.screen).__name__ == "LoginScreen"
        app.screen.query_one("#google_login", Button).press()
        for _ in range(4):
            await pilot.pause()
        assert services.auth.has_credentials()


@pytest.mark.parametrize("key", ["ctrl+p", "ctrl+t", "ctrl+s"])
async def test_editor_bindings_do_not_crash(tmp_path: Path, key: str) -> None:
    services, _, _ = build_services(tmp_path)
    app = JingleScribbleApp(services)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await pilot.press(key)
        await pilot.pause()
