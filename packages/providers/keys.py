"""Key sourcing: environment variable or OS credential store only.

Keys are never read from config files and never written anywhere.
"""

from __future__ import annotations

import importlib
import os
from typing import Mapping

KEYRING_SERVICE = "harnessly"


class SecretStr:
    """Holds a secret; str/repr never reveal it."""

    __slots__ = ("_value",)

    def __init__(self, value: str):
        self._value = value

    def get_secret_value(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "SecretStr('***')"

    def __str__(self) -> str:
        return "***"

    def __bool__(self) -> bool:
        return bool(self._value)

    def __reduce__(self):  # pickling would serialise the secret
        raise TypeError("SecretStr cannot be pickled")


def _keyring_module():
    try:
        return importlib.import_module("keyring")
    except Exception:  # not installed or broken: treat as unavailable
        return None


def resolve_key(env_var: str, environ: Mapping[str, str] | None = None) -> SecretStr | None:
    """Return the key from env var `env_var`, else the OS store, else None."""
    env = os.environ if environ is None else environ
    value = (env.get(env_var) or "").strip()
    if value:
        return SecretStr(value)
    module = _keyring_module()
    if module is not None:
        try:
            stored = module.get_password(KEYRING_SERVICE, env_var)
        except Exception:
            stored = None
        if stored and stored.strip():
            return SecretStr(stored.strip())
    return None


def store_key(env_var: str, value: str) -> None:
    """Save a key in the OS credential store only. Raises RuntimeError if none is available."""
    module = _keyring_module()
    if module is None:
        raise RuntimeError("keyring_unavailable")
    try:
        module.set_password(KEYRING_SERVICE, env_var, value)
    except Exception:
        raise RuntimeError("keyring_unavailable") from None
