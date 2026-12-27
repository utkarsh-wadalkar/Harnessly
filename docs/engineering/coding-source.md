# Coding model source

Coding requests use the user's chosen connection, the same one as the interview and the
recommendation ([ADR 010](../adr/010-user-connected-model.md)). Choose it with
`python -m scripts.provider use <provider>`; `packages.connection.config.coding_source_from_config()`
loads that choice from ignored `.local/provider.json`.

`packages/harness_adapters/coding_source.py` sends text-only requests through the
connection and returns the text plus the model identity:

- The identity holds the provider, the connection type (`cli` or `api`) and the model the
  connection reported. If none was reported it is `unknown` with a reason; the requested
  model is named in that reason but never recorded as the model.
- CLI connections do not report their model and cannot limit output tokens (see
  [providers](providers.md)), so CLI coding results cannot be compared harness-only.
- No credential is read or stored by the coding source; CLIs use their own sign-in and
  API keys come from the provider's environment variable or the OS credential store.

The earlier `CODING_ENDPOINT` catalogue probe was removed with the built-in models.

When execution is implemented, the trusted worker/gateway will hold the connection,
enforce the approved request and token allowance, and give each task container only a
temporary gateway credential and model specification, never the user's key or sign-in.
This gateway is planned, not implemented.
