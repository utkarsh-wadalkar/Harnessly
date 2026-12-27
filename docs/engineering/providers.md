# Providers

See [ADR 009](../adr/009-provider-interface.md) for the decisions behind `packages/providers/`.

## Adding a provider
Subclass `Provider` (or `CliProvider` / `ApiProvider`) and register it. A
duplicate `id` raises `DuplicateProviderError`.

```python
from packages.providers import CliProvider, register

@register
class MyToolProvider(CliProvider):
    id = "mytool"
    display_name = "My Tool"
    executable = "mytool"
    status_args = ("whoami",)       # exit code 0 == signed in
    login_args = ("login",)

    def build_args(self, request):
        return ["run"]  # the prompt is sent on stdin, never in argv
```

Rules: never read credential files, never put secrets in messages (use
`ProviderError(code, message, secrets)` or `redact`), and keep `detail` text safe.

What each connection can promise:
- Model: a result records only the model the provider reported. The CLIs' text output
  does not name the model, so CLI results record `unknown` with a reason (the requested
  model is named in the reason, not used as the identifier). Harness-only comparisons
  refuse unknown models, so they need an API connection that reports its model.
- Output tokens: API providers send `max_tokens` (`max_completion_tokens` for OpenAI).
  None of the three CLIs has an output token limit (help text checked for claude 2.1.348,
  codex-cli 0.180.0 and opencode 2.5.1), so `CliProvider.enforces_max_tokens` is `False`
  and `python -m scripts.provider list` says so.
- Time: a CLI on timeout is killed with its whole process tree (`taskkill /T` on Windows,
  the process group elsewhere). An API request has one deadline for connect and all reads.

## Testing
Never use the real network, real CLIs or the real OS keyring. For CLIs, write a fake
with `write_fake_cli` (`tests/providers/fakecli.py`) into `tmp_path`, and pass
`search_path=str(tmp_path)` (or `executable_path=`). The fake is a POSIX sh script;
on Windows it gets a `.cmd` launcher, the same way npm installs the real CLIs, and needs
the `sh` from Git for Windows. For API providers pass `transport=fake` where
`fake(method, url, headers, body, timeout, max_bytes) -> (status, bytes)`.
Fake the keyring by putting a module in `sys.modules["keyring"]`; `test_providers.py`
does this for every test. See `tests/providers/`.

## Unverified CLI details
Commands were taken from the brief and third-party summaries of vendor docs,
not verified against installed tools:
- `claude -p`, `claude auth status` (exit 0 when logged in, 1 otherwise per
  secondary sources), `claude auth login`: reasonably confident.
- `codex exec`, `codex login status`, `codex login`: unverified. Codex has no switch to
  turn tools off, so it runs in a read-only sandbox. On Windows (codex-cli 0.180.0)
  reading a file outside its folder was denied; other systems are untested.
- `opencode run` needs `--standalone`; without it a background service ignores
  `OPENCODE_CONFIG_CONTENT` and tools are not denied. Needs a version with that flag
  (tested on 2.4.2, Windows). `opencode auth list`, `opencode auth login`: unverified. `auth list`
  may exit 0 with no credentials, so output is parsed for a credential count
  (falls back to "any output"); this is a guess.
- `--model` flag for all three is assumed.
