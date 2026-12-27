"""Choose and check the model connection: python -m scripts.provider {list,connect,test,use}."""

from __future__ import annotations

import argparse
import getpass
import sys

from packages import providers
from packages.connection import Connection
from packages.connection.config import ConfigError, load_config, save_config
from packages.providers import DetectionStatus, ProviderError, redact, registry
from packages.providers.keys import store_key

STATUS_TEXT = {
    DetectionStatus.SIGNED_IN: "installed and signed in",
    DetectionStatus.NOT_SIGNED_IN: "not signed in",
    DetectionStatus.NOT_INSTALLED: "not installed",
    DetectionStatus.KEY_MISSING: "key missing",
    DetectionStatus.KEY_PRESENT: "key present",
}
TEST_PROMPT = "Reply with the single word: ok"


def _out(text: str = "") -> None:
    print(redact(text))


def _err(text: str) -> None:
    print(redact(text), file=sys.stderr)


def _chosen() -> dict | None:
    try:
        return load_config()
    except ConfigError:
        return None


def _get(provider_id: str):
    try:
        return providers.get(provider_id)
    except registry.UnknownProviderError:
        known = ", ".join(p.id for p in providers.list_providers())
        _err(f"unknown provider: {provider_id}. Choose one of: {known}")
        return None


def _status(detection) -> str:
    """Status text; a missing key also names the safe reason, such as an invalid base URL."""
    text = STATUS_TEXT[detection.status]
    if detection.status is DetectionStatus.KEY_MISSING and detection.detail:
        text += f": {detection.detail}"
    return text


def _hints(provider, detection) -> list[str]:
    lines = []
    if detection.status is DetectionStatus.NOT_INSTALLED and getattr(provider, "install_hint", ""):
        lines.append(f"  install: {provider.install_hint}")
        lines.append(f"  then sign in: {provider.login_command}")
    elif detection.status is DetectionStatus.NOT_SIGNED_IN and detection.login_command:
        lines.append(f"  sign in: {detection.login_command}")
    return lines


def cmd_list(_args) -> int:
    chosen = _chosen()
    for p in providers.list_providers():
        d = p.detect()
        mark = "*" if chosen and chosen["provider"] == p.id else " "
        _out(f"{mark} {p.id:<18} {p.kind:<4} {_status(d)}"
             + ("" if p.enforces_max_tokens else "  (cannot limit output tokens)"))
    if chosen:
        _out(f"chosen: {chosen['provider']}" + (f" (model {chosen['model']})" if chosen["model"] else ""))
    else:
        _out("chosen: none. Run: python -m scripts.provider use <provider>")
    return 0


def cmd_connect(args) -> int:
    p = _get(args.provider)
    if p is None:
        return 1
    if p.kind == "cli":
        d = p.detect()
        if d.status is DetectionStatus.SIGNED_IN:
            _out(f"{p.display_name}: installed and signed in.")
            return 0
        _err(f"{p.display_name}: {STATUS_TEXT[d.status]}.")
        for line in _hints(p, d):
            _err(line)
        return 1
    env_var = p._key_env
    if sys.stdin.isatty():
        key = getpass.getpass(f"{p.display_name} key (hidden): ")
    else:
        key = sys.stdin.read()
    key = key.strip()
    if not key:
        _err("no key given; nothing stored")
        return 1
    try:
        store_key(env_var, key)
    except RuntimeError:
        _err("no OS credential store available; install keyring or set "
             f"{env_var} in your shell instead. Nothing stored.")
        return 1
    _out(f"Key stored in the OS credential store for {p.display_name}.")
    return 0


def cmd_test(args) -> int:
    p = _get(args.provider)
    if p is None:
        return 1
    model = args.model
    if model is None:
        chosen = _chosen()
        if chosen and chosen["provider"] == p.id:
            model = chosen["model"]
    d = p.detect()  # early exit: do not call complete when it cannot work
    if d.status in (DetectionStatus.NOT_SIGNED_IN, DetectionStatus.NOT_INSTALLED,
                    DetectionStatus.KEY_MISSING):
        code = {DetectionStatus.NOT_SIGNED_IN: "not_signed_in",
                DetectionStatus.NOT_INSTALLED: "not_installed",
                DetectionStatus.KEY_MISSING: "key_missing"}[d.status]
        _err(f"{p.id}: {code}" + (f" ({d.detail})" if d.status is DetectionStatus.KEY_MISSING
                                   and d.detail else ""))
        for line in _hints(p, d):
            _err(line)
        return 1
    try:
        result = Connection(p, model).complete(TEST_PROMPT, max_tokens=16, timeout=60)
    except ProviderError as error:
        _err(f"{p.id}: failed ({error.code})")
        if error.code in ("not_installed", "not_signed_in", "key_missing"):
            _err(f"  check: python -m scripts.provider connect {p.id}")
        return 1
    _out(f"{p.id}: ok" + (f" (model {result.model})" if result.model else " (model not reported)"))
    return 0


def cmd_use(args) -> int:
    p = _get(args.provider)
    if p is None:
        return 1
    if args.model is not None and not args.model.strip():
        args.model = None  # an empty --model means no model, not a model named ""
    if args.model is None and p.kind == "api" and p.default_model() is None:
        _err(f"{p.id} needs a model: add --model NAME")
        return 1
    path = save_config(p.id, args.model)
    _out(f"Using {p.id}" + (f" with model {args.model}" if args.model else "") + f". Saved to {path}")
    d = p.detect()
    if d.status in (DetectionStatus.SIGNED_IN, DetectionStatus.KEY_PRESENT):
        return 0
    _err(f"Note: {STATUS_TEXT[d.status]}. Run: python -m scripts.provider connect {p.id}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m scripts.provider",
                                     description="Choose and check your model connection.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="show providers, status and the chosen one").set_defaults(run=cmd_list)
    for name, fn, helptext in (("connect", cmd_connect, "check a CLI sign-in or store an API key"),
                               ("test", cmd_test, "run one tiny completion"),
                               ("use", cmd_use, "choose provider and model")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("provider")
        if name != "connect":
            s.add_argument("--model")
        s.set_defaults(run=fn)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
