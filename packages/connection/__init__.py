"""The user's chosen connection (a CLI or API provider) and the model identity it yields."""

from __future__ import annotations

from dataclasses import dataclass

from packages import providers
from packages.contracts.models import ModelIdentity
from packages.providers import CompletionRequest, CompletionResult, Provider


@dataclass
class Connection:
    """One provider plus an optional model name, picked by the user."""

    provider: Provider
    model: str | None = None

    @classmethod
    def from_provider_id(cls, provider_id: str, model: str | None = None) -> "Connection":
        return cls(providers.get(provider_id), model)

    @property
    def kind(self) -> str:
        return self.provider.kind

    def complete(self, prompt: str, system: str | None = None, max_tokens: int = 1024,
                 timeout: float = 120.0) -> CompletionResult:
        return self.provider.complete(CompletionRequest(
            prompt=prompt, system=system, model=self.model, max_tokens=max_tokens, timeout=timeout))


def model_identity(provider: Provider, reported_model: str | None,
                   requested_model: str | None = None) -> ModelIdentity:
    """Model as the provider reported it, else "unknown" with a reason.

    The requested model is never substituted: a CLI or API may run another model than the
    one asked for, and only a reported identifier can make two results comparable.
    """
    model, reason = reported_model, None
    if not model or model == "unknown":
        model = "unknown"
        reason = ("cli did not report a model" if provider.kind == "cli"
                  else "api response did not report a model")
        if requested_model:
            reason += f" (requested: {requested_model})"
    return ModelIdentity(identifier=model, provider=provider.id, connection_type=provider.kind,
                         provider_endpoint_id=provider.id, revision=None,
                         revision_kind="unknown", license=None, model_unknown_reason=reason)


def identity_of(connection: Connection, result: CompletionResult) -> ModelIdentity:
    return model_identity(connection.provider, result.model, connection.model)
