"""The end-to-end card pipeline: text to strokes to SVG and GCODE."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from .domain import CardContent
from .embellish.library import EmbellishmentLibrary
from .embellish.sketch import build_sketcher
from .errors import CardTextError, EmbellishmentError
from .handwriting.synthesizer import HandwritingSpec, HandwritingSynthesizer
from .render.gcode import GcodeProfile, write_gcode
from .render.layout import AdornedText, Gap, LayoutSpec, layout_card, make_policy
from .render.svg import SvgStyle, write_svg
from .text.sanitize import sanitize
from .text.tokens import DrawingItem, GapItem, TextItem, parse_items, text_lines

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from .embellish.sketch import EmbellishmentSketcher
    from .handwriting.synthesizer import StrokeLine
    from .render.geometry import Layout
    from .render.layout.items import Drawing, LayoutItem
    from .render.layout.scale import ScalePolicy
    from .settings import OpenRouterSettings, Settings
    from .text.llm import TextImprover
    from .text.tokens import CardItem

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
    embellishments: EmbellishmentLibrary | None = None
    sketcher_factory: (
        Callable[[OpenRouterSettings], EmbellishmentSketcher | None] | None
    ) = None
    _spec: LayoutSpec = field(init=False, repr=False)
    _policy: ScalePolicy = field(init=False, repr=False)
    _svg_style: SvgStyle = field(init=False, repr=False)
    _gcode_profile: GcodeProfile = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._spec = LayoutSpec(
            paper=self.settings.paper,
            align=self.settings.layout.align,
            v_align=self.settings.layout.v_align,
            line_spacing=self.settings.layout.line_spacing,
            par_spacing=self.settings.layout.par_spacing,
            embellishment_height=self.settings.layout.embellishment_height,
        )
        self._policy = make_policy(
            self.settings.layout.scale,
            self.settings.layout.max_line_height_mm,
        )
        self._svg_style = SvgStyle()
        self._gcode_profile = GcodeProfile.from_settings(self.settings.plotter)
        if self.embellishments is None:
            self.embellishments = EmbellishmentLibrary()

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
        items = parse_items(
            clean,
            self.settings.paper.chars_per_line,
            self.settings.layout.heading_scale,
        )
        lines = text_lines(items)
        return CardContent(text=clean, lines=lines, items=items)

    def render(self, content: CardContent) -> CardResult:
        """Synthesize strokes and write the SVG and GCODE files."""
        drawings = self._resolve_drawings(content.items)
        spec = HandwritingSpec(
            style=self.settings.handwriting.style,
            bias=self.settings.handwriting.bias,
            seed=self.settings.handwriting.seed,
        )
        strokes = self.synthesizer.synthesize(content.lines, spec)
        layout = layout_card(_layout_items(content, strokes, drawings), self._spec, self._policy)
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

    def _resolve_drawings(self, items: list[CardItem]) -> dict[str, Drawing]:
        library = self._library
        names = _drawing_names(items)
        if not names:
            return {}
        missing = library.missing(names)
        if missing:
            if not self._can_generate:
                raise _missing_error(missing)
            self._generate_missing(missing)
            missing = library.missing(names)
            if missing:
                raise _missing_error(missing)
        height = self.settings.layout.embellishment_height
        return {name: library.get(name, height) for name in names}

    @property
    def _can_generate(self) -> bool:
        return self.sketcher_factory is not None or self.settings.openrouter.enabled

    def _generate_missing(self, names: list[str]) -> None:
        """Generate the missing sketches and write them to the user folder."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise EmbellishmentError(
                "cannot generate an embellishment inside an active event loop; "
                "draw the card in a worker thread"
            )
        user_dir = self._library.user_dir
        user_dir.mkdir(parents=True, exist_ok=True)

        async def run() -> None:
            sketcher = self._build_sketcher()
            if sketcher is None:
                raise EmbellishmentError(
                    "no API key configured; the Improve action is unavailable"
                )
            try:
                for name in names:
                    svg = await sketcher.sketch(name)
                    _write_asset(user_dir / f"{name}.svg", svg)
            finally:
                await sketcher.aclose()

        asyncio.run(run())

    def _build_sketcher(self) -> EmbellishmentSketcher | None:
        if self.sketcher_factory is not None:
            return self.sketcher_factory(self.settings.openrouter)
        return build_sketcher(self.settings.openrouter)

    @property
    def _library(self) -> EmbellishmentLibrary:
        library = self.embellishments
        if library is None:  # pragma: no cover - __post_init__ sets it
            raise EmbellishmentError("the embellishment library is not configured")
        return library


def _missing_error(missing: list[str]) -> EmbellishmentError:
    commands = ", ".join(f"jingle-scribble sketch {name}" for name in missing)
    return EmbellishmentError(f"missing embellishments: {commands}")


def _write_asset(path: Path, svg: str) -> None:
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(svg)
    except FileExistsError:
        return


def _layout_items(
    content: CardContent,
    strokes: list[StrokeLine],
    drawings: dict[str, Drawing],
) -> list[LayoutItem]:
    if not content.items:
        return list(strokes)
    items: list[LayoutItem] = []
    cursor = 0
    for item in content.items:
        if isinstance(item, TextItem):
            items.extend(
                _text_layout_items(item, strokes, drawings, cursor)
            )
            cursor += len(item.lines)
            continue
        if isinstance(item, GapItem):
            items.append(Gap(length=item.length))
            continue
        if isinstance(item, DrawingItem):
            items.append(replace(drawings[item.name], align=item.align))
    return items


def _drawing_names(items: list[CardItem]) -> list[str]:
    names: list[str] = []
    for item in items:
        if isinstance(item, DrawingItem):
            names.append(item.name)
        elif isinstance(item, TextItem):
            for decoration in item.decorations:
                if decoration.leading is not None:
                    names.append(decoration.leading)
                if decoration.trailing is not None:
                    names.append(decoration.trailing)
    return list(dict.fromkeys(names))


def _text_layout_items(
    item: TextItem,
    strokes: list[StrokeLine],
    drawings: dict[str, Drawing],
    cursor: int,
) -> list[LayoutItem]:
    placed: list[LayoutItem] = []
    for index, _line in enumerate(item.lines):
        stroke = replace(
            strokes[cursor + index],
            align=item.align,
            size=item.size or 1.0,
        )
        decoration = (
            item.decorations[index] if index < len(item.decorations) else None
        )
        if decoration is None or (
            decoration.leading is None and decoration.trailing is None
        ):
            placed.append(stroke)
            continue
        placed.append(
            AdornedText(
                line=stroke,
                leading=(
                    drawings[decoration.leading]
                    if decoration.leading is not None
                    else None
                ),
                trailing=(
                    drawings[decoration.trailing]
                    if decoration.trailing is not None
                    else None
                ),
                align=item.align,
            )
        )
    return placed


__all__ = ["CardPipeline", "CardResult"]
