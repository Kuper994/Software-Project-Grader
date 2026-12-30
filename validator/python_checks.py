from __future__ import annotations

from pathlib import Path

from .utils import result, skipped


def check_python_syntax(submission_dir: Path) -> dict:
    python_files = sorted(p for p in submission_dir.rglob("*.py") if p.is_file())
    if not python_files:
        return skipped("No Python files found.")
    errors = []
    for path in python_files:
        relative = path.relative_to(submission_dir).as_posix()
        try:
            # compile() also checks encoding declarations and writes no __pycache__.
            compile(path.read_bytes(), relative, "exec", dont_inherit=True)
        except SyntaxError as exc:
            line = f", line {exc.lineno}" if exc.lineno else ""
            errors.append(f"Python syntax error in {relative}{line}: {exc.msg}")
        except (ValueError, OverflowError, RecursionError) as exc:
            errors.append(f"Could not compile {relative}: {exc}")
    message = "Python syntax errors found." if errors else "Python syntax check passed."
    return result(not errors, message, "\n".join(errors))
