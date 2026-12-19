"""Filesystem locations for configuration, draft, and output."""

from __future__ import annotations

import os
from pathlib import Path

HOME_ENV_VAR = "JINGLE_HOME"
HOME_DIR_NAME = ".jingle-scribble"


def home_dir() -> Path:
    """Return the application home directory.

    The ``JINGLE_HOME`` environment variable wins when it is set. Otherwise
    the home directory is ``~/.jingle-scribble``.
    """
    override = os.environ.get(HOME_ENV_VAR)
    if override:
        return Path(override).expanduser()
    return Path.home() / HOME_DIR_NAME


def config_path() -> Path:
    """Return the path of the configuration file."""
    return home_dir() / "config.toml"


def draft_path() -> Path:
    """Return the path of the saved draft file."""
    return home_dir() / "draft.txt"


def output_dir() -> Path:
    """Return the directory for generated cards."""
    return home_dir() / "output"


def ensure_home() -> Path:
    """Create the home directory when it is absent and return it."""
    directory = home_dir()
    directory.mkdir(parents=True, exist_ok=True)
    directory.chmod(0o700)
    return directory
