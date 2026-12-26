# Integration research — 2026-10-11

**Documented** means supported by a primary source; **experimentally verified** names the check and its evidence; **unverified** means HarnessArena has not tested the claim. Upstream performance numbers are never project benchmark results.

| Integration | Documented facts / primary sources | HarnessArena verification |
| --- | --- | --- |
| User's connected model (CLI and API providers) | Provider commands and endpoints are listed in [providers](../engineering/providers.md); vendor docs describe each CLI's non-interactive mode and sign-in status command. See [ADR 010](../adr/010-user-connected-model.md). | **Unverified:** commands against installed CLIs (`codex`, `opencode` especially), whether each CLI reports its model, interview extraction quality, decision quality, usage reporting. Tests use fake CLIs/HTTP only. |
| OpenCode | [Provider documentation](https://docs.opencode.ai/docs/providers/) supports custom OpenAI-compatible endpoints and signed-in providers; config differs across major versions. | **Unverified:** exact supported commit, shared-model tool compatibility with the user's connection, budgets, trace/patch capture. Pin actual version before adapter implementation. |
| Aider | [Official endpoint guide](https://aider.chat/docs/llms/openai-compat.html) documents custom API base and `openai/` model prefix. | **Unverified:** matching the user's connected provider/model conditions and capabilities versus OpenCode. |
| Docker / WSL2 | [Docker Desktop WSL guide](https://docs.docker.com/desktop/features/wsl/) documents Linux backend integration. [Security](https://docs.docker.com/engine/security/) and [resource controls](https://docs.docker.com/engine/containers/resource_constraints/) document controls, not proof of this host's enforcement. | **Experimentally verified:** elevated WSL inventory shows Ubuntu/docker-desktop WSL2; per-user Docker CLI v29.8.2 uses desktop-linux context. Engine was stopped on inspection. Runtime isolation remains **unverified**. |
| Optional DigitalOcean | [App Platform samples](https://docs.digitalocean.com/products/app-platform/getting-started/deploy-sample-apps/) cover Next.js/Python applications; [storage guidance](https://docs.digitalocean.com/products/app-platform/how-to/store-data/) separates persistent services from app filesystems. | **Unverified:** hackathon credits/eligibility, deployed configuration. Local MVP requires none of these hosted services. |
| Challenge | [Primary open-source challenge](https://www.mlh.com/events/hacktoberfest-hack-day-pune-x-fair/challenges/01a0d987-0c41-12ea-13ac-5b85755dc2f3) requires public GitHub, an open-source license and meaningful open-source/open-weight AI use, deadline Oct 11 2026 5PM IST. | **Documented:** rules read; Pune URLs display Mumbai x FAIR. No submission or eligibility beyond those listed requirements is claimed. |

## Minimal experiment protocol

1. Run host preflight; preserve failed checks. Docker controls must pass live smoke tests before coding agents run.
2. Probe each supported connection on a non-personal fixture with the user's own sign-in or key: detection, sign-in status, one text completion, and whether the model is reported. Record failures as safe codes.
3. Freeze the 120 labeled development/calibration/test cases before evaluation. Include numerical tradeoffs and missing evidence; swap candidate order and measure cycles/abstention. Persist predictions, denominators, calibration provenance and actual latency, per connected model.
4. Run scripted interviews under the user's request allowance. Validate evidence spans, adaptive questions, conflicts, malformed output and provider failures; keep model identity evidence.
5. Execute OpenCode and Aider against one licensed curated fixture using one connected provider and model, three independent trials per pair, and a clean independent grader. Record conditions that cannot be made comparable.

No step has passed merely because its source supports it. Ticket evidence distinguishes offline fixture tests from live integration results.
