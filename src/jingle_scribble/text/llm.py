"""Language model access through the official OpenRouter SDK."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast

from openrouter import OpenRouter
from openrouter.errors import OpenRouterError

from ..errors import CardTextError
from .prompt import build_improve_messages
from .tokens import find_align_markers, find_size_markers, find_tokens

if TYPE_CHECKING:
    from collections.abc import Iterable

    from openrouter.components.chatmessages import ChatMessagesTypedDict

    from ..settings import OpenRouterSettings


class TextImprover(Protocol):
    """Protocol for a card text improver."""

    async def improve(self, text: str) -> str:
        """Return an improved version of ``text``."""
        ...

    async def aclose(self) -> None:
        """Release any resources held by the improver."""
        ...


class OpenRouterImprover:
    """Improve card text with a model served by OpenRouter."""

    def __init__(self, settings: OpenRouterSettings) -> None:
        self._settings = settings
        self._client = OpenRouter(
            api_key=settings.api_key.get_secret_value(),
            timeout_ms=int(settings.timeout * 1000),
        )

    async def improve(self, text: str) -> str:
        """Improve card text, with one retry on an empty or invalid reply."""
        stripped = text.strip()
        if not stripped:
            raise CardTextError("there is no text to improve")
        max_words = max(self._settings.max_words, len(stripped.split()))
        tokens = find_tokens(stripped)
        markers = find_align_markers(stripped)
        sizes = find_size_markers(stripped)
        first = await self._complete(stripped, max_words)
        if _is_valid(first, max_words, tokens, markers, sizes):
            return first
        second = await self._complete(stripped, max_words)
        if _is_valid(second, max_words, tokens, markers, sizes):
            return second
        raise CardTextError("the model returned empty or invalid text after two attempts")

    async def _complete(self, text: str, max_words: int) -> str:
        try:
            response = await self._client.chat.send_async(
                model=self._settings.model,
                models=[self._settings.model, *self._settings.fallback_models],
                messages=cast(
                    "Iterable[ChatMessagesTypedDict]", build_improve_messages(text, max_words)
                ),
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


def build_improver(settings: OpenRouterSettings) -> TextImprover | None:
    """Build the default improver, or None when no API key is configured."""
    if not settings.enabled:
        return None
    return OpenRouterImprover(settings)


def _is_valid(
    text: str,
    max_words: int,
    tokens: list[str],
    markers: list[str],
    sizes: list[str],
) -> bool:
    """Return True when text keeps its length, tokens, markers, and sizes."""
    return (
        bool(text.strip())
        and len(text.split()) <= max_words
        and find_tokens(text) == tokens
        and find_align_markers(text) == markers
        and find_size_markers(text) == sizes
    )
