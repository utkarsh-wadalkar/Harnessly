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


@pytest.mark.parametrize("raw,rule", [
    ("not json", "not_json"),
    ("[]", "schema_invalid"),
    (extraction(weights={"reliability": 0.9}), "weights_sum"),  # not summing to one
    (extraction(evidence=[]), "criterion_without_evidence"),
    (extraction(evidence=[{"message_id": ID1, "start": 2, "end": 7, "criterion": "reliability",
                           "quote": "fabricated"}]), "evidence_quote_not_found"),
    (extraction(constraints=[{"key": "local_inference", "value": True, "origin": "inferred",
                              "user_confirmed": True}]), "constraint_confirmed"),
    # every original criterion keeps its evidence; only the new speed weight has none
    (extraction(weights={"reliability": 0.4, "privacy": 0.3, "control": 0.2, "speed": 0.1}),
     "criterion_without_evidence"),
], ids=["text", "array", "weights", "no-evidence", "fabricated-quote", "confirmed", "uncovered"])
def test_invalid_extraction_is_safe_error(make_connection, raw, rule):
    conn, provider = make_connection(["Q1?", "Q2?", raw, raw])
    with pytest.raises(InterviewUnavailable) as error:
        Interviewer(conn).run()
    assert error.value.code == "invalid_extraction" and len(provider.requests) == 4
    assert str(error.value) == "invalid_extraction"
    assert f"rejected by rule {rule}:" in provider.requests[3].prompt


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


def _no_offsets(doc):
    for item in doc["evidence"]:
        item.pop("start", None), item.pop("end", None)
    return json.dumps(doc)


def test_missing_offsets_are_computed(make_connection):
    doc = json.loads(extraction())
    conn, _ = make_connection(["Q1?", "Q2?", _no_offsets(doc)])
    profile = Interviewer(conn).run().profile
    spans = {(e.message_id.hex[-1], e.start, e.end) for e in profile.evidence}
    assert spans == {("1", 2, 7), ("1", 40, 47), ("3", 2, 9)}


def test_wrong_offsets_are_corrected(make_connection):
    doc = json.loads(extraction())
    for item in doc["evidence"]:
        item["start"], item["end"] = 0, 1
    conn, _ = make_connection(["Q1?", "Q2?", json.dumps(doc)])
    profile = Interviewer(conn).run().profile
    assert sorted((e.start, e.end) for e in profile.evidence) == [(2, 7), (2, 9), (40, 47)]


def test_first_occurrence_is_used(make_connection):
    doc = json.loads(extraction())
    doc["evidence"][0]["quote"] = "e"
    conn, _ = make_connection(["Q1?", "Q2?", json.dumps(doc)])
    profile = Interviewer(conn).run().profile
    assert I1[profile.evidence[0].start:profile.evidence[0].end] == "e"
    assert profile.evidence[0].start == I1.find("e")


def test_confirmed_constraint_retries_without_leaking(make_connection):
    bad = extraction(constraints=[{"key": "local_inference", "value": True, "origin": "inferred",
                                   "user_confirmed": True, "note": "LEAKME"}])
    conn, provider = make_connection(["Q1?", "Q2?", bad, extraction()])
    result = Interviewer(conn).run()
    assert result.requests == 4 and len(provider.requests) == 4
    retry, first = provider.requests[3].prompt, provider.requests[2].prompt
    assert "constraint_confirmed" in retry and "LEAKME" not in retry
    assert retry.startswith(first) and retry != first


def test_unparseable_then_valid(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", "garbage SECRETTEXT", extraction()])
    assert Interviewer(conn).run().profile.weights
    assert "not_json" in provider.requests[3].prompt and "SECRETTEXT" not in provider.requests[3].prompt


def test_retry_names_quote_rule(make_connection):
    bad = _no_offsets(json.loads(extraction(evidence=[
        {"message_id": ID1, "criterion": "reliability", "quote": "fabricated"}])))
    conn, provider = make_connection(["Q1?", "Q2?", bad, extraction()])
    Interviewer(conn).run()
    assert "evidence_quote_not_found" in provider.requests[3].prompt
    assert "fabricated" not in provider.requests[3].prompt.split("rejected by rule")[1]


def test_instruction_wording_and_timeouts(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", extraction()])
    Interviewer(conn).run()
    prompt = provider.requests[2].prompt
    assert "user_confirmed set to false" in prompt and "only the JSON" in prompt
    assert all(r.timeout == 300 for r in provider.requests)


def test_retry_requests_also_use_long_timeout(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", "bad", extraction()])
    Interviewer(conn).run()
    assert [r.timeout for r in provider.requests] == [300.0] * 4


def test_allowance_is_four(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", "bad", "bad", extraction()])
    with pytest.raises(InterviewUnavailable):
        Interviewer(conn).run()
    assert len(provider.requests) == 4


def test_allowance_three_blocks_retry(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", "bad", extraction()])
    with pytest.raises(InterviewUnavailable) as error:
        Interviewer(conn, max_requests=3).run()
    assert error.value.code == "request_allowance_exhausted" and len(provider.requests) == 3


def test_two_interviews_on_one_connection_each_get_the_full_allowance(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", extraction()] * 2)
    first, second = Interviewer(conn).run(), Interviewer(conn).run()
    assert first.requests == second.requests == 3 and len(provider.requests) == 6
    again = Interviewer(conn)
    provider.replies = ["Q1?", "Q2?", extraction()] * 2
    assert again.run().requests == again.run().requests == 3  # same interviewer, new run


def test_caller_answers_replace_the_scripted_opening(make_connection):
    opening = "Speed matters most to me; I keep everything local."
    doc = {"weights": {"speed": 0.6, "privacy": 0.4}, "constraints": [], "task_distribution": {},
           "languages": [], "evidence": [
               {"message_id": ID1, "criterion": "speed", "quote": "Speed matters"},
               {"message_id": ID1, "criterion": "privacy", "quote": "everything local"}]}
    conn, provider = make_connection(["Q1?", "Q2?", json.dumps(doc)])
    result = Interviewer(conn).run((opening, "a2", "a3"))
    assert result.turns[0]["text"] == opening
    assert all(I1 not in r.prompt for r in provider.requests)
    assert {e.criterion.value for e in result.profile.evidence} == {"speed", "privacy"}


def test_quote_from_the_scripted_opening_is_not_user_evidence(make_connection):
    # The evidence quotes I1 as message 1 and I3 as message 3. Message 3 is I3 here, so only the
    # message 1 quotes can fail: they must, because this user's opening was not I1.
    raw = extraction()
    conn, _ = make_connection(["Q1?", "Q2?", raw, raw])
    with pytest.raises(InterviewUnavailable) as error:
        Interviewer(conn).run(("I only care about cost.", I3, I3))
    assert error.value.code == "invalid_extraction"


def test_user_answers_need_three_items(make_connection):
    conn, _ = make_connection([])
    with pytest.raises(ValueError):
        Interviewer(conn).run(("only", "two"))


def test_extraction_schema_asks_for_quote_not_offsets(make_connection):
    conn, provider = make_connection(["Q1?", "Q2?", extraction()])
    Interviewer(conn).run()
    prompt = provider.requests[2].prompt
    material = json.loads(prompt.split("Extraction materials:\n", 1)[1])
    evidence = material["ProfileDraft_JSON_Schema"]["$defs"]["PreferenceEvidence"]
    assert evidence["required"] == ["message_id", "criterion", "quote"]
    assert "start" not in evidence["properties"] and "end" not in evidence["properties"]
