from __future__ import annotations

import argparse
import io
from pathlib import Path

import pytest

from jingle_scribble import cli
from jingle_scribble.errors import EmbellishmentError
from jingle_scribble.settings import OpenRouterSettings, Settings


def _fake_model() -> object:
    return object()


def test_parser_card_requires_a_source() -> None:
    parser = cli.build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["card"])


def test_parser_card_rejects_both_sources() -> None:
    parser = cli.build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["card", "--text", "hi", "--file", "in.txt"])


def test_parser_card_defaults() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["card", "--text", "hi"])
    assert args.text == "hi"
    assert args.improve is False


def test_doctor_missing_key_is_a_warning(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "load_model", _fake_model)
    code = cli.run_doctor(Settings())
    out = capsys.readouterr().out
    assert "handwriting weights: ok" in out
    assert "openrouter key: missing (warning)" in out
    assert code == 0


def test_doctor_reports_paths(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "load_model", _fake_model)
    cli.run_doctor(Settings())
    err = ""
    out = capsys.readouterr().out
    assert "home directory:" in out
    assert "config file:" in out
    assert "draft file:" in out
    assert "embellishments:" in out
    assert "bundled" in out
    assert err == ""


def test_doctor_reports_env_overrides(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "load_model", _fake_model)
    monkeypatch.setenv("JINGLE_PAPER__WIDTH", "100")
    cli.run_doctor(Settings())
    out = capsys.readouterr().out
    assert "environment overrides:" in out
    assert "JINGLE_PAPER__WIDTH" in out


def test_doctor_warns_on_loose_config_permissions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "load_model", _fake_model)
    home = tmp_path / "home"
    home.mkdir()
    config = home / "config.toml"
    config.write_text("[paper]\n", encoding="utf-8")
    config.chmod(0o644)
    monkeypatch.setenv("JINGLE_HOME", str(home))
    code = cli.run_doctor(Settings())
    out = capsys.readouterr().out
    assert "readable by other users" in out
    assert code == 0


def test_doctor_missing_weights_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def _raise() -> object:
        raise FileNotFoundError("weights missing")

    monkeypatch.setattr(cli, "load_model", _raise)
    assert cli.run_doctor(Settings()) == 1


def test_doctor_ok_with_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "load_model", _fake_model)
    monkeypatch.setenv("JINGLE_OPENROUTER__API_KEY", "key")
    code = cli.run_doctor(Settings())
    out = capsys.readouterr().out
    assert "doctor: all checks passed" in out
    assert code == 0


def test_main_config_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("JINGLE_PAPER__CHARS_PER_LINE", "999")
    assert cli.main(["doctor"]) == 2
    assert "Invalid configuration" in capsys.readouterr().err


