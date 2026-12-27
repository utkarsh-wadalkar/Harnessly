"""The provider command and config loader, with fake CLIs, a fake keyring and fake providers."""

import json

import pytest
from fakecli import write_fake_cli

from packages.connection.config import (ConfigError, coding_source_from_config,
                                        connection_from_config, interviewer_from_config,
                                        recommender_from_config)
from packages.providers import (CompletionResult, Detection, DetectionStatus, Provider, ProviderError, keys, registry)
from scripts import provider as cmd

KEY = "sk-test-FAKEKEY1234567890"


class FakeKeyring:
    def __init__(self):
        self.store = {}

    def set_password(self, service, name, value):
        self.store[(service, name)] = value

    def get_password(self, service, name):
        return self.store.get((service, name))


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    monkeypatch.setenv("PATH", str(bindir))
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENAI_COMPATIBLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HARNESSLY_PROVIDER_CONFIG", str(tmp_path / "local" / "provider.json"))
    ring = FakeKeyring()
    monkeypatch.setattr(keys, "_keyring_module", lambda: ring)
    return {"bin": bindir, "ring": ring, "config": tmp_path / "local" / "provider.json"}


def fake_cli(env, name, body):
    write_fake_cli(env["bin"], name, body)


def run(capsys, *argv):
    code = cmd.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_list_shows_every_status_and_chosen(env, capsys, monkeypatch):
    fake_cli(env, "claude", "exit 0")            # signed in
    fake_cli(env, "codex", "exit 1")             # installed, not signed in
    monkeypatch.setenv("OPENAI_API_KEY", KEY)    # opencode missing, anthropic key missing
    cmd.main(["use", "claude_code", "--model", "m1"])
    capsys.readouterr()
    code, out, err = run(capsys, "list")
    assert code == 0
    rows = {line.lstrip("* ").split()[0]: line for line in out.splitlines()
            if line[:1] in "* " and line.strip()}
    assert rows["claude_code"].startswith("*") and "cli" in rows["claude_code"]
    assert "installed and signed in" in rows["claude_code"]
    assert "not signed in" in rows["codex"]
    assert "not installed" in rows["opencode"]
    assert "key missing" in rows["anthropic"] and "api" in rows["anthropic"]
    assert "key present" in rows["openai"]
    assert "cannot limit output tokens" in rows["claude_code"]
    assert "cannot limit output tokens" not in rows["openai"]
    assert "chosen: claude_code (model m1)" in out
    assert KEY not in out + err


def test_list_without_choice(capsys):
    code, out, _ = run(capsys, "list")
    assert code == 0 and "chosen: none" in out


def test_connect_not_installed_shows_install_and_login(capsys):
    code, out, err = run(capsys, "connect", "claude_code")
    assert code == 1
    assert "not installed" in err
    assert "npm install -g @anthropic-ai/claude-code" in err and "claude auth login" in err


def test_connect_not_signed_in_shows_login(env, capsys):
    fake_cli(env, "codex", "exit 1")
    code, _, err = run(capsys, "connect", "codex")
    assert code == 1 and "not signed in" in err and "codex login" in err


def test_connect_signed_in_cli(env, capsys):
    fake_cli(env, "claude", "exit 0")
    code, out, _ = run(capsys, "connect", "claude_code")
    assert code == 0 and "signed in" in out


def test_connect_api_uses_getpass_and_keyring_only(env, capsys, monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr(cmd.getpass, "getpass", lambda prompt: asked.append(prompt) or KEY)
    code, out, err = run(capsys, "connect", "anthropic")
    assert code == 0 and asked
    assert env["ring"].store == {("harnessly", "ANTHROPIC_API_KEY"): KEY}
    assert KEY not in out + err + "".join(asked)
    assert not env["config"].exists()


def test_connect_api_reads_key_from_stdin_when_not_tty(env, capsys, monkeypatch):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO(KEY + "\n"))
    code, out, err = run(capsys, "connect", "openai")
    assert code == 0 and env["ring"].store[("harnessly", "OPENAI_API_KEY")] == KEY
    assert KEY not in out + err


