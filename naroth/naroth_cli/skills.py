"""Deterministic skill library for the Naroth CLI smart layer.

A run records one skill for each non-test source file that really changed in
that run.  The skill list is a pure deterministic function of the run's
``changed_files``: sorted, deduplicated, and identical for the same input.
Test-only changes, test files, non-source files, and unsafe paths never record
a skill.  Only the Python standard library is used, with no model and no
network access.
"""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile

__all__ = [
    "SkillLibrary",
    "changed_source_files",
    "is_test_file",
    "record_run",
    "skill_names_for_report",
    "skills_for_report",
]

MAX_SKILLS = 512
MAX_LIBRARY_BYTES = 256 * 1024

SOURCE_SUFFIXES = frozenset({
    ".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
    ".go", ".rs", ".java", ".kt", ".kts", ".c", ".h", ".cc", ".cpp",
    ".cxx", ".hpp", ".hh", ".cs", ".rb", ".php", ".swift", ".scala",
    ".sh", ".bash", ".zsh",
})

_LANGUAGE_BY_SUFFIX = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".scala": "scala",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
}

_TEST_DIR_NAMES = frozenset({
    "test", "tests", "testing", "testdata", "test_data",
    "__tests__", "spec", "specs",
})


def _normalize_path(raw) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip().replace("\\", "/")
    if not text or "\x00" in text or len(text) >= 300:
        return None
    while text.startswith("./"):
        text = text[2:]
    if not text or text.startswith("/"):
        return None
    raw_parts = text.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        return None
    return PurePosixPath(text).as_posix()


def is_test_file(path) -> bool:
    """Return True when path names a test file by name or directory."""
    norm = _normalize_path(path)
    if norm is None:
        return False
    raw_base = PurePosixPath(norm).name
    parts = [part.casefold() for part in PurePosixPath(norm).parts]
    base = parts[-1]
    if any(part in _TEST_DIR_NAMES for part in parts[:-1]):
        return True
    if base == "conftest.py":
        return True
    suffix = PurePosixPath(raw_base).suffix.casefold()
    if suffix in SOURCE_SUFFIXES:
        if base in ("test.py", "tests.py", "testing.py"):
            return True
        if base.startswith("test_"):
            return True
        if (raw_base.startswith("Test") and len(raw_base) > 4
                and (raw_base[4].isupper() or raw_base[4].isdigit() or raw_base[4] == "_")):
            return True
    stem = base.rsplit(".", 1)[0]
    if stem.endswith(("_test", "_tests", "_spec", "_specs")):
        return True
    pieces = base.split(".")
    if len(pieces) >= 3 and pieces[-2] in ("test", "spec"):
        return True
    return False


def _is_source_file(path: str) -> bool:
    return PurePosixPath(path).suffix.casefold() in SOURCE_SUFFIXES


def _language(path: str) -> str:
    return _LANGUAGE_BY_SUFFIX.get(PurePosixPath(path).suffix.casefold(), "text")


def changed_source_files(report) -> list[str]:
    """Return sorted non-test source files from a run report's changed_files."""
    if not isinstance(report, dict):
        return []
    if report.get("test_only"):
        return []
    planner = report.get("planner")
    if isinstance(planner, dict) and planner.get("kind") == "test-run":
        return []
    changed = report.get("changed_files")
    if not isinstance(changed, (list, tuple)):
        return []
    kept: set[str] = set()
    for raw in changed:
        norm = _normalize_path(raw)
        if norm is None or norm in kept:
            continue
        if is_test_file(norm) or not _is_source_file(norm):
            continue
        kept.add(norm)
    return sorted(kept)


def _skill_for_path(path: str) -> dict:
    skill_id = "source-change:" + path
    return {
        "id": skill_id,
        "name": skill_id,
        "kind": "source-change",
        "file": path,
        "language": _language(path),
        "evidence": "source-changed",
    }


def skills_for_report(report) -> list[dict]:
    """Return the deterministic skill list for one run report."""
    return [_skill_for_path(path) for path in changed_source_files(report)]


def skill_names_for_report(report) -> list[str]:
    """Return only the sorted skill ids for one run report."""
    return [skill["id"] for skill in skills_for_report(report)]


class SkillLibrary:
    """Deterministic, optionally JSON-backed library of source-change skills."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else None
        self._skills: dict[str, dict] = {}
        if self.path is not None:
            self._load()

    @property
    def skills(self) -> list[dict]:
        """Return the sorted skill records currently in this library."""
        return [dict(self._skills[skill_id]) for skill_id in sorted(self._skills)]

    def record(self, report) -> list[dict]:
        """Record skills for one run and return its deterministic skill list."""
        wanted = skills_for_report(report)
        changed = False
        for skill in wanted:
            if skill["id"] in self._skills:
                continue
            if len(self._skills) >= MAX_SKILLS:
                break
            self._skills[skill["id"]] = skill
            changed = True
        if changed and self.path is not None:
            self._save()
        return [
            dict(self._skills[skill["id"]])
            for skill in wanted
            if skill["id"] in self._skills
        ]

    def _load(self) -> None:
        if self.path is None:
            return
        try:
            info = self.path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                return
            if info.st_size > MAX_LIBRARY_BYTES:
                return
            raw = self.path.read_bytes()
        except OSError:
            return
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeError, ValueError, RecursionError):
            return
        if not isinstance(data, dict) or not isinstance(data.get("skills"), list):
            return
        for item in data["skills"][:MAX_SKILLS]:
            if not isinstance(item, dict):
                continue
            path = _normalize_path(item.get("file"))
            if path is None or is_test_file(path) or not _is_source_file(path):
                continue
            skill = _skill_for_path(path)
            if item.get("id") == skill["id"]:
                self._skills[skill["id"]] = skill

    def _save(self) -> bool:
        if self.path is None:
            return False
        try:
            if self.path.is_symlink():
                return False
            raw = (
                json.dumps(
                    {"version": 1, "skills": self.skills},
                    indent=2,
                    sort_keys=True,
                ) + "\n"
            ).encode("utf-8")
            if len(raw) > MAX_LIBRARY_BYTES:
                return False
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=".naroth-skills-", dir=str(self.path.parent)
            )
            try:
                os.fchmod(fd, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp_name, self.path)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
        except OSError:
            return False
        return True


def record_run(report, library_path=None) -> list[dict]:
    """Record one run in a new library instance and return its skill list."""
    return SkillLibrary(library_path).record(report)
