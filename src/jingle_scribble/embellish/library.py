"""The embellishment library: user files first, bundled assets second.

Every SVG is normalized to unit height, centered on both axes, and resampled
for the plotter. Invalid assets raise ``EmbellishmentError`` instead of
producing a broken card.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..errors import EmbellishmentError
from ..paths import home_dir
from ..render.geometry import PenStroke
from ..render.layout.items import Drawing
from .resample import RESAMPLE_MM, resample_drawing
from .svgpath import load_svg

EMBELLISHMENT_DIR_NAME = "embellishments"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
MAX_STROKES = 30
MAX_POINTS = 5000
MIN_BBOX_FRACTION = 0.02
DEFAULT_HEIGHT_MM = 12.0
BUNDLED_DIR = Path(__file__).parent / "assets"


@dataclass(frozen=True)
class EmbellishmentSource:
    """One resolved embellishment name and its file."""

    name: str
    path: Path
    bundled: bool


class EmbellishmentLibrary:
    """Resolve names to normalized drawings with a small mtime cache."""

    def __init__(
        self,
        user_dir: Path | None = None,
        bundled_dir: Path | None = None,
    ) -> None:
        self.user_dir = user_dir or home_dir() / EMBELLISHMENT_DIR_NAME
        self.bundled_dir = bundled_dir or BUNDLED_DIR
        self._cache: dict[tuple[str, int, float], Drawing] = {}

    def get(self, name: str, height_mm: float = DEFAULT_HEIGHT_MM) -> Drawing:
        """Return a normalized drawing, or raise ``EmbellishmentError``."""
        source = self.source(name)
        try:
            mtime = source.path.stat().st_mtime_ns
        except OSError as error:
            raise EmbellishmentError(f"cannot read {source.path}: {error}") from error
        key = (str(source.path), mtime, height_mm)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        drawing = self._load(source.path, height_mm)
        self._cache = {item: value for item, value in self._cache.items() if item[0] != key[0]}
        self._cache[key] = drawing
        return drawing

    def source(self, name: str) -> EmbellishmentSource:
        """Return the winning file for ``name``, user first."""
        if not NAME_RE.fullmatch(name):
            raise EmbellishmentError(f"invalid embellishment name {name!r}")
        user_path = self.user_dir / f"{name}.svg"
        if user_path.is_file():
            return EmbellishmentSource(name=name, path=user_path, bundled=False)
        bundled_path = self.bundled_dir / f"{name}.svg"
        if bundled_path.is_file():
            return EmbellishmentSource(name=name, path=bundled_path, bundled=True)
        raise EmbellishmentError(
            f"embellishment {name!r} is missing; run "
            f"`jingle-scribble sketch {name}` or add {user_path}"
        )

    def missing(self, names: list[str]) -> list[str]:
        """Return the names that have no user file and no bundled file."""
        return [name for name in names if not self._exists(name)]

    def overrides(self) -> list[str]:
        """Return the bundled names that a user file overrides."""
        bundled = {path.stem for path in self.bundled_dir.glob("*.svg")}
        user = {path.stem for path in self.user_dir.glob("*.svg")}
        return sorted(bundled & user)

    def user_count(self) -> int:
        return len(list(self.user_dir.glob("*.svg")))

    def bundled_count(self) -> int:
        return len(list(self.bundled_dir.glob("*.svg")))

    def _exists(self, name: str) -> bool:
        if not NAME_RE.fullmatch(name):
            return False
        return (self.user_dir / f"{name}.svg").is_file() or (
            self.bundled_dir / f"{name}.svg"
        ).is_file()

    def _load(self, path: Path, height_mm: float) -> Drawing:
        if height_mm <= 0.0:
            raise EmbellishmentError("the embellishment height must be positive")
        parsed = load_svg(path)
        strokes = [np.asarray(points, dtype=float) for points in parsed.strokes]
        if not 1 <= len(strokes) <= MAX_STROKES:
            raise EmbellishmentError(
                f"{path}: {len(strokes)} strokes; the limit is {MAX_STROKES}"
            )
        all_points = np.vstack(strokes)
        if not np.isfinite(all_points).all():
            raise EmbellishmentError(f"{path}: the path has a non-finite coordinate")
        minimum = all_points.min(axis=0)
        maximum = all_points.max(axis=0)
        width = float(maximum[0] - minimum[0])
        height = float(maximum[1] - minimum[1])
        if width < MIN_BBOX_FRACTION * parsed.view_box[2]:
            raise EmbellishmentError(f"{path}: the drawing is too narrow")
        if height < MIN_BBOX_FRACTION * parsed.view_box[3]:
            raise EmbellishmentError(f"{path}: the drawing is too short")
        center = (minimum + maximum) / 2.0
        normalized = tuple((points - center) / height for points in strokes)
        resampled, count = resample_drawing(normalized, RESAMPLE_MM / height_mm)
        if count > MAX_POINTS:
            raise EmbellishmentError(
                f"{path}: {count} points after resampling; the limit is {MAX_POINTS}"
            )
        drawing_width = width / height
        return Drawing(
            strokes=tuple(PenStroke(points=points) for points in resampled),
            width=drawing_width,
        )


__all__ = ["EmbellishmentLibrary", "EmbellishmentSource"]
