from __future__ import annotations

from jingle_scribble import paths


def test_user_dirs_are_absolute() -> None:
    assert paths.user_data_dir().is_absolute()
    assert paths.user_cache_dir().is_absolute()


def test_token_path_in_data_dir() -> None:
    assert paths.token_path().parent == paths.user_data_dir()
    assert paths.token_path().name == "google-token.json"


def test_ensure_user_data_dir_is_idempotent() -> None:
    first = paths.ensure_user_data_dir()
    second = paths.ensure_user_data_dir()
    assert first == second
    assert first.is_dir()


def test_default_output_dir_is_unique_and_created() -> None:
    first = paths.default_output_dir()
    second = paths.default_output_dir()
    assert first != second
    assert first.is_dir()
