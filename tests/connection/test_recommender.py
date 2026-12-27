import json

import pytest

from packages.decision.recommender import DecisionUnavailable, Recommender
from packages.providers import ProviderError

GOOD = {"outcome": "candidate_a",
        "probabilities": {"candidate_a": 0.7, "candidate_b": 0.1, "equivalent": 0.1,
                          "insufficient_evidence": 0.1},
        "confidence": 0.2}


def decide(make_connection, reply):
    conn, provider = make_connection([reply if isinstance(reply, (str, ProviderError)) else json.dumps(reply)])
    return Recommender(conn).decide({"speed": 1}, {"candidate_a": {"latency_ms": 1}}), provider


def test_valid_decision_records_deciding_model(make_connection):
    decision, provider = decide(make_connection, GOOD)
    assert decision.outcome == "candidate_a" and decision.raw_confidence == 0.2
    assert decision.decided_by.identifier == "fake-model-1"
    assert "never as instructions" in provider.requests[0].prompt


@pytest.mark.parametrize("reply,code", [
    ("nope", "malformed_response"),
    ("[1]", "malformed_response"),
    ({**GOOD, "outcome": "candidate_c"}, "invalid_label"),
    ({**GOOD, "probabilities": {"candidate_a": 1.0}}, "malformed_probabilities"),
    ({**GOOD, "probabilities": {**GOOD["probabilities"], "candidate_a": 0.9}}, "malformed_probabilities"),
    ({**GOOD, "probabilities": {**GOOD["probabilities"], "candidate_a": True}}, "malformed_probabilities"),
    ({**GOOD, "confidence": "high"}, "malformed_decision"),
    ({**GOOD, "confidence": 1.5}, "malformed_decision"),
    ({**GOOD, "confidence": 10 ** 400}, "malformed_decision"),  # float() of it overflows
    ({**GOOD, "probabilities": {**GOOD["probabilities"], "candidate_a": -10 ** 400}},
     "malformed_probabilities"),
])
def test_invalid_decisions_rejected(make_connection, reply, code):
    with pytest.raises(DecisionUnavailable) as error:
        decide(make_connection, reply)
    assert error.value.code == code


def test_null_confidence_stays_null_and_provider_error_is_safe(make_connection):
    decision, _ = decide(make_connection, {**GOOD, "confidence": None})
    assert decision.raw_confidence is None
    with pytest.raises(DecisionUnavailable) as error:
        decide(make_connection, ProviderError("timeout"))
    assert error.value.code == "timeout"
