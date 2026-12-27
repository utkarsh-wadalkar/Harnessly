# Third-party components and review status

Original HarnessArena code/documentation is Apache-2.0; the repository's prior GPL-3.0 template is intentionally replaced at the owner's instruction. No third-party application implementation has been copied into HarnessArena. This file is a dependency-review register, not a claim that all future redistribution is licensed.

| Component | Relationship | Source / review |
| --- | --- | --- |
| OpenCode / Aider | External harness subprocess adapters planned; no forks bundled | Inspect licenses at the exact supported commits before distributing images. |
| User's connected model | Reached only through the user's own CLI or API provider; no weights, keys or endpoints are bundled | The user's agreement with their provider governs model and API terms; Harnessly adds no model license. |
| PostgreSQL | Development infrastructure image | Preserve image notices and verify the deployed digest at release. |
| Python validation dependencies | Development/contract tooling, pinned in requirements.lock | Capture package license metadata in release inventory; no blanket license substitution. |

Before release, record each deployed package/image/model revision, license identifier, required notices and adapted code. Provider pricing and licensing claims must be supported by current provider sources. Harnessly redistributes no model weights.
