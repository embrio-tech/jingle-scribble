from __future__ import annotations

from pathlib import Path

import pytest

from jingle_scribble import cli
from jingle_scribble.settings import Settings


def _fake_model() -> object:
    return object()


def test_parser_card_requires_recipient() -> None:
    parser = cli.build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["card"])


def test_parser_card_defaults() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["card", "--recipient", "Anna"])
    assert args.recipient == "Anna"
    assert args.language == "english"
    assert args.tone == "informal"


def test_doctor_reports_missing_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "load_model", _fake_model)
    code = cli.run_doctor(Settings())
    out = capsys.readouterr().out
    assert "handwriting weights: ok" in out
    assert "openrouter key: missing" in out
    assert code == 1


def test_doctor_ok_with_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "load_model", _fake_model)
    monkeypatch.setenv("JINGLE_OPENROUTER__API_KEY", "key")
    code = cli.run_doctor(Settings())
    out = capsys.readouterr().out
    assert "doctor: all checks passed" in out
    assert code == 0


def test_main_doctor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "load_model", _fake_model)
    monkeypatch.setenv("JINGLE_OPENROUTER__API_KEY", "key")
    assert cli.main(["doctor"]) == 0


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


def test_run_card_writes_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class FakeResult:
        def __init__(self, svg_path: Path) -> None:
            self.svg_path = svg_path

    class FakePipeline:
        def __init__(self, settings: Settings, generator: object, synthesizer: object) -> None:
            del generator, synthesizer
            self._settings = settings

        async def run(self, request: object) -> FakeResult:
            del request
            svg = self._settings.resolved_output_dir() / "card.svg"
            svg.write_text("<svg/>", encoding="utf-8")
            return FakeResult(svg)

    class FakeGenerator:
        async def aclose(self) -> None:
            return None

    monkeypatch.setattr(cli, "CardPipeline", FakePipeline)
    monkeypatch.setattr(cli, "build_generator", lambda settings: FakeGenerator())
    monkeypatch.setattr(cli, "get_synthesizer", lambda device: object())
    args = cli.build_parser().parse_args(["card", "--recipient", "Anna", "--out", str(tmp_path)])
    assert cli.run_card(Settings(output_dir=tmp_path), args) == 0
    assert (tmp_path / "card.svg").exists()
