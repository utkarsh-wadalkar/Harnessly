"""Provider tests. Fakes only: no real network, CLI or spending."""

import builtins
import json
import logging
import os
import pathlib
import shlex
import time
import sys
import types

import pytest
from fakecli import write_fake_cli

import packages.providers as providers
from packages.providers import (AnthropicProvider, ClaudeCodeProvider, CodexProvider,
                                CompletionRequest, DetectionStatus, OpenAICompatibleProvider,
                                OpenAIProvider, OpenCodeProvider, Provider, ProviderError,
                                SecretStr, redact, registry)

KEY = "sk-test-SECRET123"
MARKER = "TOKEN-MARKER-9f3a"
REQ = CompletionRequest(prompt="hello", model="m", timeout=5)


def fake_cli(tmp_path, name, body):
    return write_fake_cli(tmp_path, name, body)


@pytest.fixture
def guarded(tmp_path, monkeypatch):
    """Fake HOME with token files; any open of them fails the test."""
    home = tmp_path / "home"
    for d in (".claude", ".codex"):
        (home / d).mkdir(parents=True)
        (home / d / "auth.json").write_text(MARKER)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    real_open = builtins.open

    def guard(file, *a, **k):
        if "auth.json" in str(file) or ".claude" in str(file) or ".codex" in str(file):
            raise AssertionError(f"credential file opened: {file}")
        return real_open(file, *a, **k)

    monkeypatch.setattr(builtins, "open", guard)
    real_read = pathlib.Path.read_text
    monkeypatch.setattr(pathlib.Path, "read_text",
                        lambda self, *a, **k: (_ for _ in ()).throw(AssertionError("read_text"))
                        if "auth.json" in str(self) else real_read(self, *a, **k))
    return home


@pytest.fixture(autouse=True)
def no_os_keyring(monkeypatch):
    """An empty OS keyring, so a key saved on this machine never changes a missing-key test."""
    empty = types.SimpleNamespace(get_password=lambda service, name: None,
                                  set_password=lambda service, name, value: None)
    monkeypatch.setitem(sys.modules, "keyring", empty)


# ---- CLI -----------------------------------------------------------------
@pytest.mark.parametrize("cls,exe", [(ClaudeCodeProvider, "claude"), (CodexProvider, "codex"),
                                     (OpenCodeProvider, "opencode")])
def test_cli_detection_states(tmp_path, cls, exe):
    empty = tmp_path / "empty"
    empty.mkdir()
    d = cls(search_path=str(empty)).detect()
    assert d.status is DetectionStatus.NOT_INSTALLED and d.login_command is None

    bin_ = tmp_path / "bin"
    bin_.mkdir()
    ok = "echo user@example.com; echo '1 credentials'; exit 0"
    fake_cli(bin_, exe, ok)
    d = cls(search_path=str(bin_)).detect()
    assert d.status is DetectionStatus.SIGNED_IN
    assert "example.com" not in repr(d)

    fake_cli(bin_, exe, "echo user@example.com; exit 1")
    d = cls(search_path=str(bin_)).detect()
    assert d.status is DetectionStatus.NOT_SIGNED_IN
    assert d.login_command == cls(search_path=str(bin_)).login_command
    assert "example.com" not in repr(d)


def test_official_commands():
    assert ClaudeCodeProvider().login_command == "claude auth login"
    assert CodexProvider().login_command == "codex login"
    assert OpenCodeProvider().login_command == "opencode auth login"


def test_opencode_zero_credentials(tmp_path):
    fake_cli(tmp_path, "opencode", "echo '0 credentials'")
    assert OpenCodeProvider(search_path=str(tmp_path)).detect().status is DetectionStatus.NOT_SIGNED_IN


def test_cli_success_and_args(tmp_path):
    fake_cli(tmp_path, "claude", 'echo "args:$1|$2"; cat >/dev/null')
    r = ClaudeCodeProvider(search_path=str(tmp_path)).complete(CompletionRequest(prompt="hi"))
    assert r.text.startswith("args:-p|") and r.provider_id == "claude_code"
    fake_cli(tmp_path, "codex", 'echo "$1|$2"')
    assert CodexProvider(search_path=str(tmp_path)).complete(REQ).text.startswith("exec|")


