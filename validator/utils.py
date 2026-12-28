from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def result(ok: bool, message: str, details: str = "") -> dict[str, Any]:
    return {
        "status": "passed" if ok else "failed",
        "message": message,
        "details": details[-12000:],
    }


def run_command(command: list[str], cwd: Path, timeout: int = 60) -> tuple[int, str]:
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
        return completed.returncode, completed.stdout
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or ""
        if isinstance(output, bytes):
            output = output.decode(errors="replace")
        return 124, f"Command timed out after {timeout} seconds.\n{output}"
    except OSError as exc:
        return 127, str(exc)
