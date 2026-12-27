"""CNC.js plotter client."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

import httpx

from ..errors import IntegrationError

if TYPE_CHECKING:
    from ..settings import CncSettings

GCODE_ENDPOINT = "/api/gcode"


class CncSender(Protocol):
    """Protocol for sending GCODE to a plotter."""

    async def send(self, gcode: str) -> dict[str, object]:
        """Send GCODE and return the parsed response."""
        ...

    async def aclose(self) -> None:
        """Close the HTTP client."""
        ...


class CncClient:
    """Send GCODE to a CNC.js server."""

    def __init__(self, settings: CncSettings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        base_url = settings.url.rstrip("/")
        token = settings.token.get_secret_value()
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._client = client or httpx.AsyncClient(
            base_url=base_url, headers=headers, timeout=settings.timeout
        )

    async def send(self, gcode: str) -> dict[str, object]:
        """Send GCODE to the plotter and return the JSON response."""
        try:
            response = await self._client.post(
                GCODE_ENDPOINT,
                json={"port": self._settings.port, "gcode": gcode},
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise IntegrationError(
                f"the CNC server rejected the job: {error.response.status_code}"
            ) from error
        except httpx.HTTPError as error:
            raise IntegrationError(f"the CNC request failed: {error}") from error
        payload = response.json()
        return dict(payload) if isinstance(payload, dict) else {"result": payload}

    async def aclose(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()
