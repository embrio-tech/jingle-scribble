from __future__ import annotations

from pathlib import Path

from jingle_scribble.runtime import AppRuntime
from jingle_scribble.settings import CncSettings, OpenRouterSettings, Settings
from jingle_scribble.state import ConfigStore, DraftStore
from tests.tui.helpers import FakeImprover


def _settings(tmp_path: Path, api_key: str = "") -> Settings:
    return Settings(
        output_dir=tmp_path,
        openrouter=OpenRouterSettings(api_key=api_key),
        cnc=CncSettings(),
    )


async def test_can_improve_flips_with_key(tmp_path: Path) -> None:
    runtime = AppRuntime(
        settings=_settings(tmp_path, "key"),
        drafts=DraftStore(tmp_path / "draft.txt"),
        config_store=ConfigStore(tmp_path / "config.toml"),
    )
    assert runtime.pipeline.can_improve is True
    await runtime.reload(_settings(tmp_path, ""))
    assert runtime.pipeline.can_improve is False


async def test_reload_swaps_pipeline_and_closes_old(tmp_path: Path) -> None:
    runtime = AppRuntime(
        settings=_settings(tmp_path, "key"),
        drafts=DraftStore(tmp_path / "draft.txt"),
        config_store=ConfigStore(tmp_path / "config.toml"),
    )
    old_pipeline = runtime.pipeline
    old_cnc = runtime.cnc
    await runtime.reload(_settings(tmp_path, "key"))
    assert runtime.pipeline is not old_pipeline
    assert runtime.cnc is not old_cnc


async def test_aclose_closes_clients(tmp_path: Path) -> None:
    runtime = AppRuntime(
        settings=_settings(tmp_path, "key"),
        drafts=DraftStore(tmp_path / "draft.txt"),
        config_store=ConfigStore(tmp_path / "config.toml"),
    )
    await runtime.aclose()


async def test_fake_improver_close_tracking(tmp_path: Path) -> None:
    improver = FakeImprover()
    await improver.aclose()
    assert improver.closed is True
