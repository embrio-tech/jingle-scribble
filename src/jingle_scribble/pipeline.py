"""The end-to-end card pipeline: text to strokes to SVG and GCODE."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .domain import CardContent, CardRequest, Language, PaperSpec, Tone
from .handwriting.synthesizer import HandwritingSpec, HandwritingSynthesizer
from .render.gcode import write_gcode
from .render.layout import Layout, layout_card
from .render.svg import write_svg
from .text.llm import OpenRouterGenerator
from .text.sanitize import sanitize
from .text.wrap import wrap_text

if TYPE_CHECKING:
    from pathlib import Path

    from .settings import Settings
    from .text.llm import TextGenerator

SVG_NAME = "card.svg"
GCODE_NAME = "card.gcode"


@dataclass
class CardResult:
    """The files and layout produced for one card."""

    content: CardContent
    layout: Layout
    svg_path: Path
    gcode_path: Path


@dataclass
class CardPipeline:
    """Generate card text, synthesize handwriting, and render the files."""

    settings: Settings
    generator: TextGenerator
    synthesizer: HandwritingSynthesizer
    _paper: PaperSpec = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._paper = PaperSpec(
            width=self.settings.paper.width,
            height=self.settings.paper.height,
            margin=self.settings.paper.margin,
            chars_per_line=self.settings.paper.chars_per_line,
            line_spacing=self.settings.handwriting.line_spacing,
            par_spacing=self.settings.handwriting.par_spacing,
        )

    async def generate_text(self, request: CardRequest) -> CardContent:
        """Generate and lay out card text for a request."""
        raw = await self.generator.generate(request)
        text = sanitize(raw)
        lines = wrap_text(text, self.settings.paper.chars_per_line)
        return CardContent(
            text=text,
            lines=lines,
            language=request.language,
            tone=request.tone,
        )

    def render(self, content: CardContent) -> CardResult:
        """Synthesize strokes and write the SVG and GCODE files."""
        spec = HandwritingSpec(
            style=self.settings.handwriting.style,
            bias=self.settings.handwriting.bias,
            seed=self.settings.handwriting.seed,
        )
        strokes = self.synthesizer.synthesize(content.lines, spec)
        layout = layout_card(strokes, self._paper)
        output_dir = self.settings.resolved_output_dir()
        svg_path = write_svg(layout, output_dir / SVG_NAME)
        gcode_path = write_gcode(layout, output_dir / GCODE_NAME)
        return CardResult(
            content=content,
            layout=layout,
            svg_path=svg_path,
            gcode_path=gcode_path,
        )

    async def run(self, request: CardRequest) -> CardResult:
        """Generate text and render the card files."""
        content = await self.generate_text(request)
        return self.render(content)

    def content_from_text(
        self,
        text: str,
        language: Language | None = None,
        tone: Tone | None = None,
    ) -> CardContent:
        """Build card content from edited text."""
        clean = sanitize(text)
        lines = wrap_text(clean, self.settings.paper.chars_per_line)
        return CardContent(
            text=clean,
            lines=lines,
            language=language or Language.ENGLISH,
            tone=tone or Tone.INFORMAL,
        )

    def render_text(
        self,
        text: str,
        language: Language | None = None,
        tone: Tone | None = None,
    ) -> CardResult:
        """Sanitize, wrap, and render edited text."""
        return self.render(self.content_from_text(text, language, tone))


def build_generator(settings: Settings) -> OpenRouterGenerator:
    """Build the default OpenRouter text generator."""
    return OpenRouterGenerator(settings.openrouter)
