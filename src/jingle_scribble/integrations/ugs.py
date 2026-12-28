"""Universal Gcode Sender (UGS) web pendant client.

UGS serves an HTTP API from its web pendant. The ``sendGcode`` endpoint takes
a JSON body with a ``commands`` string and sends each line of that string to
the controller. This client sends the whole GCODE text in one request.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import httpx

from ..errors import IntegrationError

if TYPE_CHECKING:
    from ..settings import UgsSettings

SEND_ENDPOINT = "/api/v1/machine/sendGcode"


class UgsClient:
    """Send GCODE to a UGS web pendant."""

    def __init__(self, settings: UgsSettings, client: httpx.AsyncClient | None = None) -> None:
        base_url = settings.url.rstrip("/")
        self._client = client or httpx.AsyncClient(base_url=base_url, timeout=settings.timeout)

    async def send(self, gcode: str) -> dict[str, object]:
        """Send GCODE to the plotter and return the status."""
        try:
            response = await self._client.post(SEND_ENDPOINT, json={"commands": gcode})
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise IntegrationError(
                f"the UGS server rejected the job: {error.response.status_code}"
            ) from error
        except httpx.HTTPError as error:
            raise IntegrationError(f"the UGS request failed: {error}") from error
        return {"status": response.status_code}

    async def aclose(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()
