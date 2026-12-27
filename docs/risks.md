# Risks and evidence required

| Risk | Mitigation and release gate |
| --- | --- |
| Docker engine stopped / isolation unverified | Elevated checks found Docker CLI 29.8.2, Compose 5.5.1 and stopped Ubuntu/docker-desktop WSL2 distributions. Compose syntax validates, but the Linux daemon is stopped and startup was declined. Block execution until local engine and live isolation/limit checks pass. |
| No usable model connection | Keep model calls disabled until the user's CLI is signed in or their key is present; report presence flags and safe error codes only; never log or store keys. |
| Cost and quota unknown | The user's provider bills the user; enforce request caps, and output token caps where the connection supports them (API providers; the CLIs cannot limit output tokens); keep cost unknown unless verifiable, never promise cost-free inference. |
| CLI behavior differs from documented commands | CLI invocations are unverified against installed tools ([providers](engineering/providers.md)); verify live per CLI, treat failures as unavailable and label fallback. |
| Connected model not reported or varies by user | Record the model as reported or `unknown` with a reason; refuse harness comparisons unless provider and model are identical and known. |
| Uncalibrated selection quality | Use fixed 120 labeled cases with disjoint 40 development/40 calibration/40 test splits; gates are 90% accepted accuracy, 50% coverage, 95% swap consistency. No confidence claims until calibration evidence exists. |
| Prompt injection or host credential exposure | Curated fixtures only, protected grader, proxy-held credentials, default-deny network and adversarial isolation tests. |
| Unequal adapter capabilities | Same connected provider and model and recorded conditions; disclose tool/prompt differences and mark incomparable pairs. |
| Tiny benchmark sample | Ten curated tasks, four task families, TypeScript/Python, three independent trials per harness/task pair; display raw counts and uncertainty. |
| Missing telemetry | Preserve unknown values and metric coverage; disable recommendations dependent on unavailable must-have evidence. |
| Duplicate or stale worker completion | Transactional PostgreSQL claims, monotonic fencing tokens, idempotent finalization and recovery tests. |
| Privacy leakage in replay | Separate public/personal evidence; explicit publication, redaction allowlist, secret scanning and private-access tests. |
| Unavailable local judge session | Public replay remains available; distinguish recorded evidence from live sessions and apply quotas. No API tunnel. |
| License or provider-term mismatch | Apache-2.0 applies to original code subject to dependency review; the user's provider terms govern their model; document notices and source attribution. |
| Submission interpretation | Organizer challenge page URL says Pune while its content says Mumbai. Preserve source discrepancy; deadline is October 11, 2026, 5 PM IST. Verify public GitHub, license, meaningful open-source engineering and substantive AI behavior. |

Organizer reference: [challenge page](https://www.mlh.com/events/hacktoberfest-hack-day-pune-x-fair/challenges/01a0d987-0c41-12ea-13ac-5b85755dc2f3). Release documentation must distinguish confirmed source requirements from remaining provider and execution probe questions. Planning targets are not measured results.

