import json

import pytest

from packages.interview.interviewer import InterviewUnavailable, Interviewer
from packages.providers import ProviderError

I1 = "I value reliable results, but I do not want private source code sent to hosted services."
I2 = "I can share summaries, while keeping source code private."
I3 = "I want to approve each experiment before it runs."
ID1, ID2, ID3 = (f"00000000-0000-0000-0000-00000000000{i}" for i in (1, 2, 3))


def extraction(**over):
    doc = {"weights": {"reliability": 0.5, "privacy": 0.3, "control": 0.2},
           "constraints": [{"key": "local_inference", "value": True, "origin": "inferred",
                            "user_confirmed": False}],
           "task_distribution": {}, "languages": ["python"],
           "evidence": [
               {"message_id": ID1, "start": 2, "end": 7, "criterion": "reliability", "quote": I1[2:7]},
               {"message_id": ID1, "start": 40, "end": 47, "criterion": "privacy", "quote": I1[40:47]},
               {"message_id": ID3, "start": 2, "end": 9, "criterion": "control", "quote": I3[2:9]}]}
    doc.update(over)
    return json.dumps(doc)


def test_interview_uses_chosen_connection_and_returns_validated_profile(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", extraction()])
    result = Interviewer(conn).run()
    assert len(provider.requests) == 3
    assert result.profile.weights["reliability"] == 0.5
    assert result.profile.constraints[0].user_confirmed is False
    assert result.model.identifier == "fake-model-1" and result.model.provider == "fake"
    assert result.model.connection_type == "api"
    # answers are sent as data, in later prompts
    assert I2 in provider.requests[1].prompt and I3 in provider.requests[2].prompt


def test_fenced_json_is_accepted(make_connection):
    conn, _ = make_connection(["Q1?", "Q2?", "```json\n" + extraction() + "\n```"])
    assert Interviewer(conn).run().profile.weights


def test_unreported_model_is_unknown_with_reason(make_connection):
    conn, _ = make_connection(["Q1?", "Q2?", extraction()], reported_model=None)
    model = Interviewer(conn).run().model
    assert model.identifier == "unknown" and model.model_unknown_reason


@pytest.mark.parametrize("raw", [
    "not json",
    "[]",
    extraction(weights={"reliability": 0.9}),  # not summing to one
    extraction(evidence=[]),
    extraction(evidence=[{"message_id": ID1, "start": 2, "end": 7, "criterion": "reliability",
                          "quote": "fabricated"}]),
    extraction(constraints=[{"key": "local_inference", "value": True, "origin": "inferred",
                             "user_confirmed": True}]),
    extraction(weights={"reliability": 0.5, "speed": 0.5}),  # positive weight without evidence
], ids=["text", "array", "weights", "no-evidence", "fabricated-quote", "confirmed", "uncovered"])
def test_invalid_extraction_is_safe_error(make_connection, raw):
    conn, _ = make_connection(["Q1?", "Q2?", raw])
    with pytest.raises(InterviewUnavailable) as error:
        Interviewer(conn).run()
    assert error.value.code == "invalid_extraction"


def test_provider_error_becomes_safe_code(make_connection):
    conn, _ = make_connection([ProviderError("not_signed_in", "secret detail")])
    with pytest.raises(InterviewUnavailable) as error:
        Interviewer(conn).run()
    assert error.value.code == "not_signed_in" and "secret" not in str(error.value)


def test_request_allowance_is_enforced(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", extraction()])
    with pytest.raises(InterviewUnavailable) as error:
        Interviewer(conn, max_requests=2).run()
    assert error.value.code == "request_allowance_exhausted" and len(provider.requests) == 2
