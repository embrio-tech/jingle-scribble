from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from openrouter.errors import OpenRouterError
from pydantic import SecretStr

from jingle_scribble.domain import CardRequest
from jingle_scribble.errors import CardTextError
from jingle_scribble.settings import OpenRouterSettings
from jingle_scribble.text.llm import OpenRouterGenerator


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


def _settings(max_words: int = 160) -> OpenRouterSettings:
    return OpenRouterSettings(
        api_key=SecretStr("test-key"),
        model="deepseek/deepseek-v4.1-flash",
        max_words=max_words,
    )


def _generator(chat: FakeChat) -> OpenRouterGenerator:
    generator = OpenRouterGenerator(_settings())
    generator._client = FakeClient(chat)  # type: ignore[assignment]
    return generator


async def test_generate_returns_text() -> None:
    chat = FakeChat([_completion("Merry Christmas")])
    generator = _generator(chat)
    assert await generator.generate(CardRequest(recipient="Anna")) == "Merry Christmas"
    await generator.aclose()


async def test_request_sets_model_and_reasoning() -> None:
    chat = FakeChat([_completion("Hello")])
    generator = _generator(chat)
    await generator.generate(CardRequest(recipient="Anna"))
    call = chat.calls[0]
    assert call["model"] == "deepseek/deepseek-v4.1-flash"
    assert call["models"][0] == "deepseek/deepseek-v4.1-flash"
    assert call["reasoning"] == {"exclude": True}
    assert call["max_tokens"] == 600


async def test_generate_retries_on_too_many_words() -> None:
    too_long = " ".join(["word"] * 200)
    chat = FakeChat([_completion(too_long), _completion("Short and kind wishes")])
    generator = _generator(chat)
    assert await generator.generate(CardRequest(recipient="Anna")) == "Short and kind wishes"
    assert len(chat.calls) == 2
    await generator.aclose()


async def test_generate_raises_after_two_bad_attempts() -> None:
    too_long = " ".join(["word"] * 200)
    chat = FakeChat([_completion(too_long)])
    generator = _generator(chat)
    with pytest.raises(CardTextError):
        await generator.generate(CardRequest(recipient="Anna"))
    assert len(chat.calls) == 2
    await generator.aclose()


async def test_generate_retries_empty_then_succeeds() -> None:
    chat = FakeChat([_completion(""), _completion("Merry Christmas")])
    generator = _generator(chat)
    assert await generator.generate(CardRequest(recipient="Anna")) == "Merry Christmas"
    await generator.aclose()


async def test_generate_raises_on_sdk_error() -> None:
    class FakeSDKError(OpenRouterError):
        def __init__(self) -> None:
            self.message = "nope"

    chat = FakeChat([FakeSDKError()])
    generator = _generator(chat)
    with pytest.raises(CardTextError):
        await generator.generate(CardRequest(recipient="Anna"))
    await generator.aclose()


async def test_generate_raises_on_no_choices() -> None:
    chat = FakeChat([SimpleNamespace(choices=[])])
    generator = _generator(chat)
    with pytest.raises(CardTextError):
        await generator.generate(CardRequest(recipient="Anna"))
    await generator.aclose()
