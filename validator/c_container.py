"""Run the C checks in a disposable course container, like the course grader's Group 2."""

from __future__ import annotations

import json
import resource
import subprocess
import sys
import tarfile
import tempfile
import uuid
from pathlib import Path

from .c_checks import LIMITS
from .signatures import check_c
from .utils import result, run_command

PACKAGE = Path(__file__).resolve().parent
KEYS = ("header_signatures", "c_definitions")
CONTAINER_SECONDS = 90
ENTRY = "import sys; sys.path.insert(0, '.'); from validator.c_container import main; main()"


def check_c_in_container(submission_dir: Path, image: str) -> dict:
    name = f"pagerank-c-{uuid.uuid4().hex}"
    # Sources travel over stdin because the Docker daemon cannot see this process's temp directory.
    command = ["docker", "run", "--rm", "--name", name, "--network", "none", *LIMITS, "--pull=never",
               "--user", "1000:1000", "--tmpfs", "/work:exec,mode=1777,size=160m", "--workdir", "/work", "-i",
               "--entrypoint", "sh", image, "-ec", 'tar -xf - && exec python -I -c "$1"', "sh", ENTRY]
    try:
        with tempfile.TemporaryFile() as stream:
            with tarfile.open(fileobj=stream, mode="w") as packet:
                for module in sorted(PACKAGE.glob("*.py")):
                    packet.add(module, arcname=f"validator/{module.name}")
                packet.add(submission_dir, arcname="src")
            stream.seek(0)
            proc = subprocess.run(command, stdin=stream, capture_output=True, timeout=CONTAINER_SECONDS, check=True)
        results = json.loads(proc.stdout)
        if not isinstance(results, dict) or set(results) != set(KEYS) or not all(
                isinstance(results[k], dict) and results[k].get("status") in ("passed", "failed", "skipped")
                for k in KEYS):
            raise ValueError("Invalid C check report")
        return {k: results[k] for k in KEYS}
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as exc:
        if isinstance(exc, subprocess.TimeoutExpired):
            run_command(["docker", "rm", "-f", name], timeout=10)
        details = (getattr(exc, "stderr", None) or b"").decode(errors="replace") or str(exc)
        return {k: result(False, "The C checks could not run in the course environment.", details) for k in KEYS}


def main() -> None:
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 * 1024**2, 8 * 1024**2))
    print(json.dumps(check_c(Path("src"))))
