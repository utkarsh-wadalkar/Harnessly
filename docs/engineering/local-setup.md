# Local PostgreSQL setup

These commands start only the `postgres` Compose service. They do not start benchmark task containers or make any model calls. A named volume preserves PostgreSQL data between ordinary restarts.

Model access is not part of this setup. Harnessly ships no model; interview, coding and recommendation use the CLI or API connection you choose ([ADR 010](../adr/010-user-connected-model.md), [providers](providers.md)). Sign in to your CLI with its own login command, or export the provider's API key variable in your shell or store it in the OS credential store. Do not put model keys in `.env`.

## Prerequisites

- Docker Desktop with its Linux engine running and a local Docker context. The scripts reject a remote endpoint, even when Docker itself responds.
- At least 2 CPUs and 2 GiB reported by the Docker engine: 1 CPU/1 GiB for PostgreSQL and 1 GiB reserve. The full benchmark preflight has a separate 8 GiB requirement; meeting this infrastructure threshold does not clear that gate.
- A repository `.venv` with the locked dependencies, including `psycopg-binary` and PyYAML. On Windows, create it with Python 3.13 if absent, then install `requirements.lock` using the repository's dependency instructions. For development, `uv venv` then `uv pip install -e ".[dev]"` also works.

The ignored `.env` is user owned. On first run, the scripts append only missing `POSTGRES_PASSWORD` and `DATABASE_URL` settings. Existing values and the named volume are preserved. An existing blank or placeholder value blocks startup and the report names only the affected key. Keep `.env` private; do not paste it or print it in logs. `DATABASE_URL` must point to `harnessarena` on `127.0.0.1:5432` and use the configured PostgreSQL password.

## Start and verify

From the repository root in PowerShell:

```powershell
.\scripts\start-local.ps1
.\scripts\verify-local.ps1
```

If Docker is outside `PATH`, pass `-DockerExecutable 'C:\Program Files\Docker\Docker\resources\bin\docker.exe'` to either script. Startup waits up to 900 seconds for Compose health checks; use `-WaitTimeout 1800` on the start script if a slow first start needs more time. The scripts exit nonzero on any failed check and write a bounded, secret-free `.local/infrastructure-status.json` with safe error codes.

Verification checks the active local Linux Docker engine and its resources, the running container's CPU/memory caps, health and loopback port binding, and an authenticated PostgreSQL `SELECT` over the host TCP port. Compose receives the validated `.env` credentials explicitly, so stale shell credentials cannot override them. A mocked test result is never a live verification result.

If startup fails, inspect the report's `error.code` and `host.checks` first. Service details remain in Docker's own logs (`docker compose --profile control logs --tail 80 postgres`); review them locally without sharing credentials.

To stop the service while retaining the named volume, run `docker compose --profile control stop postgres`. Do not add a volume-removal flag when preserving the database.
