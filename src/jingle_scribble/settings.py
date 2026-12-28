"""Typed application settings with layered sources."""

from __future__ import annotations

import os
import re
from enum import StrEnum
from pathlib import Path  # noqa: TC003
from typing import Any, Literal

from pydantic import (
    BaseModel,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

from .domain import PaperSpec
from .errors import ConfigError
from .handwriting.styles import MAX_STYLE
from .paths import config_path, output_dir
from .render.gcode import (
    DEFAULT_FEED_SCALE,
    DEFAULT_MAX_FEED_RATE,
    DEFAULT_MIN_FEED_RATE,
)
from .render.layout import Align, ScaleMode, VAlign
from .text.size import MAX_SIZE, MIN_SIZE

ENV_PREFIX = "JINGLE_"
API_KEY_ALIAS = "OPENROUTER_API_KEY"
LEGACY_SPACING_KEYS = ("line_spacing", "par_spacing")
LEGACY_DRAW_SPEED_KEY = "draw_speed"

# A legacy pen command such as ``G0 Z5;``. The Z value becomes the coordinate.
PEN_Z_RE = re.compile(r"[Zz]\s*(?P<z>[-+]?\d*\.?\d+)")


def migrate_legacy_spacing(data: Any) -> Any:
    """Move legacy ``handwriting`` spacing keys into ``layout``."""
    if not isinstance(data, dict):
        return data
    handwriting = data.get("handwriting")
    if not isinstance(handwriting, dict):
        return data
    layout = data.get("layout")
    if isinstance(layout, BaseModel):
        layout_data = layout.model_dump()
    elif isinstance(layout, dict):
        layout_data = dict(layout)
    else:
        layout_data = {}
    moved = False
    for key in LEGACY_SPACING_KEYS:
        if key in handwriting:
            layout_data.setdefault(key, handwriting[key])
            moved = True
    if not moved:
        return data
    updated = dict(data)
    updated["layout"] = layout_data
    updated["handwriting"] = {
        key: value for key, value in handwriting.items() if key not in LEGACY_SPACING_KEYS
    }
    return updated


def migrate_legacy_draw_speed(data: Any) -> Any:
    """Move legacy ``plotter.draw_speed`` into ``plotter.max_feed_rate``."""
    if not isinstance(data, dict):
        return data
    plotter = data.get("plotter")
    if isinstance(plotter, BaseModel):
        plotter_data = plotter.model_dump()
    elif isinstance(plotter, dict):
        plotter_data = dict(plotter)
    else:
        return data
    if LEGACY_DRAW_SPEED_KEY not in plotter_data:
        return data
    legacy = plotter_data.pop(LEGACY_DRAW_SPEED_KEY)
    plotter_data.setdefault("max_feed_rate", legacy)
    updated = dict(data)
    updated["plotter"] = plotter_data
    return updated


class OpenRouterSettings(BaseModel):
    """Settings for the OpenRouter language model."""

    api_key: SecretStr = SecretStr("")
    model: str = "deepseek/deepseek-v4.1-flash"
    fallback_models: list[str] = Field(
        default_factory=lambda: [
            "mistralai/mistral-small-2603",
            "google/gemini-3.1-flash-lite",
        ]
    )
    max_tokens: int = Field(default=600, ge=1, le=8192)
    sketch_model: str = ""
    sketch_max_tokens: int = Field(default=4000, ge=1, le=8192)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    timeout: float = Field(default=60.0, gt=0.0)
    max_words: int = Field(default=160, ge=20, le=400)

    @property
    def enabled(self) -> bool:
        """Return True when an API key is configured."""
        return bool(self.api_key.get_secret_value())


class CncSettings(BaseModel):
    """Settings for the CNC.js plotter service."""

    url: str = "http://cnc.iot.local:8000"
    token: SecretStr = SecretStr("")
    port: str = "/dev/ttyACM0"
    timeout: float = Field(default=30.0, gt=0.0)


class UgsSettings(BaseModel):
    """Settings for a Universal Gcode Sender web pendant."""

    url: str = "http://ugs.iot.local:8080"
    timeout: float = Field(default=30.0, gt=0.0)


class SenderKind(StrEnum):
    """Which plotter service receives the GCODE."""

    CNCJS = "cncjs"
    UGS = "ugs"


class HandwritingSettings(BaseModel):
    """Handwriting synthesis settings."""

    style: int = Field(default=5, ge=0, le=MAX_STYLE)
    bias: float = Field(default=0.6, ge=0.0, le=5.0)
    device: Literal["auto", "cpu", "mps", "cuda"] = "cpu"
    seed: int | None = None


class LayoutSettings(BaseModel):
    """Alignment and vertical spacing settings for the layout engine."""

    align: Align = Align.LEFT
    v_align: VAlign = VAlign.CENTER
    scale: ScaleMode = ScaleMode.FIT_BOX
    max_line_height_mm: float = Field(default=0.0, ge=0.0)
    line_spacing: float = Field(default=1.0, gt=0.0)
    par_spacing: float = Field(default=0.5, gt=0.0)
    embellishment_height: float = Field(default=12.0, gt=0.0)
    heading_scale: float = Field(default=1.5, ge=MIN_SIZE, le=MAX_SIZE)


class PlotterSettings(BaseModel):
    """GCODE profile settings. The defaults reproduce the legacy frame."""

    feed_scale: float = Field(default=DEFAULT_FEED_SCALE, gt=0.0, allow_inf_nan=False)
    min_feed_rate: int = Field(default=DEFAULT_MIN_FEED_RATE, ge=1)
    max_feed_rate: int = Field(default=DEFAULT_MAX_FEED_RATE, ge=1)
    pen_up: float = 0.0
    pen_down: float = Field(default=5.0, description="pen-down Z coordinate, the pen pressure")

    @field_validator("pen_up", "pen_down", mode="before")
    @classmethod
    def _pen_coordinate(cls, value: Any) -> Any:
        """Accept a legacy command string such as ``G0 Z5;`` and keep its Z."""
        if isinstance(value, str):
            match = PEN_Z_RE.search(value)
            if match is not None:
                return float(match.group("z"))
        return value

    @model_validator(mode="after")
    def _check_feed_limits(self) -> PlotterSettings:
        if self.max_feed_rate < self.min_feed_rate:
            raise ValueError("max_feed_rate must be greater than or equal to min_feed_rate")
        return self


class Settings(BaseSettings):
    """Root application settings.

    The source order is: explicit arguments, environment variables, the TOML
    file, then defaults. The environment uses the ``JINGLE_`` prefix and a
    double underscore for nested fields. ``OPENROUTER_API_KEY`` is an alias for
    the OpenRouter key. The TOML file path is ``~/.jingle-scribble/config.toml``
    unless ``JINGLE_HOME`` or an explicit override changes it.
    """

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_nested_delimiter="__",
        extra="ignore",
    )

    openrouter: OpenRouterSettings = Field(default_factory=OpenRouterSettings)
    sender: SenderKind = SenderKind.CNCJS
    cnc: CncSettings = Field(default_factory=CncSettings)
    ugs: UgsSettings = Field(default_factory=UgsSettings)
    paper: PaperSpec = Field(default_factory=PaperSpec)
    handwriting: HandwritingSettings = Field(default_factory=HandwritingSettings)
    layout: LayoutSettings = Field(default_factory=LayoutSettings)
    plotter: PlotterSettings = Field(default_factory=PlotterSettings)
    output_dir: Path | None = None

    # Accept the bare ``OPENROUTER_API_KEY`` name as a convenience alias.
    openrouter_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=API_KEY_ALIAS,
        exclude=True,
    )

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_keys(cls, data: Any) -> Any:
        return migrate_legacy_draw_speed(migrate_legacy_spacing(data))

    @model_validator(mode="after")
    def _apply_api_key_alias(self) -> Settings:
        if self.openrouter_api_key is not None:
            key = self.openrouter_api_key.get_secret_value()
            if key and not self.openrouter.api_key.get_secret_value():
                self.openrouter.api_key = self.openrouter_api_key
        return self

    @field_validator("output_dir")
    @classmethod
    def _expand_output_dir(cls, value: Path | None) -> Path | None:
        return value.expanduser() if value is not None else None

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        toml_source = TomlConfigSettingsSource(settings_cls)
        return (init_settings, env_settings, toml_source, file_secret_settings)

    @classmethod
    def with_config_file(cls, path: Path) -> type[Settings]:
        """Return a subclass that reads the TOML file from ``path``.

        Each call creates a new subclass, so the shared ``model_config`` is not
        changed and other instances are not affected.
        """
        model_config = cls.model_config.copy()
        model_config["toml_file"] = str(path)
        configured = type("ConfiguredSettings", (cls,), {"model_config": model_config})
        return configured

    def resolved_output_dir(self) -> Path:
        """Return the output directory, creating it when it is absent."""
        directory = self.output_dir or output_dir()
        directory.mkdir(parents=True, exist_ok=True)
        return directory


