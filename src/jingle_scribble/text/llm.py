"""Language model access through the official OpenRouter SDK."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast

from openrouter import OpenRouter
from openrouter.errors import OpenRouterError

from ..errors import CardTextError
from .prompt import build_messages

if TYPE_CHECKING:
    from collections.abc import Iterable

    from openrouter.components.chatmessages import ChatMessagesTypedDict

    from ..domain import CardRequest
    from ..settings import OpenRouterSettings


class TextGenerator(Protocol):
    """Protocol for a card text generator."""

    async def generate(self, request: CardRequest) -> str:
        """Generate card text for a request."""
        ...


class OpenRouterGenerator:
    """Generate card text with a model served by OpenRouter."""

    def __init__(self, settings: OpenRouterSettings) -> None:
        self._settings = settings
        self._client = OpenRouter(
            api_key=settings.api_key.get_secret_value(),
            timeout_ms=int(settings.timeout * 1000),
        )

    async def generate(self, request: CardRequest) -> str:
        """Generate card text, with one retry on an empty or invalid reply."""
        first = await self._complete(request)
        if _is_valid(first, self._settings.max_words):
            return first
        second = await self._complete(request)
        if _is_valid(second, self._settings.max_words):
            return second
        raise CardTextError("the model returned empty or invalid text after two attempts")

    async def _complete(self, request: CardRequest) -> str:
        try:
            response = await self._client.chat.send_async(
                model=self._settings.model,
                models=[self._settings.model, *self._settings.fallback_models],
                messages=cast("Iterable[ChatMessagesTypedDict]", build_messages(request)),
                max_tokens=self._settings.max_tokens,
                temperature=self._settings.temperature,
                reasoning={"exclude": True},
                stream=False,
            )
        except OpenRouterError as error:
            raise CardTextError(f"the language model request failed: {error}") from error

        if not response.choices:
            raise CardTextError("the language model returned no choices")
        content = response.choices[0].message.content
        return content.strip() if isinstance(content, str) else ""

    async def aclose(self) -> None:
        """Close the OpenRouter client."""
        await self._client.__aexit__(None, None, None)  # type: ignore[no-untyped-call]


def _is_valid(text: str, max_words: int) -> bool:
    """Return True when text is non-empty and within the word limit."""
    return bool(text.strip()) and len(text.split()) <= max_words
