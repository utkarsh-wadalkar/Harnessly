# HarnessArena

An open-source, personalized AI coding harness benchmarking and recommendation platform.

**Developer interview + real Docker benchmark evidence → recommendation, all on your own connected model → recommended harness/model combination.**

Harnessly ships no model. Interview, coding and recommendation all use the CLI (`claude_code`, `codex`, `opencode`) or API (`anthropic`, `openai`, `openai_compatible`) connection you choose. Your keys stay with you and are never logged. See [ADR 010](docs/adr/010-user-connected-model.md) and [providers](docs/engineering/providers.md).

Current milestone: architecture/contracts and feasibility tooling. The application, live benchmark integrations and verified leaderboard are **not yet implemented**. [Ticket status](docs/roadmap.md) and [implementation evidence](docs/engineering/progress.md) are authoritative; generated API routes are proposed interfaces.

## Local prerequisites

- Windows 11, Docker Desktop with the WSL2/Linux backend; use dedicated curated fixtures only.
- Python 3.11 recommended (current host checks use 3.13), with an isolated virtual environment.
- A model connection of your own for live use: a signed-in CLI, or an API key in the provider's environment variable or OS credential store. No GPU and no local model are required.
- Defaults reserve resources for PostgreSQL/control modules and one benchmark container. Preflight rejects insufficient resources.

## Choose your model connection

```bash
uv venv && uv pip install -e ".[dev,keyring]"
source .venv/bin/activate                            # Windows: .venv\Scripts\activate
python -m scripts.provider list                      # providers, status, chosen one
python -m scripts.provider connect claude_code       # CLI: checks sign-in, prints install/login command
python -m scripts.provider connect anthropic         # API: hidden key prompt (or pipe the key on stdin)
python -m scripts.provider test anthropic --model M  # one tiny completion; ok or a safe error code
python -m scripts.provider use anthropic --model M   # save the choice
```

Sign in to a CLI with its own login: `claude auth login`, `codex login`, `opencode auth login` (install hints are printed when missing). API providers: `anthropic`, `openai`, `openai_compatible` (needs `--model`; base URL from `OPENAI_COMPATIBLE_BASE_URL`). API keys go only to the OS credential store (or the provider's environment variable); they are never printed or written to any file. The choice (provider id and model, no secrets) is saved in ignored `.local/provider.json`. CLI connections cannot limit output tokens and do not report which model ran: their results record the model as `unknown`, so comparing two harnesses needs an API connection that reports its model. Commands exit nonzero on failure. Run the checks with `python -m pytest`, `python -m scripts.export_contracts --check` and `python -m scripts.validate_project`.

## Validate the current milestone

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e .
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m scripts.export_contracts --check
.\.venv\Scripts\python.exe -m scripts.validate_project
.\.venv\Scripts\python.exe -m apps.worker.preflight
```

The frontend contract tooling uses pnpm 11.25.0 with a frozen lockfile: `pnpm install --frozen-lockfile`, then `pnpm contracts:check`. After an intentional schema change, export Python contracts first and run `pnpm contracts:generate`. [Generated TypeScript types](packages/contracts/generated/api.d.ts) do not imply a frontend application exists.

Preflight returns nonzero for unavailable prerequisites; that is a blocked execution state, not a benchmark failure. Provider access and isolation smoke tests remain separate live gates.

## Local infrastructure

Copy `.env.example` to ignored `.env`, configure an independent random `POSTGRES_PASSWORD`, then run preflight before starting services. Never place provider keys in source control or `.env`.

```powershell
docker compose --profile control up -d --remove-orphans --wait postgres
```

`compose.yaml` currently defines PostgreSQL only; starting it does not create a web/API application. See [local setup](docs/engineering/local-setup.md). Model access is not a service: choose your CLI or API provider with `python -m scripts.provider use <provider>`. `--remove-orphans` stops a container left from an earlier version (such as the removed LAYA model server) and keeps the PostgreSQL volume. Tests use fake CLIs and fake HTTP and make no real model calls.

## Engineering map

- [Architecture and diagrams](docs/architecture.md), [domain and invariants](docs/domain.md), [glossary](GLOSSARY.md), [ADRs](docs/adr/001-local-execution.md).
- [Research and validation status](docs/research/integrations.md), [risk register](docs/risks.md), [API semantics](docs/engineering/api-contracts.md).
- [Proposed OpenAPI](packages/contracts/generated/openapi.json), [JSON Schema](packages/contracts/generated/schema.json), [specifications and traceability](docs/specs/08-release-traceability.md).
- [Roadmap](docs/roadmap.md), [first ticket](.scratch/harnessarena/issues/01-planning.md), [contribution guide](CONTRIBUTING.md).

The first demonstrator targets one fixture, two harnesses using the same coding model, and three independent trials per pairing. The full MVP adds ten curated tasks, reproducible repeated reports, profile workflows, recommendation by your connected model and explicit fallback, plus a separate verified global leaderboard. Synthetic fixtures and upstream performance numbers are never HarnessArena benchmark results.

Original project code targets Apache-2.0. Upstream harness/model/runtime licenses remain independent; see [third-party policy](THIRD_PARTY_NOTICES.md). Primary challenge: [Best Open-Source AI Project](https://www.mlh.com/events/hacktoberfest-hack-day-pune-x-fair/challenges/01a0d987-0c41-12ea-13ac-5b85755dc2f3). Public replay and a local live demo do not require paid cloud hosting.
