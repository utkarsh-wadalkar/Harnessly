"""Offline contract checks for the PostgreSQL-only local infrastructure workflow."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from scripts import local_infra


ROOT = Path(__file__).resolve().parents[2]


def _env(tmp_path):
    path = tmp_path / ".env"
    path.write_text("OTHER_USER_SETTING=retain-me\nPOSTGRES_PASSWORD=strong-existing\n", encoding="utf-8")
    return path


def _probe(memory_gib=7.46, cpus=12, local=True):
    return {
        "docker_cli": {"available": True, "path_present": True, "version": "29.8.2"},
        "compose": {"available": True, "version": "5.5.1"},
        "docker_endpoint": {"local": local, "kind": "local_named_pipe" if local else "remote"},
        "docker_info": {"OSType": "linux", "NCPU": cpus, "MemTotal": int(memory_gib * 1024**3)},
    }


def test_init_preserves_existing_values_and_is_idempotent(tmp_path):
    path = _env(tmp_path)
    first = local_infra.ensure_env(path)
    contents = path.read_text(encoding="utf-8")
    second = local_infra.ensure_env(path)
    assert first["POSTGRES_PASSWORD"] == "strong-existing"
    assert first["DATABASE_URL"].startswith("postgresql://harnessarena:strong-existing@127.0.0.1:5432/")
    assert path.read_text(encoding="utf-8") == contents
    assert second == first
    assert "OTHER_USER_SETTING=retain-me" in contents


@pytest.mark.parametrize("line,key", [
    ("POSTGRES_PASSWORD=\n", "POSTGRES_PASSWORD"),
    ("DATABASE_URL=postgresql://harnessarena:REPLACE_LOCALLY@127.0.0.1:5432/harnessarena\n", "DATABASE_URL"),
])
def test_empty_or_placeholder_configuration_fails_without_values(tmp_path, line, key):
    path = tmp_path / ".env"
    path.write_text(line, encoding="utf-8")
    with pytest.raises(local_infra.InfraError) as error:
        local_infra.ensure_env(path)
    assert key in str(error.value)
    assert "REPLACE_LOCALLY" not in str(error.value)


def test_capacity_and_remote_endpoint_fail_closed():
    assert local_infra.check_host(_probe())["ready"]
    assert not local_infra.check_host(_probe(memory_gib=1.99))["ready"]
    assert not local_infra.check_host(_probe(cpus=1))["ready"]
    assert not local_infra.check_host(_probe(local=False))["ready"]


def test_start_uses_only_postgres_and_no_destructive_command(tmp_path, monkeypatch):
    env_path = _env(tmp_path)
    commands = []
    monkeypatch.setattr(local_infra, "collect_host_probe", lambda **kwargs: _probe())
    monkeypatch.setattr(local_infra, "resolve_docker", lambda *_args, **_kwargs: "docker")

    def runner(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    report = local_infra.run("start", root=ROOT, env_path=env_path, report_path=tmp_path / "status.json", command_runner=runner, verify_live=lambda *_args, **_kwargs: {"ready": True, "postgres": "authenticated"})
    assert report["status"] == "verified"
    assert ["docker", "compose", "--profile", "control", "up", "--build", "-d", "--remove-orphans", "--wait",
            "--wait-timeout", "900", "postgres"] in commands  # stops a leftover LAYA container
    assert all("down" not in c and "prune" not in c and "rm" not in c for c in commands)
    assert all("strong-existing" not in str(c) for c in commands)


def test_compose_uses_validated_credentials_despite_ambient_overrides(tmp_path, monkeypatch):
    env_path = _env(tmp_path)
    monkeypatch.setenv("POSTGRES_PASSWORD", "wrong-ambient-pg")
    monkeypatch.setenv("DOCKER_CONTEXT", "desktop-linux")
    monkeypatch.setattr(local_infra, "resolve_docker", lambda *_args, **_kwargs: "docker")
    observed = []

    def collect(**kwargs):
        observed.append(("probe", kwargs["environ"]))
        return _probe()

    def runner(command, **kwargs):
        observed.append(("command", kwargs["env"]))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def verify(config, docker, root, runner, compose_env):
        observed.append(("verify", compose_env))
        return {"ready": True, "postgres": "authenticated"}

    monkeypatch.setattr(local_infra, "collect_host_probe", collect)
    report = local_infra.run("start", root=ROOT, env_path=env_path, report_path=tmp_path / "status.json", command_runner=runner, verify_live=verify)
    assert report["status"] == "verified"
    for _, env in observed:
        assert env["POSTGRES_PASSWORD"] == "strong-existing"
        assert env["DOCKER_CONTEXT"] == "desktop-linux"
    assert "wrong-ambient" not in (tmp_path / "status.json").read_text(encoding="utf-8")


def test_compose_drift_blocks_startup(tmp_path):
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    path = tmp_path / "compose.yaml"
    path.write_text(yaml.safe_dump(compose), encoding="utf-8")
    local_infra.validate_compose(path)
    compose["services"]["postgres"]["image"] = "postgres:latest"
    path.write_text(yaml.safe_dump(compose), encoding="utf-8")
    with pytest.raises(local_infra.InfraError, match="compose_configuration_mismatch"):
        local_infra.validate_compose(path)
    _env(tmp_path)
    report = local_infra.run("start", root=tmp_path, report_path=tmp_path / "status.json",
                             command_runner=lambda *_args, **_kwargs: pytest.fail("invalid mapping must block before Docker"))
    assert report["status"] == "blocked"
    assert report["error"]["code"] == "compose_configuration_mismatch"


def _connection(row):
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *_args): pass
        def execute(self, query):
            assert query.startswith("SELECT ")
            return SimpleNamespace(fetchone=lambda: row)
    return Connection()


def test_verify_accepts_authenticated_database(tmp_path):
    config = local_infra.ensure_env(_env(tmp_path))
    result = local_infra.verify_services(
        config, db_connect=lambda url, **kw: _connection(("harnessarena", "harnessarena", "17.6 (Debian)")))
    assert result["ready"] and result["postgres"] == "authenticated"


def test_verify_rejects_wrong_database(tmp_path):
    config = local_infra.ensure_env(_env(tmp_path))
    result = local_infra.verify_services(
        config, db_connect=lambda url, **kw: _connection(("other", "harnessarena", "17.6")))
    assert not result["ready"] and result["postgres"] == "unavailable"


def test_runtime_inspection_requires_caps_and_loopback_port():
    commands = []
    compose_env = {"DOCKER_CONTEXT": "desktop-linux", "POSTGRES_PASSWORD": "validated"}

    def runner(command, **kwargs):
        commands.append(command)
        assert kwargs["env"] is compose_env
        if command[-2:] == ["-q", "postgres"]:
            output = "a" * 64
        else:
            output = "|".join(json.dumps(value) for value in (
                1_000_000_000, 1024**3, "running", "healthy",
                {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "5432"}]}))
        return SimpleNamespace(returncode=0, stdout=output, stderr="")

    assert local_infra._runtime_caps("docker", ROOT, runner, compose_env)["postgres"]["loopback"]
    assert len(commands) == 2


def test_report_contains_only_safe_fields(tmp_path, monkeypatch):
    env_path = _env(tmp_path)
    monkeypatch.setattr(local_infra, "collect_host_probe", lambda **kwargs: _probe(memory_gib=1))
    monkeypatch.setattr(local_infra, "resolve_docker", lambda *_args, **_kwargs: "docker")
    output = tmp_path / "status.json"
    report = local_infra.run("start", root=ROOT, env_path=env_path, report_path=output, command_runner=lambda *_args, **_kwargs: pytest.fail("startup must be blocked"))
    assert report["status"] == "blocked"
    serialized = output.read_text(encoding="utf-8")
    assert "strong-existing" not in serialized
    assert "DATABASE_URL" not in serialized
