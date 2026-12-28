from __future__ import annotations

from pathlib import Path

from .utils import result, run_command


def check_docker_build(submission_dir: Path, image_tag: str, timeout: int = 180) -> tuple[bool, dict]:
    code, output = run_command(
        ["docker", "build", "--pull", "-t", image_tag, "."],
        cwd=submission_dir,
        timeout=timeout,
    )
    return code == 0, result(code == 0,
                             "Student Docker image built successfully." if code == 0
                             else "Docker build failed.",
                             output)


def check_extension_import(image_tag: str, timeout: int = 20) -> dict:
    # Override the student's normal entrypoint so main.py is not run (it requires
    # the course SQL database). This only checks whether the extension imports.
    import_cmd = [
        "docker", "run", "--rm", "--network", "none",
        "--entrypoint", "python", image_tag, "-c",
        "import pagerankmodule; assert callable(pagerankmodule.pagerank)",
    ]
    code, output = run_command(import_cmd, cwd=Path.cwd(), timeout=timeout)
    return result(code == 0,
                  "pagerankmodule imports and exposes pagerank." if code == 0
                  else "Could not import pagerankmodule or find pagerank().",
                  output)
