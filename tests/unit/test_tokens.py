from __future__ import annotations

from jingle_scribble.text.align import Align
from jingle_scribble.text.lengths import Length, Unit
from jingle_scribble.text.sanitize import sanitize
from jingle_scribble.text.tokens import (
    DrawingItem,
    GapItem,
    LineDecoration,
    TextItem,
    find_align_markers,
    find_size_markers,
    find_tokens,
    parse_items,
    text_lines,
)
from jingle_scribble.text.wrap import wrap_text


def test_text_only_stays_one_text_item() -> None:
    items = parse_items("Merry Christmas", 50)
    assert items == [TextItem(lines=["Merry Christmas"])]


def test_token_splits_the_paragraph() -> None:
    items = parse_items("Hello {star}!", 50)
    assert items == [
        TextItem(lines=["Hello"]),
        DrawingItem(name="star"),
        TextItem(lines=["!"]),
    ]


def test_gap_token_becomes_a_gap_item() -> None:
    items = parse_items("one [2cm] two", 50)
    assert items == [
        TextItem(lines=["one"]),
        GapItem(length=Length(value=2.0, unit=Unit.CM)),
        TextItem(lines=["two"]),
    ]


def test_text_segments_wrap() -> None:
    items = parse_items("alpha beta gamma {star} delta", 9)
    assert isinstance(items[0], TextItem)
    assert items[0].lines == ["alpha", "beta", "gamma"]


def test_text_lines_flattens_every_text_item() -> None:
    items = parse_items("a {star} b [1cm] c", 50)
    assert text_lines(items) == ["a", "b", "c"]


def test_find_tokens_preserves_order() -> None:
    assert find_tokens("a {star} b [2CM] c {heart}") == ["{star}", "[2CM]", "{heart}"]


def test_adjacent_tokens_create_no_empty_text() -> None:
    items = parse_items("{star}[2cm]{heart}", 50)
    assert items == [
        DrawingItem(name="star"),
        GapItem(length=Length(value=2.0, unit=Unit.CM)),
        DrawingItem(name="heart"),
    ]


def test_invalid_token_is_sanitized_to_text() -> None:
    items = parse_items(sanitize("{Bad Name}"), 50)
    assert items == [TextItem(lines=["Bad Name"])]


def test_name_allows_digits_hyphen_and_underscore() -> None:
    items = parse_items("{candy-cane_2}", 50)
    assert items == [DrawingItem(name="candy-cane_2")]


def test_text_without_a_token_keeps_edge_blank_lines() -> None:
    assert parse_items("\nMerry\n\n", 50) == [
        TextItem(lines=["", "Merry", "", ""])
    ]


def test_text_only_lines_match_the_legacy_wrapper() -> None:
    for source in ("\nMerry Christmas", "Merry Christmas\n", "a\n\nb\n\n", ""):
        clean = sanitize(source)
        assert text_lines(parse_items(clean, 50)) == wrap_text(clean, 50)


def test_leading_drawing_attaches_to_the_line() -> None:
    assert parse_items("{cat} a cat is before the text", 50) == [
        TextItem(
            lines=["a cat is before the text"],
            decorations=(LineDecoration(leading="cat"),),
        )
    ]


def test_trailing_drawing_attaches_to_the_line() -> None:
    assert parse_items("draw a balloon at the end {balloon}", 50) == [
        TextItem(
            lines=["draw a balloon at the end"],
            decorations=(LineDecoration(trailing="balloon"),),
        )
    ]


def test_leading_and_trailing_drawings_share_the_line() -> None:
    assert parse_items("{cat} hello {balloon}", 50) == [
        TextItem(
            lines=["hello"],
            decorations=(LineDecoration(leading="cat", trailing="balloon"),),
        )
    ]


def test_leading_drawing_attaches_to_the_first_wrapped_line() -> None:
    items = parse_items("{cat} one two three four", 9)
    assert items == [
        TextItem(
            lines=["one two", "three", "four"],
            decorations=(
                LineDecoration(leading="cat"),
                LineDecoration(),
                LineDecoration(),
            ),
        )
    ]


