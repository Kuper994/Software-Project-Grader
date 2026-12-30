from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

TIMEOUT_CODE = 124
UNAVAILABLE_CODE = 127


def result(ok: bool, message: str, details: str = "") -> dict[str, Any]:
    return {"status": "passed" if ok else "failed", "message": message, "details": details[-12000:]}


def skipped(message: str, details: str = "") -> dict[str, Any]:
    return {"status": "skipped", "message": message, "details": details[-12000:]}


def run_command(command: list[str], cwd: Path | None = None, timeout: float = 60, stdin: str | None = None,
                env: dict[str, str] | None = None) -> tuple[int, str]:
    try:
        completed = subprocess.run(command, cwd=cwd, input=stdin, env=env, text=True, errors="replace",
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=max(timeout, 0.1),
                                   check=False)
        return completed.returncode, completed.stdout
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or ""
        if isinstance(output, bytes):
            output = output.decode(errors="replace")
        return TIMEOUT_CODE, f"Command timed out after {timeout:g} seconds.\n{output}"
    except OSError as exc:
        return UNAVAILABLE_CODE, str(exc)
