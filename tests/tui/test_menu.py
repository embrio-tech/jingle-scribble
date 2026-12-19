from __future__ import annotations

from pathlib import Path

from textual.widgets import Button, Input, Static

from jingle_scribble.tui.app import JingleScribbleApp
from jingle_scribble.tui.screens.editor import CardEditor
from jingle_scribble.tui.screens.menu import MenuBody, MenuScreen
from jingle_scribble.tui.screens.settings import SettingsBody, SettingsScreen

from .helpers import build_runtime


async def _open_menu(pilot) -> None:  # type: ignore[no-untyped-def]
    await pilot.press("enter")
    await pilot.pause()


def _menu(app: JingleScribbleApp) -> MenuScreen:
    screen = app.screen
    assert isinstance(screen, MenuScreen)
    return screen


async def test_write_key_opens_editor(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_menu(pilot)
        await pilot.press("w")
        await pilot.pause()
        assert isinstance(app.screen, CardEditor)


async def test_write_button_opens_editor(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_menu(pilot)
        await pilot.click("#write_card")
        await pilot.pause()
        assert isinstance(app.screen, CardEditor)


async def test_settings_key_opens_settings(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_menu(pilot)
        await pilot.press("s")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen)


async def test_first_button_focused_on_return(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_menu(pilot)
        await pilot.press("s")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert app.focused is _menu(app).query_one("#write_card", Button)


async def test_status_refreshes_after_settings_save(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test(size=(120, 60)) as pilot:
        await _open_menu(pilot)
        status = _menu(app).query_one("#status", Static)
        assert "not configured" in _render_text(status)
        await pilot.click("#settings")
        await pilot.pause()
        body = app.screen.query_one(SettingsBody)
        body.query_one("#openrouter-api_key", Input).value = "sk-test"
        await pilot.click("#save")
        for _ in range(6):
            await pilot.pause()
        status = _menu(app).query_one("#status", Static)
        assert "configured" in _render_text(status)


def _render_text(widget: Static) -> str:
    rendered = widget.render()
    return getattr(rendered, "plain", str(rendered))


async def test_quit_button_exits(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_menu(pilot)
        await pilot.press("q")
        await pilot.pause()


async def test_status_on_mount(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_menu(pilot)
        body = _menu(app).query_one(MenuBody)
        assert "OpenRouter" in _render_text(body.query_one("#status", Static))


async def test_arrows_move_between_buttons(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_menu(pilot)
        assert getattr(app.focused, "id", None) == "write_card"
        await pilot.press("down")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "settings"
        await pilot.press("down")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "quit"
        await pilot.press("up")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "settings"
