from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest

from jingle_scribble.domain import PaperSpec
from jingle_scribble.embellish.library import EmbellishmentLibrary
from jingle_scribble.errors import CardTextError, EmbellishmentError
from jingle_scribble.handwriting.synthesizer import HandwritingSpec, StrokeLine
from jingle_scribble.pipeline import CardPipeline
from jingle_scribble.render.layout import Align
from jingle_scribble.settings import (
    LayoutSettings,
    OpenRouterSettings,
    PlotterSettings,
    Settings,
)
from jingle_scribble.text.tokens import TextItem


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
            coords = np.array([[0.0, -0.5, 0.0], [5.0, 0.5, 0.0], [10.0, -0.5, 1.0]], dtype=float)
            strokes.append(StrokeLine(coords=coords, text=line))
        return strokes


VALID_SVG = '<svg viewBox="0 0 100 100"><path d="M10,10 L90,10 L50,90 Z"/></svg>'


class FakeSketcher:
    def __init__(self, svg: str = VALID_SVG, error: Exception | None = None) -> None:
        self._svg = svg
        self._error = error
        self.calls: list[str] = []
        self.closed = False

    async def sketch(self, name: str, prompt: str | None = None) -> str:
        del prompt
        self.calls.append(name)
        if self._error is not None:
            raise self._error
        return self._svg

    async def aclose(self) -> None:
        self.closed = True


def _sketch_pipeline(
    tmp_path: Path, sketcher: FakeSketcher
) -> tuple[CardPipeline, EmbellishmentLibrary]:
    library = EmbellishmentLibrary(
        user_dir=tmp_path / "embellishments",
        bundled_dir=tmp_path / "no-bundled",
    )
    settings = Settings(
        output_dir=tmp_path / "output",
        openrouter=OpenRouterSettings(api_key="key"),
    )
    pipe = CardPipeline(
        settings=settings,
        synthesizer=FakeSynthesizer(),  # type: ignore[arg-type]
        embellishments=library,
        sketcher_factory=lambda _settings: sketcher,  # type: ignore[arg-type,return-value]
    )
    return pipe, library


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


def test_render_uses_plotter_feed_limits(tmp_path: Path) -> None:
    plotter = PlotterSettings(feed_scale=1.0, min_feed_rate=1234, max_feed_rate=1234)
    settings = Settings(output_dir=tmp_path, plotter=plotter)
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


def test_content_keeps_tokens_and_flattens_text(tmp_path: Path) -> None:
    pipe, _ = _pipeline(tmp_path)
    content = pipe.content_from_text("Merry {star} and [2cm] happy")
    assert content.lines == ["Merry", "and", "happy"]
    assert [type(item).__name__ for item in content.items] == [
        "TextItem",
        "DrawingItem",
        "TextItem",
        "GapItem",
        "TextItem",
    ]


def test_render_gap_moves_the_next_line(tmp_path: Path) -> None:
    pipe, synth = _pipeline(tmp_path)
    result = pipe.render_text("one [2cm] two")
    assert synth.calls[0] == ["one", "two"]
    first = result.layout.lines[0].strokes[0].points
    second = result.layout.lines[1].strokes[0].points
    assert float(second[:, 1].min() - first[:, 1].min()) == pytest.approx(
        float(first[:, 1].max() - first[:, 1].min()) + 20.0
    )


def test_render_bundled_drawing_adds_a_placed_line(tmp_path: Path) -> None:
    pipe, synth = _pipeline(tmp_path)
    result = pipe.render_text("Merry {star} Christmas")
    assert synth.calls[0] == ["Merry", "Christmas"]
    assert len(result.layout.lines) == 3
    feeds = [int(value) for value in re.findall(r"F(\d+)", result.gcode_path.read_text())]
    assert feeds
    assert all(100 <= value <= 2000 for value in feeds)


def test_render_missing_embellishment_raises_before_synthesis(tmp_path: Path) -> None:
    pipe, synth = _pipeline(tmp_path)
    with pytest.raises(EmbellishmentError, match="jingle-scribble sketch nope"):
        pipe.render_text("Merry {nope} Christmas")
    assert synth.calls == []


async def test_improve_keeps_tokens(tmp_path: Path) -> None:
    pipe, _ = _pipeline(tmp_path, FakeImprover("Merry {star} and [2cm] bright"))
    improved = await pipe.improve_text("merry star")
    assert "{star}" in improved
    assert "[2cm]" in improved


def test_render_generates_a_missing_embellishment(tmp_path: Path) -> None:
    sketcher = FakeSketcher()
    pipe, library = _sketch_pipeline(tmp_path, sketcher)
    result = pipe.render_text("Merry {sparkle} Christmas")
    assert sketcher.calls == ["sparkle"]
    assert sketcher.closed is True
    assert (library.user_dir / "sparkle.svg").exists()
    assert len(result.layout.lines) == 3