def test_run_app_starts_tui(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []

    def fake_run_tui(settings: Settings) -> int:
        called.append(settings.openrouter.model)
        return 0

    monkeypatch.setattr(cli, "run_tui", fake_run_tui)
    assert cli.run_app() == 0
    assert called


class FakeResult:
    def __init__(self, svg_path: Path) -> None:
        self.svg_path = svg_path


class FakePipeline:
    def __init__(self, settings: Settings, synthesizer: object, improver: object) -> None:
        del synthesizer, improver
        self._settings = settings
        self.improved: list[str] = []

    @property
    def can_improve(self) -> bool:
        return True

    async def improve_text(self, text: str) -> str:
        self.improved.append(text)
        return text.upper()

    def render_text(self, text: str) -> FakeResult:
        svg = self._settings.resolved_output_dir() / "card.svg"
        svg.write_text(text, encoding="utf-8")
        return FakeResult(svg)


class FakeImprover:
    async def aclose(self) -> None:
        return None


def _patch_pipeline(monkeypatch: pytest.MonkeyPatch, pipeline: FakePipeline) -> None:
    monkeypatch.setattr(cli, "CardPipeline", lambda **kwargs: pipeline)
    monkeypatch.setattr(cli, "get_synthesizer", lambda device: object())


def test_run_card_writes_text(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pipeline = FakePipeline(Settings(output_dir=tmp_path), object(), None)
    _patch_pipeline(monkeypatch, pipeline)
    monkeypatch.setattr(cli, "build_improver", lambda settings: None)
    args = cli.build_parser().parse_args(["card", "--text", "hello", "--out", str(tmp_path)])
    assert cli.run_card(Settings(output_dir=tmp_path), args) == 0
    assert (tmp_path / "card.svg").read_text("utf-8") == "hello"


def test_run_card_reads_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pipeline = FakePipeline(Settings(output_dir=tmp_path), object(), None)
    _patch_pipeline(monkeypatch, pipeline)
    monkeypatch.setattr(cli, "build_improver", lambda settings: None)
    source = tmp_path / "in.txt"
    source.write_text("from file", encoding="utf-8")
    args = cli.build_parser().parse_args(["card", "--file", str(source), "--out", str(tmp_path)])
    assert cli.run_card(Settings(output_dir=tmp_path), args) == 0
    assert (tmp_path / "card.svg").read_text("utf-8") == "from file"


def test_run_card_reads_stdin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pipeline = FakePipeline(Settings(output_dir=tmp_path), object(), None)
    _patch_pipeline(monkeypatch, pipeline)
    monkeypatch.setattr(cli, "build_improver", lambda settings: None)
    monkeypatch.setattr("sys.stdin", io.StringIO("from stdin"))
    args = cli.build_parser().parse_args(["card", "--file", "-", "--out", str(tmp_path)])
    assert cli.run_card(Settings(output_dir=tmp_path), args) == 0
    assert (tmp_path / "card.svg").read_text("utf-8") == "from stdin"


def test_run_card_improves_when_asked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pipeline = FakePipeline(Settings(output_dir=tmp_path), object(), None)
    _patch_pipeline(monkeypatch, pipeline)
    monkeypatch.setattr(cli, "build_improver", lambda settings: FakeImprover())
    args = cli.build_parser().parse_args(
        ["card", "--text", "hello", "--improve", "--out", str(tmp_path)]
    )
    assert cli.run_card(Settings(output_dir=tmp_path), args) == 0
    assert pipeline.improved == ["hello"]
    assert (tmp_path / "card.svg").read_text("utf-8") == "HELLO"


class FakeSketcher:
    def __init__(self, svg: str = '<svg viewBox="0 0 50 50"></svg>') -> None:
        self._svg = svg
        self.closed = False
        self.calls: list[tuple[str, str | None]] = []

    async def sketch(self, name: str, prompt: str | None = None) -> str:
        self.calls.append((name, prompt))
        return self._svg

    async def aclose(self) -> None:
        self.closed = True


def _sketch_args(tmp_path: Path, **overrides: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "name": "star",
        "prompt": None,
        "force": False,
        "out": tmp_path / "embellishments",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def test_parser_sketch_defaults() -> None:
    args = cli.build_parser().parse_args(["sketch", "star"])
    assert args.name == "star"
    assert args.prompt is None
    assert args.force is False


def test_run_sketch_writes_the_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sketcher = FakeSketcher()
    monkeypatch.setattr(cli, "build_sketcher", lambda settings: sketcher)
    settings = Settings(openrouter=OpenRouterSettings(api_key="key"))
    assert cli.run_sketch(settings, _sketch_args(tmp_path)) == 0
    path = tmp_path / "embellishments" / "star.svg"
    assert path.exists()
    assert sketcher.calls == [("star", None)]
    assert sketcher.closed is True
    assert "preview:" in capsys.readouterr().out


def test_run_sketch_refuses_overwrite(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    sketcher = FakeSketcher()
    monkeypatch.setattr(cli, "build_sketcher", lambda settings: sketcher)
    path = tmp_path / "embellishments" / "star.svg"
    path.parent.mkdir(parents=True)
    path.write_text("old", encoding="utf-8")
    settings = Settings(openrouter=OpenRouterSettings(api_key="key"))
    with pytest.raises(EmbellishmentError, match="--force"):
        cli.run_sketch(settings, _sketch_args(tmp_path))


def test_run_sketch_force_overwrites(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    sketcher = FakeSketcher()
    monkeypatch.setattr(cli, "build_sketcher", lambda settings: sketcher)
    path = tmp_path / "embellishments" / "star.svg"
    path.parent.mkdir(parents=True)
    path.write_text("old", encoding="utf-8")
    settings = Settings(openrouter=OpenRouterSettings(api_key="key"))
    assert cli.run_sketch(settings, _sketch_args(tmp_path, force=True)) == 0
    assert path.read_text(encoding="utf-8").startswith("<svg")


def test_run_sketch_requires_a_key(tmp_path: Path) -> None:
    with pytest.raises(EmbellishmentError, match="no API key"):
        cli.run_sketch(Settings(), _sketch_args(tmp_path))


def test_run_sketch_rejects_a_bad_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cli, "build_sketcher", lambda settings: FakeSketcher())
    settings = Settings(openrouter=OpenRouterSettings(api_key="key"))
    with pytest.raises(EmbellishmentError, match="invalid embellishment name"):
        cli.run_sketch(settings, _sketch_args(tmp_path, name="../bad"))


class RacingSketcher(FakeSketcher):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self._path = path

    async def sketch(self, name: str, prompt: str | None = None) -> str:
        svg = await super().sketch(name, prompt)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text("raced", encoding="utf-8")
        return svg


def test_run_sketch_refuses_a_file_that_appears_during_generation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "embellishments" / "star.svg"
    monkeypatch.setattr(cli, "build_sketcher", lambda settings: RacingSketcher(path))
    settings = Settings(openrouter=OpenRouterSettings(api_key="key"))
    with pytest.raises(EmbellishmentError, match="--force"):
        cli.run_sketch(settings, _sketch_args(tmp_path))
    assert path.read_text(encoding="utf-8") == "raced"
