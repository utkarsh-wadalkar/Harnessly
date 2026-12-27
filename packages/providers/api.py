"""Bring-your-own-key API providers over stdlib urllib with an injectable transport.

Decision: `openai_compatible` requires a key unless the base URL host is a
loopback address (localhost, 127.0.0.0/8, ::1), where local servers such as
Ollama commonly need none. Non-loopback hosts must use HTTPS and a key.
"""

from __future__ import annotations

import ipaddress
import json
import os
import threading
import time
import urllib.error
import urllib.request
from typing import Callable, ClassVar, Mapping
from urllib.parse import urlsplit

from .base import (CompletionRequest, CompletionResult, Detection, DetectionStatus,
                   Provider, ProviderError)
from .keys import SecretStr, resolve_key
from .redact import redact

MAX_RESPONSE_BYTES = 4 * 1024 * 1024

# transport(method, url, headers, body, timeout, max_bytes) -> (status, bytes)
Transport = Callable[[str, str, dict, bytes, float, int], tuple[int, bytes]]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_capped(response, deadline: float, max_bytes: int) -> bytes:
    """Read up to max_bytes + 1 in chunks, failing once the request deadline has passed."""
    read = getattr(response, "read1", None) or response.read
    chunks, size = [], 0
    while size <= max_bytes:
        if time.monotonic() >= deadline:
            raise TimeoutError
        data = read(65536)
        if not data:
            break
        chunks.append(data)
        size += len(data)
    return b"".join(chunks)


def _exchange(method, url, headers, body, timeout, max_bytes, deadline):
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, _read_capped(response, deadline, max_bytes)
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            return exc.code, b""
        try:
            data = _read_capped(exc, deadline, max_bytes)
        except TimeoutError:
            raise ProviderError("timeout", "request timed out") from None
        except Exception:
            data = b""
        return exc.code, data
    except TimeoutError:
        raise ProviderError("timeout", "request timed out") from None
    except (urllib.error.URLError, OSError):
        raise ProviderError("provider_error", "transport unavailable") from None


def default_transport(method, url, headers, body, timeout, max_bytes):
    """POST with one deadline for the whole request.

    A socket timeout alone bounds each read, so a server that sends a byte before every
    timeout could hold the caller far past `timeout`. The exchange runs in a worker thread;
    the caller stops waiting at the deadline, and the worker stops at its next read.
    """
    deadline = time.monotonic() + timeout
    box: dict = {}

    def work():
        try:
            box["value"] = _exchange(method, url, headers, body, timeout, max_bytes, deadline)
        except BaseException as exc:  # handed to the caller below
            box["error"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise ProviderError("timeout", "request timed out")
    if "error" in box:
        raise box["error"]
    return box["value"]


def is_loopback(host: str | None) -> bool:
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class ApiProvider(Provider):
    kind: ClassVar[str] = "api"
    key_env: ClassVar[str]
    default_base_url: ClassVar[str]

    def __init__(self, transport: Transport | None = None,
                 environ: Mapping[str, str] | None = None, base_url: str | None = None,
                 key_env: str | None = None, max_bytes: int = MAX_RESPONSE_BYTES):
        self._transport = transport or default_transport
        self._environ = environ
        self._base_url = base_url
        self._key_env = key_env or self.key_env
        self._max_bytes = max_bytes

    # -- configuration ---------------------------------------------------
    def base_url(self) -> str:
        return (self._base_url or self.default_base_url).rstrip("/")

    def key_required(self) -> bool:
        return True

    def _key(self) -> SecretStr | None:
        return resolve_key(self._key_env, self._environ)

    def _check_url(self, url: str) -> None:
        try:
            parts = urlsplit(url)
            host = parts.hostname
        except ValueError:  # for example an unmatched "[" in an IPv6 address
            raise ProviderError("insecure_url", "base URL is not a valid URL") from None
        if parts.scheme == "https" and host:
            return
        if parts.scheme == "http" and is_loopback(host):
            return
        raise ProviderError("insecure_url", "HTTPS required (http allowed only for loopback)")

    def endpoint(self) -> str:
        raise NotImplementedError

    def build_request(self, request: CompletionRequest, key: SecretStr | None) -> tuple[dict, dict]:
        raise NotImplementedError

    def parse(self, data: dict) -> tuple[str, str | None]:
        raise NotImplementedError

    def default_model(self) -> str | None:
        return None

    # -- Provider API ----------------------------------------------------
    def detect(self) -> Detection:
        try:
            self._check_url(self.endpoint())
        except ProviderError:
            return Detection(DetectionStatus.KEY_MISSING, None, "invalid or insecure base URL")
        if self._key() is not None or not self.key_required():
            return Detection(DetectionStatus.KEY_PRESENT, None,
                             "key found (not validated)" if self.key_required() else "no key needed")
        return Detection(DetectionStatus.KEY_MISSING, None,
                         f"set environment variable {self._key_env} (or store it in the OS keyring)")

    def complete(self, request: CompletionRequest) -> CompletionResult:
        url = self.endpoint()
        self._check_url(url)  # first: a bad URL is the problem to report, not a missing key
        key = self._key()
        secrets = (key.get_secret_value(),) if key else ()
        if key is None and self.key_required():
            raise ProviderError("key_missing", f"set {self._key_env}")
        headers, payload = self.build_request(request, key)
        body = json.dumps(payload).encode("utf-8")
        try:
            status, raw = self._transport("POST", url, headers, body, request.timeout, self._max_bytes)
        except ProviderError as exc:
            raise ProviderError(exc.code, exc.message, secrets) from None
        except Exception:
            raise ProviderError("provider_error", "transport failure", secrets) from None
        if 300 <= status < 400:
            raise ProviderError("redirect_refused", "redirects are not followed", secrets)
        if len(raw) > self._max_bytes:
            raise ProviderError("output_too_large", "response exceeded size cap", secrets)
        if status in (401, 403):
            raise ProviderError("auth_failed", f"HTTP {status}", secrets)
        if status >= 400:
            raise ProviderError("provider_error", f"HTTP {status}", secrets)
        try:
            text, model = self.parse(json.loads(raw.decode("utf-8")))
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError("bad_response", "malformed provider response", secrets) from None
        if not isinstance(text, str) or not (model is None or isinstance(model, str)):
            raise ProviderError("bad_response", "malformed provider response", secrets)
        # Only the model the response reports; the requested name is not proof of what ran.
        return CompletionResult(text=redact(text, secrets), provider_id=self.id, model=model or None)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self.id!r})"


