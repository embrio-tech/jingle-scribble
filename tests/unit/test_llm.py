from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from openrouter.errors import OpenRouterError
from pydantic import SecretStr

from jingle_scribble.errors import CardTextError
from jingle_scribble.settings import OpenRouterSettings
from jingle_scribble.text.llm import OpenRouterImprover, build_improver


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
    message = SimpleNamespace(content=content)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _settings(max_words: int = 160, api_key: str = "test-key") -> OpenRouterSettings:
    return OpenRouterSettings(
        api_key=SecretStr(api_key),
        model="deepseek/deepseek-v4.1-flash",
        max_words=max_words,
    )


def _improver(chat: FakeChat, max_words: int = 160) -> OpenRouterImprover:
    improver = OpenRouterImprover(_settings(max_words=max_words))
    improver._client = FakeClient(chat)  # type: ignore[assignment]
    return improver


async def test_improve_returns_text() -> None:
    chat = FakeChat([_completion("Merry Christmas")])
    improver = _improver(chat)
    assert await improver.improve("merry christmas") == "Merry Christmas"
    await improver.aclose()


async def test_request_sets_model_and_reasoning() -> None:
    chat = FakeChat([_completion("Hello")])
    improver = _improver(chat)
    await improver.improve("hello")
    call = chat.calls[0]
    assert call["model"] == "deepseek/deepseek-v4.1-flash"
    assert call["models"][0] == "deepseek/deepseek-v4.1-flash"
    assert call["reasoning"] == {"exclude": True}
    assert call["max_tokens"] == 600


async def test_input_is_stripped_before_request() -> None:
    chat = FakeChat([_completion("Hello")])
    improver = _improver(chat)
    await improver.improve("  hello  ")
    assert "hello" in chat.calls[0]["messages"][1]["content"]
    assert "  hello  " not in chat.calls[0]["messages"][1]["content"]


async def test_empty_input_rejected_without_request() -> None:
    chat = FakeChat([_completion("Hello")])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("   ")
    assert chat.calls == []
    await improver.aclose()


async def test_retries_on_too_many_words() -> None:
    too_long = " ".join(["word"] * 200)
    chat = FakeChat([_completion(too_long), _completion("Short and kind wishes")])
    improver = _improver(chat)
    assert await improver.improve("hello") == "Short and kind wishes"
    assert len(chat.calls) == 2
    await improver.aclose()


async def test_long_input_raises_the_word_limit() -> None:
    long_input = " ".join(["word"] * 300)
    reply = " ".join(["word"] * 250)
    chat = FakeChat([_completion(reply)])
    improver = _improver(chat, max_words=160)
    assert await improver.improve(long_input) == reply
    assert len(chat.calls) == 1
    await improver.aclose()


async def test_raises_after_two_bad_attempts() -> None:
    too_long = " ".join(["word"] * 500)
    chat = FakeChat([_completion(too_long)])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("hello")
    assert len(chat.calls) == 2
    await improver.aclose()


async def test_retries_empty_then_succeeds() -> None:
    chat = FakeChat([_completion(""), _completion("Merry Christmas")])
    improver = _improver(chat)
    assert await improver.improve("hello") == "Merry Christmas"
    await improver.aclose()


async def test_raises_on_sdk_error() -> None:
    class FakeSDKError(OpenRouterError):
        def __init__(self) -> None:
            self.message = "nope"

    chat = FakeChat([FakeSDKError()])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("hello")
    await improver.aclose()


async def test_raises_on_no_choices() -> None:
    chat = FakeChat([SimpleNamespace(choices=[])])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("hello")
    await improver.aclose()


def test_build_improver_none_without_key() -> None:
    assert build_improver(_settings(api_key="")) is None


def test_build_improver_with_key() -> None:
    assert build_improver(_settings(api_key="key")) is not None


async def test_retries_when_a_token_is_dropped() -> None:
    chat = FakeChat([_completion("Merry Christmas"), _completion("Merry {star} Christmas")])
    improver = _improver(chat)
    assert await improver.improve("Merry {star} Christmas") == "Merry {star} Christmas"
    assert len(chat.calls) == 2
    await improver.aclose()


async def test_raises_when_tokens_never_match() -> None:
    chat = FakeChat([_completion("Merry Christmas")])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("Merry {star} Christmas")
    assert len(chat.calls) == 2
    await improver.aclose()


async def test_changed_token_counts_as_invalid() -> None:
    chat = FakeChat([_completion("Merry {heart} Christmas")])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("Merry {star} Christmas")
    await improver.aclose()


async def test_retries_when_a_marker_is_dropped() -> None:
    chat = FakeChat([_completion("hello there"), _completion("> hello there")])
    improver = _improver(chat)
    assert await improver.improve("> hello there") == "> hello there"
    assert len(chat.calls) == 2
    await improver.aclose()


async def test_moved_marker_counts_as_invalid() -> None:
    chat = FakeChat([_completion("hello > there")])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("> hello there")
    await improver.aclose()


async def test_marker_change_counts_as_invalid() -> None:
    chat = FakeChat([_completion("< hello")])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("> hello")
    await improver.aclose()


async def test_retries_when_a_size_marker_is_dropped() -> None:
    chat = FakeChat([_completion("hello"), _completion("^1.4^ hello")])
    improver = _improver(chat)
    assert await improver.improve("^1.4^ hello") == "^1.4^ hello"
    assert len(chat.calls) == 2
    await improver.aclose()


async def test_added_markdown_heading_counts_as_invalid() -> None:
    chat = FakeChat([_completion("# hello")])
    improver = _improver(chat)
    with pytest.raises(CardTextError):
        await improver.improve("hello")
    assert len(chat.calls) == 2
    await improver.aclose()
