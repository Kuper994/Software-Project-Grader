"""Regression tests adapted from the course grader's validation, C and Docker tests."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from validator import archive, c_checks, c_container, signatures  # noqa: E402
from validator.main import validate_submission  # noqa: E402
from validator.utils import TIMEOUT_CODE  # noqa: E402

SOLO = "012345678_111111111"
PAIR = "012345678_234567890"
LINK = "https://github.com/example/pagerank"
SIGNATURES = [
    "void pagerank_initialize(const int *seed_indices, int num_seeds, int n, double *scores, double *p)",
    "void pagerank_iteration(const int **edges, const int *degree, int num_edges, int n, const double *p, "
    "const double *scores, double damping, double *next_scores)",
    "int pagerank(const int **edges, int num_edges, int n, const int *seed_indices, int num_seeds, "
    "double damping, int max_iter, double *scores)",
]
HEADER = "".join(s + ";\n" for s in SIGNATURES)
# Stubs only: the online checker verifies the interface and never runs student code.
SOURCE = ('#include "pagerank.h"\n' + SIGNATURES[0] + " {}\n" + SIGNATURES[1] + " {}\n" + SIGNATURES[2] +
          " { return 0; }\n")


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.files = {
            "main.py": "print('hello')\n",
            "requirements.txt": "",
            "Dockerfile": "FROM python:3.12\n",
            "README.md": f"Ranks genes with PageRank. {LINK}\n",
            "pagerank.c": SOURCE,
            "pagerank.h": HEADER,
            "setup.py": "from setuptools import setup\nsetup()\n",
        }

    def pack(self, name=SOLO, root=None, prefix="", mode="w", extra=()):
        path = self.tmp / f"{prefix}{name}.tar"
        with tarfile.open(path, mode) as tar:
            for filename, text in self.files.items():
                data = text.encode()
                member = tarfile.TarInfo(f"{root or name}/{filename}")
                member.size = len(data)
                tar.addfile(member, io.BytesIO(data))
            for member in extra:
                tar.addfile(member)
        return path

    def check(self, path, archive_name=None):
        work = Path(tempfile.mkdtemp(dir=self.tmp))
        return archive.extract_and_check(path, work, archive_name)


class ArchiveTests(TempCase):
    def test_valid_uploads(self):
        self.files["lib/helper.py"] = "raise RuntimeError('must never execute')"
        for name in (SOLO, PAIR):
            extra = [tarfile.TarInfo(s) for s in (".DS_Store", "Thumbs.db", "__MACOSX/._main.py", f"{name}/._x.py")]
            folder, outcome = self.check(self.pack(name, prefix="Student_99_assignsubmission_file_", extra=extra))
            self.assertEqual(outcome["status"], "passed", outcome)
            self.assertEqual(folder.name, name)
            self.assertFalse((folder / "._x.py").exists())

    def test_original_name_for_renamed_download(self):
        path = self.pack().rename(self.tmp / "submission.tar")
        self.assertEqual(self.check(path, f"{SOLO}.tar")[1]["status"], "passed")
        self.assertEqual(self.check(path, "")[1]["status"], "failed")

    def test_invalid_ids(self):
        for bad in ("012345678", "012345678-234567890", "012345678 234567890", "01234567_234567890",
                    "012345678_012345678", "111111111_012345678", "extra_012345678_234567890"):
            folder, outcome = self.check(self.pack(bad))
            self.assertIsNone(folder, bad)
            self.assertIn("ID", outcome["details"])

    def test_compressed_corrupt_and_empty(self):
        self.assertIn("uncompressed", self.check(self.pack(mode="w:gz"))[1]["details"])
        for extension in (".zip", ".tar.gz", ".tar"):
            bad = self.tmp / (SOLO + extension)
            bad.write_bytes(b"invalid")
            self.assertEqual(self.check(bad)[1]["status"], "failed")
        self.files = {}
        self.assertEqual(self.check(self.pack())[1]["status"], "failed")

    def test_structure(self):
        for other in ("second/other.py", "loose.txt"):
            self.assertIn("one top-level", self.check(self.pack(extra=[tarfile.TarInfo(other)]))[1]["details"])
        folder, outcome = self.check(self.pack(root=PAIR))
        self.assertIsNone(folder)
        self.assertIn(f"Expected the folder '{SOLO}', found '{PAIR}'", outcome["details"])

    def test_unsafe_members(self):
        for path, kind in (("../outside", tarfile.REGTYPE), ("/absolute", tarfile.REGTYPE),
                           ("C:/outside", tarfile.REGTYPE), ("link", tarfile.SYMTYPE),
                           ("hardlink", tarfile.LNKTYPE), ("pipe", tarfile.FIFOTYPE), ("main.py", tarfile.REGTYPE)):
            entry = tarfile.TarInfo(path if "/" in path else f"{SOLO}/{path}")
            entry.type = kind
            if entry.islnk() or entry.issym():
                entry.linkname = f"{SOLO}/main.py"
            folder, outcome = self.check(self.pack(extra=[entry]))
            self.assertIsNone(folder, path)
            self.assertEqual(outcome["status"], "failed")

    def test_project_files(self):
        del self.files["requirements.txt"]
        self.files.update({"README.md": "PageRank. See https://example.com/help", "pagerank.c": " \n"})
        folder, outcome = self.check(self.pack())
        for detail in ("requirements.txt", "Git repository", "pagerank.c is empty"):
            self.assertIn(detail, outcome["details"])
        self.assertTrue(archive.is_buildable(folder))
        del self.files["README.md"]
        self.assertIn("README.md", self.check(self.pack())[1]["details"])
        del self.files["setup.py"]
        self.assertIn("setup.py", self.check(self.pack())[1]["details"])

    def test_readme(self):
        for link in (LINK, "https://gitlab.com/group/subgroup/repo", "git@example.edu:course/repo.git"):
            self.files["README.md"] = f"[Repository]({link})"
            self.assertIn("description", self.check(self.pack())[1]["details"])
            self.files["README.md"] += "\nThis project ranks disease genes."
            self.assertEqual(self.check(self.pack())[1]["status"], "passed")

    def test_case_sensitive_and_empty(self):
        self.files["Main.py"] = self.files.pop("main.py")
        self.files["Dockerfile"] = "\n"
        folder, outcome = self.check(self.pack())
        self.assertIn("main.py", outcome["details"])
        self.assertIn("Dockerfile is empty", outcome["details"])
        self.assertFalse(archive.is_buildable(folder))

    def test_entry_limit(self):
        with mock.patch.object(archive, "MAX_MEMBERS", len(self.files)):
            outcome = self.check(self.pack(extra=[tarfile.TarInfo("._meta")]))[1]
        self.assertIn("exceeds", outcome["details"])


@unittest.skipUnless(shutil.which("gcc") or shutil.which("cc"), "C compiler required")
class CTests(TempCase):
    def project(self, header=HEADER, source=SOURCE, **extra):
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        (root / "pagerank.h").write_text(header)
        (root / "pagerank.c").write_text(source)
        for name, text in extra.items():
            (root / f"{name}.c").write_text(text)
        return root

    def test_valid_and_free_parameter_names(self):
        root = self.project(HEADER.replace("max_iter", "limit").replace("const int *", "int const *"))
        self.assertEqual(signatures.check_header_signatures(root)["status"], "passed")
        self.assertEqual(signatures.check_function_definitions(root)["status"], "passed")

    def test_bad_headers(self):
        for old, new in (("int max_iter", "double max_iter"), ("int pagerank(", "double pagerank("),
                         ("const int *degree", "int *degree"), ("int pagerank(", "int other(")):
            outcome = signatures.check_header_signatures(self.project(HEADER.replace(old, new)))
            self.assertEqual(outcome["status"], "failed", new)
            self.assertIn("pagerank", outcome["details"])

    def test_bad_definitions(self):
        missing = SOURCE.replace(SIGNATURES[2] + " { return 0; }\n", "")
        outcome = signatures.check_function_definitions(self.project(source=missing))
        self.assertIn("Missing definitions: pagerank", outcome["details"])
        conflict = SOURCE.replace('#include "pagerank.h"', "").replace("int max_iter", "double max_iter")
        outcome = signatures.check_function_definitions(self.project(source=conflict))
        self.assertIn("Incorrect signature for pagerank", outcome["details"])

    def test_additional_sources(self):
        main = SOURCE.replace(SIGNATURES[2] + " { return 0; }\n", "")
        root = self.project(source=main, helper=SIGNATURES[2] + " { return 0; }\n")
        self.assertEqual(signatures.check_function_definitions(root)["status"], "passed")

    def test_flow(self):
        outcome = validate_submission(self.pack(), run_docker=False)
        self.assertEqual([v["status"] for v in outcome.values()], ["passed"] * 4 + ["skipped"] * 2)
        self.files["lib/other.py"] = "return 1"
        self.files["pagerank.h"] = HEADER.replace("int max_iter", "double max_iter")
        del self.files["Dockerfile"]
        outcome = validate_submission(self.pack())
        self.assertIn("lib/other.py, line 1", outcome["python_syntax"]["details"])
        self.assertEqual(outcome["header_signatures"]["status"], "failed")
        self.assertEqual(outcome["c_definitions"]["status"], "skipped")
        self.assertEqual(outcome["docker_build"]["status"], "skipped")
        del self.files["pagerank.h"]
        self.assertEqual(validate_submission(self.pack())["header_signatures"]["status"], "skipped")


class DockerTests(TempCase):
    def fake(self, runs, config=None):
        self.commands = []
        runs = list(runs)

        def run(command, cwd=None, timeout=60, **_):
            self.commands.append(command)
            if command[1:3] == ["image", "inspect"]:
                return 0, json.dumps(config or {})
            return runs.pop(0) if command[1] == "run" else (0, "")
        return mock.patch.object(c_checks, "run_command", run)

    def test_probe_uses_image_interpreter(self):
        with self.fake([(0, "PAGERANK_EXTENSION_OK\n")], {"Entrypoint": ["/venv/bin/python3.12", "main.py"]}):
            self.assertEqual(c_checks.check_extension_import("img")["status"], "passed")
        command = self.commands[-1]
        self.assertEqual(command[-4], "/venv/bin/python3.12")
        self.assertEqual(command[command.index("--network") + 1], "none")

    def test_python3_fallback(self):
        with self.fake([(127, ""), (0, "PAGERANK_EXTENSION_OK\n")]):
            self.assertEqual(c_checks.check_extension_import("img")["status"], "passed")
        self.assertEqual([c[-4] for c in self.commands if c[1] == "run"], ["python", "python3"])

    def test_failures(self):
        for runs, detail in (([(127, ""), (127, "")], "interpreter"), ([(1, "")], "import"),
                             ([(21, "")], "compiled"), ([(22, "")], "callable"), ([(0, "")], "import"),
                             ([(TIMEOUT_CODE, "")], "exceeded")):
            with self.fake(runs):
                outcome = c_checks.check_extension_import("img")
            self.assertEqual(outcome["status"], "failed")
            self.assertIn(detail, outcome["message"])

    def test_c_checks_run_in_isolated_course_container(self):
        report = {k: {"status": "passed", "message": "", "details": ""} for k in c_container.KEYS}

        def run(command, stdin, **_):
            self.assertEqual(command[command.index("--network") + 1], "none")
            self.assertIn("course-env", command)
            self.assertNotIn("-v", command)
            with tarfile.open(fileobj=stdin) as packet:
                self.assertIn("validator/c_container.py", packet.getnames())
            return subprocess.CompletedProcess(command, 0, json.dumps(report).encode(), b"")

        with mock.patch.object(c_container.subprocess, "run", run):
            self.assertEqual(c_container.check_c_in_container(self.tmp, "course-env"), report)
        with mock.patch.object(c_container.subprocess, "run", side_effect=subprocess.CalledProcessError(125, "x")):
            outcome = c_container.check_c_in_container(self.tmp, "course-env")
        self.assertEqual({v["status"] for v in outcome.values()}, {"failed"})

    def test_probe_rejects_pure_python_module(self):
        (self.tmp / "pagerankmodule.py").write_text("def pagerank(): pass\n")
        self.assertEqual(subprocess.run([sys.executable, "-c", c_checks.PROBE], cwd=self.tmp).returncode, 21)


if __name__ == "__main__":
    unittest.main()
