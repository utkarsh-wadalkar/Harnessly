"""Saved provider choice (provider id and model only) and builders that use it.

The file never holds a key or token. Default: <repo>/.local/provider.json (git-ignored);
override with the HARNESSLY_PROVIDER_CONFIG environment variable or a path argument.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from packages import providers
from packages.connection import Connection
from packages.decision.recommender import Recommender
from packages.harness_adapters.coding_source import CodingSource
from packages.interview.interviewer import Interviewer

ROOT = Path(__file__).resolve().parents[2]
CONFIG_ENV = "HARNESSLY_PROVIDER_CONFIG"
NO_CONFIG_MESSAGE = "no provider chosen; run: python -m scripts.provider use <provider>"


class ConfigError(Exception):
    """Plain, safe message for the user."""


def config_path(path: str | os.PathLike | None = None) -> Path:
    if path is not None:
        return Path(path)
    return Path(os.environ.get(CONFIG_ENV) or ROOT / ".local" / "provider.json")


def save_config(provider_id: str, model: str | None = None,
                path: str | os.PathLike | None = None) -> Path:
    target = config_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"provider": provider_id, "model": model}, indent=2) + "\n",
                      encoding="utf-8")
    return target


def load_config(path: str | os.PathLike | None = None) -> dict:
    target = config_path(path)
    if not target.is_file():
        raise ConfigError(NO_CONFIG_MESSAGE)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ConfigError(f"provider config is unreadable: {target}") from None
    provider, model = (data.get("provider"), data.get("model")) if isinstance(data, dict) else (None, None)
    if not isinstance(provider, str) or not provider or not (model is None or isinstance(model, str)):
        raise ConfigError(f"provider config is invalid: {target}")
    return {"provider": provider, "model": model}


def connection_from_config(path: str | os.PathLike | None = None) -> Connection:
    data = load_config(path)
    try:
        return Connection.from_provider_id(data["provider"], data["model"])
    except KeyError:
        raise ConfigError(f"saved provider is unknown: {data['provider']}") from None


def interviewer_from_config(path=None) -> Interviewer:
    return Interviewer(connection_from_config(path))


def coding_source_from_config(path=None) -> CodingSource:
    return CodingSource(connection_from_config(path))


def recommender_from_config(path=None) -> Recommender:
    return Recommender(connection_from_config(path))
