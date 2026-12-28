from __future__ import annotations

import httpx
import pytest
import respx

from jingle_scribble.errors import IntegrationError
from jingle_scribble.integrations.cnc import CncClient
from jingle_scribble.integrations.sender import build_sender
from jingle_scribble.integrations.ugs import UgsClient
from jingle_scribble.settings import UgsSettings, load_settings


def _settings() -> UgsSettings:
    return UgsSettings(url="http://ugs.local:8080")


def _client() -> UgsClient:
    return UgsClient(_settings(), client=httpx.AsyncClient(base_url="http://ugs.local:8080"))


async def test_send_posts_commands() -> None:
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post("http://ugs.local:8080/api/v1/machine/sendGcode").mock(
            return_value=httpx.Response(200)
        )
        client = _client()
        result = await client.send("G0 X0 Y0\nG1 X5 Y5")
        await client.aclose()
    assert route.called
    request = route.calls[0].request
    assert b"commands" in request.content
    assert b"G1 X5 Y5" in request.content
    assert result["status"] == 200


async def test_send_raises_on_error_status() -> None:
    with respx.mock(assert_all_called=False) as mock:
        mock.post("http://ugs.local:8080/api/v1/machine/sendGcode").mock(
            return_value=httpx.Response(500)
        )
        client = _client()
        with pytest.raises(IntegrationError):
            await client.send("G0;")
        await client.aclose()


def test_build_sender_selects_ugs() -> None:
    assert isinstance(build_sender(load_settings(sender="ugs")), UgsClient)


def test_build_sender_defaults_to_cncjs() -> None:
    assert isinstance(build_sender(load_settings()), CncClient)
