# Dependency and runtime policy

Production and CI target Python 3.11; the current Windows validation environment uses Python 3.13.3. `requirements.lock` pins the resolved development/test dependency set; it is installed before editable project installation. CI checks Python 3.11 and 3.13. Production runtime verification is recorded separately from host unit tests.

No model, checkpoint or model runtime is a dependency: all model work uses the user's own CLI or API connection ([ADR 010](../adr/010-user-connected-model.md)). The optional `keyring` extra reads API keys from the OS credential store. Supported CLI versions are the user's own installs and are not pinned by this repository.

`postgres:17.6` is a development tag, not benchmark provenance. Runtime benchmark/grader images must be pinned by digest. No GPU override, CUDA runtime, paid Docker security feature, local GPU or cloud worker is assumed.

The frontend workspace is reserved but not installed; choose and lock actual Next.js/Tailwind/accessibility dependencies when its first accepted workflow ticket is implemented. Do not claim a runnable web application from the workspace declaration.
