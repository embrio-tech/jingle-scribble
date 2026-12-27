from __future__ import annotations

import pytest

from jingle_scribble.render.layout.metrics import LineMetrics
from jingle_scribble.render.layout.scale import (
    Box,
    FitBox,
    FitWidest,
    ScaleMode,
    make_policy,
)


def _metrics(width: float, height: float = 1.0) -> LineMetrics:
    return LineMetrics(x_min=0.0, x_max=width, width=width, height=height)


BOX = Box(width=100.0, height=50.0)


def test_fit_widest_fills_the_box_width() -> None:
    metrics = [_metrics(10.0), _metrics(20.0)]
    scale = FitWidest().scale(metrics, BOX, lambda _s: 0.0)
    assert scale == pytest.approx(100.0 / 20.0)


def test_fit_widest_ignores_the_height_function() -> None:
    metrics = [_metrics(10.0)]
    calls = 0

    def content_height(_scale: float) -> float:
        nonlocal calls
        calls += 1
        return 0.0

    FitWidest().scale(metrics, BOX, content_height)
    assert calls == 0


def test_fit_box_returns_the_width_scale_when_it_fits() -> None:
    metrics = [_metrics(10.0)]
    scale = FitBox().scale(metrics, BOX, lambda _s: 10.0)
    assert scale == pytest.approx(100.0 / 10.0)


def test_fit_box_shrinks_when_the_height_binds() -> None:
    metrics = [_metrics(10.0)]

    def content_height(scale: float) -> float:
        return scale * 100.0

    scale = FitBox().scale(metrics, BOX, content_height)
    assert content_height(scale) <= BOX.height
    assert content_height(scale) == pytest.approx(BOX.height, abs=1e-3)


def test_fit_box_cap_limits_a_small_line_height() -> None:
    metrics = [_metrics(1.0, height=2.0)]
    scale = FitBox(max_line_height_mm=3.0).scale(metrics, BOX, lambda _s: 0.0)
    assert scale == pytest.approx(3.0 / 2.0)


def test_fit_box_returns_the_width_scale_for_infeasible_fixed_content() -> None:
    metrics = [_metrics(10.0)]
    scale = FitBox().scale(metrics, BOX, lambda _s: 200.0)
    assert scale == pytest.approx(100.0 / 10.0)


def test_fit_box_returns_zero_without_ink() -> None:
    scale = FitBox().scale([], BOX, lambda _s: 0.0)
    assert scale == 0.0


def test_make_policy_selects_the_mode() -> None:
    assert isinstance(make_policy(ScaleMode.FIT_WIDTH), FitWidest)
    assert isinstance(make_policy(ScaleMode.FIT_BOX), FitBox)


def test_make_policy_carries_the_cap() -> None:
    policy = make_policy(ScaleMode.FIT_BOX, 4.0)
    assert isinstance(policy, FitBox)
    assert policy.max_line_height_mm == 4.0


def test_fit_box_leaves_slack_at_the_height_boundary() -> None:
    # The float round trip (h - m) + m can exceed h. The policy must return a
    # scale whose content is strictly below the box, so check_fits agrees.
    paper_height = 23.3
    margin = 6.35
    box = Box(width=100.0, height=paper_height - margin)
    metrics = [_metrics(10.0)]

    def content_height(scale: float) -> float:
        return scale * 100.0

    scale = FitBox().scale(metrics, box, content_height)
    assert content_height(scale) + margin <= paper_height
