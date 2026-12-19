"""Shared pytest fixtures for Jingle Scribble tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolate_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the application home at a temporary directory.

    Every test gets its own home so a real ``~/.jingle-scribble`` is never read
    or written. The fixture also clears the settings environment variables a
    developer may have set.
    """
    monkeypatch.setenv("JINGLE_HOME", str(tmp_path / "home"))
    for name in list(os.environ):
        if name == "OPENROUTER_API_KEY" or (name.startswith("JINGLE_") and name != "JINGLE_HOME"):
            monkeypatch.delenv(name, raising=False)
