"""Bring-your-own-model providers: official CLIs and API keys."""

from __future__ import annotations

from .api import AnthropicProvider, ApiProvider, OpenAICompatibleProvider, OpenAIProvider
from .base import (CompletionRequest, CompletionResult, Detection, DetectionStatus,
                   Provider, ProviderError)
from .cli import ClaudeCodeProvider, CliProvider, CodexProvider, OpenCodeProvider
from .keys import SecretStr, resolve_key
from .redact import redact
from .registry import DuplicateProviderError, get, list_providers, register

for _cls in (ClaudeCodeProvider, CodexProvider, OpenCodeProvider,
             AnthropicProvider, OpenAIProvider, OpenAICompatibleProvider):
    register(_cls)


def detect_all() -> dict[str, Detection]:
    return {p.id: p.detect() for p in list_providers()}


__all__ = [
    "AnthropicProvider", "ApiProvider", "ClaudeCodeProvider", "CliProvider", "CodexProvider",
    "CompletionRequest", "CompletionResult", "Detection", "DetectionStatus",
    "DuplicateProviderError", "OpenAICompatibleProvider", "OpenAIProvider", "OpenCodeProvider",
    "Provider", "ProviderError", "SecretStr", "detect_all", "get", "list_providers",
    "redact", "register", "resolve_key",
]