class AnthropicProvider(ApiProvider):
    id = "anthropic"
    display_name = "Anthropic API"
    key_env = "ANTHROPIC_API_KEY"
    default_base_url = "https://api.anthropic.com"

    def endpoint(self) -> str:
        return self.base_url() + "/v1/messages"

    def default_model(self) -> str | None:
        return "claude-sonnet-5-5"

    def build_request(self, request, key):
        headers = {"content-type": "application/json", "anthropic-version": "2023-06-01"}
        if key:
            headers["x-api-key"] = key.get_secret_value()
        payload = {"model": request.model or self.default_model(), "max_tokens": request.max_tokens,
                   "messages": [{"role": "user", "content": request.prompt}]}
        if request.system:
            payload["system"] = request.system
        return headers, payload

    def parse(self, data):
        text = "".join(b["text"] for b in data["content"] if b.get("type") == "text")
        return text, data.get("model")


class OpenAIProvider(ApiProvider):
    id = "openai"
    display_name = "OpenAI API"
    key_env = "OPENAI_API_KEY"
    default_base_url = "https://api.openai.com/v1"

    def endpoint(self) -> str:
        return self.base_url() + "/chat/completions"

    def default_model(self) -> str | None:
        return "gpt-4o-mini"

    def build_request(self, request, key):
        headers = {"content-type": "application/json"}
        if key:
            headers["authorization"] = "Bearer " + key.get_secret_value()
        messages = []
        if request.system:
            messages.append({"role": "system", "content": request.system})
        messages.append({"role": "user", "content": request.prompt})
        payload = {"model": request.model or self.default_model(), "messages": messages,
                   "max_completion_tokens": request.max_tokens}
        return headers, payload

    def parse(self, data):
        return data["choices"][0]["message"]["content"], data.get("model")


class OpenAICompatibleProvider(OpenAIProvider):
    id = "openai_compatible"
    display_name = "OpenAI-compatible API"
    key_env = "OPENAI_COMPATIBLE_API_KEY"
    default_base_url = "http://localhost:11434/v1"
    base_url_env = "OPENAI_COMPATIBLE_BASE_URL"

    def base_url(self) -> str:
        env = os.environ if self._environ is None else self._environ
        return (self._base_url or env.get(self.base_url_env) or self.default_base_url).rstrip("/")

    def key_required(self) -> bool:
        try:
            return not is_loopback(urlsplit(self.base_url()).hostname)
        except ValueError:
            return True

    def default_model(self) -> str | None:
        return None

    def build_request(self, request, key):
        if not request.model:
            raise ProviderError("invalid_config", "model is required for openai_compatible")
        headers, payload = super().build_request(request, key)
        # Compatible servers (Ollama, vLLM, llama.cpp) honour max_tokens; not all know the newer name.
        payload["max_tokens"] = payload.pop("max_completion_tokens")
        return headers, payload
