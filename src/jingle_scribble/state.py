"""Local state persistence with atomic writes and private permissions."""

from __future__ import annotations

import tempfile
import tomllib
from pathlib import Path

import tomli_w

from .errors import StateError

PRIVATE_MODE = 0o600


def _atomic_write_text(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` through a sibling temporary file."""
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=directory,
        prefix=path.name,
        suffix=".tmp",
        delete=False,
    ) as handle:
        handle.write(text)
        temp_path = Path(handle.name)
    temp_path.chmod(PRIVATE_MODE)
    temp_path.replace(path)


class DraftStore:
    """Load and save the editor draft text at ``path``."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        """Return the file the draft is stored in."""
        return self._path

    def load(self) -> str:
        """Return the saved draft, or an empty string when it does not exist."""
        try:
            return self._path.read_text("utf-8")
        except FileNotFoundError:
            return ""
        except OSError as error:
            raise StateError(f"cannot read the draft file: {error}") from error

    def save(self, text: str) -> None:
        """Write the draft atomically with mode 0600."""
        try:
            _atomic_write_text(self._path, text)
        except OSError as error:
            raise StateError(f"cannot write the draft file: {error}") from error


class ConfigStore:
    """Load and save the TOML configuration at ``path``."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        """Return the file the configuration is stored in."""
        return self._path

    def load(self) -> dict[str, object]:
        """Return the saved configuration, or an empty mapping when absent."""
        try:
            with self._path.open("rb") as handle:
                return tomllib.load(handle)
        except FileNotFoundError:
            return {}
        except (OSError, tomllib.TOMLDecodeError) as error:
            raise StateError(f"cannot read the config file: {error}") from error

    def save(self, data: dict[str, object]) -> None:
        """Write the configuration atomically with mode 0600."""
        try:
            text = tomli_w.dumps(data)
        except (TypeError, ValueError) as error:
            raise StateError(f"cannot serialize the config file: {error}") from error
        try:
            _atomic_write_text(self._path, text)
        except OSError as error:
            raise StateError(f"cannot write the config file: {error}") from error


__all__ = ["ConfigStore", "DraftStore"]
