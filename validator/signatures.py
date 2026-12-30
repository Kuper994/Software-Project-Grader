"""Check the C interface from section 3.1 with a compiler. Student code is never executed."""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import sys
import sysconfig
import tempfile
from pathlib import Path

from .utils import TIMEOUT_CODE, result, run_command, skipped

# The compiler checks C types, so parameter names, typedefs and formatting are free.
PROTOTYPES = {
    "pagerank_initialize": ("void", "const int *, int, int, double *, double *"),
    "pagerank_iteration": ("void", "const int **, const int *, int, int, const double *, const double *, "
                                   "double, double *"),
    "pagerank": ("int", "const int **, int, int, const int *, int, double, int, double *"),
}
COMPILE_SECONDS = 10
# The same two groups as the course grader's Tests 2.1 and 2.2. Each driver is only linked, never run.
GROUPS = {
    ("pagerank_initialize", "pagerank_iteration"):
        "int main(void) { pagerank_initialize(0, 0, 0, 0, 0); pagerank_iteration(0, 0, 0, 0, 0, 0, 0.0, 0); }\n",
    ("pagerank",): "int main(void) { return pagerank(0, 0, 0, 0, 0, 0.0, 0, 0); }\n",
}


def _declarations(names=tuple(PROTOTYPES)) -> str:
    return "".join(f"{PROTOTYPES[n][0]} {n}({PROTOTYPES[n][1]});\n" for n in names)


def _includes(src: Path) -> list[str]:
    flags = ["-iquote", str(src), "-I", sysconfig.get_path("include")]
    spec = importlib.util.find_spec("numpy")
    if spec and spec.origin:
        numpy = Path(spec.origin).parent
        flags += ["-I", str(numpy / "_core/include"), "-I", str(numpy / "core/include")]
    return flags


def _compile(args: list[str], cwd: Path, stdin: str | None = None) -> tuple[int, str]:
    compiler = shutil.which("cc") or shutil.which("gcc") or "cc"
    env = {**os.environ, "LC_ALL": "C"}
    return run_command([compiler, *args], cwd=cwd, timeout=COMPILE_SECONDS, stdin=stdin, env=env)


def _compiler_message(name: str, output: str) -> str:
    quoted = rf"['‘`]{name}['’]"
    if re.search(quoted + r" undeclared|undeclared identifier " + quoted, output):
        return f"Missing declaration for {name} in pagerank.h."
    if re.search(r"conflicting types for " + quoted, output):
        returns, params = PROTOTYPES[name]
        detail = re.search(rf"(?:declaration|definition) of '{name}' with type '([^']+)'", output)
        actual = re.fullmatch(r"(\w+)\((.*)\)", detail[1]) if detail else None
        if actual and actual[1] == returns:
            received, required = [t.strip() for t in actual[2].split(",")], params.split(", ")
            if len(received) == len(required):
                for index, (got, want) in enumerate(zip(received, required), 1):
                    if got != want:
                        return f"Incorrect signature for {name}. Parameter {index} must be {want}, received {got}."
        return f"Incorrect signature for {name}. Expected {returns} {name}({params})."
    return f"Could not check {name}. Make sure pagerank.h compiles."


def check_header_signatures(submission_dir: Path) -> dict:
    src = submission_dir.resolve()
    command = [*_includes(src), "-fsyntax-only", "-x", "c", "-"]
    errors, logs = [], []
    with tempfile.TemporaryDirectory(prefix="pagerank-c-") as tmp:
        for name in PROTOTYPES:
            # Require the name first, then redeclare it with the exact required types.
            probe = f'#include "pagerank.h"\n_Static_assert(sizeof(&{name}) > 0, "{name}");\n' + _declarations([name])
            code, output = _compile([*command, "-std=gnu11", "-Wstrict-prototypes"], Path(tmp), probe)
            if not code and "-Wstrict-prototypes" in output:
                code, output = _compile([*command, "-std=gnu2x"], Path(tmp), probe)
            if code == TIMEOUT_CODE:
                return result(False, f"C header check exceeded {COMPILE_SECONDS} seconds.", output)
            if code:
                errors.append(_compiler_message(name, output))
                logs.append(output)
    if errors:
        return result(False, "Required declarations do not match the assignment.", "\n".join(errors + logs))
    return result(True, "All three required declarations match.")


def _undefined(output: str) -> bool:
    return bool(re.search(r"undefined reference to|undefined symbol", output, re.IGNORECASE))


def _missing(output: str) -> list[str]:
    return [name for name in PROTOTYPES
            if re.search(rf"undefined reference to ['‘`]{name}['’]|(?:\"|\s)_{name}(?:\"|,)", output)]


def _link(src: Path, names: tuple[str, ...]) -> tuple[int, str]:
    gc = ["-Wl,-dead_strip"] if sys.platform == "darwin" else ["-Wl,--gc-sections"]
    with tempfile.TemporaryDirectory(prefix="pagerank-c-") as tmp:
        work = Path(tmp)
        (work / "required.h").write_text(_declarations(names))
        (work / "driver.c").write_text(GROUPS[names])
        # Force the required prototypes onto the definitions, even if a source omits pagerank.h.
        command = ["-std=gnu11", *_includes(src), "-include", "required.h", "-ffunction-sections",
                   "-fdata-sections", *gc, "driver.c", str(src / "pagerank.c"), "-o", "check"]
        code, output = _compile([*command, "-lm"], work)
        if code and _undefined(output):
            # Additional C sources are allowed by the assignment.
            extra = [str(p) for p in sorted(src.rglob("*.c")) if p.is_file() and p != src / "pagerank.c"]
            if extra:
                code, output = _compile([*command, *extra, "-lm"], work)
    return code, output


def check_function_definitions(submission_dir: Path, header_ok: bool = True) -> dict:
    src = submission_dir.resolve()
    for names in GROUPS:
        code, output = _link(src, names)
        if code:
            break
    else:
        return result(True, "All three required C function definitions were found.")
    if code == TIMEOUT_CODE:
        return result(False, f"C compilation exceeded {COMPILE_SECONDS} seconds.", output)
    if not header_ok:
        return skipped("Skipped because the C header declarations are invalid.", output)
    missing = _missing(output)
    if missing:
        return result(False, "Required C function definitions were not found.",
                      "Missing definitions: " + ", ".join(missing) + "\n" + output)
    conflicts = [_compiler_message(n, output) for n in names
                 if re.search(rf"conflicting types for ['‘`]{n}['’]", output)]
    if conflicts:
        return result(False, "C function definitions do not match the assignment.", "\n".join([*conflicts, output]))
    return result(False, "Could not compile or link the C code. Check pagerank.h, pagerank.c and their dependencies.",
                  output)


def check_c(submission_dir: Path) -> dict:
    header = check_header_signatures(submission_dir)
    definitions = check_function_definitions(submission_dir, header_ok=header["status"] == "passed")
    return {"header_signatures": header, "c_definitions": definitions}
