from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from jingle_scribble.embellish.humanize import humanize
from jingle_scribble.embellish.library import EmbellishmentLibrary
from jingle_scribble.embellish.resample import resample_stroke
from jingle_scribble.embellish.svgpath import load_svg
from jingle_scribble.errors import EmbellishmentError


def _write(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_flatten_relative_commands_arcs_and_close(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "shape.svg",
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
        <g><path d="M10,10 l20,0 a10,10 0 0 1 0,20 z"/></g>
        </svg>""",
    )
    parsed = load_svg(path)
    assert parsed.view_box == (0.0, 0.0, 100.0, 100.0)
    assert len(parsed.strokes) == 1
    assert parsed.strokes[0].shape[0] > 4


@pytest.mark.parametrize(
    "body",
    [
        '<svg viewBox="0 0 10 10"><use href="#x"/></svg>',
        '<svg viewBox="0 0 10 10"><path transform="scale(2)" d="M0,0 L1,1"/></svg>',
        '<svg viewBox="0 0 10 10"><text>hi</text></svg>',
        '<svg viewBox="0 0 10 10"><rect width="1" height="1"/></svg>',
    ],
)
def test_rejects_unsupported_svg_content(tmp_path: Path, body: str) -> None:
    path = _write(tmp_path / "bad.svg", body)
    with pytest.raises(EmbellishmentError):
        load_svg(path)


def test_view_box_falls_back_to_width_and_height(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "size.svg",
        '<svg width="20px" height="30px"><path d="M0,0 L20,30"/></svg>',
    )
    assert load_svg(path).view_box == (0.0, 0.0, 20.0, 30.0)


def test_invalid_view_box_raises(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "bad-viewbox.svg",
        '<svg viewBox="0 0 0 100"><path d="M0,0 L10,10"/></svg>',
    )
    with pytest.raises(EmbellishmentError):
        load_svg(path)


def test_library_prefers_the_user_file(tmp_path: Path) -> None:
    user = tmp_path / "user"
    bundled = tmp_path / "bundled"
    _write(
        bundled / "star.svg",
        '<svg viewBox="0 0 100 100"><path d="M10,10 L90,10 L50,90 Z"/></svg>',
    )
    _write(
        user / "star.svg",
        '<svg viewBox="0 0 100 100"><path d="M9,9 L91,9 L50,60 Z"/></svg>',
    )
    library = EmbellishmentLibrary(user_dir=user, bundled_dir=bundled)
    drawing = library.get("star")
    assert drawing.width == pytest.approx(82.0 / 51.0)
    assert library.source("star").bundled is False
    assert library.overrides() == ["star"]


def test_library_uses_the_bundled_asset(tmp_path: Path) -> None:
    library = EmbellishmentLibrary(
        user_dir=tmp_path / "user",
        bundled_dir=tmp_path / "bundled",
    )
    assert library.missing(["star"]) == ["star"]
    _write(
        tmp_path / "bundled" / "star.svg",
        '<svg viewBox="0 0 100 100"><path d="M10,10 L90,10 L50,90 Z"/></svg>',
    )
    assert library.missing(["star"]) == []
    assert library.get("star").width == pytest.approx(1.0)


def test_library_rejects_an_unknown_name(tmp_path: Path) -> None:
    library = EmbellishmentLibrary(user_dir=tmp_path / "user", bundled_dir=tmp_path)
    with pytest.raises(EmbellishmentError):
        library.get("../secrets")


def test_library_rejects_a_degenerate_drawing(tmp_path: Path) -> None:
    bundled = tmp_path / "bundled"
    _write(
        bundled / "flat.svg",
        '<svg viewBox="0 0 100 100"><path d="M10,10 L90,10"/></svg>',
    )
    library = EmbellishmentLibrary(user_dir=tmp_path / "user", bundled_dir=bundled)
    with pytest.raises(EmbellishmentError):
        library.get("flat")


def test_library_cache_returns_the_same_drawing(tmp_path: Path) -> None:
    bundled = tmp_path / "bundled"
    _write(
        bundled / "star.svg",
        '<svg viewBox="0 0 100 100"><path d="M10,10 L90,10 L50,90 Z"/></svg>',
    )
    library = EmbellishmentLibrary(user_dir=tmp_path / "user", bundled_dir=bundled)
    assert library.get("star") is library.get("star")


def test_resample_uses_the_requested_step() -> None:
    points = np.array([[0.0, 0.0], [5.0, 0.0]])
    resampled = resample_stroke(points, 0.5)
    distances = np.hypot(*np.diff(resampled, axis=0).T)
    assert resampled.shape[0] == 11
    assert distances == pytest.approx(0.5)


def test_resample_keeps_a_single_point() -> None:
    points = np.array([[1.0, 2.0]])
    assert resample_stroke(points, 0.5).shape == (1, 2)


def test_resample_rejects_a_bad_step() -> None:
    with pytest.raises(ValueError):
        resample_stroke(np.array([[0.0, 0.0], [1.0, 1.0]]), 0.0)


def test_humanize_is_deterministic_for_a_fixed_seed(tmp_path: Path) -> None:
    bundled = tmp_path / "bundled"
    _write(
        bundled / "star.svg",
        '<svg viewBox="0 0 100 100"><path d="M10,10 L90,10 L50,90 Z"/></svg>',
    )
    library = EmbellishmentLibrary(user_dir=tmp_path / "user", bundled_dir=bundled)
    drawing = library.get("star")
    first = humanize(drawing, seed=7, index=2)
    second = humanize(drawing, seed=7, index=2)
    assert np.array_equal(first.strokes[0].points, second.strokes[0].points)
    assert first.width != pytest.approx(drawing.width)


def test_bundled_assets_all_load() -> None:
    library = EmbellishmentLibrary()
    for name in ("heart", "star", "snowflake", "tree", "bell", "divider"):
        drawing = library.get(name)
        assert drawing.strokes
        assert drawing.width > 0.0


def test_cache_drops_a_stale_file_entry(tmp_path: Path) -> None:
    bundled = tmp_path / "bundled"
    path = _write(
        bundled / "star.svg",
        '<svg viewBox="0 0 100 100"><path d="M10,10 L90,10 L50,90 Z"/></svg>',
    )
    library = EmbellishmentLibrary(user_dir=tmp_path / "user", bundled_dir=bundled)
    library.get("star")
    stamp = path.stat().st_mtime_ns
    os.utime(path, ns=(stamp + 1_000_000, stamp + 1_000_000))
    library.get("star")
    assert len(library._cache) == 1
