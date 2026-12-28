from __future__ import annotations

import re
import tarfile
from pathlib import Path, PurePosixPath

from .utils import result

REQUIRED_FILES = {
    "main.py",
    "requirements.txt",
    "Dockerfile",
    "README.md",
    "pagerank.c",
    "pagerank.h",
}
MAX_MEMBERS = 500
MAX_UNPACKED_BYTES = 100 * 1024 * 1024
STUDENT_DIR = re.compile(r"^\d{9} \d{9}$")


def extract_and_check(archive_path: Path, work_dir: Path) -> tuple[Path | None, dict]:
    try:
        with tarfile.open(archive_path, mode="r:*") as archive:
            members = archive.getmembers()
            if len(members) > MAX_MEMBERS:
                return None, result(False, "Archive contains too many entries.")
            total_size = 0
            for member in members:
                name = PurePosixPath(member.name)
                if name.is_absolute() or ".." in name.parts:
                    return None, result(False, "Archive contains an unsafe path.", member.name)
                if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                    return None, result(False, "Archive contains a link or special file.", member.name)
                total_size += member.size
                if total_size > MAX_UNPACKED_BYTES:
                    return None, result(False, "Unpacked archive exceeds 100 MB.")
            archive.extractall(work_dir, members=members, filter="data")

        top_level = [p for p in work_dir.iterdir()]
        dirs = [p for p in top_level if p.is_dir()]
        if len(dirs) != 1 or len(top_level) != 1:
            return None, result(
                False,
                "Archive must contain exactly one top-level student directory.",
                "Expected a folder named '<student_id1> <student_id2>'.",
            )
        submission_dir = dirs[0]
        if not STUDENT_DIR.fullmatch(submission_dir.name):
            return None, result(
                False,
                "Student directory name is invalid.",
                "Expected two 9-digit IDs separated by one space.",
            )
        missing = sorted(name for name in REQUIRED_FILES if not (submission_dir / name).is_file())
        if missing:
            return submission_dir, result(False, "Required files are missing.", ", ".join(missing))
        return submission_dir, result(True, "TAR extracted and required files found.")
    except (tarfile.TarError, OSError, ValueError) as exc:
        return None, result(False, "Could not open or extract TAR archive.", str(exc))