def test_cli_stdin_closed_and_neutral_cwd(tmp_path):
    fake_cli(tmp_path, "claude", 'cat; pwd')
    out = ClaudeCodeProvider(search_path=str(tmp_path)).complete(REQ).text
    assert os.getcwd() not in out and "harnessly-cwd-" in out


def test_cli_failures(tmp_path):
    with pytest.raises(ProviderError) as e:
        ClaudeCodeProvider(search_path=str(tmp_path)).complete(REQ)
    assert e.value.code == "not_installed"
    fake_cli(tmp_path, "claude", "echo oops; exit 3")
    with pytest.raises(ProviderError) as e:
        ClaudeCodeProvider(search_path=str(tmp_path)).complete(REQ)
    assert e.value.code == "provider_error" and "oops" not in str(e.value)
    fake_cli(tmp_path, "claude", "sleep 5")
    with pytest.raises(ProviderError) as e:
        ClaudeCodeProvider(search_path=str(tmp_path), timeout=0.3).complete(REQ)
    assert e.value.code == "timeout"
    fake_cli(tmp_path, "claude", "yes x | head -c 5000")
    with pytest.raises(ProviderError) as e:
        ClaudeCodeProvider(search_path=str(tmp_path), max_output_bytes=1000).complete(REQ)
    assert e.value.code == "output_too_large"


def test_cli_does_not_inject_keys(tmp_path):
    fake_cli(tmp_path, "claude", 'echo "[${ANTHROPIC_API_KEY}]"')
    out = ClaudeCodeProvider(search_path=str(tmp_path), env={"PATH": "/usr/bin:/bin"}).complete(REQ)
    assert out.text == "[]"


def test_redact_ordinary_words_and_standalone_keys():
    assert redact("risk-based, task-oriented") == "risk-based, task-oriented"
    out = redact("key sk-abcdef123456 and (sk-ant-api03-xyz789) end")
    assert "abcdef123456" not in out and "xyz789" not in out
    assert out == "key [REDACTED] and ([REDACTED]) end"
    assert redact("embeddedsk-realvalue99", ["sk-realvalue99"]) == "embedded[REDACTED]"


def test_cli_output_redacted_but_ordinary_text_kept(tmp_path):
    fake_cli(tmp_path, "claude", 'cat >/dev/null; echo "risk-based, task-oriented"')
    r = ClaudeCodeProvider(search_path=str(tmp_path)).complete(REQ)
    assert r.text == "risk-based, task-oriented"
    fake_cli(tmp_path, "claude", 'cat >/dev/null; echo "leak $MY_API_KEY and sk-standalone123"')
    env = {"PATH": "/usr/bin:/bin", "MY_API_KEY": "plainsecretvalue"}
    r = ClaudeCodeProvider(search_path=str(tmp_path), env=env).complete(REQ)
    assert "plainsecretvalue" not in r.text and "standalone123" not in r.text
    assert r.text == "leak [REDACTED] and [REDACTED]"


def test_opencode_no_authenticated_integrations(tmp_path):
    fake_cli(tmp_path, "opencode", "echo 'No authenticated integrations'; exit 0")
    assert OpenCodeProvider(search_path=str(tmp_path)).detect().status is DetectionStatus.NOT_SIGNED_IN
    fake_cli(tmp_path, "opencode", "echo 'Credentials'; echo 'OpenAI oauth'; echo '1 credentials'")
    assert OpenCodeProvider(search_path=str(tmp_path)).detect().status is DetectionStatus.SIGNED_IN


