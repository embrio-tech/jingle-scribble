"""Build the plotter sender that the settings select."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..settings import SenderKind
from .cnc import CncClient
from .ugs import UgsClient

if TYPE_CHECKING:
    from ..settings import Settings
    from .cnc import CncSender


def build_sender(settings: Settings) -> CncSender:
    """Return the CNC.js or the UGS client for ``settings.sender``."""
    if settings.sender == SenderKind.UGS:
        return UgsClient(settings.ugs)
    return CncClient(settings.cnc)


__all__ = ["build_sender"]
