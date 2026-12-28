"""The card editor screen."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.screen import Screen
from textual.timer import Timer
from textual.widgets import Button, Footer, Header, TextArea
from textual.worker import NoActiveWorker, Worker, get_current_worker

from ...errors import JingleScribbleError, StateError
from ...runtime import app_runtime
from ..navigation import ArrowFocusMixin

DRAFT_SAVE_DELAY = 1.0


class EditorArea(TextArea):
    """The editable card text area."""


class ButtonRow(Horizontal):
    """A row of action buttons below the text area."""


class CardEditor(ArrowFocusMixin, Screen[None]):
    """Edit, improve, draw, preview, and send one card."""

    BINDINGS = [
        ("left", "focus_previous_button", "Previous"),
        ("right", "focus_next_button", "Next"),
        ("escape", "back", "Back"),
        ("ctrl+r", "improve", "Improve"),
        ("ctrl+s", "save_draft", "Save draft"),
        ("ctrl+g", "draw_card", "Draw card"),
        ("ctrl+p", "preview", "Preview SVG"),
        ("ctrl+t", "send_gcode", "Transfer GCODE"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._svg_path: Path | None = None
        self._gcode_path: Path | None = None
        self._save_failed = False
        self._draft_loaded = False
        self._drawing = False
        self._improving = False
        self._improve_worker: Worker[str] | None = None
        self._save_timer: Timer | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield EditorArea(id="text")
        with ButtonRow(id="button-row"):
            yield Button("Improve", variant="primary", id="improve")
            yield Button("Draw card", variant="success", id="draw")
            yield Button("Preview SVG", id="preview")
            yield Button("Transfer GCODE", id="send")
        yield Footer()

    def on_screen_resume(self) -> None:
        """Load the draft on first entry, focus the text, and refresh actions."""
        if not self._draft_loaded:
            self._load_draft()
            self._draft_loaded = True
        self._text_area.focus()
        self._refresh_actions()

    @property
    def _text_area(self) -> EditorArea:
        return self.query_one("#text", EditorArea)

    def _load_draft(self) -> None:
        area = self._text_area
        try:
            area.load_text(app_runtime(self).drafts.load())
        except StateError as error:
            self.app.notify(str(error), severity="error", timeout=10)

    # --- Button wiring and gating ---------------------------------------

    @on(Button.Pressed, "#improve")
    async def _press_improve(self) -> None:
        await self.run_action("improve")

    @on(Button.Pressed, "#draw")
    async def _press_draw(self) -> None:
        await self.run_action("draw_card")

    @on(Button.Pressed, "#preview")
    async def _press_preview(self) -> None:
        await self.run_action("preview")

    @on(Button.Pressed, "#send")
    async def _press_send(self) -> None:
        await self.run_action("send_gcode")

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Gate the actions that need a key, text, or a drawn output."""
        if action == "improve":
            return self._can_improve()
        if action == "draw_card":
            return self._can_draw()
        if action in ("preview", "send_gcode"):
            return self._has_output()
        return super().check_action(action, parameters)

    def _can_improve(self) -> bool:
        runtime = app_runtime(self)
        return runtime.pipeline.can_improve and not self._improving

    def _can_draw(self) -> bool:
        return bool(self._text_area.text.strip()) and not self._drawing

    def _has_output(self) -> bool:
        return self._svg_path is not None and self._svg_path.exists()

    def _can_send(self) -> bool:
        return self._gcode_path is not None and self._gcode_path.exists()

    def _refresh_actions(self) -> None:
        can_improve = self._can_improve()
        self.query_one("#improve", Button).disabled = not can_improve
        self.query_one("#draw", Button).disabled = not self._can_draw()
        self.query_one("#preview", Button).disabled = not self._has_output()
        self.query_one("#send", Button).disabled = not self._can_send()
        self._text_area.border_subtitle = (
            "" if can_improve else "No API key: Improve is unavailable"
        )
        self.refresh_bindings()

    # --- Improve ---------------------------------------------------------

    def action_improve(self) -> None:
        """Improve the current text in a worker."""
        text = self._text_area.text
        if not text.strip():
            self.app.notify("Write something before you improve it.", severity="warning", timeout=6)
            return
        self._improving = True
        self._refresh_actions()
        self._improve_worker = self._improve(text)

    @work(exclusive=True, group="improve")
    async def _improve(self, snapshot: str) -> None:
        try:
            improved = await app_runtime(self).pipeline.improve_text(snapshot)
        except JingleScribbleError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        finally:
            self._finish_improve()
        if self._text_area.text != snapshot:
            self.app.notify("Text changed while improving; the result is discarded.", timeout=6)
            return
        self._text_area.replace(improved, start=(0, 0), end=self._text_area.document.end)
        self.app.notify("Card text improved.", timeout=5)

    def _finish_improve(self) -> None:
        worker = self._improve_worker
        try:
            current = get_current_worker()
        except NoActiveWorker:
            current = None
        if worker is not None and current is not None and current is not worker:
            return
        self._improving = False
        self._improve_worker = None
        self._refresh_actions()

    # --- Draw, preview, send --------------------------------------------

    def action_draw_card(self) -> None:
        """Draw the current text into SVG and GCODE in a thread worker."""
        self._save_draft_now()
        self._drawing = True
        self._refresh_actions()
        self._draw(self._text_area.text)

    @work(exclusive=True, thread=True, group="draw")
    def _draw(self, text: str) -> None:
        try:
            result = app_runtime(self).pipeline.render_text(text)
        except JingleScribbleError as error:
            self.app.call_from_thread(self._draw_failed, str(error))
            return
        self.app.call_from_thread(self._draw_finished, result.svg_path, result.gcode_path)

    def _draw_failed(self, message: str) -> None:
        self._drawing = False
        self._refresh_actions()
        self.app.notify(message, severity="error")

    def _draw_finished(self, svg_path: Path, gcode_path: Path) -> None:
        self._svg_path = svg_path
        self._gcode_path = gcode_path
        self._drawing = False
        self._refresh_actions()
        self.app.notify("Card drawn.", timeout=5)

    def action_preview(self) -> None:
        """Open the drawn SVG in the browser, with a window fallback."""
        if not self._has_output():
            self.app.notify("Draw the card first.", severity="error", timeout=10)
            return
        assert self._svg_path is not None
        self._open_preview(self._svg_path)

    @work(exclusive=True, group="preview")
    async def _open_preview(self, svg_path: Path) -> None:
        import asyncio

        command = [sys.executable, "-m", "jingle_scribble.preview", str(svg_path)]
        try:
            process = await asyncio.to_thread(
                subprocess.Popen,
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            self.app.notify(f"Could not open the preview: {error}", severity="error", timeout=10)
            return
        try:
            await asyncio.to_thread(process.wait, timeout=0.5)
        except subprocess.TimeoutExpired:
            return
        if process.returncode != 0:
            self.app.notify("Preview failed.", severity="error", timeout=10)

    def action_send_gcode(self) -> None:
        """Send the drawn GCODE to the plotter in a worker."""
        if not self._can_send():
            self.app.notify("Draw the card first.", severity="error", timeout=10)
            return
        assert self._gcode_path is not None
        self._send(self._gcode_path)

    @work(exclusive=True, group="send")
    async def _send(self, path: Path) -> None:
        try:
            gcode = await _read_text(path)
            await app_runtime(self).cnc.send(gcode)
        except JingleScribbleError as error:
            self.app.notify(str(error), severity="error", timeout=10)
            return
        self.app.notify("GCODE sent.", timeout=5)

    # --- Draft persistence ----------------------------------------------

    @on(TextArea.Changed)
    def _schedule_save(self) -> None:
        self._invalidate_output()
        if self._save_timer is not None:
            self._save_timer.stop()
        self._save_timer = self.set_timer(DRAFT_SAVE_DELAY, self._save_draft_now, name="draft-save")
        self._refresh_actions()

    def _invalidate_output(self) -> None:
        self._svg_path = None
        self._gcode_path = None

    def action_save_draft(self) -> None:
        """Save the draft immediately."""
        self._save_draft_now()
        self.app.notify("Draft saved.", timeout=5)

    def action_back(self) -> None:
        """Save the draft and return to the menu."""
        self._save_draft_now()
        self.app.pop_screen()

    def _save_draft_now(self) -> None:
        self._save_timer = None
        areas = self.query(EditorArea)
        if len(areas) == 0:
            return
        try:
            app_runtime(self).drafts.save(areas.first(EditorArea).text)
        except StateError as error:
            self._notify_save_error(str(error))
            return
        self._save_failed = False

    def _notify_save_error(self, message: str) -> None:
        if self._save_failed:
            return
        self._save_failed = True
        self.app.notify(f"Could not save the draft: {message}", severity="error", timeout=10)

    def on_unmount(self) -> None:
        if self._save_timer is not None:
            self._save_timer.stop()
            self._save_timer = None
        self._save_draft_now()


async def _read_text(path: Path) -> str:
    import asyncio

    return await asyncio.to_thread(path.read_text, "utf-8")