def test_render_generates_each_missing_name(tmp_path: Path) -> None:
    sketcher = FakeSketcher()
    pipe, library = _sketch_pipeline(tmp_path, sketcher)
    pipe.render_text("Merry {sparkle} and {holly}")
    assert sketcher.calls == ["sparkle", "holly"]
    assert (library.user_dir / "sparkle.svg").exists()
    assert (library.user_dir / "holly.svg").exists()


def test_render_does_not_regenerate_an_existing_asset(tmp_path: Path) -> None:
    sketcher = FakeSketcher()
    pipe, library = _sketch_pipeline(tmp_path, sketcher)
    library.user_dir.mkdir(parents=True)
    (library.user_dir / "sparkle.svg").write_text(VALID_SVG, encoding="utf-8")
    pipe.render_text("Merry {sparkle}")
    assert sketcher.calls == []


def test_render_reports_a_sketch_failure(tmp_path: Path) -> None:
    sketcher = FakeSketcher(error=EmbellishmentError("model failed"))
    pipe, library = _sketch_pipeline(tmp_path, sketcher)
    with pytest.raises(EmbellishmentError, match="model failed"):
        pipe.render_text("Merry {sparkle}")
    assert sketcher.closed is True
    assert not (library.user_dir / "sparkle.svg").exists()


def _y_extent(result_layout: object, index: int) -> tuple[float, float]:
    lines = result_layout.lines  # type: ignore[attr-defined]
    ys = np.vstack([stroke.points for stroke in lines[index].strokes])[:, 1]
    return float(ys.min()), float(ys.max())


def test_render_places_a_leading_drawing_on_the_text_line(tmp_path: Path) -> None:
    sketcher = FakeSketcher()
    pipe, _library = _sketch_pipeline(tmp_path, sketcher)
    result = pipe.render_text("{sparkle} hello")
    assert sketcher.calls == ["sparkle"]
    assert len(result.layout.lines) == 2
    drawing_top, drawing_bottom = _y_extent(result.layout, 0)
    text_top, text_bottom = _y_extent(result.layout, 1)
    assert drawing_top <= text_top
    assert text_bottom <= drawing_bottom


def test_render_places_a_trailing_drawing_on_the_text_line(tmp_path: Path) -> None:
    sketcher = FakeSketcher()
    pipe, _library = _sketch_pipeline(tmp_path, sketcher)
    result = pipe.render_text("hello {sparkle}")
    assert sketcher.calls == ["sparkle"]
    assert len(result.layout.lines) == 2
    text_top, text_bottom = _y_extent(result.layout, 0)
    drawing_top, drawing_bottom = _y_extent(result.layout, 1)
    assert drawing_top <= text_top
    assert text_bottom <= drawing_bottom


def test_render_applies_per_line_alignment_markers(tmp_path: Path) -> None:
    left = 16.0 / 2
    box = 105.0 - 16.0
    settings = Settings(output_dir=tmp_path, layout=LayoutSettings(align=Align.LEFT))
    pipe = CardPipeline(settings=settings, synthesizer=FakeSynthesizer())  # type: ignore[arg-type]
    result = pipe.render_text("wide wide wide\n> hi")
    wide = np.vstack([stroke.points for stroke in result.layout.lines[0].strokes])
    right_line = np.vstack([stroke.points for stroke in result.layout.lines[1].strokes])
    assert float(right_line[:, 0].max()) == pytest.approx(left + box)
    assert float(wide[:, 0].min()) == pytest.approx(left)


def test_render_scales_a_heading_line_larger(tmp_path: Path) -> None:
    settings = Settings(output_dir=tmp_path, layout=LayoutSettings(align=Align.LEFT))
    pipe = CardPipeline(settings=settings, synthesizer=FakeSynthesizer())  # type: ignore[arg-type]
    result = pipe.render_text("body body body body\n# Title")
    body = np.vstack([stroke.points for stroke in result.layout.lines[0].strokes])
    title = np.vstack([stroke.points for stroke in result.layout.lines[1].strokes])
    body_height = float(body[:, 1].max() - body[:, 1].min())
    title_height = float(title[:, 1].max() - title[:, 1].min())
    assert title_height > body_height


def test_render_uses_the_configured_heading_scale(tmp_path: Path) -> None:
    settings = Settings(
        output_dir=tmp_path,
        layout=LayoutSettings(align=Align.LEFT, heading_scale=2.0),
        paper=PaperSpec(chars_per_line=20),
    )
    pipe = CardPipeline(settings=settings, synthesizer=FakeSynthesizer())  # type: ignore[arg-type]
    content = pipe.content_from_text("body body\n# Title")
    sizes = [item.size for item in content.items if isinstance(item, TextItem)]
    assert 2.0 in sizes


def test_render_uses_the_configured_v_align(tmp_path: Path) -> None:
    settings = Settings(
        output_dir=tmp_path,
        layout=LayoutSettings(v_align="bottom"),
        paper=PaperSpec(height=300.0),
    )
    pipe = CardPipeline(settings=settings, synthesizer=FakeSynthesizer())  # type: ignore[arg-type]
    result = pipe.render_text("hi")
    points = np.vstack([stroke.points for stroke in result.layout.lines[0].strokes])
    assert float(points[:, 1].min()) > 100.0