def test_connect_api_without_keyring_fails_and_hides_key(env, capsys, monkeypatch):
    import io
    monkeypatch.setattr(keys, "_keyring_module", lambda: None)
    monkeypatch.setattr("sys.stdin", io.StringIO(KEY))
    code, out, err = run(capsys, "connect", "openai")
    assert code == 1 and KEY not in out + err and "Nothing stored" in err


def test_connect_unknown_provider(capsys):
    code, _, err = run(capsys, "connect", "nope")
    assert code == 1 and "unknown provider: nope" in err


def test_test_command_ok(env, capsys):
    # PATH holds only the fakes, so use the shell's own read: ok only if the prompt arrived
    fake_cli(env, "claude", 'if [ "$1" = auth ]; then exit 0; fi; IFS= read -r prompt; '
                            '[ "$prompt" = "Reply with the single word: ok" ] || exit 9; echo ok')
    code, out, _ = run(capsys, "test", "claude_code", "--model", "m")
    assert code == 0 and "claude_code: ok (model not reported)" in out


def test_test_command_failure_shows_code_only(env, capsys, monkeypatch):
    # signed in per status (args "auth status"), but completion fails
    fake_cli(env, "claude", 'if [ "$1" = auth ]; then exit 0; fi; cat >/dev/null; echo secret-stuff; exit 3')
    code, out, err = run(capsys, "test", "claude_code")
    assert code == 1 and "failed (provider_error)" in err
    assert "secret-stuff" not in out + err


def test_use_saves_config_without_secrets(env, capsys):
    env["ring"].set_password("harnessly", "OPENAI_API_KEY", KEY)
    code, out, err = run(capsys, "use", "openai", "--model", "gpt-x")
    assert code == 0
    assert json.loads(env["config"].read_text()) == {"provider": "openai", "model": "gpt-x"}
    assert KEY not in env["config"].read_text() + out + err


def test_use_unknown_provider_and_missing_model(capsys, env):
    code, _, err = run(capsys, "use", "nope")
    assert code == 1 and "unknown provider" in err and not env["config"].exists()
    code, _, err = run(capsys, "use", "openai_compatible")
    assert code == 1 and "--model" in err


def test_missing_and_bad_config_give_clear_messages(env):
    with pytest.raises(ConfigError, match="no provider chosen"):
        connection_from_config()
    env["config"].parent.mkdir()
    env["config"].write_text("{not json")
    with pytest.raises(ConfigError, match="unreadable"):
        connection_from_config()
    env["config"].write_text(json.dumps({"provider": "gone", "model": None}))
    with pytest.raises(ConfigError, match="unknown"):
        connection_from_config()


# --- loader: interview, coding source and recommender from the saved config ----------------

class ScriptedProvider(Provider):
    id = "scripted"
    display_name = "Scripted"
    kind = "api"
    replies: list = []
    requests: list = []

    def detect(self):
        return Detection(DetectionStatus.KEY_PRESENT)

    def complete(self, request):
        type(self).requests.append(request)
        reply = type(self).replies.pop(0)
        if isinstance(reply, ProviderError):
            raise reply
        return CompletionResult(text=reply, provider_id=self.id, model=request.model)


@pytest.fixture
def scripted():
    ScriptedProvider.replies, ScriptedProvider.requests = [], []
    registry.register(ScriptedProvider)
    yield ScriptedProvider
    registry.unregister("scripted")


