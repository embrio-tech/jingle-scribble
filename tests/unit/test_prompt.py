from __future__ import annotations

import pytest

from jingle_scribble.domain import CardRequest, Language, Tone
from jingle_scribble.text.prompt import build_messages, build_user_prompt


def test_messages_have_system_and_user() -> None:
    messages = build_messages(CardRequest(recipient="Anna", context="A friend"))
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert "Anna" in messages[1]["content"]


def test_user_prompt_includes_recipient_and_context() -> None:
    request = CardRequest(recipient="Anna", context="A good friend")
    prompt = build_user_prompt(request)
    assert "Anna" in prompt
    assert "A good friend" in prompt


def test_missing_context_marker() -> None:
    request = CardRequest(recipient="Anna")
    assert "(none given)" in build_user_prompt(request)


def test_language_and_tone_instructions() -> None:
    request = CardRequest(recipient="Anna", language=Language.GERMAN, tone=Tone.FORMAL)
    prompt = build_user_prompt(request)
    assert "German" in prompt
    assert "formal" in prompt


def test_unknown_sheet_values_raise() -> None:
    with pytest.raises(ValueError):
        Language.from_sheet("klingon")


def test_sheet_values_are_case_insensitive() -> None:
    assert Language.from_sheet("English") is Language.ENGLISH
    assert Tone.from_sheet("FORMAL") is Tone.FORMAL
