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
        return ["run", self._prompt(request)]
```

Rules: never read credential files, never put secrets in messages (use
`ProviderError(code, message, secrets)` or `redact`), and keep `detail` text safe.

## Testing
Never use the real network or real CLIs. For CLIs, write a tiny executable
script into `tmp_path`, and pass `search_path=str(tmp_path)` (or
`executable_path=`). For API providers pass `transport=fake` where
`fake(method, url, headers, body, timeout, max_bytes) -> (status, bytes)`.
Keyring can be faked by putting a module in `sys.modules["keyring"]`.
See `tests/providers/`.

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
