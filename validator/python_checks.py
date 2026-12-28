from __future__ import annotations

import py_compile
from pathlib import Path

from .utils import result


def check_python_syntax(submission_dir: Path) -> dict:
    python_files = list(submission_dir.rglob("*.py"))
    if not python_files:
        return result(False, "No Python files found.")
    errors = []
    for path in python_files:
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(str(exc))
    return result(not errors, "Python syntax check passed." if not errors else "Python syntax errors found.",
                  "\n".join(errors))
