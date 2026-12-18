"""Filesystem locations for tokens, cache, and output."""

from __future__ import annotations

import tempfile
from pathlib import Path

import platformdirs

APP_NAME = "jingle-scribble"
APP_AUTHOR = "embrio-tech"


def user_data_dir() -> Path:
    """Return the platform user data directory for the application."""
    return Path(platformdirs.user_data_dir(APP_NAME, APP_AUTHOR))


def user_cache_dir() -> Path:
    """Return the platform user cache directory for the application."""
    return Path(platformdirs.user_cache_dir(APP_NAME, APP_AUTHOR))


def token_path() -> Path:
    """Return the path of the stored Google OAuth token file."""
    return user_data_dir() / "google-token.json"


def default_output_dir() -> Path:
    """Return a per-run temporary directory for generated cards."""
    return Path(tempfile.mkdtemp(prefix="jingle-scribble-"))


def ensure_user_data_dir() -> Path:
    """Create the user data directory when it is absent and return it."""
    directory = user_data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    return directory
