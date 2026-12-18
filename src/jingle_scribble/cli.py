"""Command line interface for Jingle Scribble."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from .domain import CardRequest, Language, Tone
from .errors import ConfigError, JingleScribbleError
from .handwriting.synthesizer import get_synthesizer
from .handwriting.weights import load_model
from .integrations.cnc import CncClient
from .integrations.google_auth import GoogleAuth
from .integrations.sheets import SheetsClient
from .pipeline import CardPipeline, build_generator
from .settings import Settings, load_settings
from .tui.app import JingleScribbleApp
from .tui.services import Services


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(prog="jingle-scribble")
    sub = parser.add_subparsers(dest="command")

    card = sub.add_parser("card", help="generate one card without the TUI")
    card.add_argument("--recipient", required=True)
    card.add_argument("--context", default="")
    card.add_argument(
        "--language",
        default=Language.ENGLISH.value,
        choices=[member.value for member in Language],
    )
    card.add_argument(
        "--tone",
        default=Tone.INFORMAL.value,
        choices=[member.value for member in Tone],
    )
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
    synthesizer = get_synthesizer(settings.handwriting.device)
    pipeline = CardPipeline(
        settings=settings,
        generator=build_generator(settings),
        synthesizer=synthesizer,
    )
    auth = GoogleAuth(settings.google)
    cnc = CncClient(settings.cnc)

    def sheets_factory() -> SheetsClient:
        credentials = auth.get_credentials()
        if credentials is None:
            raise JingleScribbleError("sign in to Google first")
        return SheetsClient(credentials, settings.google)

    services = Services(
        settings=settings,
        pipeline=pipeline,
        auth=auth,
        cnc=cnc,
        sheets_factory=sheets_factory,
    )
    app = JingleScribbleApp(services)
    app.run()
    return 0


def run_card(settings: Settings, args: argparse.Namespace) -> int:
    """Generate one card headless and write the files."""
    synthesizer = get_synthesizer(settings.handwriting.device)
    generator = build_generator(settings)
    pipeline = CardPipeline(
        settings=settings,
        generator=generator,
        synthesizer=synthesizer,
    )
    request = CardRequest(
        recipient=args.recipient,
        context=args.context,
        language=Language(args.language),
        tone=Tone(args.tone),
    )

    async def _run() -> Path:
        try:
            result = await pipeline.run(request)
        finally:
            await generator.aclose()
        return result.svg_path.parent

    output = asyncio.run(_run())
    print(f"wrote card.svg and card.gcode to {output}")
    return 0


def run_doctor(settings: Settings) -> int:
    """Check configuration, weights, and assets. Print a report."""
    problems: list[str] = []
    try:
        load_model()
        print("handwriting weights: ok")
    except FileNotFoundError as error:
        problems.append(str(error))
        print("handwriting weights: missing")

    if settings.openrouter.api_key.get_secret_value():
        print("openrouter key: set")
    else:
        problems.append("the OpenRouter API key is not set")
        print("openrouter key: missing")

    if settings.google.client_id and settings.google.spreadsheet_id:
        print("google sheets: configured")
    else:
        print("google sheets: not configured (optional)")

    if problems:
        for problem in problems:
            print(f"  - {problem}")
        return 1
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
