"""Secret redaction applied to every error message, log line and report."""

from __future__ import annotations

import re
from typing import Iterable

REPLACEMENT = "[REDACTED]"

_PATTERNS = [
    re.compile(r"(?<![A-Za-z0-9_])sk-ant-[A-Za-z0-9_\-]{4,}"),
    re.compile(r"(?<![A-Za-z0-9_])sk-[A-Za-z0-9_\-]{4,}"),
    re.compile(r"(?i)bearer\s+[^\s\"',;]+"),
    re.compile(r"(?i)(x-api-key|api[_-]?key|authorization)(\s*[\"']?\s*[:=]\s*[\"']?)[^\s\"',;}]+"),
]


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    """Remove known secret values first, then generic key-shaped patterns."""
    out = str(text)
    for secret in sorted({s for s in secrets if s}, key=len, reverse=True):
        out = out.replace(secret, REPLACEMENT)
    out = _PATTERNS[0].sub(REPLACEMENT, out)
    out = _PATTERNS[1].sub(REPLACEMENT, out)
    out = _PATTERNS[2].sub("Bearer " + REPLACEMENT, out)
    out = _PATTERNS[3].sub(lambda m: m.group(1) + m.group(2) + REPLACEMENT, out)
    return out
