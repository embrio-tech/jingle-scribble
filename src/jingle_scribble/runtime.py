"""The application runtime: the collaborators the TUI screens use.

The runtime rebuilds the pipeline, the improver, and the CNC client when the
settings change, so a new configuration takes effect without a restart.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .handwriting.synthesizer import get_synthesizer
from .integrations.sender import build_sender
from .pipeline import CardPipeline
from .text.llm import build_improver

if TYPE_CHECKING:
    from .integrations.cnc import CncSender
    from .settings import Settings
    from .state import ConfigStore, DraftStore


class AppRuntime:
    """Build and rebuild the pipeline, the improver, and the CNC client."""

    def __init__(
        self,
        settings: Settings,
        drafts: DraftStore,
        config_store: ConfigStore,
    ) -> None:
        self.settings = settings
        self.drafts = drafts
        self.config_store = config_store
        self.pipeline = self._build_pipeline(settings)
        self.cnc: CncSender = build_sender(settings)

    def _build_pipeline(self, settings: Settings) -> CardPipeline:
        synthesizer = get_synthesizer(settings.handwriting.device)
        return CardPipeline(
            settings=settings,
            synthesizer=synthesizer,
            improver=build_improver(settings.openrouter),
        )

    async def reload(self, settings: Settings) -> None:
        """Swap in a new configuration and close the clients it replaces."""
        old_pipeline = self.pipeline
        old_cnc = self.cnc
        self.settings = settings
        self.pipeline = self._build_pipeline(settings)
        self.cnc = build_sender(settings)
        if old_pipeline.improver is not None:
            await old_pipeline.improver.aclose()
        await old_cnc.aclose()

    async def aclose(self) -> None:
        """Close the improver and the CNC client."""
        if self.pipeline.improver is not None:
            await self.pipeline.improver.aclose()
        await self.cnc.aclose()


def app_runtime(screen: object) -> AppRuntime:
    """Return the runtime of the app that owns a screen.

    Textual types ``Screen.app`` as a generic ``App``, so this helper narrows
    it to the concrete application that carries an ``AppRuntime``.
    """
    from .tui.app import JingleScribbleApp

    app = getattr(screen, "app", None)
    if not isinstance(app, JingleScribbleApp):
        raise TypeError("screen is not attached to a JingleScribbleApp")
    return app.runtime


__all__ = ["AppRuntime", "app_runtime"]
