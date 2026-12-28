from __future__ import annotations

import re
from pathlib import Path

from .utils import result

# Whitespace and line breaks are ignored. These are the exact public interfaces
# specified in the project instructions.
EXPECTED = {
    "pagerank_initialize": (
        r"void\s+pagerank_initialize\s*\(\s*const\s+int\s*\*\s*seed_indices\s*,"
        r"\s*int\s+num_seeds\s*,\s*int\s+n\s*,\s*double\s*\*\s*scores\s*,"
        r"\s*double\s*\*\s*p\s*\)\s*;"
    ),
    "pagerank_iteration": (
        r"void\s+pagerank_iteration\s*\(\s*const\s+int\s*\*\s*\*\s*edges\s*,"
        r"\s*const\s+int\s*\*\s*degree\s*,\s*int\s+num_edges\s*,\s*int\s+n\s*,"
        r"\s*const\s+double\s*\*\s*p\s*,\s*const\s+double\s*\*\s*scores\s*,"
        r"\s*double\s+damping\s*,\s*double\s*\*\s*next_scores\s*\)\s*;"
    ),
    "pagerank": (
        r"int\s+pagerank\s*\(\s*const\s+int\s*\*\s*\*\s*edges\s*,"
        r"\s*int\s+num_edges\s*,\s*int\s+n\s*,\s*const\s+int\s*\*\s*seed_indices\s*,"
        r"\s*int\s+num_seeds\s*,\s*double\s+damping\s*,\s*int\s+max_iter\s*,"
        r"\s*double\s*\*\s*scores\s*\)\s*;"
    ),
}


def _remove_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def check_header_signatures(submission_dir: Path) -> dict:
    header = submission_dir / "pagerank.h"
    if not header.is_file():
        return result(False, "pagerank.h is missing.")
    content = _remove_comments(header.read_text(errors="replace"))
    missing = [name for name, pattern in EXPECTED.items()
               if not re.search(pattern, content, flags=re.S)]
    if missing:
        return result(False, "Required declarations do not match the assignment.",
                      "Missing or mismatched declarations: " + ", ".join(missing))
    return result(True, "All three required declarations match.")


def check_function_definitions(submission_dir: Path) -> dict:
    sources = list(submission_dir.rglob("*.c"))
    if not sources:
        return result(False, "No C source files found.")
    combined = _remove_comments("\n".join(p.read_text(errors="replace") for p in sources))
    # Definition check: declaration-like signature followed by an opening brace,
    # rather than a semicolon. The full type check is performed against the header.
    patterns = {
        "pagerank_initialize": r"\bvoid\s+pagerank_initialize\s*\([^;{}]*\)\s*\{",
        "pagerank_iteration": r"\bvoid\s+pagerank_iteration\s*\([^;{}]*\)\s*\{",
        "pagerank": r"\bint\s+pagerank\s*\([^;{}]*\)\s*\{",
    }
    missing = [name for name, pattern in patterns.items()
               if not re.search(pattern, combined, flags=re.S)]
    if missing:
        return result(False, "Required C function definitions were not found.",
                      "Missing definitions: " + ", ".join(missing))
    return result(True, "All three required C function definitions were found.")
