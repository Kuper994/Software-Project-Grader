from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import uuid
from pathlib import Path

from .archive import extract_and_check
from .python_checks import check_python_syntax
from .signatures import check_header_signatures, check_function_definitions
from .c_checks import check_docker_build, check_extension_import


def validate_submission(archive_path: Path, run_docker: bool = True) -> dict:
    results = {}
    with tempfile.TemporaryDirectory(prefix="pagerank-check-") as temp:
        work_dir = Path(temp)
        submission_dir, archive_result = extract_and_check(archive_path, work_dir)
        results["archive"] = archive_result
        if submission_dir is None:
            return results

        results["python_syntax"] = check_python_syntax(submission_dir)
        results["header_signatures"] = check_header_signatures(submission_dir)
        results["c_definitions"] = check_function_definitions(submission_dir)

        if run_docker:
            image_tag = f"pagerank-submission-{uuid.uuid4().hex[:12]}"
            built, build_result = check_docker_build(submission_dir, image_tag)
            results["docker_build"] = build_result
            if built:
                results["extension_import"] = check_extension_import(image_tag)
                # Best-effort cleanup; runner itself is disposable.
                import subprocess
                subprocess.run(["docker", "image", "rm", "-f", image_tag],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                results["extension_import"] = {
                    "status": "skipped",
                    "message": "Skipped because Docker build failed.",
                    "details": "",
                }
        else:
            results["docker_build"] = {
                "status": "skipped", "message": "Docker checks disabled.", "details": ""
            }
            results["extension_import"] = {
                "status": "skipped", "message": "Docker checks disabled.", "details": ""
            }
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a PageRank project TAR archive.")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--no-docker", action="store_true",
                        help="Run archive, Python syntax and C signature checks only.")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    results = validate_submission(args.archive, run_docker=not args.no_docker)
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
