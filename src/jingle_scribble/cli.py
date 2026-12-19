"""Command line interface for Jingle Scribble."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from . import paths
from .errors import ConfigError, JingleScribbleError
from .handwriting.synthesizer import get_synthesizer
from .handwriting.weights import load_model
from .pipeline import CardPipeline
from .runtime import AppRuntime
from .settings import Settings, env_overrides, load_settings
from .state import ConfigStore, DraftStore
from .text.llm import build_improver
from .tui.app import JingleScribbleApp


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(prog="jingle-scribble")
    sub = parser.add_subparsers(dest="command")

    card = sub.add_parser("card", help="render one card without the TUI")
    source = card.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", help="card text to render")
    source.add_argument(
        "--file",
        type=Path,
        help="read the card text from a file, or - for standard input",
    )
    card.add_argument("--improve", action="store_true", help="improve the text before rendering")
    card.add_argument("--out", type=Path, default=None, help="output directory")
    card.add_argument("--config", type=Path, default=None, help="path to config.toml")

    sub.add_parser("doctor", help="check configuration and assets")
    return parser


def _load_settings(args: argparse.Namespace) -> Settings:
    overrides: dict[str, object] = {}
    if getattr(args, "out", None) is not None:
        overrides["output_dir"] = args.out
    return load_settings(getattr(args, "config", None), **overrides)


def run_tui(settings: Settings) -> int:
    """Run the Textual user interface."""
    paths.ensure_home()
    runtime = AppRuntime(
        settings=settings,
        drafts=DraftStore(paths.draft_path()),
        config_store=ConfigStore(paths.config_path()),
    )
    app = JingleScribbleApp(runtime)
    app.run()
    return 0


def _read_card_text(args: argparse.Namespace) -> str:
    if args.text is not None:
        return str(args.text)
    source = args.file
    if str(source) == "-":
        return sys.stdin.read()
    return Path(source).read_text("utf-8")


def run_card(settings: Settings, args: argparse.Namespace) -> int:
    """Render one card headless and write the files."""
    paths.ensure_home()
    text = _read_card_text(args)
    synthesizer = get_synthesizer(settings.handwriting.device)
    improver = build_improver(settings.openrouter)
    pipeline = CardPipeline(
        settings=settings,
        synthesizer=synthesizer,
        improver=improver,
    )

    async def _run() -> Path:
        try:
            card_text = text
            if args.improve:
                card_text = await pipeline.improve_text(text)
            result = pipeline.render_text(card_text)
        finally:
            if improver is not None:
                await improver.aclose()
        return result.svg_path.parent

    output = asyncio.run(_run())
    print(f"wrote card.svg and card.gcode to {output}")
    return 0


def _config_permission_warning() -> str | None:
    config = paths.config_path()
    if not config.exists():
        return None
    mode = config.stat().st_mode
    if mode & 0o077:
        return f"the config file {config} is readable by other users; run chmod 600 {config}"
    return None


def run_doctor(settings: Settings) -> int:
    """Check configuration, weights, and assets. Print a report."""
    problems: list[str] = []
    warnings: list[str] = []

    print(f"home directory: {paths.home_dir()}")
    config = paths.config_path()
    if config.exists():
        print(f"config file: {config} (found)")
    else:
        print(f"config file: {config} (not found)")

    try:
        load_model()
        print("handwriting weights: ok")
    except FileNotFoundError as error:
        problems.append(str(error))
        print("handwriting weights: missing")

    if settings.openrouter.enabled:
        print("openrouter key: set")
    else:
        warnings.append("the OpenRouter API key is not set; Improve is unavailable")
        print("openrouter key: missing (warning)")

    overrides = env_overrides()
    if overrides:
        print(f"environment overrides: {', '.join(overrides)}")

    permission_warning = _config_permission_warning()
    if permission_warning is not None:
        warnings.append(permission_warning)

    print(f"draft file: {paths.draft_path()}")

    if problems:
        for problem in problems:
            print(f"  - {problem}")
        return 1
    for warning in warnings:
        print(f"  - warning: {warning}")
    print("doctor: all checks passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point for the ``jingle-scribble`` console script."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        settings = _load_settings(args)
    except ConfigError as error:
        print(str(error), file=sys.stderr)
        return 2

    command = args.command or "tui"
    try:
        if command == "card":
            return run_card(settings, args)
        if command == "doctor":
            return run_doctor(settings)
        return run_tui(settings)
    except JingleScribbleError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


def run_app() -> int:
    """Start the text interface directly.

    This is the entry point for the ``jingle-scribble-tui`` console script,
    so ``uv run jingle-scribble-tui`` opens the app without a subcommand.
    """
    try:
        settings = _load_settings(build_parser().parse_args([]))
    except ConfigError as error:
        print(str(error), file=sys.stderr)
        return 2
    try:
        return run_tui(settings)
    except JingleScribbleError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
