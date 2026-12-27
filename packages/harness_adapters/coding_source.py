"""Coding model source: the user's chosen connection, text only."""

from __future__ import annotations

from dataclasses import dataclass

from packages.connection import Connection, identity_of
from packages.contracts.models import ModelIdentity


@dataclass(frozen=True)
class CodingResponse:
    text: str
    model: ModelIdentity  # as reported by the connection; "unknown" + reason if not reported


class CodingSource:
    def __init__(self, connection: Connection):
        self.connection = connection

    def generate(self, prompt: str, system: str | None = None, max_tokens: int = 4096) -> CodingResponse:
        result = self.connection.complete(prompt, system=system, max_tokens=max_tokens)
        return CodingResponse(result.text, identity_of(self.connection, result))
