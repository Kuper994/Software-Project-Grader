"""Docker build and extension checks, aligned with Test 1.2 of the course grader."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .utils import TIMEOUT_CODE, result, run_command

BUILD_SECONDS = 900
IMPORT_SECONDS = 20
# Same sandbox limits as the course grader's student containers.
LIMITS = ["--cpus", "1", "--memory", "512m", "--pids-limit", "256", "--security-opt=no-new-privileges",
          "--cap-drop", "ALL", "--read-only", "--tmpfs", "/tmp:size=100m"]

# Runs inside the student's image. Explicit checks work even under python -O.
PROBE = """
import importlib.machinery
import sys
import pagerankmodule

if not isinstance(pagerankmodule.__spec__.loader, importlib.machinery.ExtensionFileLoader):
    sys.exit(21)
if not callable(getattr(pagerankmodule, 'pagerank', None)):
    sys.exit(22)
print('PAGERANK_EXTENSION_OK')
"""


def check_docker_build(submission_dir: Path, image_tag: str, timeout: int = BUILD_SECONDS) -> tuple[bool, dict]:
    code, output = run_command(["docker", "build", "--force-rm", "-t", image_tag, "."], cwd=submission_dir,
                               timeout=timeout)
    if code == 0:
        return True, result(True, "Student Docker image built successfully.", output)
    if code == TIMEOUT_CODE:
        return False, result(False, f"Docker build exceeded {timeout} seconds.", output)
    return False, result(False, "Docker build failed. Check your Dockerfile, dependencies and C compilation.", output)


def _interpreters(image_tag: str, timeout: int) -> list[str]:
    """Prefer the interpreter used by the image, including explicit venv paths."""
    code, output = run_command(["docker", "image", "inspect", "--format", "{{json .Config}}", image_tag],
                               timeout=timeout)
    try:
        settings = (json.loads(output) or {}) if code == 0 else {}
    except json.JSONDecodeError:
        settings = {}
    candidates = []
    for command in (settings.get("Entrypoint"), settings.get("Cmd")):
        if command and re.fullmatch(r"python(?:\d+(?:\.\d+)?)?", Path(command[0]).name):
            candidates.append(command[0])
    for var in settings.get("Env") or []:
        if var.startswith("VIRTUAL_ENV=/"):
            candidates.append(var.split("=", 1)[1] + "/bin/python")
    return list(dict.fromkeys([*candidates, "python", "python3"]))


def check_extension_import(image_tag: str, timeout: int = IMPORT_SECONDS) -> dict:
    # Override the student's entrypoint so main.py is not run (it requires the course SQL database).
    interpreters = _interpreters(image_tag, timeout)
    deadline = time.monotonic() + timeout
    name = image_tag + "-import"
    output = ""
    for interpreter in interpreters:
        command = ["docker", "run", "--rm", "--name", name, "--network", "none", *LIMITS,
                   "--entrypoint", interpreter, image_tag, "-c", PROBE]
        code, output = run_command(command, timeout=deadline - time.monotonic())
        if code in (126, 127):
            continue
        if code == TIMEOUT_CODE:
            run_command(["docker", "rm", "-f", name], timeout=10)
            return result(False, f"Importing pagerankmodule exceeded {timeout} seconds.", output)
        if code == 21:
            return result(False, "pagerankmodule must be a compiled Python extension.", output)
        if code == 22:
            return result(False, "The extension must expose a callable pagerankmodule.pagerank.", output)
        if code != 0 or "PAGERANK_EXTENSION_OK" not in output.splitlines():
            return result(False, "Could not import pagerankmodule. Check the module name and dependencies.", output)
        return result(True, "pagerankmodule imports and exposes pagerank.", output)
    return result(False, "Could not start a Python interpreter in the built image.", output)


def remove_image(image_tag: str) -> None:
    run_command(["docker", "image", "rm", "-f", image_tag], timeout=30)
