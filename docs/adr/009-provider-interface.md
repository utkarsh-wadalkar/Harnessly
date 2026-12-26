# ADR 009: Bring-your-own-model provider interface

Status: Accepted (part 1 of 3, additive)

## Context
Harnessly should work with the model access a user already has instead of
requiring a specific hosted or local model. This ADR adds `packages/providers/`.

## Decisions
- **Bring your own model.** A typed `Provider` interface (`detect`, `complete`)
  with a registry. Six providers ship: `claude_code`, `codex`, `opencode`
  (CLI) and `anthropic`, `openai`, `openai_compatible` (API).
- **CLI providers run the official CLI on its own sign-in.** We invoke the
  tool non-interactively and detect sign-in only through its own status
  command. We never read, copy, log or store token files (`~/.claude`,
  `~/.codex`, `auth.json`, ...), never handle OAuth tokens, and never build a
  home-made Claude/ChatGPT login. When not signed in we only name the official
  login command. Raw status output is discarded (it may contain an account email).
- **API keys come only from an environment variable or the OS credential
  store** (optional `keyring` extra). Never from a config file; never written.
- **Redaction everywhere.** All errors, results and logs pass through
  `redact()`; keys are held in a `SecretStr` whose repr is `***`.
- **Transport rules.** No redirects, timeouts, response size cap, HTTPS
  required except loopback.
- **Loopback key rule.** `openai_compatible` needs no key only when its base
  URL host is loopback (localhost, 127.0.0.0/8, ::1); any other host needs
  HTTPS and a key.
- Official third-party OAuth, if vendors offer it, is only a possible later option.

## Follow-up
Part 1 removed the Gemma, Qwen and LAYA roles from code; [ADR 010](010-user-connected-model.md)
replaces [ADR 003](003-model-boundaries.md) and records that all model work uses the user's connection.
