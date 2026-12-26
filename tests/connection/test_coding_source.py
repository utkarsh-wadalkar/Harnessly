from packages.harness_adapters.coding_source import CodingSource


def test_coding_source_uses_chosen_connection_and_records_model(make_connection):
    conn, provider = make_connection(["diff"], model="requested")
    out = CodingSource(conn).generate("fix it", system="be brief", max_tokens=99)
    assert out.text == "diff" and out.model.identifier == "fake-model-1"
    req = provider.requests[0]
    assert (req.model, req.system, req.max_tokens) == ("requested", "be brief", 99)


def test_unreported_model_falls_back_to_requested_then_unknown(make_connection):
    conn, _ = make_connection(["x"], reported_model=None, model="requested")
    assert CodingSource(conn).generate("p").model.identifier == "requested"
    conn, _ = make_connection(["x"], reported_model=None)
    model = CodingSource(conn).generate("p").model
    assert model.identifier == "unknown" and model.model_unknown_reason
