"""Command line interface for Jingle Scribble."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from . import paths
from .embellish.library import NAME_RE, EmbellishmentLibrary
from .embellish.sketch import build_sketcher
from .errors import ConfigError, EmbellishmentError, JingleScribbleError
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

    sketch = sub.add_parser("sketch", help="generate one embellishment with an LLM")
    sketch.add_argument("name", help="embellishment name, for example star")
    sketch.add_argument("--prompt", default=None, help="subject description for the model")
    sketch.add_argument("--force", action="store_true", help="overwrite an existing file")
    sketch.add_argument("--out", type=Path, default=None, help="output folder")
    sketch.add_argument("--config", type=Path, default=None, help="path to config.toml")

    sub.add_parser("doctor", help="check configuration and assets")
    return parser


def _load_settings(args: argparse.Namespace) -> Settings:
    overrides: dict[str, object] = {}
    if getattr(args, "command", None) == "card" and getattr(args, "out", None) is not None:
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


def run_sketch(settings: Settings, args: argparse.Namespace) -> int:
    """Generate one embellishment SVG and write it to the user folder."""
    paths.ensure_home()
    name = str(args.name).strip().lower()
    if NAME_RE.fullmatch(name) is None:
        raise EmbellishmentError(f"invalid embellishment name {args.name!r}")
    sketcher = build_sketcher(settings.openrouter)
    if sketcher is None:
        raise EmbellishmentError("no API key configured; the Improve action is unavailable")
    output = (
        Path(args.out).expanduser()
        if args.out is not None
        else paths.home_dir() / "embellishments"
    )
    path = output / f"{name}.svg"
    if path.exists() and not args.force:
        raise EmbellishmentError(f"{path} exists; use --force to overwrite it")

    async def _generate() -> str:
        try:
            return await sketcher.sketch(name, args.prompt)
        finally:
            await sketcher.aclose()

    svg = asyncio.run(_generate())
    output.mkdir(parents=True, exist_ok=True)
    if args.force:
        path.write_text(svg, encoding="utf-8")
    else:
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(svg)
        except FileExistsError as error:
            raise EmbellishmentError(f"{path} exists; use --force to overwrite it") from error
    print(f"wrote {path}")
    print(f"preview: python -m jingle_scribble.preview {path}")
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
    library = EmbellishmentLibrary()
    print(
        "embellishments: "
        f"{library.user_count()} user, {library.bundled_count()} bundled, "
        f"folder {library.user_dir}"
    )
    embellishment_overrides = library.overrides()
    if embellishment_overrides:
        print(f"user embellishment overrides: {', '.join(embellishment_overrides)}")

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
        if command == "sketch":
            return run_sketch(settings, args)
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
