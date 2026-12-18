from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from jingle_scribble.domain import CardRequest, Language
from jingle_scribble.handwriting.synthesizer import HandwritingSpec, StrokeLine
from jingle_scribble.pipeline import CardPipeline
from jingle_scribble.settings import Settings


class FakeGenerator:
    def __init__(self, text: str) -> None:
        self._text = text

    async def generate(self, request: CardRequest) -> str:
        del request
        return self._text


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


@pytest.fixture()
def pipeline(tmp_path: Path) -> tuple[CardPipeline, FakeSynthesizer]:
    synth = FakeSynthesizer()
    settings = Settings(output_dir=tmp_path)
    pipe = CardPipeline(
        settings=settings,
        generator=FakeGenerator("Merry Christmas [friend] and a happy new year"),
        synthesizer=synth,  # type: ignore[arg-type]
    )
    return pipe, synth


async def test_generate_text_sanitizes_and_wraps(
    pipeline: tuple[CardPipeline, FakeSynthesizer],
) -> None:
    pipe, _ = pipeline
    content = await pipe.generate_text(CardRequest(recipient="Anna", language=Language.ENGLISH))
    assert content.language is Language.ENGLISH
    assert all(len(line) <= pipe.settings.paper.chars_per_line for line in content.lines)


async def test_run_writes_svg_and_gcode(
    pipeline: tuple[CardPipeline, FakeSynthesizer],
) -> None:
    pipe, synth = pipeline
    result = await pipe.run(CardRequest(recipient="Anna"))
    assert result.svg_path.exists()
    assert result.gcode_path.exists()
    assert result.svg_path.suffix == ".svg"
    assert result.gcode_path.read_text().startswith("G90;")
    assert synth.calls


async def test_run_passes_lines_to_synthesizer(
    pipeline: tuple[CardPipeline, FakeSynthesizer],
) -> None:
    pipe, synth = pipeline
    content = await pipe.generate_text(CardRequest(recipient="Anna"))
    pipe.render(content)
    assert synth.calls[0] == content.lines
