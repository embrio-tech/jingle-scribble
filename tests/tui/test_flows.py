from __future__ import annotations

from pathlib import Path

from jingle_scribble.tui.app import JingleScribbleApp
from jingle_scribble.tui.screens.editor import CardEditor
from jingle_scribble.tui.screens.menu import MenuScreen
from jingle_scribble.tui.screens.settings import SettingsScreen
from jingle_scribble.tui.screens.start import StartScreen

from .helpers import build_runtime


async def test_start_then_menu(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        assert isinstance(app.screen, StartScreen)
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, MenuScreen)


async def test_menu_to_editor(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#write_card")
        await pilot.pause()
        assert isinstance(app.screen, CardEditor)


async def test_menu_to_settings_and_back(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#settings")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, MenuScreen)


async def test_quit_button_exits(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#quit")
        await pilot.pause()


async def test_quit_key_exits_from_start(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        assert isinstance(app.screen, StartScreen)
        await pilot.press("q")
        await pilot.pause()


async def test_quit_key_exits_from_menu(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, MenuScreen)
        await pilot.press("q")
        await pilot.pause()
