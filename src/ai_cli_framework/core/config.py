"""Configuration loading and management."""

import os
import re
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG_PATH = Path(__file__).parent.parent.parent.parent / "config" / "config.yaml"


def _resolve_env_vars(value: Any) -> Any:
    """Recursively resolve ${ENV_VAR} patterns in config values."""
    if isinstance(value, str):
        pattern = re.compile(r"\$\{(\w+)\}")
        matches = pattern.findall(value)
        if len(matches) == 1 and pattern.fullmatch(value.strip()):
            return os.environ.get(matches[0], "")
        for var in matches:
            value = value.replace(f"${{{var}}}", os.environ.get(var, ""))
        return value
    if isinstance(value, dict):
        return {k: _resolve_env_vars(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_env_vars(item) for item in value]
    return value


def load_config(path: Path | str | None = None) -> dict:
    """Load and resolve configuration from YAML file."""
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH

    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    return _resolve_env_vars(config)


class Config:
    """Singleton configuration accessor with reload support."""

    _instance: "Config | None" = None
    _data: dict = {}
    _config_path: Path | str | None = None

    def __new__(cls, config_path: Path | str | None = None):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load(config_path)
        return cls._instance

    def _load(self, config_path: Path | str | None = None):
        self._config_path = config_path
        self._data = load_config(config_path)

    def reload(self, config_path: Path | str | None = None):
        """Reload configuration from file, allowing path override."""
        self._load(config_path or self._config_path)

    @property
    def llm(self) -> dict:
        return self._data.get("llm", {})

    @property
    def agent(self) -> dict:
        return self._data.get("agent", {})

    @property
    def display(self) -> dict:
        return self._data.get("display", {})

    @property
    def history(self) -> dict:
        return self._data.get("history", {})

    def get(self, key: str, default: Any = None) -> Any:
        keys = key.split(".")
        value = self._data
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default
        return value if value is not None else default
