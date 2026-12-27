"""Fake CLI executables for provider tests: a POSIX sh script, plus a .cmd launcher on Windows.

On Windows, npm installs CLIs as .cmd shims; the launcher makes the provider find and start the
fake the same way. The script body still needs a POSIX sh (Git for Windows ships one).
"""

import os
import shutil
import stat
import sys

import pytest

# Resolved once, before tests narrow PATH.
WINDOWS = sys.platform == "win32"
SH = shutil.which("sh") if WINDOWS else "/bin/sh"


def write_fake_cli(directory, name, body):
    """Write executable `name` in `directory` that runs the sh `body`; return its path."""
    script = directory / (name + ".sh" if WINDOWS else name)
    script.write_text("#!/bin/sh\n" + body + "\n", newline="\n")
    if not WINDOWS:
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        return script
    if SH is None:
        pytest.skip("fake CLIs need a POSIX sh on Windows (Git for Windows provides one)")
    launcher = directory / (name + ".cmd")
    launcher.write_text(f'@"{os.path.normpath(SH)}" "%~dp0{name}.sh" %*\r\n', newline="")
    return launcher
