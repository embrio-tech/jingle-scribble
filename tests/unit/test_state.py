from __future__ import annotations

from pathlib import Path

import pytest

from jingle_scribble.errors import StateError
from jingle_scribble.state import ConfigStore, DraftStore


def test_missing_file_loads_empty(tmp_path: Path) -> None:
    store = DraftStore(tmp_path / "draft.txt")
    assert store.load() == ""


def test_roundtrip(tmp_path: Path) -> None:
    store = DraftStore(tmp_path / "draft.txt")
    store.save("Merry Christmas\nand a happy new year")
    assert store.load() == "Merry Christmas\nand a happy new year"


def test_save_uses_private_mode(tmp_path: Path) -> None:
    path = tmp_path / "draft.txt"
    store = DraftStore(path)
    store.save("secret")
    assert path.stat().st_mode & 0o777 == 0o600


def test_save_creates_parent_directory(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "draft.txt"
    store = DraftStore(path)
    store.save("hello")
    assert path.read_text("utf-8") == "hello"


def test_save_replaces_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "draft.txt"
    store = DraftStore(path)
    store.save("first")
    store.save("second")
    assert store.load() == "second"


def test_no_temp_files_left_behind(tmp_path: Path) -> None:
    path = tmp_path / "draft.txt"
    store = DraftStore(path)
    store.save("hello")
    assert list(tmp_path.iterdir()) == [path]


def test_save_error_wrapped(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    store = DraftStore(blocker / "draft.txt")
    with pytest.raises(StateError):
        store.save("hello")


def test_load_error_wrapped(tmp_path: Path) -> None:
    directory = tmp_path / "adir"
    directory.mkdir()
    store = DraftStore(directory)
    with pytest.raises(StateError):
        store.load()


def test_config_missing_loads_empty(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "config.toml")
    assert store.load() == {}


def test_config_roundtrip(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "config.toml")
    data: dict[str, object] = {
        "paper": {"width": 120.0, "chars_per_line": 40},
        "output_dir": str(tmp_path / "out"),
    }
    store.save(data)
    assert store.load() == data


def test_config_save_uses_private_mode(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    data: dict[str, object] = {"paper": {"width": 100.0}}
    ConfigStore(path).save(data)
    assert path.stat().st_mode & 0o777 == 0o600


def test_config_merge_keeps_unknown_keys(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "config.toml")
    data: dict[str, object] = {"custom": {"keep": "me"}, "paper": {"width": 100.0}}
    store.save(data)
    loaded = store.load()
    assert loaded["custom"] == {"keep": "me"}


def test_config_decode_error_wrapped(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("not = valid = toml", encoding="utf-8")
    with pytest.raises(StateError):
        ConfigStore(path).load()


def test_config_load_error_wrapped(tmp_path: Path) -> None:
    directory = tmp_path / "adir"
    directory.mkdir()
    with pytest.raises(StateError):
        ConfigStore(directory).load()
