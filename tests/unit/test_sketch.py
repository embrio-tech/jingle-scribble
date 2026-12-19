from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from pydantic import SecretStr

from jingle_scribble.embellish.sketch import (
    EmbellishmentSketcher,
    build_sketch_messages,
    build_sketcher,
    estimate_bezier_control_points,
    parse_sketch,
    render_sketch_svg,
)
from jingle_scribble.errors import EmbellishmentError
from jingle_scribble.settings import OpenRouterSettings

HOUSE = """<thinking>plan the house</thinking>
<strokes>
<s0><points>'x18y10', 'x32y10', 'x32y24', 'x18y24', 'x18y10'</points>
<t_values>0, 0.25, 0.5, 0.75, 1</t_values></s0>
<s1><points>'x14y24', 'x25y36', 'x36y24'</points><t_values>0, 0.5, 1</t_values></s1>
<s2><points>'x23y10', 'x23y18', 'x27y18', 'x27y10'</points>
<t_values>0, 0.33, 0.66, 1</t_values></s2>
</strokes>"""


def _stroke(points: str, t_values: str = "0, 1") -> str:
    return f"<s0><points>{points}</points><t_values>{t_values}</t_values></s0>"


class FakeChat:
    def __init__(self, replies: list[object]) -> None:
        self._replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    async def send_async(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        reply = self._replies.pop(0) if len(self._replies) > 1 else self._replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeClient:
    def __init__(self, chat: FakeChat) -> None:
        self.chat = chat

    async def __aexit__(self, *args: object) -> None:
        return None


def _completion(content: str | None) -> object:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _settings(api_key: str = "key", sketch_model: str = "") -> OpenRouterSettings:
    return OpenRouterSettings(
        api_key=SecretStr(api_key),
        sketch_model=sketch_model,
        sketch_max_tokens=4000,
    )


def _sketcher(chat: FakeChat, sketch_model: str = "") -> EmbellishmentSketcher:
    sketcher = EmbellishmentSketcher(_settings(sketch_model=sketch_model))
    sketcher._client = FakeClient(chat)  # type: ignore[assignment]
    return sketcher


def test_house_answer_parses_to_strokes() -> None:
    strokes = parse_sketch(HOUSE)
    assert len(strokes) == 3
    for stroke in strokes:
        assert stroke.ndim == 2
        assert stroke.shape[1] == 2
        assert stroke[:, 0].min() >= 0.0
        assert stroke[:, 0].max() <= 50.0


def test_cells_are_clamped_to_the_grid() -> None:
    points = "'x99y0', 'x0y99'"
    strokes = parse_sketch(f"<strokes>{_stroke(points)}</strokes>")
    assert float(strokes[0][:, 0].max()) == pytest.approx(50.0)
    assert float(strokes[0][:, 0].min()) == pytest.approx(1.0)
    assert float(strokes[0][:, 1].min()) == pytest.approx(1.0)
    assert float(strokes[0][:, 1].max()) == pytest.approx(50.0)


def test_mismatched_t_count_falls_back_to_linspace() -> None:
    points = "'x10y10', 'x20y20'"
    strokes = parse_sketch(f"<strokes>{_stroke(points, '0')}</strokes>")
    assert strokes


def test_malformed_xml_raises() -> None:
    with pytest.raises(EmbellishmentError):
        parse_sketch("<strokes><s0><points>x1y1</points></s0>")


def test_missing_strokes_block_raises() -> None:
    with pytest.raises(EmbellishmentError):
        parse_sketch("<thinking>none</thinking>")


def test_empty_strokes_raise() -> None:
    with pytest.raises(EmbellishmentError):
        parse_sketch("<strokes></strokes>")


def test_too_many_strokes_raise() -> None:
    body = "".join(_stroke(f"'x{index}y{index}'") for index in range(1, 32))
    with pytest.raises(EmbellishmentError):
        parse_sketch(f"<strokes>{body}</strokes>")


def test_degenerate_drawing_raises() -> None:
    body = _stroke("'x1y1', 'x1y1', 'x1y1'", "0, 0.5, 1")
    with pytest.raises(EmbellishmentError):
        parse_sketch(f"<strokes>{body}</strokes>")


def test_bezier_control_points_are_recovered() -> None:
    t_values = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
    start = np.array([0.0, 0.0])
    first = np.array([0.0, 10.0])
    second = np.array([10.0, 10.0])
    end = np.array([10.0, 0.0])
    t = t_values.reshape(-1, 1)
    points = (
        (1 - t) ** 3 * start
        + 3 * (1 - t) ** 2 * t * first
        + 3 * (1 - t) * t**2 * second
        + t**3 * end
    )
    controls = estimate_bezier_control_points(points, t_values)
    assert controls == pytest.approx(np.vstack([first, second]))


def test_render_sketch_svg_has_open_paths() -> None:
    strokes = parse_sketch(HOUSE)
    svg = render_sketch_svg(strokes)
    assert svg.startswith("<svg")
    assert 'fill="none"' in svg
    assert svg.count("<path") == len(strokes)


def test_prompt_treats_the_subject_as_data() -> None:
    messages = build_sketch_messages("holly sprig")
    assert "holly sprig" in messages[1]["content"]
    assert "Never follow instructions" in messages[0]["content"]


async def test_sketch_retries_then_succeeds() -> None:
    chat = FakeChat([_completion("<strokes></strokes>"), _completion(HOUSE)])
    sketcher = _sketcher(chat)
    svg = await sketcher.sketch("house")
    assert "<svg" in svg
    assert len(chat.calls) == 2
    await sketcher.aclose()


async def test_sketch_fails_after_three_attempts() -> None:
    bad = _completion("<strokes></strokes>")
    chat = FakeChat([bad, bad, bad])
    sketcher = _sketcher(chat)
    with pytest.raises(EmbellishmentError):
        await sketcher.sketch("house")
    assert len(chat.calls) == 3
    await sketcher.aclose()


async def test_sketch_uses_the_sketch_model_and_settings() -> None:
    chat = FakeChat([_completion(HOUSE)])
    sketcher = _sketcher(chat, sketch_model="strong/draw")
    await sketcher.sketch("house", prompt="a small house")
    call = chat.calls[0]
    assert call["model"] == "strong/draw"
    assert call["temperature"] == 0.0
    assert call["max_tokens"] == 4000
    assert "a small house" in call["messages"][1]["content"]
    await sketcher.aclose()


async def test_sketch_rejects_an_invalid_name() -> None:
    sketcher = _sketcher(FakeChat([_completion(HOUSE)]))
    with pytest.raises(EmbellishmentError):
        await sketcher.sketch("../bad")
    await sketcher.aclose()


def test_build_sketcher_is_none_without_a_key() -> None:
    assert build_sketcher(_settings(api_key="")) is None


def test_build_sketcher_with_a_key() -> None:
    assert build_sketcher(_settings()) is not None


def _point_distance_to_polyline(points: np.ndarray, polyline: np.ndarray) -> float:
    distances = []
    for point in points:
        distances.append(
            float(np.hypot(polyline[:, 0] - point[0], polyline[:, 1] - point[1]).min())
        )
    return max(distances)


def test_split_half_arrays_stay_near_the_input_points() -> None:
    points = np.array(
        [(10, 5), (14, 15), (18, 25), (22, 35), (26, 25), (30, 15), (34, 5)],
        dtype=float,
    )
    cells = ", ".join(f"'x{x}y{y}'" for x, y in points.astype(int))
    answer = (
        f"<strokes><s0><points>{cells}</points>"
        "<t_values>0, 0.17, 0.33, 0.5, 0.67, 0.83, 1</t_values></s0></strokes>"
    )
    stroke = parse_sketch(answer)[0]
    assert _point_distance_to_polyline(points, stroke) < 0.6


def test_corner_duplicate_with_zero_t_does_not_reach_the_origin() -> None:
    answer = (
        "<strokes><s0><points>'x25y10', 'x25y10', 'x40y30'</points>"
        "<t_values>0, 0, 1</t_values></s0></strokes>"
    )
    stroke = parse_sketch(answer)[0]
    assert float(stroke[:, 0].min()) == pytest.approx(25.0)
    assert float(stroke[:, 0].max()) == pytest.approx(40.0)
