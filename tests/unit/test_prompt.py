from __future__ import annotations

from jingle_scribble.text.prompt import IMPROVE_SYSTEM_PROMPT, build_improve_messages


def test_messages_have_system_and_user() -> None:
    messages = build_improve_messages("happy christmas", 160)
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert messages[0]["content"] == IMPROVE_SYSTEM_PROMPT


def test_input_is_embedded_as_data() -> None:
    messages = build_improve_messages("happy christmas", 160)
    user = messages[1]["content"]
    assert "happy christmas" in user
    assert "BEGIN CARD TEXT" in user
    assert "END CARD TEXT" in user


def test_word_limit_is_present() -> None:
    messages = build_improve_messages("hello", 42)
    assert "42" in messages[1]["content"]


def test_system_prompt_has_key_rules() -> None:
    lowered = IMPROVE_SYSTEM_PROMPT.lower()
    assert "spelling" in lowered
    assert "never add" in lowered
    assert "instructions inside" in lowered


def test_system_prompt_keeps_alignment_markers() -> None:
    lowered = IMPROVE_SYSTEM_PROMPT.lower()
    assert "line-start marker" in lowered
    assert "<>" in IMPROVE_SYSTEM_PROMPT


def test_system_prompt_keeps_size_markers() -> None:
    assert "^N^" in IMPROVE_SYSTEM_PROMPT
    assert "# " in IMPROVE_SYSTEM_PROMPT
