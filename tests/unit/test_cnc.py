from __future__ import annotations

import httpx
import pytest
import respx
from pydantic import SecretStr

from jingle_scribble.errors import IntegrationError
from jingle_scribble.integrations.cnc import CncClient
from jingle_scribble.settings import CncSettings


def _settings() -> CncSettings:
    return CncSettings(url="http://cnc.local:8000", token=SecretStr("token"), port="/dev/ttyACM0")


def _client() -> CncClient:
    settings = _settings()
    http = httpx.AsyncClient(base_url=settings.url, headers={"Authorization": "Bearer token"})
    return CncClient(settings, client=http)


async def test_send_posts_gcode() -> None:
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post("http://cnc.local:8000/api/gcode").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        client = _client()
        result = await client.send("G0 X0 Y0;")
        await client.aclose()
    assert result == {"ok": True}
    assert route.called
    request = route.calls[0].request
    assert b"/dev/ttyACM0" in request.content


async def test_send_raises_on_error_status() -> None:
    with respx.mock(assert_all_called=False) as mock:
        mock.post("http://cnc.local:8000/api/gcode").mock(
            return_value=httpx.Response(500, json={"error": "boom"})
        )
        client = _client()
        with pytest.raises(IntegrationError):
            await client.send("G0;")
        await client.aclose()
