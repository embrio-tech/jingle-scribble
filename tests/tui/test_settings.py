from __future__ import annotations

from pathlib import Path

from textual.widgets import Button, Input, Select

from jingle_scribble.tui.app import JingleScribbleApp
from jingle_scribble.tui.screens.menu import MenuScreen
from jingle_scribble.tui.screens.settings import SettingsBody, SettingsScreen

from .helpers import build_runtime


async def _open_settings(pilot) -> None:  # type: ignore[no-untyped-def]
    await pilot.press("enter")
    await pilot.pause()
    await pilot.click("#settings")
    await pilot.pause()


def _body(app: JingleScribbleApp) -> SettingsBody:
    screen = app.screen
    assert isinstance(screen, SettingsScreen)
    return screen.query_one(SettingsBody)


def _screen(app: JingleScribbleApp) -> SettingsScreen:
    screen = app.screen
    assert isinstance(screen, SettingsScreen)
    return screen


async def test_prefill_from_defaults(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        assert body.query_one("#openrouter-model", Input).value == "deepseek/deepseek-v4.1-flash"
        assert body.query_one("#paper-chars_per_line", Input).value == "50"
        assert body.query_one("#handwriting-device", Select).value == "cpu"
        assert body.query_one("#layout-embellishment_height", Input).value == "12.0"
        assert body.query_one("#layout-v_align", Select).value == "center"
        assert body.query_one("#layout-scale", Select).value == "fit_box"
        assert body.query_one("#layout-max_line_height_mm", Input).value == "0.0"
        assert body.query_one("#layout-heading_scale", Input).value == "1.5"
        assert body.query_one("#openrouter-sketch_model", Input).value == ""
        assert body.query_one("#openrouter-sketch_max_tokens", Input).value == "4000"
        assert body.query_one("#plotter-feed_scale", Input).value == "1584.0"
        assert body.query_one("#plotter-min_feed_rate", Input).value == "100"
        assert body.query_one("#plotter-max_feed_rate", Input).value == "2000"
        assert body.query_one("#plotter-pen_up", Input).value == "0.0"
        assert body.query_one("#plotter-pen_down", Input).value == "5.0"
        assert body.query_one("#cnc-sender", Select).value == "cncjs"
        assert body.query_one("#ugs-url", Input).value == "http://ugs.iot.local:8080"
        assert body.query_one("#ugs-timeout", Input).value == "30.0"


async def test_save_pen_down_round_trip(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#plotter-pen_up", Input).value = "0.5"
        body.query_one("#plotter-pen_down", Input).value = "7.5"
        _screen(app).action_save()
        for _ in range(6):
            await pilot.pause()
        assert runtime.settings.plotter.pen_up == 0.5
        assert runtime.settings.plotter.pen_down == 7.5


async def test_save_sender_and_ugs_round_trip(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#cnc-sender", Select).value = "ugs"
        body.query_one("#ugs-url", Input).value = "http://pendant.local:8080"
        body.query_one("#ugs-timeout", Input).value = "12.5"
        _screen(app).action_save()
        for _ in range(6):
            await pilot.pause()
        assert runtime.settings.sender == "ugs"
        assert runtime.settings.ugs.url == "http://pendant.local:8080"
        assert runtime.settings.ugs.timeout == 12.5


async def test_save_layout_widgets_round_trip(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#layout-v_align", Select).value = "bottom"
        body.query_one("#layout-scale", Select).value = "fit_width"
        body.query_one("#layout-max_line_height_mm", Input).value = "6.5"
        body.query_one("#layout-heading_scale", Input).value = "2.0"
        _screen(app).action_save()
        for _ in range(6):
            await pilot.pause()
        assert runtime.settings.layout.v_align == "bottom"
        assert runtime.settings.layout.scale == "fit_width"
        assert runtime.settings.layout.max_line_height_mm == 6.5
        assert runtime.settings.layout.heading_scale == 2.0


async def test_prefill_migrates_legacy_draw_speed(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    runtime.config_store.save({"plotter": {"draw_speed": 1234}})
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        assert body.query_one("#plotter-feed_scale", Input).value == "1584.0"
        assert body.query_one("#plotter-min_feed_rate", Input).value == "100"
        assert body.query_one("#plotter-max_feed_rate", Input).value == "1234"


async def test_prefill_migrates_legacy_spacing(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    runtime.config_store.save({"handwriting": {"line_spacing": 1.6, "par_spacing": 0.4}})
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        assert body.query_one("#layout-line_spacing", Input).value == "1.6"
        assert body.query_one("#layout-par_spacing", Input).value == "0.4"


async def test_save_clears_the_handwriting_seed(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    runtime.config_store.save({"handwriting": {"seed": 7}})
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        assert body.query_one("#handwriting-seed", Input).value == "7"
        body.query_one("#handwriting-seed", Input).value = ""
        _screen(app).action_save()
        for _ in range(6):
            await pilot.pause()
        assert runtime.settings.handwriting.seed is None
        saved = runtime.config_store.load()
        handwriting = saved["handwriting"]
        assert isinstance(handwriting, dict)
        assert "seed" not in handwriting


async def test_save_clears_the_output_dir(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    runtime.config_store.save({"output_dir": str(tmp_path / "cards")})
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#output_dir", Input).value = ""
        _screen(app).action_save()
        for _ in range(6):
            await pilot.pause()
        assert runtime.settings.output_dir is None


async def test_save_writes_file_and_reloads(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#paper-width", Input).value = "120"
        _screen(app).action_save()
        for _ in range(6):
            await pilot.pause()
        assert runtime.config_store.path.exists()
        assert runtime.settings.paper.width == 120
        assert isinstance(app.screen, MenuScreen)


async def test_save_api_key_enables_improve(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#openrouter-api_key", Input).value = "sk-test"
        _screen(app).action_save()
        for _ in range(6):
            await pilot.pause()
        assert runtime.settings.openrouter.enabled is True


async def test_invalid_value_shows_error_and_writes_nothing(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#paper-chars_per_line", Input).value = "999"
        _screen(app).action_save()
        for _ in range(4):
            await pilot.pause()
        assert not runtime.config_store.path.exists()
        assert isinstance(app.screen, SettingsScreen)


async def test_unknown_keys_are_kept(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    seed: dict[str, object] = {"custom": {"keep": "me"}, "paper": {"width": 100.0}}
    runtime.config_store.save(seed)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#paper-width", Input).value = "130"
        _screen(app).action_save()
        for _ in range(6):
            await pilot.pause()
        saved = runtime.config_store.load()
        assert saved["custom"] == {"keep": "me"}
        paper = saved["paper"]
        assert isinstance(paper, dict)
        assert paper["width"] == 130


async def test_env_banner_shown(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("JINGLE_PAPER__WIDTH", "111")
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        banner = _body(app).query_one("#env-banner")
        assert banner.display is True


async def test_cancel_discards(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        body = _body(app)
        body.query_one("#paper-width", Input).value = "130"
        _screen(app).action_cancel()
        await pilot.pause()
        assert not runtime.config_store.path.exists()
        assert isinstance(app.screen, MenuScreen)


async def test_save_button_click(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test(size=(120, 60)) as pilot:
        await _open_settings(pilot)
        _body(app).query_one("#paper-width", Input).value = "120"
        await pilot.click("#save")
        for _ in range(6):
            await pilot.pause()
        assert runtime.config_store.path.exists()
        assert runtime.settings.paper.width == 120
        assert isinstance(app.screen, MenuScreen)


async def test_cancel_button_click(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test(size=(120, 60)) as pilot:
        await _open_settings(pilot)
        _body(app).query_one("#paper-width", Input).value = "130"
        await pilot.click("#cancel")
        await pilot.pause()
        assert not runtime.config_store.path.exists()
        assert isinstance(app.screen, MenuScreen)


async def test_enter_in_input_saves(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        field = _body(app).query_one("#paper-width", Input)
        field.focus()
        field.value = "120"
        await pilot.press("enter")
        for _ in range(6):
            await pilot.pause()
        assert runtime.settings.paper.width == 120
        assert isinstance(app.screen, MenuScreen)


async def test_first_input_focused_on_open(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        assert app.focused is _body(app).query_one("#openrouter-api_key", Input)


async def test_cancel_then_reenter_shows_stored_values(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test() as pilot:
        await _open_settings(pilot)
        _body(app).query_one("#paper-width", Input).value = "130"
        await pilot.press("escape")
        await pilot.pause()
        await pilot.click("#settings")
        await pilot.pause()
        assert _body(app).query_one("#paper-width", Input).value != "130"


async def test_arrows_move_between_buttons(tmp_path: Path) -> None:
    runtime, _, _ = build_runtime(tmp_path)
    app = JingleScribbleApp(runtime)
    async with app.run_test(size=(120, 60)) as pilot:
        await _open_settings(pilot)
        _screen(app).query_one("#save", Button).focus()
        await pilot.pause()
        await pilot.press("right")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "cancel"
        await pilot.press("left")
        await pilot.pause()
        assert getattr(app.focused, "id", None) == "save"
