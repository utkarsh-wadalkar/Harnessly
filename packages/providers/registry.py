"""Provider registry. Adding a provider = subclass Provider + register."""

from __future__ import annotations

from typing import Callable

from .base import Provider

_FACTORIES: dict[str, Callable[[], Provider]] = {}


class DuplicateProviderError(ValueError):
    pass


def register(factory: Callable[[], Provider] | None = None, *, id: str | None = None):
    """Register a Provider class or zero-arg factory. Usable as a decorator."""
    def apply(f):
        provider_id = id or getattr(f, "id", None)
        if not provider_id:
            raise ValueError("provider needs an id")
        if provider_id in _FACTORIES:
            raise DuplicateProviderError(f"provider already registered: {provider_id}")
        _FACTORIES[provider_id] = f
        return f
    return apply(factory) if factory is not None else apply


def unregister(id: str) -> None:
    _FACTORIES.pop(id, None)


def get(id: str) -> Provider:
    try:
        return _FACTORIES[id]()
    except KeyError:
        raise KeyError(f"unknown provider: {id}") from None


def list_providers() -> list[Provider]:
    return [factory() for factory in _FACTORIES.values()]