def load_settings(config_path_override: Path | None = None, **overrides: object) -> Settings:
    """Load settings and convert validation failures into ``ConfigError``.

    The TOML path is resolved at call time so ``JINGLE_HOME`` is honored.
    """
    settings_cls = Settings.with_config_file(config_path_override or config_path())
    try:
        return settings_cls(**overrides)  # type: ignore[arg-type]
    except ValidationError as error:
        raise ConfigError(_format_validation_error(error)) from error


def validate_config(data: dict[str, object]) -> Settings:
    """Validate a merged configuration mapping and return the settings.

    The settings screen uses this before it writes the file. A validation
    failure becomes a ``ConfigError`` with the field paths.
    """
    try:
        return Settings(**data)  # type: ignore[arg-type]
    except ValidationError as error:
        raise ConfigError(_format_validation_error(error)) from error


def env_overrides() -> list[str]:
    """Return the names of the environment variables that override the file."""
    names: list[str] = []
    for name in os.environ:
        if name == API_KEY_ALIAS or (name.startswith(ENV_PREFIX) and name != "JINGLE_HOME"):
            names.append(name)
    return sorted(names)


def _format_validation_error(error: ValidationError) -> str:
    lines = ["Invalid configuration:"]
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"])
        lines.append(f"  - {location}: {item['msg']}")
    return "\n".join(lines)
