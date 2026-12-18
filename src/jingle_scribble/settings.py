"""Typed application settings with layered sources."""

from __future__ import annotations

from pathlib import Path  # noqa: TC003
from typing import Literal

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

from .errors import ConfigError
from .paths import default_output_dir

MAX_CHARS_PER_LINE = 75
MAX_STYLE = 12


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
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    timeout: float = Field(default=60.0, gt=0.0)
    max_words: int = Field(default=160, ge=20, le=400)


class GoogleSettings(BaseModel):
    """Settings for Google OAuth and Sheets."""

    client_id: str = ""
    client_secret: SecretStr = SecretStr("")
    spreadsheet_id: str = ""
    callback_port: int = Field(default=10530, ge=1024, le=65535)
    scopes: list[str] = Field(
        default_factory=lambda: ["https://www.googleapis.com/auth/spreadsheets"]
    )


class CncSettings(BaseModel):
    """Settings for the CNC.js plotter service."""

    url: str = "http://cnc.iot.local:8000"
    token: SecretStr = SecretStr("")
    port: str = "/dev/ttyACM0"
    timeout: float = Field(default=30.0, gt=0.0)


class PaperSettings(BaseModel):
    """Physical paper and layout settings in millimeters."""

    width: float = Field(default=105.0, gt=0.0)
    height: float = Field(default=140.0, gt=0.0)
    margin: float = Field(default=16.0, ge=0.0)
    chars_per_line: int = Field(default=50, ge=1, le=MAX_CHARS_PER_LINE)


class HandwritingSettings(BaseModel):
    """Handwriting synthesis settings."""

    style: int = Field(default=5, ge=0, le=MAX_STYLE)
    bias: float = Field(default=0.6, ge=0.0, le=5.0)
    line_spacing: float = Field(default=1.0, gt=0.0)
    par_spacing: float = Field(default=0.5, gt=0.0)
    device: Literal["auto", "cpu", "mps", "cuda"] = "cpu"
    seed: int | None = None


class Settings(BaseSettings):
    """Root application settings.

    The source order is: explicit arguments, environment variables, the TOML
    file, then defaults. The environment uses the ``JINGLE_`` prefix and a
    double underscore for nested fields. ``OPENROUTER_API_KEY`` is an alias for
    the OpenRouter key.
    """

    model_config = SettingsConfigDict(
        env_prefix="JINGLE_",
        env_nested_delimiter="__",
        env_file=".env",
        extra="ignore",
        toml_file="config.toml",
    )

    openrouter: OpenRouterSettings = Field(default_factory=OpenRouterSettings)
    google: GoogleSettings = Field(default_factory=GoogleSettings)
    cnc: CncSettings = Field(default_factory=CncSettings)
    paper: PaperSettings = Field(default_factory=PaperSettings)
    handwriting: HandwritingSettings = Field(default_factory=HandwritingSettings)
    output_dir: Path | None = None

    # Accept the bare ``OPENROUTER_API_KEY`` name as a convenience alias.
    openrouter_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="OPENROUTER_API_KEY",
        exclude=True,
    )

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
        return (init_settings, env_settings, dotenv_settings, toml_source, file_secret_settings)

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
        """Return the output directory, creating a per-run directory if unset."""
        directory = self.output_dir or default_output_dir()
        directory.mkdir(parents=True, exist_ok=True)
        return directory


def load_settings(config_path: Path | None = None, **overrides: object) -> Settings:
    """Load settings and convert validation failures into ``ConfigError``."""
    settings_cls = Settings.with_config_file(config_path) if config_path is not None else Settings
    try:
        return settings_cls(**overrides)  # type: ignore[arg-type]
    except ValidationError as error:
        raise ConfigError(_format_validation_error(error)) from error


def _format_validation_error(error: ValidationError) -> str:
    lines = ["Invalid configuration:"]
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"])
        lines.append(f"  - {location}: {item['msg']}")
    return "\n".join(lines)
