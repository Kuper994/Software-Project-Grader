from __future__ import annotations

import argparse
import json
import tempfile
import uuid
from pathlib import Path

from .archive import extract_and_check, is_buildable, project_files
from .c_checks import check_docker_build, check_extension_import, remove_image
from .python_checks import check_python_syntax
from .signatures import check_function_definitions, check_header_signatures
from .utils import skipped


def _check_c(submission_dir: Path) -> dict:
    if not {"pagerank.c", "pagerank.h"} <= project_files(submission_dir).keys():
        reason = skipped("The C checks require pagerank.c and pagerank.h.")
        return {"header_signatures": reason, "c_definitions": reason}
    header = check_header_signatures(submission_dir)
    definitions = check_function_definitions(submission_dir, header_ok=header["status"] == "passed")
    return {"header_signatures": header, "c_definitions": definitions}


def _check_docker(submission_dir: Path, run_docker: bool) -> dict:
    reason = ""
    if not run_docker:
        reason = "Docker checks disabled."
    elif not is_buildable(submission_dir):
        reason = "The Docker build requires main.py and a nonempty Dockerfile."
    if reason:
        return {"docker_build": skipped(reason), "extension_import": skipped(reason)}

    image_tag = f"pagerank-submission-{uuid.uuid4().hex[:12]}"
    try:
        built, build_result = check_docker_build(submission_dir, image_tag)
        extension = (check_extension_import(image_tag) if built
                     else skipped("Skipped because Docker build failed."))
    finally:
        remove_image(image_tag)
    return {"docker_build": build_result, "extension_import": extension}


def validate_submission(archive_path: Path, run_docker: bool = True, archive_name: str | None = None) -> dict:
    with tempfile.TemporaryDirectory(prefix="pagerank-check-") as temp:
        submission_dir, archive_result = extract_and_check(archive_path, Path(temp), archive_name)
        results = {"archive": archive_result}
        if submission_dir is None:
            return results
        results["python_syntax"] = check_python_syntax(submission_dir)
        results.update(_check_c(submission_dir))
        results.update(_check_docker(submission_dir, run_docker))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a PageRank project TAR archive.")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--archive-name", help="Original filename, if the archive was saved under another name.")
    parser.add_argument("--no-docker", action="store_true",
                        help="Run archive, Python syntax and C signature checks only.")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    results = validate_submission(args.archive, run_docker=not args.no_docker, archive_name=args.archive_name)
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for name, item in results.items():
            print(f"[{item['status'].upper()}] {name}: {item['message']}")
            if item.get("details"):
                print(item["details"])
    return 0 if all(v["status"] in {"passed", "skipped"} for v in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