def test_trailing_drawing_attaches_to_the_last_wrapped_line() -> None:
    items = parse_items("one two three four {balloon}", 9)
    assert items == [
        TextItem(
            lines=["one two", "three", "four"],
            decorations=(
                LineDecoration(),
                LineDecoration(),
                LineDecoration(trailing="balloon"),
            ),
        )
    ]


def test_drawings_on_each_source_line_stay_separate() -> None:
    items = parse_items("{cat} first\nsecond {balloon}", 50)
    assert items == [
        TextItem(
            lines=["first"],
            decorations=(LineDecoration(leading="cat"),),
        ),
        TextItem(
            lines=["second"],
            decorations=(LineDecoration(trailing="balloon"),),
        ),
    ]


def test_interior_drawing_remains_a_block() -> None:
    assert parse_items("hello {cat} more", 50) == [
        TextItem(lines=["hello"]),
        DrawingItem(name="cat"),
        TextItem(lines=["more"]),
    ]


def test_marker_forces_the_per_line_parser() -> None:
    items = parse_items("> hello", 50)
    assert items == [TextItem(lines=["hello"], align=Align.RIGHT)]


def test_marker_applies_to_every_wrapped_line() -> None:
    items = parse_items("<> one two three four", 9)
    assert items == [TextItem(lines=["one two", "three", "four"], align=Align.CENTER)]


def test_marker_with_leading_and_trailing_drawings() -> None:
    items = parse_items("<> {cat} hello {balloon}", 50)
    assert items == [
        TextItem(
            lines=["hello"],
            decorations=(LineDecoration(leading="cat", trailing="balloon"),),
            align=Align.CENTER,
        )
    ]


def test_marker_on_a_drawing_only_line() -> None:
    assert parse_items("<> {star}", 50) == [DrawingItem(name="star", align=Align.CENTER)]


def test_marker_on_an_interior_token_line() -> None:
    assert parse_items("> a {star} b", 50) == [
        TextItem(lines=["a"], align=Align.RIGHT),
        DrawingItem(name="star", align=Align.RIGHT),
        TextItem(lines=["b"], align=Align.RIGHT),
    ]


def test_marker_only_line_becomes_blank() -> None:
    assert parse_items("<>", 50) == [TextItem(lines=[""])]


def test_find_align_markers_preserves_order() -> None:
    assert find_align_markers("> a\n<> b\nplain") == [">", "<>"]


def test_marker_before_a_gap_only_line_is_ignored() -> None:
    assert parse_items("> [2cm]", 50) == [GapItem(length=Length(value=2.0, unit=Unit.CM))]


def test_size_marker_sets_the_text_item_size() -> None:
    assert parse_items("^1.4^ hello", 50) == [TextItem(lines=["hello"], size=1.4)]


def test_heading_marker_uses_the_heading_scale() -> None:
    assert parse_items("# hello", 50) == [TextItem(lines=["hello"], size=1.5)]


def test_heading_marker_honors_a_custom_scale() -> None:
    assert parse_items("# hello", 50, 2.0) == [TextItem(lines=["hello"], size=2.0)]


def test_size_marker_forces_the_per_line_parser() -> None:
    items = parse_items("^1.4^ hello", 50)
    assert items == [TextItem(lines=["hello"], size=1.4)]


def test_size_marker_wraps_sooner() -> None:
    items = parse_items("^2^ one two three four", 10)
    assert isinstance(items[0], TextItem)
    assert items[0].size == 2.0
    assert all(len(line) <= 5 for line in items[0].lines)


def test_size_and_align_markers_combine_in_either_order() -> None:
    assert parse_items("<> ^1.4^ hi", 50) == [
        TextItem(lines=["hi"], align=Align.CENTER, size=1.4)
    ]
    assert parse_items("^1.4^ <> hi", 50) == [
        TextItem(lines=["hi"], align=Align.CENTER, size=1.4)
    ]


def test_size_marker_on_a_drawing_only_line_is_ignored() -> None:
    assert parse_items("^1.4^ {star}", 50) == [DrawingItem(name="star")]


def test_size_marker_only_line_becomes_blank() -> None:
    assert parse_items("^1.4^", 50) == [TextItem(lines=[""])]


def test_find_size_markers_preserves_order() -> None:
    assert find_size_markers("^1.4^ a\n# b\nplain") == ["^1.4^", "#"]
