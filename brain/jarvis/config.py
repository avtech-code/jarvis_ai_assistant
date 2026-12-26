"""Load and validate Jarvis settings from config files."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import tomllib

from pydantic import BaseModel, Field, ValidationError, field_validator


class OllamaSettings(BaseModel):
    host: str = Field(default="127.0.0.1:11434")

    @field_validator("host")
    @classmethod
    def _validate_host(cls, v: str) -> str:
        if ":" not in v:
            raise ValueError("ollama host must be host:port")
        return v


class BridgeSettings(BaseModel):
    port: int = Field(default=8765, ge=1, le=65535)
    secret: str = Field(default="replace-with-a-secret-generated-at-install")


class WorkspaceSettings(BaseModel):
    path: str = Field(default="./workspace")


class LimitsSettings(BaseModel):
    max_file_size_mb: int = Field(default=10, gt=0)
    max_file_count: int = Field(default=1000, gt=0)


class Settings(BaseModel):
    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    bridge: BridgeSettings = Field(default_factory=BridgeSettings)
    workspace: WorkspaceSettings = Field(default_factory=WorkspaceSettings)
    limits: LimitsSettings = Field(default_factory=LimitsSettings)

    model_config = {"extra": "forbid"}


_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_SETTINGS_PATH = _PROJECT_ROOT / "config" / "settings.toml"


def load_settings(path: str | Path = _DEFAULT_SETTINGS_PATH) -> Settings:
    """Load settings.toml and return a validated Settings object.

    The default path is resolved relative to the project root, not the
    current working directory, so it works from any directory.
    Unknown keys are rejected (Pydantic extra='forbid').
    """
    config_path = Path(path)
    if not config_path.is_absolute():
        config_path = _PROJECT_ROOT / config_path
    if not config_path.exists():
        return Settings()

    with config_path.open("rb") as f:
        data: dict[str, Any] = tomllib.load(f)

    try:
        return Settings.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Invalid settings in {config_path}: {exc}") from exc
