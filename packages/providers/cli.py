"""CLI providers: run the official CLI on the sign-in it already holds.

This module never reads, opens, copies or logs any credential file. Sign-in is
detected only through the CLI's own status command (exit code / classified
stdout); raw status output is discarded because it may contain account details.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import threading
from typing import ClassVar, Mapping, Sequence

from .base import (CompletionRequest, CompletionResult, Detection, DetectionStatus,
                   Provider, ProviderError)
from .redact import redact

MAX_OUTPUT_BYTES = 1024 * 1024
DETECT_TIMEOUT = 20.0


class _Capped:
    """Result of a bounded subprocess run."""

    def __init__(self, returncode: int | None, stdout: bytes, truncated: bool, timed_out: bool):
        self.returncode = returncode
        self.stdout = stdout
        self.truncated = truncated
        self.timed_out = timed_out


def run_capped(argv: Sequence[str], timeout: float, max_bytes: int,
               env: Mapping[str, str]) -> _Capped:
    """Run argv (no shell), stdin closed, neutral cwd, stdout capped, stderr discarded."""
    with tempfile.TemporaryDirectory(prefix="harnessly-cwd-") as cwd:
        proc = subprocess.Popen(list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, cwd=cwd, env=dict(env), shell=False)
        chunks: list[bytes] = []
        state = {"size": 0, "truncated": False}

        def pump() -> None:
            assert proc.stdout is not None
            while True:
                data = proc.stdout.read(65536)
                if not data:
                    return
                if state["size"] + len(data) > max_bytes:
                    state["truncated"] = True
                    proc.kill()
                    return
                chunks.append(data)
                state["size"] += len(data)

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
        proc.wait()
        reader.join(5)
        if proc.stdout:
            proc.stdout.close()
        return _Capped(proc.returncode, b"".join(chunks), state["truncated"], timed_out)


class CliProvider(Provider):
    kind: ClassVar[str] = "cli"
    executable: ClassVar[str]
    status_args: ClassVar[tuple[str, ...]]
    login_args: ClassVar[tuple[str, ...]]

    def __init__(self, executable_path: str | None = None, search_path: str | None = None,
                 env: Mapping[str, str] | None = None, timeout: float | None = None,
                 max_output_bytes: int = MAX_OUTPUT_BYTES):
        self._executable_path = executable_path
        self._search_path = search_path
        self._env = env
        self._timeout = timeout
        self._max_output_bytes = max_output_bytes

    @property
    def login_command(self) -> str:
        return " ".join((self.executable, *self.login_args))

    def _locate(self) -> str | None:
        if self._executable_path:
            return self._executable_path if os.access(self._executable_path, os.X_OK) else None
        return shutil.which(self.executable, path=self._search_path)

    def _environment(self) -> dict[str, str]:
        # A copy of the inherited environment; no keys are added.
        return dict(os.environ if self._env is None else self._env)

    def _run(self, exe: str, args: Sequence[str], timeout: float) -> _Capped:
        try:
            return run_capped([exe, *args], timeout, self._max_output_bytes, self._environment())
        except OSError:
            raise ProviderError("provider_error", "could not start " + self.executable) from None

    def _signed_in(self, result: _Capped) -> bool:
        return result.returncode == 0

    def build_args(self, request: CompletionRequest) -> list[str]:
        raise NotImplementedError

    @staticmethod
    def _prompt(request: CompletionRequest) -> str:
        text = f"{request.system}\n\n{request.prompt}" if request.system else request.prompt
        # A leading dash would be parsed as a CLI flag.
        return "\n" + text if text.startswith("-") else text

    def detect(self) -> Detection:
        exe = self._locate()
        if exe is None:
            return Detection(DetectionStatus.NOT_INSTALLED, None,
                             f"{self.executable} not found on PATH")
        try:
            result = self._run(exe, self.status_args, self._timeout or DETECT_TIMEOUT)
        except ProviderError:
            return Detection(DetectionStatus.NOT_SIGNED_IN, self.login_command,
                             "sign-in status could not be determined")
        if not result.timed_out and not result.truncated and self._signed_in(result):
            return Detection(DetectionStatus.SIGNED_IN, None, "signed in")
        return Detection(DetectionStatus.NOT_SIGNED_IN, self.login_command,
                         f"not signed in; run: {self.login_command}")

    def complete(self, request: CompletionRequest) -> CompletionResult:
        exe = self._locate()
        if exe is None:
            raise ProviderError("not_installed", f"{self.executable} not found on PATH")
        result = self._run(exe, self.build_args(request), self._timeout or request.timeout)
        if result.timed_out:
            raise ProviderError("timeout", f"{self.executable} timed out")
        if result.truncated:
            raise ProviderError("output_too_large", "output exceeded size cap")
        if result.returncode != 0:
            raise ProviderError("provider_error", f"{self.executable} exited with status {result.returncode}")
        text = result.stdout.decode("utf-8", errors="replace").strip()
        if not text:
            raise ProviderError("bad_response", "empty output")
        return CompletionResult(text=redact(text), provider_id=self.id, model=request.model)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self.id!r})"


class ClaudeCodeProvider(CliProvider):
    id = "claude_code"
    display_name = "Claude Code"
    executable = "claude"
    status_args = ("auth", "status")
    login_args = ("auth", "login")

    def build_args(self, request: CompletionRequest) -> list[str]:
        args = ["-p"]
        if request.model:
            args += ["--model", request.model]
        return args + [self._prompt(request)]


class CodexProvider(CliProvider):
    id = "codex"
    display_name = "Codex"
    executable = "codex"
    status_args = ("login", "status")
    login_args = ("login",)

    def build_args(self, request: CompletionRequest) -> list[str]:
        args = ["exec"]
        if request.model:
            args += ["--model", request.model]
        return args + [self._prompt(request)]


class OpenCodeProvider(CliProvider):
    id = "opencode"
    display_name = "OpenCode"
    executable = "opencode"
    status_args = ("auth", "list")
    login_args = ("auth", "login")

    def _signed_in(self, result: _Capped) -> bool:
        # `auth list` may exit 0 with no credentials; look for a credential count.
        if result.returncode != 0:
            return False
        text = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout.decode("utf-8", errors="replace"))
        match = re.search(r"(\d+)\s+credentials?", text, re.IGNORECASE)
        if match:
            return int(match.group(1)) > 0
        return bool(text.strip())

    def build_args(self, request: CompletionRequest) -> list[str]:
        args = ["run"]
        if request.model:
            args += ["--model", request.model]
        return args + [self._prompt(request)]
