from __future__ import annotations

from pathlib import Path

import pytest

from jingle_scribble.errors import ConfigError
from jingle_scribble.settings import (
    Settings,
    env_overrides,
    load_settings,
    migrate_legacy_draw_speed,
    validate_config,
)


def test_defaults() -> None:
    settings = load_settings()
    assert settings.paper.chars_per_line == 50
    assert settings.handwriting.style == 5
    assert settings.openrouter.model == "deepseek/deepseek-v4.1-flash"
    assert settings.handwriting.device == "cpu"
    assert settings.layout.align == "left"
    assert settings.layout.v_align == "center"
    assert settings.layout.scale == "fit_box"
    assert settings.layout.max_line_height_mm == 0.0
    assert settings.layout.heading_scale == 1.5
    assert settings.layout.embellishment_height == 12.0
    assert settings.openrouter.sketch_model == ""
    assert settings.openrouter.sketch_max_tokens == 4000
    assert settings.sender == "cncjs"
    assert settings.ugs.url == "http://ugs.iot.local:8080"
    assert settings.ugs.timeout == 30.0
    assert settings.plotter.feed_scale == 1584.0
    assert settings.plotter.min_feed_rate == 100
    assert settings.plotter.max_feed_rate == 2000
    assert settings.plotter.pen_up == 0.0
    assert settings.plotter.pen_down == 5.0


def test_layout_v_align_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JINGLE_LAYOUT__V_ALIGN", "bottom")
    assert load_settings().layout.v_align == "bottom"


def test_layout_scale_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JINGLE_LAYOUT__SCALE", "fit_width")
    assert load_settings().layout.scale == "fit_width"


def test_invalid_v_align_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JINGLE_LAYOUT__V_ALIGN", "sideways")
    with pytest.raises(ConfigError):
        load_settings()


def test_sender_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JINGLE_SENDER", "ugs")
    assert load_settings().sender == "ugs"


def test_invalid_sender_raises() -> None:
    with pytest.raises(ConfigError):
        load_settings(sender="grbl")


def test_max_line_height_must_not_be_negative() -> None:
    with pytest.raises(ConfigError):
        load_settings(layout={"max_line_height_mm": -1.0})


def test_heading_scale_must_be_in_range() -> None:
    with pytest.raises(ConfigError):
        load_settings(layout={"heading_scale": 9.0})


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


def test_bare_openrouter_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "bare-key")
    settings = load_settings()
    assert settings.openrouter.api_key.get_secret_value() == "bare-key"


def test_bare_alias_does_not_override_explicit_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "bare-key")
    monkeypatch.setenv("JINGLE_OPENROUTER__API_KEY", "explicit-key")
    settings = load_settings()
    assert settings.openrouter.api_key.get_secret_value() == "explicit-key"


def test_empty_key_is_allowed() -> None:
    settings = load_settings()
    assert settings.openrouter.api_key.get_secret_value() == ""
    assert settings.openrouter.enabled is False


def test_enabled_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JINGLE_OPENROUTER__API_KEY", "key")
    assert load_settings().openrouter.enabled is True


def test_toml_read_from_jingle_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        "[paper]\nchars_per_line = 30\n\n[handwriting]\nstyle = 3\nbias = 0.9\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JINGLE_HOME", str(home))
    settings = load_settings()
    assert settings.paper.chars_per_line == 30
    assert settings.handwriting.style == 3
    assert settings.handwriting.bias == 0.9


def test_missing_toml_is_tolerated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("JINGLE_HOME", str(tmp_path / "absent"))
    assert load_settings().paper.chars_per_line == 50


def test_legacy_handwriting_spacing_migrates(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        "[handwriting]\nline_spacing = 1.4\npar_spacing = 0.3\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JINGLE_HOME", str(home))
    settings = load_settings()
    assert settings.layout.line_spacing == 1.4
    assert settings.layout.par_spacing == 0.3


def test_layout_keys_win_over_legacy_spacing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        "[handwriting]\nline_spacing = 1.4\n\n[layout]\nline_spacing = 2.0\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JINGLE_HOME", str(home))
    assert load_settings().layout.line_spacing == 2.0


def test_legacy_draw_speed_migrates_to_max_feed_rate() -> None:
    settings = load_settings(plotter={"draw_speed": 1234})
    assert settings.plotter.max_feed_rate == 1234
    assert settings.plotter.min_feed_rate == 100
    assert settings.plotter.feed_scale == 1584.0


def test_new_feed_keys_win_over_legacy_draw_speed() -> None:
    settings = load_settings(plotter={"draw_speed": 1234, "max_feed_rate": 1500})
    assert settings.plotter.max_feed_rate == 1500


def test_legacy_draw_speed_key_is_removed() -> None:
    migrated = migrate_legacy_draw_speed({"plotter": {"draw_speed": 1500}})
    assert "draw_speed" not in migrated["plotter"]
    assert migrated["plotter"]["max_feed_rate"] == 1500


def test_feed_scale_must_be_positive() -> None:
    with pytest.raises(ConfigError):
        load_settings(plotter={"feed_scale": 0.0})


def test_pen_down_accepts_a_legacy_command_string() -> None:
    settings = load_settings(plotter={"pen_up": "G0 Z0;", "pen_down": "G0 Z7.5;"})
    assert settings.plotter.pen_up == 0.0
    assert settings.plotter.pen_down == 7.5


def test_feed_scale_must_be_finite() -> None:
    with pytest.raises(ConfigError):
        load_settings(plotter={"feed_scale": float("inf")})


def test_min_feed_rate_must_be_positive() -> None:
    with pytest.raises(ConfigError):
        load_settings(plotter={"min_feed_rate": 0})


def test_max_feed_rate_must_not_be_below_minimum() -> None:
    with pytest.raises(ConfigError):
        load_settings(plotter={"min_feed_rate": 500, "max_feed_rate": 100})


def test_config_file_override(tmp_path: Path) -> None:
    other = tmp_path / "other.toml"
    other.write_text("[paper]\nchars_per_line = 33\n", encoding="utf-8")
    overridden = load_settings(other)
    assert overridden.paper.chars_per_line == 33
    assert load_settings().paper.chars_per_line == 50


def test_env_beats_toml(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text("[paper]\nchars_per_line = 41\n", encoding="utf-8")
    monkeypatch.setenv("JINGLE_HOME", str(home))
    monkeypatch.setenv("JINGLE_PAPER__CHARS_PER_LINE", "43")
    assert load_settings().paper.chars_per_line == 43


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


def test_resolved_output_dir_defaults_to_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("JINGLE_HOME", str(home))
    resolved = Settings().resolved_output_dir()
    assert resolved == home / "output"
    assert resolved.is_dir()


def test_env_overrides_lists_jingle_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JINGLE_PAPER__WIDTH", "100")
    monkeypatch.setenv("OPENROUTER_API_KEY", "key")
    names = env_overrides()
    assert "JINGLE_PAPER__WIDTH" in names
    assert "OPENROUTER_API_KEY" in names


def test_env_overrides_excludes_jingle_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("JINGLE_HOME", str(tmp_path / "home"))
    assert "JINGLE_HOME" not in env_overrides()


def test_env_overrides_empty_by_default() -> None:
    assert env_overrides() == []


def test_validate_config_accepts_data() -> None:
    settings = validate_config({"paper": {"width": 120.0}})
    assert settings.paper.width == 120.0


def test_validate_config_rejects_bad_data() -> None:
    with pytest.raises(ConfigError) as info:
        validate_config({"paper": {"chars_per_line": 999}})
    assert "paper.chars_per_line" in str(info.value)