def test_codex_build_args():
    assert CodexProvider().build_args(CompletionRequest(prompt="p", model="m")) == \
        ["exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "--model", "m", "-"]
    assert CodexProvider().build_args(CompletionRequest(prompt="p")) == \
        ["exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "-"]


@pytest.mark.parametrize("cls,exe", [(ClaudeCodeProvider, "claude"), (CodexProvider, "codex"),
                                     (OpenCodeProvider, "opencode")])
def test_large_prompt_on_stdin_not_argv(tmp_path, cls, exe):
    # Report the total argv length, then the stdin byte count and hash.
    fake_cli(tmp_path, exe, 'echo "argv=$(printf %s "$*" | wc -c)"; '
             'c=$(cat); printf "%s" "$c" | wc -c; printf "%s" "$c" | sha256sum | cut -c1-16')
    prompt = "-" + "abcdefghij" * 30000  # ~300 KB, leading dash
    out = cls(search_path=str(tmp_path)).complete(
        CompletionRequest(prompt=prompt, model="m", timeout=20)).text.split()
    import hashlib
    assert str(len(prompt)) in out
    assert hashlib.sha256(prompt.encode()).hexdigest()[:16] in out
    argv_len = int([w for w in out if w.startswith("argv=")][0][5:])
    assert argv_len < 100


def test_cli_that_never_reads_stdin_does_not_hang(tmp_path):
    fake_cli(tmp_path, "claude", "echo done")
    r = ClaudeCodeProvider(search_path=str(tmp_path), timeout=10).complete(
        CompletionRequest(prompt="x" * 400000, timeout=10))
    assert r.text == "done"
    fake_cli(tmp_path, "claude", "sleep 5")
    with pytest.raises(ProviderError) as e:
        ClaudeCodeProvider(search_path=str(tmp_path), timeout=0.5).complete(
            CompletionRequest(prompt="x" * 400000))
    assert e.value.code == "timeout"


# ---- API -----------------------------------------------------------------
def make_transport(status=200, body=b"{}", calls=None):
    def t(method, url, headers, data, timeout, max_bytes):
        if calls is not None:
            calls.append((method, url, headers, json.loads(data)))
        return status, body if isinstance(body, bytes) else json.dumps(body).encode()
    return t


ANTH_OK = {"content": [{"type": "text", "text": "hi"}], "model": "claude-x"}
OAI_OK = {"choices": [{"message": {"content": "hi"}}], "model": "gpt-x"}


def api_cases(transport, environ):
    return [
        (AnthropicProvider(transport=transport, environ=environ), ANTH_OK),
        (OpenAIProvider(transport=transport, environ=environ), OAI_OK),
        (OpenAICompatibleProvider(transport=transport, environ=environ,
                                  base_url="https://example.test/v1"), OAI_OK),
    ]


ENV = {"ANTHROPIC_API_KEY": KEY, "OPENAI_API_KEY": KEY, "OPENAI_COMPATIBLE_API_KEY": KEY}


def test_api_success_requests():
    calls = []
    for cls, url, ok in [
        (AnthropicProvider, "https://api.anthropic.com/v1/messages", ANTH_OK),
        (OpenAIProvider, "https://api.openai.com/v1/chat/completions", OAI_OK),
    ]:
        calls.clear()
        r = cls(transport=make_transport(body=ok, calls=calls), environ=ENV).complete(REQ)
        assert r.text == "hi"
        method, u, headers, payload = calls[0]
        assert u == url and method == "POST"
        if cls is AnthropicProvider:
            assert headers["x-api-key"] == KEY and headers["anthropic-version"] == "2023-06-01"
        else:
            assert headers["authorization"] == "Bearer " + KEY


@pytest.mark.parametrize("status,body,code", [
    (401, {"error": KEY}, "auth_failed"),
    (500, {"error": f"boom {KEY} Bearer {KEY}"}, "provider_error"),
    (200, b"{not json " + KEY.encode(), "bad_response"),
    (200, {"unexpected": KEY}, "bad_response"),
    (302, b"", "redirect_refused"),
])
def test_api_failures(status, body, code, caplog, capsys):
    for p, _ in api_cases(make_transport(status, body), ENV):
        with pytest.raises(ProviderError) as e:
            p.complete(REQ)
        assert e.value.code == code
        assert KEY not in str(e.value) and KEY not in repr(e.value)
        assert KEY not in repr(p)
    assert KEY not in caplog.text and KEY not in capsys.readouterr().out


def test_api_oversize():
    p = OpenAIProvider(transport=make_transport(body=b"x" * 50), environ=ENV, max_bytes=10)
    with pytest.raises(ProviderError) as e:
        p.complete(REQ)
    assert e.value.code == "output_too_large"


def test_non_https_refused_and_loopback_allowed():
    called = []
    p = OpenAICompatibleProvider(transport=make_transport(body=OAI_OK, calls=called),
                                 environ=ENV, base_url="http://example.test/v1")
    with pytest.raises(ProviderError) as e:
        p.complete(REQ)
    assert e.value.code == "insecure_url" and not called
    assert p.detect().status is DetectionStatus.KEY_MISSING
    p = OpenAICompatibleProvider(transport=make_transport(body=OAI_OK), environ=ENV,
                                 base_url="http://localhost:11434/v1")
    assert p.complete(REQ).text == "hi"
    with pytest.raises(ProviderError):
        OpenAIProvider(transport=make_transport(body=OAI_OK), environ=ENV,
                       base_url="http://api.openai.com/v1").complete(REQ)


def test_loopback_key_rule():
    local = OpenAICompatibleProvider(environ={}, base_url="http://127.0.0.1:8000/v1")
    assert local.detect().status is DetectionStatus.KEY_PRESENT
    calls = []
    local._transport = make_transport(body=OAI_OK, calls=calls)
    local.complete(REQ)
    assert "authorization" not in calls[0][2]
    remote = OpenAICompatibleProvider(environ={}, base_url="https://example.test/v1",
                                      transport=make_transport(body=OAI_OK))
    assert remote.detect().status is DetectionStatus.KEY_MISSING
    with pytest.raises(ProviderError) as e:
        remote.complete(REQ)
    assert e.value.code == "key_missing"


def test_default_transport_does_not_follow_redirects():
    import http.server, threading
    from packages.providers.api import default_transport

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/x")
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, _ = default_transport("POST", f"http://127.0.0.1:{srv.server_port}/", {}, b"{}", 5, 100)
    finally:
        srv.shutdown()
    assert status == 302


def test_detect_key_states():
    assert AnthropicProvider(environ={}).detect().status is DetectionStatus.KEY_MISSING
    d = AnthropicProvider(environ=ENV).detect()
    assert d.status is DetectionStatus.KEY_PRESENT and KEY not in repr(d)


# ---- keys / redaction ------------------------------------------------------
def test_secretstr_and_redact():
    s = SecretStr(KEY)
    assert KEY not in repr(s) and KEY not in str(s) and KEY not in f"{s!r}{s}"
    text = "a sk-ant-api03-abcdef b sk-proj_abcdef Bearer abc.def x-api-key: zzz123 " + KEY
    out = redact(text, [KEY])
    for bad in ("sk-ant-api03", "sk-proj", "abc.def", "zzz123", KEY):
        assert bad not in out


def test_keyring_fake(monkeypatch):
    fake = types.SimpleNamespace(get_password=lambda svc, name: "kr-secret" if name == "OPENAI_API_KEY" else None)
    monkeypatch.setitem(sys.modules, "keyring", fake)
    from packages.providers.keys import resolve_key
    assert resolve_key("OPENAI_API_KEY", {}).get_secret_value() == "kr-secret"
    assert resolve_key("OTHER", {}) is None
    assert resolve_key("OPENAI_API_KEY", {"OPENAI_API_KEY": "env"}).get_secret_value() == "env"


def test_keyring_unavailable(monkeypatch):
    monkeypatch.setitem(sys.modules, "keyring", None)  # import raises
    from packages.providers.keys import resolve_key
    assert resolve_key("X", {}) is None


# ---- registry --------------------------------------------------------------
def test_registry():
    assert {p.id for p in providers.list_providers()} >= {
        "claude_code", "codex", "opencode", "anthropic", "openai", "openai_compatible"}
    assert providers.get("codex").kind == "cli"

    @registry.register
    class Custom(Provider):
        id = "custom_x"
        display_name = "Custom"
        kind = "api"

        def detect(self):
            return providers.Detection(DetectionStatus.KEY_MISSING)

        def complete(self, request):
            raise ProviderError("key_missing")

    try:
        assert providers.get("custom_x").display_name == "Custom"
        with pytest.raises(providers.DuplicateProviderError):
            registry.register(Custom)
    finally:
        registry.unregister("custom_x")
    with pytest.raises(KeyError):
        providers.get("custom_x")


# ---- end-to-end leak / credential-file guard ---------------------------------
def test_no_credential_files_read_and_no_leaks(guarded, tmp_path, caplog, capsys, monkeypatch):
    caplog.set_level(logging.DEBUG)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    fake_cli(bin_, "claude", "exit 1")
    fake_cli(bin_, "codex", f"echo {KEY}; exit 2")
    seen = []
    for p in (ClaudeCodeProvider(search_path=str(bin_)), CodexProvider(search_path=str(bin_)),
              OpenCodeProvider(search_path=str(bin_))):
        seen.append(repr(p.detect()))
        try:
            p.complete(REQ)
        except ProviderError as e:
            seen += [str(e), repr(e)]
    for status, body in [(401, b"x"), (500, KEY.encode()), (200, b"bad")]:
        for p in (AnthropicProvider(transport=make_transport(status, body)),
                  OpenAIProvider(transport=make_transport(status, body))):
            seen.append(repr(p) + repr(p.detect()))
            try:
                p.complete(REQ)
            except ProviderError as e:
                seen += [str(e), repr(e)]
    monkeypatch.setenv("PATH", str(bin_))  # detect_all must find only the fakes, never host CLIs
    seen.append(repr(providers.detect_all()))
    captured = capsys.readouterr()
    blob = "\n".join(seen) + caplog.text + captured.out + captured.err
    assert KEY not in blob and MARKER not in blob


# ---- connection rules ----------------------------------------------------
def test_openai_sends_max_completion_tokens_not_max_tokens():
    calls = []
    OpenAIProvider(transport=make_transport(body=OAI_OK, calls=calls), environ=ENV).complete(
        CompletionRequest(prompt="x", model="m", max_tokens=77))
    payload = calls[0][3]
    assert payload["max_completion_tokens"] == 77 and "max_tokens" not in payload


def _recording_cli(tmp_path, name):
    log = tmp_path / "log"
    target = shlex.quote(log.as_posix())
    fake_cli(tmp_path, name, f'cat >/dev/null; {{ echo "ARGV:$*"; echo "PWD:$PWD"; env; }} > {target}; echo ok')
    return log


@pytest.mark.parametrize("cls,exe", [(ClaudeCodeProvider, "claude"), (CodexProvider, "codex"),
                                     (OpenCodeProvider, "opencode")])
def test_cli_child_env_has_no_api_keys_and_runs_in_empty_cwd(tmp_path, cls, exe):
    log = _recording_cli(tmp_path, exe)
    env = {"PATH": "/usr/bin:/bin", "ANTHROPIC_API_KEY": "a-secret", "OPENAI_API_KEY": "o-secret",
           "GEMINI_API_KEY": "g-secret", "GOOGLE_API_KEY": "go-secret",
           "GOOGLE_GENERATIVE_AI_API_KEY": "gg-secret", "OPENROUTER_API_KEY": "r-secret",
           "HOME": "/home/x"}
    assert cls(search_path=str(tmp_path), env=env).complete(REQ).text == "ok"
    seen = log.read_text()
    for secret in ("a-secret", "o-secret", "g-secret", "go-secret", "gg-secret", "r-secret"):
        assert secret not in seen
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        assert name + "=" not in seen
    assert "HOME=/home/x" in seen  # the CLI's own sign-in location is kept
    cwd = next(l for l in seen.splitlines() if l.startswith("PWD:"))[4:]
    assert "harnessly-cwd-" in cwd and not os.path.exists(cwd)


def test_claude_is_text_only():
    args = ClaudeCodeProvider().build_args(CompletionRequest(prompt="p"))
    assert args[args.index("--tools") + 1] == ""
    assert {"--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"} <= set(args)


def test_codex_is_read_only():
    args = CodexProvider().build_args(CompletionRequest(prompt="p"))
    assert args[args.index("--sandbox") + 1] == "read-only"


def test_opencode_tools_denied_through_env_and_recorded_argv(tmp_path):
    log = _recording_cli(tmp_path, "opencode")
    OpenCodeProvider(search_path=str(tmp_path), env={"PATH": "/usr/bin:/bin"}).complete(REQ)
    seen = log.read_text()
    config = json.loads(next(l for l in seen.splitlines() if l.startswith("OPENCODE_CONFIG_CONTENT="))
                        .split("=", 1)[1])
    assert config["tools"]["bash"] is False and config["tools"]["edit"] is False
    assert config["permission"]["bash"] == "deny" and config["permission"]["edit"] == "deny"
    assert "ARGV:run --standalone --model m" in seen


def test_recording_cli_works_when_the_path_has_spaces(tmp_path):
    spaced = tmp_path / "with space"
    spaced.mkdir()
    log = _recording_cli(spaced, "claude")
    assert ClaudeCodeProvider(search_path=str(spaced)).complete(REQ).text == "ok"
    assert "ARGV:-p" in log.read_text()


# ---- review fixes ------------------------------------------------------------
def test_cli_result_does_not_claim_the_requested_model(tmp_path):
    fake_cli(tmp_path, "claude", "cat >/dev/null; echo ok")
    result = ClaudeCodeProvider(search_path=str(tmp_path)).complete(REQ)  # REQ asks for model "m"
    assert result.text == "ok" and result.model is None


def test_api_result_does_not_claim_the_requested_model():
    body = {"choices": [{"message": {"content": "hi"}}]}  # no "model" in the response
    assert OpenAIProvider(transport=make_transport(body=body), environ=ENV).complete(REQ).model is None


def test_non_string_model_in_response_is_bad_response():
    p = OpenAIProvider(transport=make_transport(body={**OAI_OK, "model": 5}), environ=ENV)
    with pytest.raises(ProviderError) as e:
        p.complete(REQ)
    assert e.value.code == "bad_response"


def test_openai_compatible_sends_max_tokens():
    calls = []
    OpenAICompatibleProvider(transport=make_transport(body=OAI_OK, calls=calls), environ=ENV,
                             base_url="http://localhost:1/v1").complete(
        CompletionRequest(prompt="x", model="m", max_tokens=77))
    payload = calls[0][3]
    assert payload["max_tokens"] == 77 and "max_completion_tokens" not in payload


def test_malformed_base_url_is_a_safe_error_not_a_crash():
    p = OpenAICompatibleProvider(environ={"OPENAI_COMPATIBLE_BASE_URL": "http://[::1/v1"},
                                 transport=make_transport(body=OAI_OK))
    d = p.detect()
    assert d.status is DetectionStatus.KEY_MISSING and "base URL" in d.detail
    with pytest.raises(ProviderError) as e:
        p.complete(REQ)
    assert e.value.code == "insecure_url"


def test_cli_providers_say_they_cannot_limit_output_tokens():
    assert not any(c.enforces_max_tokens for c in (ClaudeCodeProvider, CodexProvider, OpenCodeProvider))
    assert all(c.enforces_max_tokens for c in (AnthropicProvider, OpenAIProvider, OpenAICompatibleProvider))


def test_cli_timeout_kills_descendants_holding_stdout(tmp_path):
    # Both sleeps inherit stdout; killing only the direct child would leave the pipe open.
    fake_cli(tmp_path, "claude", "cat >/dev/null; sleep 30 & sleep 30")
    start = time.monotonic()
    with pytest.raises(ProviderError) as e:
        ClaudeCodeProvider(search_path=str(tmp_path), timeout=1).complete(REQ)
    assert e.value.code == "timeout" and time.monotonic() - start < 10


def test_default_transport_enforces_one_deadline_for_slow_responses():
    import http.server
    import threading
    from packages.providers.api import default_transport

    class Drip(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # one byte every 0.2 s: each read beats the socket timeout
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            try:
                for _ in range(100):
                    self.wfile.write(b"x")
                    self.wfile.flush()
                    time.sleep(0.2)
            except OSError:
                pass

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Drip)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    start = time.monotonic()
    try:
        with pytest.raises(ProviderError) as e:
            default_transport("POST", f"http://127.0.0.1:{srv.server_port}/", {}, b"{}", 1.0, 10_000)
        elapsed = time.monotonic() - start
    finally:
        srv.shutdown()
        srv.server_close()
    assert e.value.code == "timeout" and elapsed < 3


def test_failing_factory_is_not_reported_as_unknown():
    def broken():
        raise KeyError("inside the factory")

    registry.register(broken, id="broken_x")
    try:
        with pytest.raises(KeyError) as e:
            providers.get("broken_x")
        assert not isinstance(e.value, registry.UnknownProviderError)
    finally:
        registry.unregister("broken_x")
    with pytest.raises(registry.UnknownProviderError):
        providers.get("missing_x")
