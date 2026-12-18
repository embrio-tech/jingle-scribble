"""Google OAuth and Sheets access."""

from __future__ import annotations

from pathlib import Path  # noqa: TC003
from typing import TYPE_CHECKING

from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from ..errors import IntegrationError
from ..paths import ensure_user_data_dir, token_path

if TYPE_CHECKING:
    from ..settings import GoogleSettings

TOKEN_MODE = 0o600


class GoogleAuth:
    """Store and refresh Google OAuth credentials for the Sheets scope."""

    def __init__(self, settings: GoogleSettings, token_file: Path | None = None) -> None:
        self._settings = settings
        self._token_file = token_file or token_path()

    def has_credentials(self) -> bool:
        """Return True when a stored token file exists."""
        return self._token_file.exists()

    def get_credentials(self) -> Credentials | None:
        """Return valid credentials, refreshing them when possible."""
        if not self._token_file.exists():
            return None
        credentials = Credentials.from_authorized_user_file(
            str(self._token_file), self._settings.scopes
        )
        if credentials.valid:
            return credentials
        if credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(GoogleRequest())
            except Exception as error:
                raise IntegrationError(f"could not refresh the Google token: {error}") from error
            self._save(credentials)
            return credentials
        return None

    def authorize(self, port: int | None = None) -> Credentials:
        """Run the installed-app flow and store the token. Blocking."""
        if not self._settings.client_id or not self._settings.client_secret.get_secret_value():
            raise IntegrationError("Google client id and client secret are required")
        client_config = {
            "installed": {
                "client_id": self._settings.client_id,
                "client_secret": self._settings.client_secret.get_secret_value(),
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://127.0.0.1"],
            }
        }
        flow = InstalledAppFlow.from_client_config(client_config, self._settings.scopes)
        credentials = flow.run_local_server(port=port or self._settings.callback_port)
        self._save(credentials)
        return credentials

    def logout(self) -> None:
        """Delete the stored token file when it exists."""
        if self._token_file.exists():
            self._token_file.unlink()

    def _save(self, credentials: Credentials) -> None:
        ensure_user_data_dir()
        self._token_file.write_text(credentials.to_json(), encoding="utf-8")
        self._token_file.chmod(TOKEN_MODE)
