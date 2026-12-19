"""Shared keyboard focus movement for screens with buttons."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from textual.widgets import Button

if TYPE_CHECKING:
    from textual.css.query import QueryType
    from textual.widget import Widget


class _FocusHost(Protocol):
    """The parts of a ``Screen`` the mixin uses."""

    focused: Widget | None

    def focus_next(self, selector: str | type[QueryType] = "*") -> Widget | None: ...

    def focus_previous(self, selector: str | type[QueryType] = "*") -> Widget | None: ...

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None: ...


class ArrowFocusMixin:
    """Move focus between buttons with the arrow keys.

    The arrow actions are enabled only while a ``Button`` has focus, so a
    focused ``TextArea``, ``Input``, or ``Select`` keeps its own arrow keys.
    """

    def action_focus_previous_button(self) -> None:
        """Focus the previous button."""
        host: _FocusHost = self  # type: ignore[assignment]
        host.focus_previous(Button)

    def action_focus_next_button(self) -> None:
        """Focus the next button."""
        host: _FocusHost = self  # type: ignore[assignment]
        host.focus_next(Button)

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Gate the arrow actions on a focused button."""
        host: _FocusHost = self  # type: ignore[assignment]
        if action in ("focus_previous_button", "focus_next_button"):
            return isinstance(host.focused, Button)
        return True


__all__ = ["ArrowFocusMixin"]
