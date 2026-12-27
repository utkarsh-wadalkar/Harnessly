"""Typed provider interface shared by CLI and API providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import ClassVar, Literal

from .redact import redact


class DetectionStatus(str, Enum):
    SIGNED_IN = "installed_signed_in"  # CLI installed and signed in
    NOT_SIGNED_IN = "installed_not_signed_in"  # CLI installed, sign-in needed
    NOT_INSTALLED = "not_installed"  # CLI executable not found
    KEY_MISSING = "key_missing"  # API provider has no usable key/config
    KEY_PRESENT = "key_present"  # API provider has a key (not validated online)


# Safe error codes. Messages never carry provider output or credentials.
ERROR_CODES = frozenset({
    "not_installed", "not_signed_in", "key_missing", "timeout", "provider_error",
    "bad_response", "auth_failed", "redirect_refused", "insecure_url",
    "output_too_large", "invalid_config",
})


class ProviderError(Exception):
    """Provider failure with a safe code. The message is redacted on creation."""

    def __init__(self, code: str, message: str | None = None, secrets: tuple[str, ...] = ()):
        self.code = code
        self.message = redact(message if message is not None else code, secrets)
        super().__init__(f"{code}: {self.message}")


@dataclass(frozen=True)
class Detection:
    status: DetectionStatus
    login_command: str | None = None  # official command to run when not signed in
    detail: str = ""  # safe text; never raw status-command output


@dataclass(frozen=True)
class CompletionRequest:
    # Prompt text may quote secrets or personal answers; keep it out of repr() and logs.
    prompt: str = field(repr=False)
    system: str | None = field(default=None, repr=False)
    model: str | None = None
    max_tokens: int = 1024
    timeout: float = 120.0


@dataclass(frozen=True)
class CompletionResult:
    text: str
    provider_id: str
    model: str | None = None


class Provider(ABC):
    id: ClassVar[str]
    display_name: ClassVar[str]
    kind: ClassVar[Literal["cli", "api"]]
    # Whether CompletionRequest.max_tokens actually limits the output.
    enforces_max_tokens: ClassVar[bool] = True

    @abstractmethod
    def detect(self) -> Detection:
        """Report availability without spending quota or leaking credentials."""

    @abstractmethod
    def complete(self, request: CompletionRequest) -> CompletionResult:
        """Run one completion or raise ProviderError."""
