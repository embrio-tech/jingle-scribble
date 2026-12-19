from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from jingle_scribble.errors import CardTextError
from jingle_scribble.handwriting.synthesizer import HandwritingSpec, StrokeLine
from jingle_scribble.pipeline import CardPipeline
from jingle_scribble.render.layout import Align
from jingle_scribble.settings import LayoutSettings, PlotterSettings, Settings


class FakeImprover:
    def __init__(self, text: str) -> None:
        self._text = text
        self.closed = False

    async def improve(self, text: str) -> str:
        del text
        return self._text

    async def aclose(self) -> None:
        self.closed = True


class FakeSynthesizer:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def synthesize(self, lines: list[str], spec: HandwritingSpec) -> list[StrokeLine]:
        del spec
        self.calls.append(list(lines))
        strokes = []
        for line in lines:
            if not line:
                strokes.append(StrokeLine(coords=np.zeros((0, 3)), text=""))
                continue
            coords = np.array([[0.0, 0.0, 0.0], [5.0, 1.0, 0.0], [10.0, 0.0, 1.0]], dtype=float)
            strokes.append(StrokeLine(coords=coords, text=line))
        return strokes


def _pipeline(
    tmp_path: Path, improver: FakeImprover | None = None
) -> tuple[CardPipeline, FakeSynthesizer]:
    synth = FakeSynthesizer()
    settings = Settings(output_dir=tmp_path)
    pipe = CardPipeline(
        settings=settings,
        synthesizer=synth,  # type: ignore[arg-type]
        improver=improver,
    )
    return pipe, synth


def test_content_from_text_sanitizes_and_wraps(tmp_path: Path) -> None:
    pipe, _ = _pipeline(tmp_path)
    content = pipe.content_from_text("Merry [friend] Christmas")
    assert all(len(line) <= pipe.settings.paper.chars_per_line for line in content.lines)
    assert "[" not in content.text


def test_render_text_writes_svg_and_gcode(tmp_path: Path) -> None:
    pipe, synth = _pipeline(tmp_path)
    result = pipe.render_text("Merry Christmas")
    assert result.svg_path.exists()
    assert result.gcode_path.exists()
    assert result.svg_path.suffix == ".svg"
    assert result.gcode_path.read_text().startswith("G90;")
    assert synth.calls


def test_render_passes_lines_to_synthesizer(tmp_path: Path) -> None:
    pipe, synth = _pipeline(tmp_path)
    content = pipe.content_from_text("Merry Christmas")
    pipe.render(content)
    assert synth.calls[0] == content.lines


def test_render_uses_plotter_speed(tmp_path: Path) -> None:
    settings = Settings(output_dir=tmp_path, plotter=PlotterSettings(draw_speed=1234))
    pipe = CardPipeline(settings=settings, synthesizer=FakeSynthesizer())  # type: ignore[arg-type]
    result = pipe.render_text("Merry")
    assert "G1 F1234 " in result.gcode_path.read_text()


def test_render_uses_layout_alignment(tmp_path: Path) -> None:
    settings = Settings(output_dir=tmp_path, layout=LayoutSettings(align=Align.RIGHT))
    pipe = CardPipeline(settings=settings, synthesizer=FakeSynthesizer())  # type: ignore[arg-type]
    result = pipe.render_text("Merry")
    points = np.vstack([stroke.points for stroke in result.layout.lines[0].strokes])
    expected = pipe.settings.paper.width - pipe.settings.paper.margin / 2
    assert float(points[:, 0].max()) == pytest.approx(expected)


async def test_improve_text_sanitizes_reply(tmp_path: Path) -> None:
    pipe, _ = _pipeline(tmp_path, FakeImprover("Merry [name] Christmas"))
    improved = await pipe.improve_text("merry xmas")
    assert "[" not in improved


async def test_improve_text_without_improver_raises(tmp_path: Path) -> None:
    pipe, _ = _pipeline(tmp_path)
    assert pipe.can_improve is False
    with pytest.raises(CardTextError):
        await pipe.improve_text("merry xmas")


def test_can_improve_true_with_improver(tmp_path: Path) -> None:
    pipe, _ = _pipeline(tmp_path, FakeImprover("hi"))
    assert pipe.can_improve is True
