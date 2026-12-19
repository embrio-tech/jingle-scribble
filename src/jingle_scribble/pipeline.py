"""The end-to-end card pipeline: text to strokes to SVG and GCODE."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .domain import CardContent
from .errors import CardTextError
from .handwriting.synthesizer import HandwritingSpec, HandwritingSynthesizer
from .render.gcode import GcodeProfile, write_gcode
from .render.layout import LayoutSpec, layout_card
from .render.svg import SvgStyle, write_svg
from .text.sanitize import sanitize
from .text.wrap import wrap_text

if TYPE_CHECKING:
    from pathlib import Path

    from .render.geometry import Layout
    from .settings import Settings
    from .text.llm import TextImprover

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
    """Improve card text, synthesize handwriting, and render the files."""

    settings: Settings
    synthesizer: HandwritingSynthesizer
    improver: TextImprover | None = None
    _spec: LayoutSpec = field(init=False, repr=False)
    _svg_style: SvgStyle = field(init=False, repr=False)
    _gcode_profile: GcodeProfile = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._spec = LayoutSpec(
            paper=self.settings.paper,
            align=self.settings.layout.align,
            line_spacing=self.settings.layout.line_spacing,
            par_spacing=self.settings.layout.par_spacing,
        )
        self._svg_style = SvgStyle()
        self._gcode_profile = GcodeProfile.from_settings(self.settings.plotter)

    @property
    def can_improve(self) -> bool:
        """Return True when a text improver is available."""
        return self.improver is not None

    async def improve_text(self, text: str) -> str:
        """Improve the text and return drawable characters only."""
        if self.improver is None:
            raise CardTextError("no API key configured; the Improve action is unavailable")
        improved = await self.improver.improve(text)
        return sanitize(improved)

    def content_from_text(self, text: str) -> CardContent:
        """Build card content from text."""
        clean = sanitize(text)
        lines = wrap_text(clean, self.settings.paper.chars_per_line)
        return CardContent(text=clean, lines=lines)

    def render(self, content: CardContent) -> CardResult:
        """Synthesize strokes and write the SVG and GCODE files."""
        spec = HandwritingSpec(
            style=self.settings.handwriting.style,
            bias=self.settings.handwriting.bias,
            seed=self.settings.handwriting.seed,
        )
        strokes = self.synthesizer.synthesize(content.lines, spec)
        layout = layout_card(strokes, self._spec)
        output_dir = self.settings.resolved_output_dir()
        svg_path = write_svg(layout, output_dir / SVG_NAME, self._svg_style)
        gcode_path = write_gcode(layout, output_dir / GCODE_NAME, self._gcode_profile)
        return CardResult(
            content=content,
            layout=layout,
            svg_path=svg_path,
            gcode_path=gcode_path,
        )

    def render_text(self, text: str) -> CardResult:
        """Sanitize, wrap, and render text."""
        return self.render(self.content_from_text(text))
