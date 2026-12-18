from __future__ import annotations

from pathlib import Path

import pytest

from jingle_scribble.errors import ConfigError
from jingle_scribble.settings import Settings, load_settings


def test_defaults() -> None:
    settings = load_settings()
    assert settings.paper.chars_per_line == 50
    assert settings.handwriting.style == 5
    assert settings.openrouter.model == "deepseek/deepseek-v4.1-flash"
    assert settings.handwriting.device == "cpu"


def test_env_overrides_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JINGLE_PAPER__CHARS_PER_LINE", "42")
    monkeypatch.setenv("JINGLE_HANDWRITING__DEVICE", "mps")
    settings = load_settings()
    assert settings.paper.chars_per_line == 42
    assert settings.handwriting.device == "mps"


def test_nested_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JINGLE_OPENROUTER__API_KEY", "secret-key")
    settings = load_settings()
    assert settings.openrouter.api_key.get_secret_value() == "secret-key"


def test_toml_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "config.toml"
    config.write_text(
        "[paper]\nchars_per_line = 30\n\n[handwriting]\nstyle = 3\nbias = 0.9\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    settings = Settings()
    assert settings.paper.chars_per_line == 30
    assert settings.handwriting.style == 3
    assert settings.handwriting.bias == 0.9


def test_out_of_range_style() -> None:
    with pytest.raises(ConfigError) as info:
        load_settings(handwriting={"style": 99})
    assert "handwriting.style" in str(info.value)


def test_chars_per_line_cap() -> None:
    with pytest.raises(ConfigError):
        load_settings(paper={"chars_per_line": 100})


def test_resolved_output_dir_creates(tmp_path: Path) -> None:
    target = tmp_path / "cards"
    settings = load_settings(output_dir=target)
    resolved = settings.resolved_output_dir()
    assert resolved == target
    assert resolved.is_dir()


def test_resolved_output_dir_defaults_to_temp() -> None:
    settings = load_settings()
    resolved = settings.resolved_output_dir()
    assert resolved.is_dir()
