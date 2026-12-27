import pytest

from packages.benchmark.results import (BenchmarkResult, NotComparableError, compare_harnesses,
                                        harness_only_comparability)
from packages.connection import model_identity
from packages.contracts.models import ModelIdentity
from packages.providers import ClaudeCodeProvider, OpenAIProvider


def result(harness, identity, outcome="pass"):
    return BenchmarkResult(harness_id=harness, task_id="t1", outcome=outcome, model=identity)


A = model_identity(OpenAIProvider(), "gpt-x")
B = model_identity(OpenAIProvider(), "gpt-y")


def test_result_records_provider_connection_type_and_model():
    assert (A.provider, A.connection_type, A.identifier) == ("openai", "api", "gpt-x")
    cli = model_identity(ClaudeCodeProvider(), "claude-x")
    assert (cli.provider, cli.connection_type) == ("claude_code", "cli")


def test_unknown_model_is_recorded_with_reason_not_guessed():
    unknown = model_identity(ClaudeCodeProvider(), None)
    assert unknown.identifier == "unknown" and unknown.model_unknown_reason
    # a requested model is not proof of what ran: it is named in the reason, never recorded
    asked = model_identity(OpenAIProvider(), None, "gpt-x")
    assert asked.identifier == "unknown" and "requested: gpt-x" in asked.model_unknown_reason


def test_literal_unknown_report_gets_a_reason():
    reported = model_identity(OpenAIProvider(), "unknown")
    assert reported.identifier == "unknown" and reported.model_unknown_reason


def test_same_requested_cli_model_is_not_comparable():
    # neither CLI run reported its model, so asking both for "m" proves nothing
    a, b = (model_identity(ClaudeCodeProvider(), None, "m") for _ in range(2))
    assert not harness_only_comparability(result("h1", a), result("h2", b)).comparable


def test_identity_validation_requires_reason_only_when_unknown():
    kw = dict(provider="p", connection_type="cli", provider_endpoint_id="p", revision_kind="unknown")
    with pytest.raises(ValueError):
        ModelIdentity(identifier="unknown", **kw)
    with pytest.raises(ValueError):
        ModelIdentity(identifier="m", model_unknown_reason="x", **kw)


def test_same_model_compares_as_harness_only():
    out = compare_harnesses(result("h1", A), result("h2", A, "fail"))
    assert out["winner"] == "h1" and out["model"] == "gpt-x"


def test_different_models_refused():
    with pytest.raises(NotComparableError, match="different models"):
        compare_harnesses(result("h1", A), result("h2", B))


def test_different_providers_refused():
    other = model_identity(ClaudeCodeProvider(), "gpt-x")
    assert not harness_only_comparability(result("h1", A), result("h2", other)).comparable


def test_unknown_models_refused_even_when_both_unknown():
    u = model_identity(ClaudeCodeProvider(), None)
    with pytest.raises(NotComparableError, match="model unknown"):
        compare_harnesses(result("h1", u), result("h2", u))


def test_different_reported_revisions_refused():
    r1, r2 = (A.model_copy(update={"revision": rev, "revision_kind": "immutable"}) for rev in ("r1", "r2"))
    with pytest.raises(NotComparableError, match="different model revisions"):
        compare_harnesses(result("h1", r1), result("h2", r2))
    assert compare_harnesses(result("h1", r1), result("h2", r1))["winner"] is None


@pytest.mark.parametrize("outcomes", [("pass", "unavailable"), ("unavailable", "fail")])
def test_unavailable_outcome_is_not_a_loss(outcomes):
    with pytest.raises(NotComparableError, match="no graded outcome"):
        compare_harnesses(result("h1", A, outcomes[0]), result("h2", A, outcomes[1]))
