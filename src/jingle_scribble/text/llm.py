"""Language model access through OpenRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from openai import APIError, AsyncOpenAI

from ..errors import CardTextError
from .prompt import build_messages

if TYPE_CHECKING:
    import httpx

    from ..domain import CardRequest
    from ..settings import OpenRouterSettings

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class TextGenerator(Protocol):
    """Protocol for a card text generator."""

    async def generate(self, request: CardRequest) -> str:
        """Generate card text for a request."""
        ...


class OpenRouterGenerator:
    """Generate card text with a model served by OpenRouter."""

    def __init__(
        self,
        settings: OpenRouterSettings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._client = AsyncOpenAI(
            api_key=settings.api_key.get_secret_value(),
            base_url=OPENROUTER_BASE_URL,
            timeout=settings.timeout,
            max_retries=2,
            http_client=_cast_client(http_client),
        )

    async def generate(self, request: CardRequest) -> str:
        """Generate card text, with one regeneration on a rule violation."""
        first = await self._complete(request)
        if _is_valid(first, self._settings.max_words):
            return first
        second = await self._complete(request)
        if _is_valid(second, self._settings.max_words):
            return second
        raise CardTextError("the model returned text that breaks the card rules after two attempts")

    async def _complete(self, request: CardRequest) -> str:
        models = [self._settings.model, *self._settings.fallback_models]
        try:
            response = await self._client.chat.completions.create(
                model=self._settings.model,
                messages=build_messages(request),  # type: ignore[arg-type]
                max_tokens=self._settings.max_tokens,
                temperature=self._settings.temperature,
                extra_body={
                    "models": models,
                    "reasoning": {"effort": "minimal", "exclude": True},
                },
            )
        except APIError as error:
            raise CardTextError(f"the language model request failed: {error}") from error
        except Exception as error:
            raise CardTextError(f"the language model request failed: {error}") from error

        if not response.choices:
            raise CardTextError("the language model returned no choices")
        content = response.choices[0].message.content or ""
        text = content.strip()
        if not text:
            raise CardTextError("the language model returned empty text")
        return text

    async def aclose(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.close()


def _is_valid(text: str, max_words: int) -> bool:
    """Return True when text is non-empty and within the word limit."""
    return bool(text.strip()) and len(text.split()) <= max_words


def _cast_client(client: httpx.AsyncClient | None) -> Any:
    """Return the client unchanged, typed as ``Any``.

    The OpenAI SDK vendors its own httpx build, so its static ``http_client``
    type differs from the installed httpx package even though the runtime
    object is compatible.
    """
    return client