def test_loader_builds_interview_coding_and_recommender(env, capsys, scripted):
    extraction = _extraction
    code, _, _ = run(capsys, "use", "scripted", "--model", "saved-model")
    assert code == 0
    assert connection_from_config().model == "saved-model"

    scripted.replies = ["Q1?", "Q2?", extraction()]
    result = interviewer_from_config().run()
    assert result.profile.weights and result.model.identifier == "saved-model"

    scripted.replies = ["a diff"]
    assert coding_source_from_config().generate("fix").text == "a diff"

    scripted.replies = [json.dumps({
        "outcome": "equivalent",
        "probabilities": {"candidate_a": 0.1, "candidate_b": 0.1, "equivalent": 0.7,
                          "insufficient_evidence": 0.1}, "confidence": None})]
    decision = recommender_from_config().decide({"speed": 1}, {"candidate_a": {}})
    assert decision.outcome == "equivalent" and decision.decided_by.provider == "scripted"
    assert {r.model for r in scripted.requests} == {"saved-model"}


def _extraction():
    i1 = "I value reliable results, but I do not want private source code sent to hosted services."
    mid = "00000000-0000-0000-0000-000000000001"
    return json.dumps({
        "weights": {"reliability": 0.6, "privacy": 0.4}, "constraints": [],
        "task_distribution": {}, "languages": ["python"],
        "evidence": [
            {"message_id": mid, "start": 2, "end": 7, "criterion": "reliability", "quote": i1[2:7]},
            {"message_id": mid, "start": 40, "end": 47, "criterion": "privacy", "quote": i1[40:47]}]})


def test_opencode_runs_standalone():
    from packages.providers import CompletionRequest, OpenCodeProvider
    args = OpenCodeProvider().build_args(CompletionRequest(prompt="p", model="m"))
    assert args == ["run", "--standalone", "--model", "m"]


def test_interview_instruction_requires_sums_of_one(scripted):
    from packages.interview.interviewer import InterviewUnavailable, Interviewer
    scripted.replies = ["Q1?", "Q2?", "x", "x"]  # both extraction attempts invalid
    with pytest.raises(InterviewUnavailable) as error:
        Interviewer(connection_from_config_for("scripted")).run()
    assert error.value.code == "invalid_extraction"
    last = scripted.requests[-1].prompt
    assert "weights must add up to exactly 1, and so must the values in task_distribution" in last


def connection_from_config_for(pid):
    from packages.connection import Connection
    return Connection.from_provider_id(pid)


@pytest.mark.parametrize("script,code,hint", [
    ("exit 1", "not_signed_in", "claude auth login"),
])
def test_test_exits_early_when_signed_out(env, capsys, script, code, hint):
    fake_cli(env, "claude", script)
    rc, out, err = run(capsys, "test", "claude_code")
    assert rc == 1 and f"claude_code: {code}" in err and hint in err


def test_test_early_exit_does_not_call_complete(env, capsys, monkeypatch):
    from packages.providers import ClaudeCodeProvider
    fake_cli(env, "claude", "exit 1")
    monkeypatch.setattr(ClaudeCodeProvider, "complete",
                        lambda *a, **k: pytest.fail("complete called"))
    assert run(capsys, "test", "claude_code")[0] == 1
    assert run(capsys, "test", "codex") [0] == 1  # not installed
    code, _, err = run(capsys, "test", "anthropic")
    assert code == 1 and "anthropic: key_missing" in err


def test_invalid_base_url_is_shown_instead_of_only_key_missing(capsys, monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_BASE_URL", "http://remote.example/v1")  # http, not loopback
    code, out, _ = run(capsys, "list")
    row = next(line for line in out.splitlines() if "openai_compatible" in line)
    assert code == 0 and "invalid or insecure base URL" in row
    code, _, err = run(capsys, "test", "openai_compatible", "--model", "m")
    assert code == 1 and "invalid or insecure base URL" in err


def test_use_rejects_an_empty_required_model(env, capsys):
    code, _, err = run(capsys, "use", "openai_compatible", "--model", "")
    assert code == 1 and "needs a model" in err and not env["config"].exists()


def test_failing_provider_factory_is_not_called_unknown(capsys):
    def broken():
        raise KeyError("inside the factory")

    registry.register(broken, id="broken_cmd")
    try:
        with pytest.raises(KeyError):
            cmd.main(["connect", "broken_cmd"])
    finally:
        registry.unregister("broken_cmd")
    assert "unknown provider" not in capsys.readouterr().err
