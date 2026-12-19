"""Shared fakes and builders for the TUI tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from jingle_scribble import paths
from jingle_scribble.handwriting.synthesizer import HandwritingSpec, StrokeLine
from jingle_scribble.pipeline import CardPipeline
from jingle_scribble.runtime import AppRuntime
from jingle_scribble.settings import CncSettings, OpenRouterSettings, Settings
from jingle_scribble.state import ConfigStore, DraftStore


class FakeImprover:
    def __init__(self, text: str = "Improved text") -> None:
        self._text = text
        self.closed = False

    async def improve(self, text: str) -> str:
        del text
        return self._text

    async def aclose(self) -> None:
        self.closed = True


class FakeSynthesizer:
    def synthesize(self, lines: list[str], spec: HandwritingSpec) -> list[StrokeLine]:
        del spec
        strokes = []
        for line in lines:
            if not line:
                strokes.append(StrokeLine(coords=np.zeros((0, 3)), text=""))
                continue
            coords = np.array([[0.0, -0.5, 0.0], [5.0, 0.5, 0.0], [10.0, -0.5, 1.0]], dtype=float)
            strokes.append(StrokeLine(coords=coords, text=line))
        return strokes


class FakeCnc:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed = False

    async def send(self, gcode: str) -> dict[str, object]:
        self.sent.append(gcode)
        return {"ok": True}

    async def aclose(self) -> None:
        self.closed = True


class FakeRuntime(AppRuntime):
    """An AppRuntime that never loads the handwriting model or the SDK."""

    def __init__(
        self,
        settings: Settings,
        drafts: DraftStore,
        config_store: ConfigStore,
        improver: FakeImprover | None = None,
        cnc: FakeCnc | None = None,
    ) -> None:
        self.settings = settings
        self.drafts = drafts
        self.config_store = config_store
        self._active_improver = improver
        self.pipeline = self._build_pipeline(settings)
        self.cnc = cnc or FakeCnc()

    def _build_pipeline(self, settings: Settings) -> CardPipeline:
        improver = self._active_improver if settings.openrouter.enabled else None
        return CardPipeline(
            settings=settings,
            synthesizer=FakeSynthesizer(),  # type: ignore[arg-type]
            improver=improver,
        )

    async def reload(self, settings: Settings) -> None:
        old_pipeline = self.pipeline
        old_cnc = self.cnc
        self.settings = settings
        self.pipeline = self._build_pipeline(settings)
        self.cnc = FakeCnc()
        if settings.openrouter.enabled:
            self._active_improver = FakeImprover()
        if old_pipeline.improver is not None:
            await old_pipeline.improver.aclose()
        await old_cnc.aclose()


def build_runtime(
    tmp_path: Path,
    improver: FakeImprover | None = None,
) -> tuple[FakeRuntime, FakeImprover | None, FakeCnc]:
    api_key = "test-key" if improver is not None else ""
    settings = Settings(
        output_dir=tmp_path / "output",
        openrouter=OpenRouterSettings(api_key=api_key),
        cnc=CncSettings(),
    )
    drafts = DraftStore(paths.draft_path())
    config_store = ConfigStore(paths.config_path())
    cnc = FakeCnc()
    runtime = FakeRuntime(settings, drafts, config_store, improver=improver, cnc=cnc)
    return runtime, improver, cnc
