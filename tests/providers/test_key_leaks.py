"""No API key or CLI token may reach logs, errors, repr() or results (fakes only)."""

import logging
import stat

import pytest

from packages.providers import (AnthropicProvider, ClaudeCodeProvider, CodexProvider,
                                CompletionRequest, OpenAICompatibleProvider, OpenAIProvider,
                                OpenCodeProvider, ProviderError)

FAKE_KEY = "sk-test-FAKEKEY1234567890"
FAKE_TOKEN = "cli-token-FAKETOKEN9876543210"
SECRETS = (FAKE_KEY, FAKE_TOKEN)
REQ = CompletionRequest(prompt="hello", model="m", timeout=10)


def fake_cli(tmp_path, name, body):
    path = tmp_path / name
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def assert_clean(*things):
    for t in things:
        for s in SECRETS:
            assert s not in str(t), t


CLI_ENV = {"PATH": "/usr/bin:/bin", "OTHER_SERVICE_KEY": FAKE_KEY, "CLAUDE_CODE_OAUTH_TOKEN": FAKE_TOKEN}
CLIS = [(ClaudeCodeProvider, "claude"), (CodexProvider, "codex"), (OpenCodeProvider, "opencode")]


@pytest.mark.parametrize("cls,exe", CLIS)
def test_cli_result_redacts_echoed_env_secrets(tmp_path, caplog, cls, exe):
    fake_cli(tmp_path, exe, 'cat >/dev/null; echo "key=$OTHER_SERVICE_KEY tok=$CLAUDE_CODE_OAUTH_TOKEN"')
    p = cls(search_path=str(tmp_path), env=CLI_ENV)
    with caplog.at_level(logging.DEBUG):
        r = p.complete(REQ)
    assert r.text == "key=[REDACTED] tok=[REDACTED]"
    assert_clean(r.text, repr(r), repr(p), repr(REQ), caplog.text)


@pytest.mark.parametrize("cls,exe", CLIS)
def test_cli_failure_does_not_leak(tmp_path, caplog, cls, exe):
    fake_cli(tmp_path, exe, 'cat >/dev/null; echo "$OTHER_SERVICE_KEY $CLAUDE_CODE_OAUTH_TOKEN"; '
             'echo "$OTHER_SERVICE_KEY" >&2; exit 3')
    p = cls(search_path=str(tmp_path), env=CLI_ENV)
    with caplog.at_level(logging.DEBUG), pytest.raises(ProviderError) as e:
        p.complete(REQ)
    assert e.value.code == "provider_error"
    assert_clean(e.value, e.value.args, e.value.message, repr(e.value), repr(p), caplog.text)


@pytest.mark.parametrize("cls,exe", CLIS)
def test_cli_detect_does_not_leak(tmp_path, caplog, cls, exe):
    fake_cli(tmp_path, exe, 'echo "No authenticated integrations $OTHER_SERVICE_KEY $CLAUDE_CODE_OAUTH_TOKEN"; exit 1')
    p = cls(search_path=str(tmp_path), env=CLI_ENV)
    with caplog.at_level(logging.DEBUG):
        d = p.detect()
    assert_clean(d, repr(d), repr(p), caplog.text)


def test_cli_secret_in_prompt_is_not_in_repr_of_request_or_provider(tmp_path):
    req = CompletionRequest(prompt="hi", model="m")
    p = ClaudeCodeProvider(search_path=str(tmp_path), env=CLI_ENV)
    assert_clean(repr(p), repr(req))


def make_transport(status, body):
    def t(method, url, headers, data, timeout, max_bytes):
        return status, body
    return t


API_ENV = {"ANTHROPIC_API_KEY": FAKE_KEY, "OPENAI_API_KEY": FAKE_KEY,
           "OPENAI_COMPATIBLE_API_KEY": FAKE_KEY}


def api_providers(transport):
    return [
        AnthropicProvider(transport=transport, environ=API_ENV),
        OpenAIProvider(transport=transport, environ=API_ENV),
        OpenAICompatibleProvider(transport=transport, environ=API_ENV,
                                 base_url="https://example.test/v1"),
    ]


@pytest.mark.parametrize("status,body", [
    (401, ('{"error": "bad key %s"}' % FAKE_KEY).encode()),
    (429, ("rate limited for Bearer %s" % FAKE_KEY).encode()),
    (500, ("x-api-key: %s" % FAKE_KEY).encode()),
    (200, ("{not json " + FAKE_KEY).encode()),
    (200, ('{"unexpected": "%s"}' % FAKE_KEY).encode()),
])
def test_api_errors_do_not_leak(caplog, status, body):
    for p in api_providers(make_transport(status, body)):
        with caplog.at_level(logging.DEBUG), pytest.raises(ProviderError) as e:
            p.complete(REQ)
        assert_clean(e.value, e.value.args, e.value.message, repr(e.value), repr(p))
    assert_clean(caplog.text)


def test_api_success_result_redacts_echoed_key(caplog):
    anth = ('{"content": [{"type": "text", "text": "the key is %s"}], "model": "x"}' % FAKE_KEY).encode()
    oai = ('{"choices": [{"message": {"content": "the key is %s"}}], "model": "x"}' % FAKE_KEY).encode()
    for p, body in zip(api_providers(None), (anth, oai, oai)):
        p._transport = make_transport(200, body)
        with caplog.at_level(logging.DEBUG):
            r = p.complete(REQ)
        assert "[REDACTED]" in r.text
        assert_clean(r.text, repr(r), repr(p), repr(REQ))
    assert_clean(caplog.text)


def test_api_transport_exception_does_not_leak(caplog):
    def boom(*a, **k):
        raise OSError("connect failed with key " + FAKE_KEY)
    for p in api_providers(boom):
        with caplog.at_level(logging.DEBUG), pytest.raises(ProviderError) as e:
            p.complete(REQ)
        assert_clean(e.value, e.value.args, repr(e.value), repr(p))
        assert e.value.__cause__ is None or FAKE_KEY not in str(e.value.__cause__)
    assert_clean(caplog.text)
