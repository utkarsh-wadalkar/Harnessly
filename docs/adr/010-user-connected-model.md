# ADR 010: All model work uses the user's own connected model

Status: accepted. Replaces [ADR 003](003-model-boundaries.md).

Decision: every model call HarnessArena makes (preference interview, coding, recommendation) goes through one connection the user chose: a CLI provider (`claude_code`, `codex`, `opencode`) or an API provider (`anthropic`, `openai`, `openai_compatible`) from [ADR 009](009-provider-interface.md). Harnessly ships, builds, downloads and hosts no model. No built-in, hosted-by-us or local-by-default model exists.

Details, as implemented in `packages/`:

- `packages/connection` wraps one provider plus an optional user-chosen model name. It derives a `ModelIdentity` (provider, connection type, model as reported, else `unknown` with a stated reason that names any requested model; the requested model is never recorded as the model).
- Interview (`packages/interview/interviewer.py`): at most four requests (two turns, one extraction and one retry) per interview on the user's connection. Output is a `ProfileDraft`; evidence quotes must be exact substrings of user answers and constraints stay unconfirmed until the user confirms them. Failures give safe codes (`request_allowance_exhausted`, `invalid_extraction`, provider codes).
- Coding (`packages/harness_adapters/coding_source.py`): text-only generation through the same connection; the response carries the model identity the connection reported.
- Recommendation (`packages/decision/recommender.py`): the connection compares two eligible candidates from confirmed preferences and measurements and returns one of `candidate_a`, `candidate_b`, `equivalent`, `insufficient_evidence` with probabilities. Output is strictly validated; anything else raises a safe `DecisionUnavailable` code. Probabilities are the model's uncalibrated statement and are never a reliability claim. The deterministic weighted baseline remains the labeled fallback, with its cause.
- Benchmarks (`packages/benchmark/results.py`): each result records provider, connection type and model. Harness-versus-harness comparison is refused unless provider and model are identical and known.
- Keys stay with the user: read only from the provider's environment variable or the OS credential store, never from a config file, and never logged or stored; all output passes `redact()`. CLI providers use the tool's own sign-in, run text-only, and have API-key environment variables stripped from the child process.
- Tests use fake CLI executables and fake HTTP transports. They make no real network or CLI calls.

Why: the user already has model access they trust and pay for. Using it avoids our hosting, credentials, eligibility checks, GPU/CPU model runtime and redistribution questions, and makes the model behind every measurement the user's explicit choice.

Tradeoff: results depend on the connected model and are comparable only for the same provider and model. Quality and cost vary by user, and a CLI may not report its model (recorded as unknown, which blocks cross-harness comparison). Recommendations lose the earlier fixed, separately validated decision model; the baseline and its labeled fallback carry that gap. Live behavior of the CLI commands is still unverified (see [providers](../engineering/providers.md)).

The earlier evaluation tickets for the removed models are obsolete; the roadmap carries the replacement scope.

## Provider command and saved choice

`python -m scripts.provider` has `list`, `connect`, `test` and `use`. `use` writes only the provider id and model to the git-ignored `.local/provider.json` (override with `HARNESSLY_PROVIDER_CONFIG`). `packages/connection/config.py` builds the connection, interviewer, coding source and recommender from that file. API keys are stored only in the OS credential store (`keyring`), read from a hidden prompt or from stdin when not a terminal; they are never printed or written to config. Decisions: a missing config is an error with the exact `use` command, not a silent default; `use` saves even when the provider is not yet connected and prints a note; install hints are the official npm packages of each CLI and are unverified live.
