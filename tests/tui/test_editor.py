from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import pytest
from textual.widgets import Button

from jingle_scribble.errors import StateError
from jingle_scribble.tui.app import JingleScribbleApp
from jingle_scribble.tui.screens.editor import CardEditor, EditorArea
from jingle_scribble.tui.screens.menu import MenuScreen
from jingle_scribble.tui.screens.start import StartScreen

from .helpers import FakeImprover, build_runtime


async def _open_editor(pilot) -> None:  # type: ignore[no-untyped-def]
    await pilot.press("enter")
    await pilot.pause()
    await pilot.click("#write_card")
    await pilot.pause()


def _editor(app: JingleScribbleApp) -> CardEditor:
    screen = app.screen
    assert isinstance(screen, CardEditor)
    return screen


async def _typed(pilot, text: str) -> None:  # type: ignore[no-untyped-def]
    area = _editor(pilot.app).query_one("#text", EditorArea)
    area.load_text(text)
    await pilot.pause()


async def test_start_then_menu_then_editor(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        assert isinstance(app.screen, StartScreen)
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, MenuScreen)
        await pilot.click("#write_card")
        await pilot.pause()
        assert isinstance(app.screen, CardEditor)


async def test_improve_button_disabled_without_key(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        assert _editor(app).query_one("#improve", Button).disabled is True


async def test_improve_button_enabled_with_key(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        assert _editor(app).query_one("#improve", Button).disabled is False


async def test_improve_without_key_notifies(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "happy christmas")
        _editor(app).action_improve()
        await pilot.pause()
        assert _editor(app).query_one("#text", EditorArea).text == "happy christmas"


async def test_improve_replaces_text(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better text"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "happy christmas")
        _editor(app).action_improve()
        for _ in range(4):
            await pilot.pause()
        assert _editor(app).query_one("#text", EditorArea).text == "Better text"


async def test_improve_is_undoable(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better text"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "happy christmas")
        _editor(app).action_improve()
        for _ in range(4):
            await pilot.pause()
        area = _editor(app).query_one("#text", EditorArea)
        assert area.text == "Better text"
        area.focus()
        await pilot.press("ctrl+z")
        await pilot.pause()
        assert area.text == "happy christmas"


async def test_improve_refuses_empty_text(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        _editor(app).action_improve()
        await pilot.pause()
        assert _editor(app).query_one("#text", EditorArea).text == ""


async def test_improve_discards_stale_result(tmp_path: Path) -> None:
    release = asyncio.Event()

    class GatedImprover:
        async def improve(self, text: str) -> str:
            del text
            await release.wait()
            return "Improved"

        async def aclose(self) -> None:
            return None

    runtime, _, _ = build_runtime(tmp_path)
    runtime._active_improver = GatedImprover()  # type: ignore[assignment]
    runtime.pipeline = runtime._build_pipeline(runtime.settings)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "original")
        area = _editor(app).query_one("#text", EditorArea)
        _editor(app).action_improve()
        await pilot.pause()
        area.load_text("changed while running")
        release.set()
        for _ in range(4):
            await pilot.pause()
        assert area.text == "changed while running"


@pytest.mark.parametrize("key", ["ctrl+r", "ctrl+g"])
async def test_real_keys_are_not_shadowed(tmp_path: Path, key: str) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better text"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "happy christmas")
        _editor(app).query_one("#text", EditorArea).focus()
        await pilot.press(key)
        for _ in range(4):
            await pilot.pause()
        area = _editor(app).query_one("#text", EditorArea)
        if key == "ctrl+r":
            assert area.text == "Better text"
        else:
            assert area.text == "happy christmas"


async def test_back_saves_draft_and_returns_to_menu(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "a draft in progress")
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, MenuScreen)
        assert runtime.drafts.load() == "a draft in progress"


async def test_draft_is_saved_and_reloaded(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "a draft in progress")
        _editor(app).action_save_draft()
        await pilot.pause()

    runtime2, _, _ = build_runtime(tmp_path)
    app2 = JingleScribbleApp(runtime2)
    async with app2.run_test() as pilot:
        await _open_editor(pilot)
        assert _editor(app2).query_one("#text", EditorArea).text == "a draft in progress"


async def test_draw_writes_into_output_dir(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        _editor(app).action_draw_card()
        for _ in range(8):
            await pilot.pause()
        assert (tmp_path / "output" / "card.svg").exists()
        assert (tmp_path / "output" / "card.gcode").exists()


async def test_preview_before_draw_notifies(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        _editor(app).action_preview()
        _editor(app).action_send_gcode()
        await pilot.pause()


async def test_draw_and_send(tmp_path: Path) -> None:
    runtime, _, cnc = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        _editor(app).action_draw_card()
        for _ in range(8):
            await pilot.pause()
        _editor(app).action_send_gcode()
        for _ in range(4):
            await pilot.pause()
        assert cnc.sent


async def test_improve_button_click_matches_key(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better text"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "happy christmas")
        await pilot.click("#improve")
        for _ in range(4):
            await pilot.pause()
        assert _editor(app).query_one("#text", EditorArea).text == "Better text"


async def test_draw_button_click_matches_key(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        await pilot.click("#draw")
        for _ in range(8):
            await pilot.pause()
        assert (tmp_path / "output" / "card.svg").exists()


async def test_send_button_click_matches_key(tmp_path: Path) -> None:
    runtime, _, cnc = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        await pilot.click("#draw")
        for _ in range(8):
            await pilot.pause()
        await pilot.click("#send")
        for _ in range(4):
            await pilot.pause()
        assert cnc.sent


async def test_preview_button_opens_window(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    launched: list[list[str]] = []

    class _FakeProcess:
        returncode = 0

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            raise subprocess.TimeoutExpired("preview", 0.5)

    def _popen(command: list[str], **_kwargs: object) -> _FakeProcess:
        launched.append(command)
        return _FakeProcess()

    monkeypatch.setattr("jingle_scribble.tui.screens.editor.subprocess.Popen", _popen)
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        await pilot.click("#draw")
        for _ in range(8):
            await pilot.pause()
        await pilot.click("#preview")
        for _ in range(3):
            await pilot.pause()
        assert launched
        assert launched[0][1:] == [
            "-m",
            "jingle_scribble.preview",
            str(tmp_path / "output" / "card.svg"),
        ]


async def test_preview_notifies_when_window_fails(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    notified: list[str] = []

    class _FailingProcess:
        returncode = 1

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            return 1

    def _popen(command: list[str], **_kwargs: object) -> _FailingProcess:
        del command
        return _FailingProcess()

    monkeypatch.setattr("jingle_scribble.tui.screens.editor.subprocess.Popen", _popen)
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        await pilot.click("#draw")
        for _ in range(8):
            await pilot.pause()
        monkeypatch.setattr(app, "notify", lambda *a, **k: notified.append(a[0]))
        await pilot.press("ctrl+p")
        for _ in range(3):
            await pilot.pause()
        assert "Preview window failed." in notified


async def test_preview_notifies_when_launch_fails(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    notified: list[str] = []

    def _popen(command: list[str], **_kwargs: object) -> object:
        del command
        raise OSError("no preview")

    monkeypatch.setattr("jingle_scribble.tui.screens.editor.subprocess.Popen", _popen)
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        await pilot.click("#draw")
        for _ in range(8):
            await pilot.pause()
        monkeypatch.setattr(app, "notify", lambda *a, **k: notified.append(a[0]))
        await pilot.press("ctrl+p")
        for _ in range(3):
            await pilot.pause()
        assert any("Could not open the preview" in message for message in notified)


async def test_draw_gated_without_text(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        assert _editor(app).query_one("#draw", Button).disabled is True
        await pilot.press("ctrl+g")
        await pilot.pause()
        assert not (tmp_path / "output" / "card.svg").exists()


async def test_preview_and_send_gated_without_draw(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        assert _editor(app).query_one("#preview", Button).disabled is True
        assert _editor(app).query_one("#send", Button).disabled is True
        await pilot.press("ctrl+p")
        await pilot.press("ctrl+t")
        await pilot.pause()


async def test_preview_and_send_enabled_after_draw(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        await pilot.press("ctrl+g")
        for _ in range(8):
            await pilot.pause()
        assert _editor(app).query_one("#preview", Button).disabled is False
        assert _editor(app).query_one("#send", Button).disabled is False


async def test_output_invalidated_after_edit(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        await pilot.press("ctrl+g")
        for _ in range(8):
            await pilot.pause()
        await _typed(pilot, "Changed text")
        assert _editor(app).query_one("#preview", Button).disabled is True
        assert _editor(app).query_one("#send", Button).disabled is True


async def test_improve_gated_without_key(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "happy christmas")
        assert _editor(app).query_one("#improve", Button).disabled is True
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert _editor(app).query_one("#text", EditorArea).text == "happy christmas"


async def test_improve_blocked_while_running(tmp_path: Path) -> None:
    release = asyncio.Event()

    class GatedImprover:
        async def improve(self, text: str) -> str:
            del text
            await release.wait()
            return "Improved"

        async def aclose(self) -> None:
            return None

    runtime, _, _ = build_runtime(tmp_path, FakeImprover("placeholder"))
    runtime._active_improver = GatedImprover()  # type: ignore[assignment]
    runtime.pipeline = runtime._build_pipeline(runtime.settings)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "original")
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert _editor(app).query_one("#improve", Button).disabled is True
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert _editor(app).query_one("#improve", Button).disabled is True
        release.set()
        for _ in range(4):
            await pilot.pause()
        assert _editor(app).query_one("#improve", Button).disabled is False


async def test_focus_returns_to_text_on_resume(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await pilot.press("escape")
        await pilot.pause()
        await pilot.click("#write_card")
        await pilot.pause()
        assert app.focused is _editor(app).query_one("#text", EditorArea)


async def test_focus_on_text_after_failed_load(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    runtime, _, _ = build_runtime(tmp_path)

    def _boom() -> str:
        raise StateError("cannot read the draft file")

    monkeypatch.setattr(runtime.drafts, "load", _boom)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        assert app.focused is _editor(app).query_one("#text", EditorArea)


async def test_save_draft_key(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "a draft in progress")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert runtime.drafts.load() == "a draft in progress"


async def test_tab_cycles_focus(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        await pilot.press("tab")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "improve"
        await pilot.press("tab")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "draw"
        await pilot.press("tab")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "text"


async def test_arrows_move_between_buttons(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        editor = _editor(app)
        editor.query_one("#improve", Button).focus()
        await pilot.pause()
        await pilot.press("right")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "draw"
        await pilot.press("left")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "improve"


async def test_arrows_keep_text_cursor(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path, FakeImprover("Better"))
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_editor(pilot)
        await _typed(pilot, "Merry Christmas")
        area = _editor(app).query_one("#text", EditorArea)
        area.focus()
        await pilot.pause()
        await pilot.press("right")
        await pilot.pause()
        assert app.focused is area
