"""Benchmark results record provider, connection type and model; comparisons guard on them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

from packages.contracts.models import ModelIdentity


class BenchmarkResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    harness_id: str
    task_id: str
    outcome: Literal["pass", "fail", "invalid_patch", "unavailable"]
    model: ModelIdentity  # provider, connection_type, identifier (or "unknown" + reason)


class NotComparableError(ValueError):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class Comparability:
    comparable: bool
    reason: str | None = None


def harness_only_comparability(a: BenchmarkResult, b: BenchmarkResult) -> Comparability:
    """Results differ only by harness when provider and model match and are known."""
    for r in (a, b):
        if r.model.identifier == "unknown":
            return Comparability(False, f"model unknown for harness {r.harness_id}: {r.model.model_unknown_reason}")
    if a.model.provider != b.model.provider:
        return Comparability(False, f"different providers: {a.model.provider} vs {b.model.provider}")
    if a.model.identifier != b.model.identifier:
        return Comparability(False, f"different models: {a.model.identifier} vs {b.model.identifier}")
    if a.model.revision and b.model.revision and a.model.revision != b.model.revision:
        return Comparability(False, f"different model revisions: {a.model.revision} vs {b.model.revision}")
    return Comparability(True)


def compare_harnesses(a: BenchmarkResult, b: BenchmarkResult) -> dict:
    """Compare two harnesses on one task; refuses unless the model is the same and known."""
    verdict = harness_only_comparability(a, b)
    if not verdict.comparable:
        raise NotComparableError(verdict.reason or "not comparable")
    if a.task_id != b.task_id:
        raise NotComparableError("different tasks")
    for r in (a, b):
        if r.outcome == "unavailable":  # no graded result: neither a loss nor a win
            raise NotComparableError(f"no graded outcome for harness {r.harness_id}")
    rank = {"pass": 1}
    wa, wb = rank.get(a.outcome, 0), rank.get(b.outcome, 0)
    winner = a.harness_id if wa > wb else b.harness_id if wb > wa else None
    return {"task_id": a.task_id, "model": a.model.identifier, "provider": a.model.provider, "winner": winner}
