from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import SecretStr

from jingle_scribble.errors import IntegrationError
from jingle_scribble.integrations.google_auth import GoogleAuth
from jingle_scribble.settings import GoogleSettings


def _settings() -> GoogleSettings:
    return GoogleSettings(
        client_id="client",
        client_secret=SecretStr("secret"),
        spreadsheet_id="sheet",
    )


def test_no_token_means_no_credentials(tmp_path: Path) -> None:
    auth = GoogleAuth(_settings(), token_file=tmp_path / "token.json")
    assert auth.has_credentials() is False
    assert auth.get_credentials() is None


def test_logout_removes_token(tmp_path: Path) -> None:
    token = tmp_path / "token.json"
    token.write_text("{}", encoding="utf-8")
    auth = GoogleAuth(_settings(), token_file=token)
    assert auth.has_credentials() is True
    auth.logout()
    assert auth.has_credentials() is False


def test_authorize_requires_client_id(tmp_path: Path) -> None:
    settings = GoogleSettings(client_id="", spreadsheet_id="sheet")
    auth = GoogleAuth(settings, token_file=tmp_path / "token.json")
    with pytest.raises(IntegrationError):
        auth.authorize()
