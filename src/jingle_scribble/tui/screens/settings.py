"""The settings screen: edit every parameter and save to the config file."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from textual import on
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from ...domain import PaperSpec
from ...errors import ConfigError, JingleScribbleError, StateError
from ...paths import config_path, draft_path, home_dir
from ...render.layout import Align, ScaleMode, VAlign
from ...runtime import app_runtime
from ...settings import (
    CncSettings,
    HandwritingSettings,
    LayoutSettings,
    OpenRouterSettings,
    PlotterSettings,
    SenderKind,
    UgsSettings,
    env_overrides,
    migrate_legacy_draw_speed,
    migrate_legacy_spacing,
    validate_config,
)
from ..navigation import ArrowFocusMixin

if TYPE_CHECKING:
    from ...state import ConfigStore

DEVICES = ("auto", "cpu", "mps", "cuda")


def _defaults() -> dict[str, Any]:
    """Return the built-in defaults as a plain mapping, ignoring the environment."""
    return {
        "openrouter": OpenRouterSettings().model_dump(mode="json"),
        "paper": PaperSpec().model_dump(mode="json"),
        "handwriting": HandwritingSettings().model_dump(mode="json"),
        "layout": LayoutSettings().model_dump(mode="json"),
        "sender": SenderKind.CNCJS.value,
        "cnc": CncSettings().model_dump(mode="json"),
        "ugs": UgsSettings().model_dump(mode="json"),
        "plotter": PlotterSettings().model_dump(mode="json"),
        "output_dir": None,
    }


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Return ``base`` with ``overlay`` merged in, layer by layer."""
    result = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class SettingsBody(Container):
    """The settings form."""

    def compose(self) -> ComposeResult:
        yield Static("", id="env-banner")
        with TabbedContent():
            with TabPane("Language model", id="tab-model"):
                yield Label("API key")
                yield Input(password=True, id="openrouter-api_key")
                yield Label("Model")
                yield Input(id="openrouter-model")
                yield Label("Fallback models (comma separated)")
                yield Input(id="openrouter-fallback_models")
                yield Label("Max tokens")
                yield Input(id="openrouter-max_tokens")
                yield Label("Sketch model (optional)")
                yield Input(id="openrouter-sketch_model")
                yield Label("Sketch max tokens")
                yield Input(id="openrouter-sketch_max_tokens")
                yield Label("Temperature")
                yield Input(id="openrouter-temperature")
                yield Label("Timeout (seconds)")
                yield Input(id="openrouter-timeout")
                yield Label("Max words")
                yield Input(id="openrouter-max_words")
            with TabPane("Paper", id="tab-paper"):
                yield Label("Width (mm)")
                yield Input(id="paper-width")
                yield Label("Height (mm)")
                yield Input(id="paper-height")
                yield Label("Margin (mm)")
                yield Input(id="paper-margin")
                yield Label("Characters per line")
                yield Input(id="paper-chars_per_line")
            with TabPane("Handwriting", id="tab-handwriting"):
                yield Label("Style (0 to 12)")
                yield Input(id="handwriting-style")
                yield Label("Bias")
                yield Input(id="handwriting-bias")
                yield Label("Device")
                yield Select(
                    ((name, name) for name in DEVICES),
                    id="handwriting-device",
                    allow_blank=False,
                )
                yield Label("Seed (optional)")
                yield Input(id="handwriting-seed")
            with TabPane("Layout", id="tab-layout"):
                yield Label("Line spacing")
                yield Input(id="layout-line_spacing")
                yield Label("Paragraph spacing")
                yield Input(id="layout-par_spacing")
                yield Label("Embellishment height (mm)")
                yield Input(id="layout-embellishment_height")
                yield Label("Alignment")
                yield Select(
                    ((align.value, align.value) for align in Align),
                    id="layout-align",
                    allow_blank=False,
                )
                yield Label("Vertical alignment")
                yield Select(
                    ((v.value, v.value) for v in VAlign),
                    id="layout-v_align",
                    allow_blank=False,
                )
                yield Label("Scale")
                yield Select(
                    ((mode.value, mode.value) for mode in ScaleMode),
                    id="layout-scale",
                    allow_blank=False,
                )
                yield Label("Max line height (mm, 0 = off)")
                yield Input(id="layout-max_line_height_mm")
                yield Label("Heading scale")
                yield Input(id="layout-heading_scale")
            with TabPane("Plotter", id="tab-cnc"):
                yield Label("Sender")
                yield Select(
                    ((kind.value, kind.value) for kind in SenderKind),
                    id="cnc-sender",
                    allow_blank=False,
                )
                yield Label("CNC.js URL")
                yield Input(id="cnc-url")
                yield Label("CNC.js token")
                yield Input(password=True, id="cnc-token")
                yield Label("CNC.js port")
                yield Input(id="cnc-port")
                yield Label("CNC.js timeout (seconds)")
                yield Input(id="cnc-timeout")
                yield Label("UGS URL")
                yield Input(id="ugs-url")
                yield Label("UGS timeout (seconds)")
                yield Input(id="ugs-timeout")
                yield Label("Feed scale (model steps per minute)")
                yield Input(id="plotter-feed_scale")
                yield Label("Minimum feed rate (mm/min)")
                yield Input(id="plotter-min_feed_rate")
                yield Label("Maximum feed rate (mm/min)")
                yield Input(id="plotter-max_feed_rate")
                yield Label("Pen-up Z coordinate")
                yield Input(id="plotter-pen_up")
                yield Label("Pen-down Z coordinate (pen pressure)")
                yield Input(id="plotter-pen_down")
            with TabPane("Storage", id="tab-storage"):
                yield Label("Output folder (optional)")
                yield Input(id="output_dir")
                yield Label(f"Home: {home_dir()}")
                yield Label(f"Config: {config_path()}")
                yield Label(f"Draft: {draft_path()}")
        with Horizontal(id="button-row"):
            yield Button("Save settings", variant="success", id="save")
            yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        self._prefill()
        self._show_env_banner()

    def reset(self) -> None:
        """Re-read the stored config and the environment banner."""
        self._prefill()
        self._show_env_banner()

    def focus_first_input(self) -> None:
        """Focus the first input of the active tab."""
        pane = self.query_one(TabbedContent).active_pane
        if pane is None:
            return
        inputs = pane.query(Input)
        if inputs:
            inputs.first(Input).focus()

    def _show_env_banner(self) -> None:
        names = env_overrides()
        banner = self.query_one("#env-banner", Static)
        if names:
            banner.update(
                "Environment overrides active: "
                + ", ".join(names)
                + ". The file value is saved, but the environment wins."
            )
        else:
            banner.display = False

    def _prefill(self) -> None:
        store = app_runtime(self).config_store
        try:
            file_data = store.load()
        except StateError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            file_data = {}
        data = _deep_merge(
            _defaults(),
            migrate_legacy_draw_speed(migrate_legacy_spacing(file_data)),
        )
        self._set_input("openrouter-api_key", _secret(data, "openrouter", "api_key"))
        self._set_input("openrouter-model", _get(data, "openrouter", "model"))
        self._set_input(
            "openrouter-fallback_models",
            ", ".join(_get(data, "openrouter", "fallback_models") or []),
        )
        self._set_input("openrouter-max_tokens", _get(data, "openrouter", "max_tokens"))
        self._set_input(
            "openrouter-sketch_model",
            _get(data, "openrouter", "sketch_model") or "",
        )
        self._set_input(
            "openrouter-sketch_max_tokens",
            _get(data, "openrouter", "sketch_max_tokens"),
        )
        self._set_input("openrouter-temperature", _get(data, "openrouter", "temperature"))
        self._set_input("openrouter-timeout", _get(data, "openrouter", "timeout"))
        self._set_input("openrouter-max_words", _get(data, "openrouter", "max_words"))
        self._set_input("paper-width", _get(data, "paper", "width"))
        self._set_input("paper-height", _get(data, "paper", "height"))
        self._set_input("paper-margin", _get(data, "paper", "margin"))
        self._set_input("paper-chars_per_line", _get(data, "paper", "chars_per_line"))
        self._set_input("handwriting-style", _get(data, "handwriting", "style"))
        self._set_input("handwriting-bias", _get(data, "handwriting", "bias"))
        device = _get(data, "handwriting", "device") or "cpu"
        self.query_one("#handwriting-device", Select).value = device
        seed = _get(data, "handwriting", "seed")
        self._set_input("handwriting-seed", "" if seed is None else seed)
        self._set_input("layout-line_spacing", _get(data, "layout", "line_spacing"))
        self._set_input("layout-par_spacing", _get(data, "layout", "par_spacing"))
        self._set_input(
            "layout-embellishment_height",
            _get(data, "layout", "embellishment_height"),
        )
        align = _get(data, "layout", "align") or Align.LEFT.value
        self.query_one("#layout-align", Select).value = align
        v_align = _get(data, "layout", "v_align") or VAlign.CENTER.value
        self.query_one("#layout-v_align", Select).value = v_align
        scale = _get(data, "layout", "scale") or ScaleMode.FIT_BOX.value
        self.query_one("#layout-scale", Select).value = scale
        self._set_input(
            "layout-max_line_height_mm",
            _get(data, "layout", "max_line_height_mm"),
        )
        self._set_input("layout-heading_scale", _get(data, "layout", "heading_scale"))
        sender = data.get("sender") or SenderKind.CNCJS.value
        self.query_one("#cnc-sender", Select).value = sender
        self._set_input("cnc-url", _get(data, "cnc", "url"))
        self._set_input("cnc-token", _secret(data, "cnc", "token"))
        self._set_input("cnc-port", _get(data, "cnc", "port"))
        self._set_input("cnc-timeout", _get(data, "cnc", "timeout"))
        self._set_input("ugs-url", _get(data, "ugs", "url"))
        self._set_input("ugs-timeout", _get(data, "ugs", "timeout"))
        self._set_input("plotter-feed_scale", _get(data, "plotter", "feed_scale"))
        self._set_input("plotter-min_feed_rate", _get(data, "plotter", "min_feed_rate"))
        self._set_input("plotter-max_feed_rate", _get(data, "plotter", "max_feed_rate"))
        self._set_input("plotter-pen_up", _get(data, "plotter", "pen_up"))
        self._set_input("plotter-pen_down", _get(data, "plotter", "pen_down"))
        self._set_input("output_dir", data.get("output_dir") or "")

    def _set_input(self, widget_id: str, value: object) -> None:
        self.query_one(f"#{widget_id}", Input).value = "" if value is None else str(value)

    def collect(self) -> dict[str, Any]:
        """Build the configuration mapping from the current input values."""
        data: dict[str, Any] = {
            "openrouter": {
                "api_key": self._input("openrouter-api_key"),
                "model": self._input("openrouter-model"),
                "fallback_models": _split_list(self._input("openrouter-fallback_models")),
                "max_tokens": _as_int(self._input("openrouter-max_tokens")),
                "sketch_model": self._input("openrouter-sketch_model"),
                "sketch_max_tokens": _as_int(
                    self._input("openrouter-sketch_max_tokens")
                ),
                "temperature": _as_float(self._input("openrouter-temperature")),
                "timeout": _as_float(self._input("openrouter-timeout")),
                "max_words": _as_int(self._input("openrouter-max_words")),
            },
            "paper": {
                "width": _as_float(self._input("paper-width")),
                "height": _as_float(self._input("paper-height")),
                "margin": _as_float(self._input("paper-margin")),
                "chars_per_line": _as_int(self._input("paper-chars_per_line")),
            },
            "handwriting": {
                "style": _as_int(self._input("handwriting-style")),
                "bias": _as_float(self._input("handwriting-bias")),
                "device": self.query_one("#handwriting-device", Select).value,
            },
            "layout": {
                "line_spacing": _as_float(self._input("layout-line_spacing")),
                "par_spacing": _as_float(self._input("layout-par_spacing")),
                "embellishment_height": _as_float(
                    self._input("layout-embellishment_height")
                ),
                "align": self.query_one("#layout-align", Select).value,
                "v_align": self.query_one("#layout-v_align", Select).value,
                "scale": self.query_one("#layout-scale", Select).value,
                "max_line_height_mm": _as_float(
                    self._input("layout-max_line_height_mm")
                ),
                "heading_scale": _as_float(self._input("layout-heading_scale")),
            },
            "cnc": {
                "url": self._input("cnc-url"),
                "token": self._input("cnc-token"),
                "port": self._input("cnc-port"),
                "timeout": _as_float(self._input("cnc-timeout")),
            },
            "sender": self.query_one("#cnc-sender", Select).value,
            "ugs": {
                "url": self._input("ugs-url"),
                "timeout": _as_float(self._input("ugs-timeout")),
            },
            "plotter": {
                "feed_scale": _as_float(self._input("plotter-feed_scale")),
                "min_feed_rate": _as_int(self._input("plotter-min_feed_rate")),
                "max_feed_rate": _as_int(self._input("plotter-max_feed_rate")),
                "pen_up": _as_float(self._input("plotter-pen_up")),
                "pen_down": _as_float(self._input("plotter-pen_down")),
            },
        }
        seed = self._input("handwriting-seed")
        data["handwriting"]["seed"] = _as_int(seed) if seed else None
        output = self._input("output_dir")
        data["output_dir"] = output or None
        return data

    def _input(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value.strip()

    def save(self) -> None:
        """Validate, write the config file, and reload the runtime."""
        runtime = app_runtime(self)
        data = self.collect()
        try:
            validate_config(data)
        except ConfigError as error:
            self.app.notify(str(error), severity="error", timeout=12)
            return
        try:
            _save_merged(runtime.config_store, data)
        except StateError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        self.run_worker(self._do_reload(runtime))

    async def _do_reload(self, runtime: object) -> None:
        from ...runtime import AppRuntime
        from ...settings import load_settings

        assert isinstance(runtime, AppRuntime)
        try:
            await runtime.reload(load_settings())
        except JingleScribbleError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        self.app.notify("Settings saved.", timeout=5)
        self.app.pop_screen()


class SettingsScreen(ArrowFocusMixin, Screen[None]):
    """The settings screen."""

    BINDINGS = [
        ("left", "focus_previous_button", "Previous"),
        ("right", "focus_next_button", "Next"),
        ("ctrl+s", "save", "Save"),
        ("escape", "cancel", "Cancel"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        with VerticalScroll():
            yield SettingsBody()
        yield Footer()

    def on_screen_resume(self) -> None:
        """Discard pending edits and focus the first input of the active tab."""
        bodies = self.query(SettingsBody)
        if not bodies:
            return
        body = bodies.first(SettingsBody)
        body.reset()
        body.focus_first_input()

    @on(Button.Pressed, "#save")
    async def _press_save(self) -> None:
        await self.run_action("save")

    @on(Button.Pressed, "#cancel")
    async def _press_cancel(self) -> None:
        await self.run_action("cancel")

    @on(Input.Submitted)
    async def _input_submitted(self) -> None:
        await self.run_action("save")

    def action_save(self) -> None:
        """Save the settings from the body."""
        self.query_one(SettingsBody).save()

    def action_cancel(self) -> None:
        """Leave the screen and discard the changes."""
        self.app.pop_screen()


def _save_merged(store: ConfigStore, incoming: dict[str, Any]) -> None:
    """Merge ``incoming`` into the stored config, keeping unknown keys.

    A ``None`` value in ``incoming`` clears the key, because TOML has no null.
    """
    existing = store.load()
    merged = _deep_merge(existing, incoming)
    store.save(_drop_none(merged))


def _drop_none(data: dict[str, Any]) -> dict[str, Any]:
    """Return ``data`` without ``None`` values, recursively for mappings."""
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        if value is None:
            continue
        if isinstance(value, dict):
            cleaned[key] = _drop_none(value)
        else:
            cleaned[key] = value
    return cleaned


def _get(data: dict[str, Any], section: str, key: str) -> Any:
    section_data = data.get(section)
    if isinstance(section_data, dict):
        return section_data.get(key)
    return None


def _secret(data: dict[str, Any], section: str, key: str) -> str:
    value = _get(data, section, key)
    return value if isinstance(value, str) else ""


def _split_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _as_int(value: str) -> int | str:
    try:
        return int(value)
    except ValueError:
        return value


def _as_float(value: str) -> float | str:
    try:
        return float(value)
    except ValueError:
        return value


__all__ = ["SettingsBody", "SettingsScreen"]
