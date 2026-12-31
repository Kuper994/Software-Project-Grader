"""Archive and required-file checks, aligned with Test 1.1 of the course grader."""

from __future__ import annotations

import re
import shutil
import stat
import tarfile
from pathlib import Path, PurePosixPath, PureWindowsPath

from .utils import result

NO_PARTNER_ID = "111111111"
REQUIRED_FILES = ("main.py", "requirements.txt", "Dockerfile", "README.md", "pagerank.c", "pagerank.h", "setup.py")
NONEMPTY_FILES = ("Dockerfile", "pagerank.c", "pagerank.h")
BUILD_FILES = ("main.py", "Dockerfile")
MAX_MEMBERS = 500
MAX_UNPACKED_BYTES = 100 * 1024 * 1024
METADATA = {"__MACOSX", ".DS_Store", "Thumbs.db"}
NAME_RULE = ("Name the archive <student_id1>_<student_id2>.tar using two distinct nine-digit IDs. "
             "Use 111111111 only as the second ID for an individual submission.")

# Recognize common Git hosts, self-hosted Git clone URLs and SSH remotes.
# Never fetch a URL from a submission or require a public repository.
REPOSITORY = re.compile(r"(?:https?://(?:[\w.-]*git[\w.-]*|bitbucket\.org|codeberg\.org)/[\w.-]+/[\w.-]+"
                        r"|https?://[^\s<>]+\.git\b|(?:ssh|git)://[^\s<>]+/[\w.-]+|git@[\w.-]+:[\w./-]+)",
                        re.IGNORECASE)


class InvalidArchive(ValueError):
    """A problem with the uploaded archive."""


def upload_name(name: str) -> str:
    """Keep the submitted filename intact, removing only Moodle's prefix."""
    return name.rsplit("_file_", 1)[-1]


def parse_ids(name: str) -> tuple[str, ...]:
    match = re.fullmatch(r"([0-9]{9})_([0-9]{9})", name)
    if not match:
        return ()
    first, second = match.groups()
    if first == NO_PARTNER_ID or first == second:
        return ()
    return (first,) if second == NO_PARTNER_ID else (first, second)


def _read_members(archive: tarfile.TarFile) -> dict[PurePosixPath, tarfile.TarInfo]:
    members = {}
    size = 0
    for count, member in enumerate(archive, 1):
        size += member.size
        if count > MAX_MEMBERS or member.size < 0 or size > MAX_UNPACKED_BYTES:
            raise InvalidArchive("Archive exceeds 500 entries or 100 MiB unpacked.")
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or "\\" in member.name or PureWindowsPath(member.name).drive:
            raise InvalidArchive("Archive contains an unsafe path.")
        if not member.name.isprintable() or len(path.parts) > 500:
            raise InvalidArchive("Archive contains an invalid or excessively deep path.")
        if not (member.isfile() or member.isdir()):
            raise InvalidArchive("Archive contains a link or special file.")
        if not path.parts and member.isdir():
            continue  # optional ./ entry
        if not path.parts:
            raise InvalidArchive("Archive contains an unnamed file.")
        if any(part in METADATA or part.startswith("._") for part in path.parts):
            continue  # Ignore OS metadata, as the course grader does.
        if path in members and not (member.isdir() and members[path].isdir()):
            raise InvalidArchive(f"Duplicate archive entry '{path}'.")
        members[path] = member
    return members


def _extract(archive_path: Path, work_dir: Path) -> Path:
    # "r:" rejects compressed data, even if renamed to .tar.
    with tarfile.open(archive_path, "r:") as archive:
        members = _read_members(archive)
        roots = {p.parts[0] for p in members}
        if len(roots) != 1 or any(len(p.parts) == 1 and m.isfile() for p, m in members.items()):
            raise InvalidArchive("The TAR must contain exactly one top-level project folder.")
        for relative, member in members.items():
            target = work_dir / relative
            try:
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, target.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
                if member.mode & 0o111:
                    target.chmod(0o755)
            except (FileExistsError, NotADirectoryError, IsADirectoryError) as exc:
                raise InvalidArchive(f"Conflicting archive entries at '{relative}'.") from exc
        return work_dir / roots.pop()


def _readme_errors(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    errors = []
    if not REPOSITORY.search(text):
        errors.append("Add a Git repository link to README.md.")
    prose = re.sub(r"\[[^\[\]\n]*\]\([^\n)]*\)|(?:https?://|ssh://|git://|git@)\S+", "", text, flags=re.IGNORECASE)
    labels = {"shared", "git", "github", "gitlab", "repository", "repo", "link"}
    if not any(word.casefold() not in labels for word in re.findall(r"[^\W\d_]+", prose)):
        errors.append("Add a short project description to README.md.")
    return errors


def project_files(project: Path) -> dict[str, Path]:
    """Top-level files by exact name, so matching stays case-sensitive on every filesystem."""
    return {p.name: p for p in project.iterdir() if p.is_file()}


def is_buildable(project: Path) -> bool:
    files = project_files(project)
    return all(name in files for name in BUILD_FILES) and bool(files["Dockerfile"].read_bytes().strip())


def _project_errors(project: Path) -> list[str]:
    files = project_files(project)
    errors = []
    missing = [name for name in REQUIRED_FILES if name not in files]
    if missing:
        errors.append("Missing required files: " + ", ".join(missing))
    errors.extend(f"{name} is empty." for name in NONEMPTY_FILES
                  if name in files and not files[name].read_bytes().strip())
    if "README.md" in files:
        errors.extend(_readme_errors(files["README.md"]))
    return errors


def extract_and_check(archive_path: Path, work_dir: Path, archive_name: str | None = None) -> tuple[Path | None, dict]:
    """Return the extracted project (None if later checks cannot run) and the archive result."""
    filename = upload_name(archive_path.name if archive_name is None else archive_name)
    has_suffix = filename.endswith(".tar")
    name = filename[:-4] if has_suffix else Path(filename).stem
    errors = [] if parse_ids(name) else [NAME_RULE]

    project = None
    try:
        if not stat.S_ISREG(archive_path.lstat().st_mode):
            errors.append("The upload must be a regular file.")
        elif not has_suffix:
            errors.append("Submit an uncompressed .tar file.")
        else:
            project = _extract(archive_path, work_dir)
        if project is not None:
            if project.name != name:
                errors.append(f"Expected the folder '{name}', found '{project.name}'.")
            blocked = bool(errors)
            errors.extend(_project_errors(project))
            if blocked:
                project = None
    except InvalidArchive as exc:
        errors.append(str(exc))
    except (tarfile.TarError, EOFError, ValueError, OverflowError):
        errors.append("Could not read the archive. Submit a valid uncompressed .tar file.")
    except OSError as exc:
        return None, result(False, "Could not open or extract TAR archive.", str(exc))

    if errors:
        return project, result(False, "Archive structure or required files are invalid.", "\n".join(errors))
    return project, result(True, "TAR extracted and required files found.")
