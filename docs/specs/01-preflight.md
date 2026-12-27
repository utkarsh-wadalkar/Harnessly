# Spec 01: Feasibility and preflight

## Contract

Preflight records OS, WSL2/Docker Desktop availability, Docker CLI/version, engine access, CPU/memory capability, PostgreSQL reachability and provider configuration without printing credentials. Each check is pass/fail/unknown with timestamp, command or request provenance and bounded output. Failure cannot be reported as a successful probe.

The model connection is the user's own CLI or API provider (see [ADR 010](../adr/010-user-connected-model.md)); no model service runs locally. Preflight reports, per provider, whether it is detected and signed in or keyed, using only the provider's own status command or an environment/credential-store presence flag. Raw status output is discarded and keys are never printed.

Provider probe: confirm the chosen connection is detected, signed in or keyed, and returns a structured extraction on a non-personal fixture. A key is required except for an OpenAI-compatible endpoint on a loopback address (localhost, 127.0.0.0/8, ::1), which may need none. Coding probes use the same connected provider and model. Quota, entitlement and zero cost are never assumed.

## Acceptance scenarios

- Given missing Docker CLI or denied WSL access, when preflight runs, then execution readiness is blocked with the failed check retained.
- Given no credentials, when a provider probe is requested, then no paid/unverified call occurs and missing configuration is reported.
- Given the connection is unavailable or returns invalid output, when selection is requested, then the result identifies deterministic fallback and its cause.
- Given verified provider eligibility and limits, when a fixture probe runs, then model identifier, usage source, request outcome and effective caps are recorded without secrets.

## Required validation

Unit checks for readiness aggregation and secret-safe output; fake CLIs and fake HTTP for unavailable/denied/invalid-output providers; live Docker resource evidence; a real response from the user's connection on a non-personal fixture. Unavailable live prerequisites leave their tickets open.

## Current provenance notes

Elevated inspection found Docker CLI 29.8.2, Compose 5.5.1 and Ubuntu/docker-desktop WSL2 distributions. The engine and distributions were stopped; Docker startup was declined. Compose configuration parsing passes without starting services. Execution-limit enforcement, PostgreSQL and live provider readiness remain unverified. Host Python is 3.13 for current checks; production/CI target is 3.11 and requires its own validation.

