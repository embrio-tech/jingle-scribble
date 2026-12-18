from __future__ import annotations

from jingle_scribble.domain import Language, Tone
from jingle_scribble.integrations.sheets import parse_row


def test_parse_full_row() -> None:
    row = parse_row(
        5,
        ["Anna", "Muster", "", "A good friend", "german", "formal", "Hallo Anna"],
    )
    assert row.recipient == "Anna Muster"
    assert row.context == "A good friend"
    assert row.language is Language.GERMAN
    assert row.tone is Tone.FORMAL
    assert row.text == "Hallo Anna"


def test_parse_short_row_is_safe() -> None:
    row = parse_row(3, ["Bob"])
    assert row.recipient == "Bob"
    assert row.context == ""
    assert row.language is Language.ENGLISH
    assert row.tone is Tone.INFORMAL
    assert row.text is None


def test_unknown_language_falls_back() -> None:
    row = parse_row(2, ["A", "B", "", "", "klingon", "formal"])
    assert row.language is Language.ENGLISH
    assert row.tone is Tone.FORMAL


def test_capitalized_values_parse() -> None:
    row = parse_row(2, ["A", "B", "", "", "Italian", "Informal"])
    assert row.language is Language.ITALIAN
    assert row.tone is Tone.INFORMAL
