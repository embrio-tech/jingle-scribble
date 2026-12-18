from __future__ import annotations

import json

import httpx
import pytest
import respx
from pydantic import SecretStr

from jingle_scribble.domain import CardRequest
from jingle_scribble.errors import CardTextError
from jingle_scribble.settings import OpenRouterSettings
from jingle_scribble.text.llm import OPENROUTER_BASE_URL, OpenRouterGenerator

ENDPOINT = f"{OPENROUTER_BASE_URL}/chat/completions"


def _completion(content: str) -> dict[str, object]:
    return {
        "id": "gen-1",
        "object": "chat.completion",
        "created": 0,
        "model": "deepseek/deepseek-v4.1-flash",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
    }


def _settings() -> OpenRouterSettings:
    return OpenRouterSettings(
        api_key=SecretStr("test-key"),
        model="deepseek/deepseek-v4.1-flash",
        fallback_models=[],
    )


def _generator(mock: respx.MockRouter) -> OpenRouterGenerator:
    return OpenRouterGenerator(_settings(), http_client=httpx.AsyncClient())


async def test_generate_returns_text() -> None:
    with respx.mock(assert_all_called=False) as mock:
        mock.post(ENDPOINT).mock(
            return_value=httpx.Response(200, json=_completion("Merry Christmas"))
        )
        generator = _generator(mock)
        text = await generator.generate(CardRequest(recipient="Anna"))
        await generator.aclose()
    assert text == "Merry Christmas"


async def test_generate_regenerates_on_too_many_words() -> None:
    too_long = " ".join(["word"] * 200)
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(ENDPOINT)
        route.side_effect = [
            httpx.Response(200, json=_completion(too_long)),
            httpx.Response(200, json=_completion("Short and kind wishes")),
        ]
        generator = _generator(mock)
        text = await generator.generate(CardRequest(recipient="Anna"))
        await generator.aclose()
    assert text == "Short and kind wishes"
    assert route.call_count == 2


async def test_generate_raises_after_two_bad_attempts() -> None:
    too_long = " ".join(["word"] * 200)
    with respx.mock(assert_all_called=False) as mock:
        mock.post(ENDPOINT).mock(return_value=httpx.Response(200, json=_completion(too_long)))
        generator = _generator(mock)
        with pytest.raises(CardTextError):
            await generator.generate(CardRequest(recipient="Anna"))
        await generator.aclose()


async def test_generate_raises_on_http_error() -> None:
    with respx.mock(assert_all_called=False) as mock:
        mock.post(ENDPOINT).mock(return_value=httpx.Response(500, json={"error": "boom"}))
        generator = _generator(mock)
        with pytest.raises(CardTextError):
            await generator.generate(CardRequest(recipient="Anna"))
        await generator.aclose()


async def test_generate_raises_on_empty_choice() -> None:
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(ENDPOINT)
        route.mock(return_value=httpx.Response(200, json=_completion("")))
        generator = _generator(mock)
        with pytest.raises(CardTextError):
            await generator.generate(CardRequest(recipient="Anna"))
        await generator.aclose()
    assert route.call_count == 2


async def test_generate_retries_empty_then_succeeds() -> None:
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(ENDPOINT)
        route.side_effect = [
            httpx.Response(200, json=_completion("")),
            httpx.Response(200, json=_completion("Merry Christmas")),
        ]
        generator = _generator(mock)
        text = await generator.generate(CardRequest(recipient="Anna"))
        await generator.aclose()
    assert text == "Merry Christmas"
    assert route.call_count == 2


async def test_request_excludes_reasoning() -> None:
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(ENDPOINT).mock(
            return_value=httpx.Response(200, json=_completion("Hello"))
        )
        generator = _generator(mock)
        await generator.generate(CardRequest(recipient="Anna"))
        await generator.aclose()
    body = json.loads(route.calls[0].request.content)
    assert body["reasoning"] == {"exclude": True}
    assert body["models"][0] == "deepseek/deepseek-v4.1-flash"
