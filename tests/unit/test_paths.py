from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from jingle_scribble import paths

if TYPE_CHECKING:
    import pytest


def test_home_dir_uses_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    target = tmp_path / "custom"
    monkeypatch.setenv("JINGLE_HOME", str(target))
    assert paths.home_dir() == target


def test_home_dir_defaults_to_dot_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JINGLE_HOME", raising=False)
    assert paths.home_dir() == Path.home() / ".jingle-scribble"


def test_derived_paths_live_under_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("JINGLE_HOME", str(tmp_path / "home"))
    assert paths.config_path() == paths.home_dir() / "config.toml"
    assert paths.draft_path() == paths.home_dir() / "draft.txt"
    assert paths.output_dir() == paths.home_dir() / "output"


def test_ensure_home_is_idempotent_with_private_mode(tmp_path: Path) -> None:
    first = paths.ensure_home()
    second = paths.ensure_home()
    assert first == second
    assert first.is_dir()
    assert first.stat().st_mode & 0o777 == 0o700
