from __future__ import annotations

import pytest

from jingle_scribble.text.lengths import GAP_RE, Length, Unit, parse_length

CONTENT_HEIGHT = 100.0
LINE_PITCH = 10.0


def _mm(value: float, unit: str) -> float:
    parsed = parse_length(f"[{value}{unit}]")
    assert parsed is not None
    return parsed.to_mm(CONTENT_HEIGHT, LINE_PITCH)


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (2, "mm", 2.0),
        (1.5, "cm", 15.0),
        (0.5, "in", 12.7),
        (12, "pt", 12 * 25.4 / 72),
        (1, "pc", 25.4 / 6),
        (96, "px", 25.4),
        (10, "%", 10.0),
        (2, "ln", 20.0),
    ],
)
def test_every_unit_converts(value: float, unit: str, expected: float) -> None:
    assert _mm(value, unit) == pytest.approx(expected)


def test_parse_accepts_decimal_comma_and_spaces() -> None:
    assert parse_length("[1,5 cm]") == Length(value=1.5, unit=Unit.CM)


def test_parse_accepts_upper_case_unit() -> None:
    assert parse_length("[2CM]") == Length(value=2.0, unit=Unit.CM)


def test_parse_accepts_without_brackets() -> None:
    assert parse_length(" 0.5in ") == Length(value=0.5, unit=Unit.IN)


def test_parse_accepts_zero() -> None:
    assert parse_length("[0mm]") == Length(value=0.0, unit=Unit.MM)


@pytest.mark.parametrize(
    "token",
    ["[2]", "[name]", "[2nd]", "[-1cm]", "[1 parsec]", "[1.2.3cm]", "[cm]"],
)
def test_parse_rejects_legacy_and_invalid_tokens(token: str) -> None:
    assert parse_length(token) is None


@pytest.mark.parametrize("token", ["[2]", "[name]", "[2nd]", "[-1cm]", "[1 parsec]"])
def test_gap_re_does_not_match_invalid_tokens(token: str) -> None:
    assert GAP_RE.fullmatch(token) is None


def test_percent_uses_the_content_height() -> None:
    parsed = parse_length("[10%]")
    assert parsed is not None
    assert parsed.to_mm(124.0, 8.0) == pytest.approx(12.4)


def test_line_uses_the_line_pitch() -> None:
    parsed = parse_length("[1ln]")
    assert parsed is not None
    assert parsed.to_mm(124.0, 8.5) == pytest.approx(8.5)
