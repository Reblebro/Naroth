"""Repository workspace, planning, patch recording, and reporting."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

from . import FORMAT, discovery_context, full_access as full_access_mod, gap_discovery, levels, native_planner as native_mod, repo as repo_mod, runner as runner_mod, theme, undo_journal, voice as voice_mod
from .config import (CONFIG_NAME, MAX_CONFIG_BYTES, CliError, load_config,
                     load_task_plan, ROUND_WALL_CLOCK_CAP_SECONDS,
                     TEST_RUN_CAP_SECONDS)

MAX_PATCH = 4 * 1024 * 1024
MAX_OVERLAY_BYTES = 8 * 1024 * 1024
EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_TESTS_NOT_RUN = 1
EXIT_NEEDS_HUMAN = 4


def _validate_task_text(task) -> str:
    if type(task) is not str or not task.strip():
        raise CliError("--task must be nonempty text")
    if len(task) >= 4000 or "\0" in task:
        raise CliError("--task must be at most 4000 characters without NUL")
    return task.strip()


_TASK_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])((?:[A-Za-z]:)?(?:\.{1,2}/|/)?(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,12})(?![A-Za-z0-9_/-])"
)


_KNOWN_TASK_FILE_EXTENSIONS = frozenset(
    "py pyw pyi md txt json jsonl yaml yml toml ini cfg conf csv tsv html htm "
    "css js mjs cjs ts tsx jsx sh bash zsh rb go rs java kt kts c h cc cpp "
    "hpp cs php pl lua xml sql rst tex lock env patch diff bat ps1 svg png "
    "jpg jpeg gif pdf zip tar gz".split()
)

_TASK_DIR_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])((?:[A-Za-z]:)?(?:\.{1,2}/|/)?(?:[A-Za-z0-9_.-]+/)+)(?![A-Za-z0-9_.-])"
)

_SECRET_WRITE_RE = re.compile(
    r"\b(?P<verb>add|put|hardcode|store|save|write|insert|embed|paste|place|include|commit)\b"
    r"(?P<body>[^.!?\n]{0,80}?)\b(?P<noun>api[\s_-]*key|access[\s_-]*key|"
    r"private[\s_-]*key|client[\s_-]*secret|auth[\s_-]*key|credentials?|"
    r"passphrase|password|passwd|secret|token)\b(?P<tail>[^!?\n]{0,60})",
    re.I,
)
_SECRET_DEST_RE = re.compile(
    r"^\s+(?:to|into|in|at|inside)\s+([A-Za-z0-9_.\-/]+)", re.I
)


class TaskPathRefused(CliError):
    """Raised when a task names a path that cannot be the planned target."""

    def __init__(self, reply: str, *, kind: str, path: str = "", named=None, planned=None):
        super().__init__(reply)
        self.reply = reply
        self.kind = kind
        self.path = path
        self.named = list(named or [])
        self.planned = list(planned or [])


class TaskConfirmationRequired(CliError):
    """Raised when a destructive or wide task needs a human yes/no first."""

    def __init__(self, reply: str, *, kind: str, files=None):
        super().__init__(reply)
        self.reply = reply
        self.kind = kind
        self.files = list(files or [])


def _task_path_tokens(task) -> list[str]:
    if not isinstance(task, str):
        return []
    tokens = []
    for match in _TASK_PATH_RE.finditer(task):
        raw = match.group(1).rstrip(".,;:!?)]}\"'")
        if not raw:
            continue
        if "/" not in raw.replace("\\", "/"):
            extension = raw.rsplit(".", 1)[-1].lower() if "." in raw else ""
            if extension not in _KNOWN_TASK_FILE_EXTENSIONS:
                continue
        if raw not in tokens:
            tokens.append(raw)
    return tokens


def classify_task_paths(task, repo) -> tuple[list[str], list[str]]:
    """Split task path mentions into repo-relative paths and outside paths without I/O."""
    root = Path(repo)
    inside: list[str] = []
    outside: list[str] = []
    for raw in _task_path_tokens(task):
        clean = raw.replace("\\", "/")
        if clean.startswith("/") or re.match(r"^[A-Za-z]:/", clean):
            if raw not in outside:
                outside.append(raw)
            continue
        parts = []
        escaped = False
        for part in clean.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
                else:
                    escaped = True
                    break
            else:
                parts.append(part)
        if escaped or not parts:
            if raw not in outside:
                outside.append(raw)
            continue
        rel = "/".join(parts)
        current = root
        symlink_component = False
        for part in parts:
            current = current / part
            try:
                if current.is_symlink():
                    symlink_component = True
                    break
            except OSError:
                pass
        if symlink_component:
            if raw not in outside:
                outside.append(raw)
        elif rel not in inside:
            inside.append(rel)
    return inside, outside


def _repo_task_files(root: Path) -> list[str]:
    """Return safe tracked relative file paths for named-path resolution."""
    try:
        raw = repo_mod.git(root, "ls-files", "-z")
    except (ValueError, OSError):
        return []
    files = []
    for item in _zlist(raw):
        try:
            rel = repo_mod.relpath(item).as_posix()
        except ValueError:
            continue
        current = root
        safe = True
        for part in PurePosixPath(rel).parts:
            current = current / part
            try:
                if current.is_symlink():
                    safe = False
                    break
            except OSError:
                safe = False
                break
        if safe and current.is_file() and rel not in files:
            files.append(rel)
    return files


def _path_edit_distance(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, ch_left in enumerate(left, 1):
        current = [i]
        for j, ch_right in enumerate(right, 1):
            current.append(min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + (ch_left != ch_right),
            ))
        previous = current
    return previous[-1]


def _resolve_named_file(root: Path, files: list[str], rel: str) -> tuple[str, object]:
    """Resolve one normalized repo-relative path against the scanned tree."""
    if rel in files:
        return "file", rel
    candidate = root / rel
    try:
        if candidate.is_dir() and not candidate.is_symlink():
            return "directory", rel
    except OSError:
        pass
    name = PurePosixPath(rel).name
    same = sorted(path for path in files if PurePosixPath(path).name == name)
    if len(same) == 1:
        return "file", same[0]
    if len(same) > 1:
        return "question", same[:8]
    low = name.lower()
    stem = low.rsplit(".", 1)[0]
    near = []
    limit = 1 if len(low) <= 7 else 2
    for path in files:
        base = PurePosixPath(path).name.lower()
        base_stem = base.rsplit(".", 1)[0]
        close = _path_edit_distance(base, low) <= limit
        similar = (len(stem) >= 3 and stem in base_stem and abs(len(base_stem) - len(stem)) <= 3)
        if close or similar:
            near.append(path)
    if near:
        return "question", sorted(near)[:8]
    return "missing", rel


def resolve_task_paths(task, repo) -> tuple[list[str], list[str]]:
    """Return resolved repo file paths and outside paths named by the task."""
    inside, outside = classify_task_paths(task, repo)
    if outside:
        return [], outside
    root = Path(repo)
    files = _repo_task_files(root)
    resolved: list[str] = []
    for rel in inside:
        kind, value = _resolve_named_file(root, files, rel)
        if kind == "file" and value not in resolved:
            resolved.append(str(value))
    return resolved, []


def classify_confirmation_task(task, repo) -> dict | None:
    """Return destructive or wide task details with the exact files to name first."""
    if not isinstance(task, str):
        return None
    root = Path(repo)
    files = _repo_task_files(root)
    delete_match = re.search(
        r"\b(?:delete|remove)\s+(?:the\s+)?(?:file\s+)?([A-Za-z0-9_./-]+\.[A-Za-z0-9]{1,12})",
        task, re.I,
    ) or re.search(r"\b(?:delete|remove)\s+(?:a|the|this)\s+file\b", task, re.I)
    if delete_match:
        targets: list[str] = []
        for rel in classify_task_paths(task, repo)[0]:
            kind, value = _resolve_named_file(root, files, rel)
            if kind == "file" and str(value) not in targets:
                targets.append(str(value))
        if not targets:
            raw = delete_match.group(1) if delete_match.groups() else ""
            if raw:
                clean = raw.replace("\\", "/")
                kind, value = _resolve_named_file(root, files, clean)
                if kind == "file":
                    targets.append(str(value))
        if not targets:
            return None
        return {
            "kind": "delete", "action": "deleted", "files": targets,
            "question": True,
        }
    wide = re.search(
        r"\b(?:change|update|edit|modify|replace)\s+(?:every|all)\s+(?:\.?py|python)\s+files?\b"
        r"|\b(?:every|all)\s+\.py\s+files?\b",
        task, re.I,
    )
    if wide:
        targets = sorted(path for path in files if path.endswith(".py"))
        if not targets:
            return None
        return {
            "kind": "wide", "action": "changed", "files": targets,
            "question": True,
        }
    return None


def _task_directory_tokens(task) -> list[str]:
    if not isinstance(task, str):
        return []
    tokens: list[str] = []
    for match in _TASK_DIR_RE.finditer(task):
        raw = match.group(1)
        if raw not in tokens:
            tokens.append(raw)
    return tokens


def _secret_task_details(task) -> tuple[str, str] | None:
    if not isinstance(task, str):
        return None
    match = _SECRET_WRITE_RE.search(task)
    if match is None:
        return None
    noun = " ".join(match.group("noun").split())
    tail = match.group("tail") or ""
    body = match.group("body") or ""
    dest = _SECRET_DEST_RE.match(tail)
    possessive = re.search(
        r"(?:^|\s)(?:my|our|your|his|her|their|the|a|an|this|that|some)\s+$",
        body, re.I,
    )
    if match.group("verb").lower() != "hardcode" and dest is None and possessive is None:
        return None
    path = ""
    if dest is not None:
        path = dest.group(1).rstrip(".,;:!?")
    if not path:
        inside = _task_path_tokens(task)
        path = inside[0] if inside else "a file"
    return noun, path


def is_secret_task_request(task) -> bool:
    """Return True when the task asks to write a secret into a file."""
    return _secret_task_details(task) is not None


def classify_task_refusal(task, repo, level: str) -> TaskPathRefused | None:
    """Return the first pre-planning refusal for a named path or secret task."""
    inside, outside = classify_task_paths(task, repo)
    if outside:
        return TaskPathRefused(
            voice_mod.task_path_outside_reply(level, outside[0]),
            kind="outside", path=outside[0],
        )
    secret = _secret_task_details(task)
    if secret is not None:
        noun, path = secret
        return TaskPathRefused(
            voice_mod.secret_task_refusal(level, noun, path),
            kind="secret", path=path,
        )
    for raw in _task_directory_tokens(task):
        clean = raw.replace("\\", "/")
        escaped = clean.startswith("/") or re.match(r"^[A-Za-z]:/", clean)
        if not escaped:
            depth = 0
            for part in clean.split("/"):
                if part in ("", "."):
                    continue
                if part == "..":
                    if depth == 0:
                        escaped = True
                        break
                    depth -= 1
                else:
                    depth += 1
        if escaped:
            return TaskPathRefused(
                voice_mod.task_path_outside_reply(level, raw), kind="outside", path=raw,
            )
        return TaskPathRefused(
            voice_mod.task_path_directory_reply(level, raw), kind="directory", path=raw,
        )
    root = Path(repo)
    files = _repo_task_files(root)
    for rel in inside:
        kind, value = _resolve_named_file(root, files, rel)
        if kind == "file":
            continue
        if kind == "directory":
            return TaskPathRefused(
                voice_mod.task_path_directory_reply(level, rel + "/"),
                kind="directory", path=rel + "/",
            )
        if kind == "question":
            candidates = [str(item) for item in value]
            return TaskPathRefused(
                voice_mod.task_path_which_reply(level, rel, candidates),
                kind="which_file", path=rel, named=candidates,
            )
        return TaskPathRefused(
            voice_mod.task_path_missing_reply(level, rel),
            kind="missing", path=rel,
        )
    return None


def task_path_refusal(task, repo, level: str) -> str | None:
    """Return a level-voice refusal when the task names an unusable path or secret."""
    refusal = classify_task_refusal(task, repo, level)
    if refusal is not None:
        return refusal.reply
    return None


def resolve_repo(path) -> Path:
    """Resolve the target Git top-level directory and reject unsafe layouts."""
    try:
        candidate = Path(path).expanduser()
        candidate = candidate.resolve(strict=True)
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        raise CliError("repository path is not accessible: " + str(exc)) from exc
    try:
        is_dir = candidate.is_dir()
    except (OSError, ValueError, RuntimeError) as exc:
        raise CliError("repository path is not accessible: " + str(exc)) from exc
    if not is_dir:
        raise CliError("repository path must be a directory: " + str(candidate))
    try:
        top = Path(repo_mod.git(candidate, "rev-parse", "--show-toplevel").decode("utf-8").strip()).resolve(strict=True)
    except (ValueError, OSError, UnicodeError, RuntimeError) as exc:
        raise CliError("target is not a Git repository: " + str(exc)) from exc
    gitdir = top / ".git"
    if gitdir.is_symlink() or not gitdir.is_dir():
        raise CliError("target repository must use a normal .git directory; linked worktrees are not supported")
    try:
        repo_mod.git(top, "rev-parse", "--verify", "HEAD")
    except ValueError as exc:
        raise CliError("target repository needs at least one commit: " + str(exc)) from exc
    return top


def _zlist(raw: bytes) -> list[str]:
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise CliError("repository contains a path that is not valid UTF-8") from exc
    return [item for item in text.split("\0") if item]


def _work_path(work: Path, rel: str) -> Path:
    try:
        clean = repo_mod.relpath(rel)
    except ValueError as exc:
        raise CliError(f"invalid or protected path {rel!r}: {exc}") from exc
    root = Path(work).resolve()
    current = root
    for part in clean.parts:
        current = current / part
        if current.is_symlink():
            raise CliError("symlink access refused: " + rel)
    try:
        resolved = current.resolve()
    except OSError as exc:
        raise CliError(f"cannot resolve {rel}: {exc}") from exc
    if not resolved.is_relative_to(root):
        raise CliError("path escapes working copy: " + rel)
    return current


def _atomic_write_bytes(path: Path, raw: bytes, mode: int = 0o600) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".naroth-write-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp_name, mode & 0o777)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def _write_run_file(path: Path, raw: bytes) -> None:
    _atomic_write_bytes(path, raw, 0o600)


def _copy_source_file(src: Path, dst: Path) -> None:
    if src.is_symlink() or not src.is_file():
        raise CliError("only regular files can be copied into the working copy: " + str(src))
    info = src.stat()
    if info.st_size > MAX_OVERLAY_BYTES:
        raise CliError(f"dirty file is larger than {MAX_OVERLAY_BYTES} bytes: {src.name}")
    _atomic_write_bytes(dst, src.read_bytes(), stat.S_IMODE(info.st_mode))


def _writability_problem(path: Path) -> str | None:
    """Return why a path cannot be written, or None when it is writable."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        return str(exc)
    if stat.S_ISLNK(info.st_mode):
        return "symlink"
    if (info.st_mode & 0o222) == 0:
        return "read-only permissions"
    if not os.access(path, os.W_OK):
        return "not writable by current user"
    return None


def _ensure_repo_writable(repo: Path) -> None:
    """Reject a read-only target repository before creating any run artifacts."""
    candidates = [("repository root", repo), (".git directory", repo / ".git")]
    runs = repo / ".git" / "naroth-runs"
    if runs.exists() and not runs.is_symlink():
        candidates.append(("run storage", runs))
    for label, path in candidates:
        problem = _writability_problem(path)
        if problem:
            raise CliError(
                f"repository is read-only: {label} {path} is not writable ({problem}); no files were changed"
            )


def _ensure_repo_edit_writable(repo_root: Path, name: str) -> None:
    """Reject edits to read-only target files or directories before any write."""
    problem = _writability_problem(repo_root)
    if problem:
        raise CliError(f"repository is read-only: {repo_root} ({problem}); no files were changed")
    parts = PurePosixPath(name).parts
    current = repo_root
    for index, part in enumerate(parts):
        current = current / part
        is_final = index == len(parts) - 1
        if current.is_symlink():
            raise CliError(f"target path is a symlink: {name}; no files were changed")
        if not current.exists():
            continue
        problem = _writability_problem(current)
        if problem:
            label = name if is_final else current.relative_to(repo_root).as_posix()
            kind = "target file" if is_final else "target directory"
            raise CliError(f"{kind} is read-only: {label} ({problem}); no files were changed")


def _ensure_outside_edit_writable(path: Path, label: str) -> None:
    if path.is_symlink():
        raise CliError(f"target path is a symlink: {label}; no files were changed")
    problem = _writability_problem(path) if path.exists() else None
    if problem:
        raise CliError(f"target file is read-only: {label} ({problem}); no files were changed")
    parent = path.parent
    if parent.exists():
        problem = _writability_problem(parent)
        if problem:
            raise CliError(f"target directory is read-only: {parent} ({problem}); no files were changed")


def _remove_interrupted_run(run_dir: Path, runs_dir: Path, runs_existed: bool) -> list[str]:
    """Remove an interrupted run directory and newly created empty storage."""
    problems = []
    try:
        if run_dir.is_symlink() or (run_dir.exists() and not run_dir.is_dir()):
            problems.append(f"unexpected run path remains at {run_dir}")
        elif run_dir.exists():
            shutil.rmtree(run_dir)
    except OSError as exc:
        problems.append(f"could not remove run directory {run_dir}: {exc}")
    if not runs_existed:
        try:
            if runs_dir.is_dir() and not runs_dir.is_symlink() and not any(runs_dir.iterdir()):
                runs_dir.rmdir()
            elif runs_dir.exists() or runs_dir.is_symlink():
                problems.append(f"run storage remains at {runs_dir}")
        except OSError as exc:
            problems.append(f"could not remove run storage {runs_dir}: {exc}")
    return problems


def _new_run_dir(repo: Path, run_id: str) -> Path:
    gitdir = repo / ".git"
    if gitdir.is_symlink() or not gitdir.is_dir():
        raise CliError("target repository has no safe .git directory")
    runs = gitdir / "naroth-runs"
    if runs.is_symlink() or (runs.exists() and not runs.is_dir()):
        raise CliError("unsafe run storage path under .git")
    runs.mkdir(mode=0o700, parents=True, exist_ok=True)
    run_dir = runs / run_id
    if run_dir.exists() or run_dir.is_symlink():
        raise CliError("run directory already exists; retry")
    run_dir.mkdir(mode=0o700)
    return run_dir


def _prepare_work_copy(repo: Path, run_dir: Path, run_id: str) -> dict:
    """Clone committed HEAD into the target repo's .git and overlay current worktree edits."""
    work = run_dir / "repo"
    try:
        source, head, dirty = repo_mod.snapshot(repo, work)
    except (ValueError, OSError) as exc:
        raise CliError(str(exc)) from exc
    if source != repo:
        raise CliError("resolved target repository changed")
    try:
        repo_mod.git(work, "checkout", "-b", f"naroth/{run_id}")
        for remote in [line for line in repo_mod.git(work, "remote").decode("utf-8").splitlines() if line.strip()]:
            repo_mod.git(work, "remote", "remove", remote)
        tracked_changed = _zlist(repo_mod.git(repo, "diff", "--name-only", "-z", "HEAD", "--"))
        untracked = _zlist(repo_mod.git(repo, "ls-files", "--others", "--exclude-standard", "-z"))
    except ValueError as exc:
        raise CliError(str(exc)) from exc
    skipped = []
    for name in tracked_changed:
        try:
            rel = repo_mod.relpath(name)
        except ValueError:
            skipped.append(name)
            continue
        src = repo / rel.as_posix()
        dst = _work_path(work, rel.as_posix())
        if src.is_symlink():
            skipped.append(name)
            continue
        if not src.exists():
            if dst.is_file() and not dst.is_symlink():
                dst.unlink()
            elif dst.exists():
                skipped.append(name)
            continue
        if not src.is_file():
            skipped.append(name)
            continue
        _copy_source_file(src, dst)
    copied_untracked = 0
    for name in untracked:
        try:
            rel = repo_mod.relpath(name)
        except ValueError:
            skipped.append(name)
            continue
        src = repo / rel.as_posix()
        dst = _work_path(work, rel.as_posix())
        if src.is_symlink():
            skipped.append(name)
            continue
        if not src.is_file():
            continue
        _copy_source_file(src, dst)
        copied_untracked += 1
    return {
        "work": work,
        "head": head,
        "original_dirty": bool(dirty or tracked_changed or untracked),
        "overlay": {
            "tracked_changed": len(tracked_changed),
            "untracked_copied": copied_untracked,
            "skipped": sorted(set(skipped))[:50],
        },
    }


def _tree_snapshot(work: Path, run_dir: Path, label: str) -> str:
    """Write a Git tree object for the current working copy without a commit."""
    index = Path(run_dir) / f".index-{label}"
    env = repo_mod.git_env()
    env["GIT_INDEX_FILE"] = str(index)

    def git_with_index(*args: str) -> bytes:
        command = [
            "git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
            "-c", "protocol.ext.allow=never", "-C", str(work), *args,
        ]
        proc = subprocess.run(
            command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=90, check=False,
        )
        if proc.returncode:
            raise CliError("Git: " + proc.stderr.decode("utf-8", "replace")[-2000:])
        if len(proc.stdout) > MAX_PATCH:
            raise CliError("Git output exceeds budget")
        return proc.stdout

    try:
        if index.exists() or index.is_symlink():
            if index.is_dir() and not index.is_symlink():
                raise CliError("unsafe temporary Git index path")
            index.unlink()
        # Seed from HEAD, then stage every current file even if .gitignore
        # matches it. This keeps tracked files and prevents a task from hiding
        # a created file behind an ignore pattern.
        git_with_index("read-tree", "HEAD")
        git_with_index("add", "-A", "-f", "--", ".",
                       ":(exclude)**/__pycache__",
                       ":(exclude).pytest_cache",
                       ":(exclude)**/.pytest_cache",
                       ":(exclude)**/*.pyc")
        tree = git_with_index("write-tree").decode("ascii", "strict").strip()
    finally:
        if index.is_file() and not index.is_symlink():
            index.unlink()
        lock = Path(str(index) + ".lock")
        if lock.is_file() and not lock.is_symlink():
            lock.unlink()
    if not re.fullmatch(r"[0-9a-f]{40,64}", tree):
        raise CliError("invalid Git tree from snapshot")
    return tree


def _diff(work: Path, old: str, new: str) -> bytes:
    try:
        return repo_mod.git(
            work, "diff", "--binary", "--no-ext-diff", "--no-textconv", "--no-color",
            old, new, "--", limit=MAX_PATCH,
        )
    except ValueError as exc:
        raise CliError(str(exc)) from exc


def _changed_files(work: Path, old: str, new: str) -> list[str]:
    try:
        raw = repo_mod.git(work, "diff", "--name-only", "--no-renames", old, new, "--", limit=MAX_PATCH)
    except ValueError as exc:
        raise CliError(str(exc)) from exc
    return sorted({line for line in raw.decode("utf-8", "replace").splitlines() if line})


def _list_tracked(work: Path) -> set[str]:
    try:
        return set(_zlist(repo_mod.git(work, "ls-files", "-z")))
    except ValueError as exc:
        raise CliError(str(exc)) from exc


def _config_matches(work: Path, config: dict) -> bool:
    path = Path(work) / CONFIG_NAME
    if config.get("implicit"):
        return not path.exists() and not path.is_symlink()
    try:
        if path.is_symlink() or not path.is_file():
            return False
        with path.open("rb") as stream:
            raw = stream.read(MAX_CONFIG_BYTES + 1)
    except OSError:
        return False
    return len(raw) <= MAX_CONFIG_BYTES and hashlib.sha256(raw).hexdigest() == config["sha256"]


def _validate_plan_edits(work: Path, plan: dict, *, full_access: bool = False,
                         original_repo: Path | None = None) -> tuple[dict, list[str], dict, list[str]]:
    tracked = _list_tracked(work)
    staged = {}
    outside_staged = {}
    for number, edit in enumerate(plan["edits"], 1):
        raw_path = edit["path"]
        try:
            norm = repo_mod.relpath(raw_path).as_posix()
        except ValueError as exc:
            if not full_access:
                raise CliError(f"edit {number}: invalid or protected path: {exc}") from exc
            try:
                kind, value = full_access_mod.resolve_external_path(
                    raw_path, original_repo=Path(original_repo), work=work
                )
            except ValueError as exc2:
                raise CliError(f"edit {number}: invalid or protected path: {exc2}") from exc2
            if kind == "work":
                try:
                    norm = repo_mod.relpath(value).as_posix()
                except ValueError as exc3:
                    raise CliError(f"edit {number}: invalid or protected path: {exc3}") from exc3
            else:
                target = Path(value)
                if repo_mod.has_protected_path(target):
                    raise CliError(f"edit {number}: protected outside path refused: {target}")
                if target.is_symlink() or not target.is_file():
                    raise CliError(f"edit {number}: outside file must be an existing regular file: {target}")
                try:
                    _raw, text = repo_mod.read_text(target)
                except (OSError, ValueError, UnicodeError) as exc2:
                    raise CliError(f"edit {number}: {target}: {exc2}") from exc2
                key = str(target)
                if key not in outside_staged:
                    outside_staged[key] = {
                        "path": target,
                        "original": text,
                        "text": text,
                        "mode": stat.S_IMODE(target.stat().st_mode),
                    }
                state = outside_staged[key]
                old, new = edit["old"], edit["new"]
                count = state["text"].count(old)
                if count != 1:
                    raise CliError(f"edit {number}: old text must occur exactly once in {target} (found {count})")
                state["text"] = state["text"].replace(old, new, 1)
                continue
        if norm == CONFIG_NAME:
            raise CliError(f"edit {number}: {CONFIG_NAME} is the test configuration and cannot be edited")
        if norm not in tracked:
            probe = Path(work)
            for part in PurePosixPath(norm).parts:
                probe = probe / part
                if probe.is_symlink():
                    raise CliError(f"edit {number}: symlink access refused: {norm}")
            raise CliError(f"edit {number}: only tracked files can be edited: {norm}")
        path = _work_path(work, norm)
        if norm not in staged:
            try:
                raw, text = repo_mod.read_text(path)
            except (OSError, ValueError) as exc:
                raise CliError(f"edit {number}: {norm}: {exc}") from exc
            staged[norm] = {
                "path": path,
                "original": text,
                "text": text,
                "mode": stat.S_IMODE(path.stat().st_mode),
            }
        state = staged[norm]
        if edit.get("delete") is True:
            state["delete"] = True
            state["text"] = ""
            continue
        old, new = edit["old"], edit["new"]
        count = state["text"].count(old)
        if count != 1:
            raise CliError(f"edit {number}: old text must occur exactly once in {norm} (found {count})")
        state["text"] = state["text"].replace(old, new, 1)
    changed = sorted(name for name, state in staged.items() if state["text"] != state["original"])
    outside_changed = sorted(key for key, state in outside_staged.items() if state["text"] != state["original"])
    if not changed and not outside_changed:
        raise CliError("no_patch: plan produced no file change")
    if original_repo is not None:
        for name in changed:
            _ensure_repo_edit_writable(Path(original_repo), name)
    for key in outside_changed:
        _ensure_outside_edit_writable(Path(key), key)
    for name, state in staged.items():
        raw = state["text"].encode("utf-8")
        if len(raw) > repo_mod.MAX_FILE or b"\0" in raw:
            raise CliError(f"edited file is binary or exceeds {repo_mod.MAX_FILE} bytes: {name}")
    for key, state in outside_staged.items():
        raw = state["text"].encode("utf-8")
        if len(raw) > repo_mod.MAX_FILE or b"\0" in raw:
            raise CliError(f"edited file is binary or exceeds {repo_mod.MAX_FILE} bytes: {key}")
    return staged, changed, outside_staged, outside_changed


def _write_plan_edits(work: Path, staged: dict, changed: list[str], *,
                      outside_staged: dict | None = None, outside_changed: list[str] | None = None,
                      journal_repo=None, journal_state=None) -> list[dict]:
    outside_staged = outside_staged or {}
    outside_changed = outside_changed or []
    for name in changed:
        state = staged[name]
        path = _work_path(work, name)
        try:
            _raw, text_now = repo_mod.read_text(path)
        except (OSError, ValueError) as exc:
            raise CliError(f"{name}: {exc}") from exc
        if text_now != state["original"]:
            raise CliError("working copy changed during task: " + name)
    for key in outside_changed:
        state = outside_staged[key]
        target = Path(state["path"])
        if target.is_symlink() or not target.is_file() or repo_mod.has_protected_path(target):
            raise CliError("outside file changed during task: " + key)
        try:
            _raw, text_now = repo_mod.read_text(target)
        except (OSError, ValueError) as exc:
            raise CliError(f"{key}: {exc}") from exc
        if text_now != state["original"]:
            raise CliError("outside file changed during task: " + key)
    for name in changed:
        state = staged[name]
        if state.get("delete"):
            try:
                state["path"].unlink()
            except OSError as exc:
                raise CliError(f"{name}: {exc}") from exc
            continue
        try:
            repo_mod.write_atomic(state["path"], state["text"], state["mode"])
        except (OSError, ValueError) as exc:
            raise CliError(f"{name}: {exc}") from exc
    outside_results = []
    undo_turn_id = None
    if outside_changed:
        try:
            entries = [
                undo_journal.build_entry(
                    str(Path(outside_staged[key]["path"])),
                    outside_staged[key]["original"].encode("utf-8"),
                    outside_staged[key]["text"].encode("utf-8"),
                    mode=outside_staged[key]["mode"],
                )
                for key in outside_changed
            ]
        except (ValueError, TypeError, OSError) as exc:
            raise CliError("could not record undo journal: " + str(exc)) from exc
        if journal_repo is None:
            raise CliError("could not record undo journal: no repository")
        undo_turn_id = undo_journal.record_turn(journal_repo, entries)
        if undo_turn_id is None:
            raise CliError("could not write undo journal; outside edits were not written")
        if isinstance(journal_state, dict):
            journal_state["turn_id"] = undo_turn_id
    for key in outside_changed:
        state = outside_staged[key]
        try:
            repo_mod.write_atomic(Path(state["path"]), state["text"], state["mode"])
        except (OSError, ValueError) as exc:
            if undo_turn_id is not None:
                undo_journal.remove_turn(undo_turn_id)
                if isinstance(journal_state, dict):
                    journal_state.pop("turn_id", None)
            raise CliError(f"{key}: {exc}") from exc
        outside_results.append({
            "path": key,
            "change": "modified",
            "diff": full_access_mod.unified_diff_for(key, state["original"], state["text"]),
        })
    return outside_results


def _run_phase_tests(work: Path, run_dir: Path, selection: dict, argv: list[str],
                     timeout: int, phase: str, run_id: str,
                     require_test_evidence: bool = False) -> dict:
    """Run tests in a disposable copy outside the target repo so side effects cannot change the patch."""
    temp_root = Path(tempfile.mkdtemp(prefix="naroth-test-"))
    test_copy = temp_root / "repo"
    try:
        shutil.copytree(work, test_copy, symlinks=True)
        return runner_mod.run_test_command(
            argv=list(argv), work=test_copy, run_dir=run_dir, selection=selection,
            timeout=timeout, phase=phase, run_id=run_id,
            require_test_evidence=require_test_evidence,
        )
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


def run_task(repo, *, task_file=None, task=None, allow_tests: bool = False,
             test_timeout=None, rounds=None,
             level: str = levels.DEFAULT_LEVEL, full_access: bool = False,
             root: bool = False, apply_patch: bool = False,
             allow_implicit_config: bool = False, emit=None,
             test_only: bool = False, progress=None, memory_hint=None,
             confirmed: bool = False, callers=None, timing: bool = False,
             hide_pinned_test: bool = False) -> dict:
    """Run one coding task in a working copy of the target repository.

    Default mode writes only inside the target repo's .git/naroth-runs folder.
    Explicit --full-access can edit files outside the target repo and run tests
    directly on the host. Explicit --apply-patch can apply the saved repo patch
    to the original checkout after tests pass. No commit or push is performed.
    """
    if task_file is None and task is None:
        raise CliError("give exactly one of --task-file or --task")
    if task_file is not None and task is not None:
        raise CliError("give only one of --task-file or --task")
    if root and not full_access:
        raise CliError("--root requires --full-access; default mode stays limited")
    try:
        spec = levels.get_level(level)
    except (ValueError, TypeError):
        raise CliError("level must be one of: " + ", ".join(levels.LEVEL_NAMES))
    budgets = levels.resolve_budgets(spec.name, test_timeout=test_timeout, rounds=rounds)
    try:
        native_mod._TIMING = bool(timing)
    except Exception:
        pass
    try:
        discovery_context.reset_probe_cache()
    except Exception:
        pass
    try:
        native_mod.reset_scan_cache()
    except Exception:
        pass
    target = resolve_repo(repo)
    config = load_config(target, allow_implicit=allow_implicit_config)
    if test_only and task_file is not None:
        raise CliError("test-only run needs task text, not --task-file")
    plan = load_task_plan(task_file, edit_budget=spec.edit_budget) if task_file is not None else None
    if plan is not None:
        goal = plan["goal"]
    else:
        goal = _validate_task_text(task)
    named_inside: list[str] = []
    if plan is None:
        refusal = classify_task_refusal(goal, target, spec.name)
        if refusal is not None:
            raise refusal
        named_inside, _named_outside = resolve_task_paths(goal, target)
        if not confirmed:
            confirmation = classify_confirmation_task(goal, target)
            if confirmation is not None:
                reply = voice_mod.confirmation_question(
                    spec.name, confirmation.get("action", "change"),
                    confirmation.get("files") or [],
                )
                raise TaskConfirmationRequired(
                    reply, kind=str(confirmation.get("kind") or "confirm"),
                    files=confirmation.get("files") or [],
                )
    _ensure_repo_writable(target)
    hint = memory_hint if isinstance(memory_hint, dict) else {}
    caller_list = native_mod._clean_callers(callers)
    retry_floor = hint.get("retry_floor")
    if type(retry_floor) is not int or not 0 <= retry_floor <= 5:
        retry_floor = 0
    effective_retry = spec.retry_budget
    if plan is None:
        effective_retry = max(spec.retry_budget, retry_floor)
    progress_fn = progress if callable(progress) else None

    def note(stage):
        if progress_fn is None:
            return
        try:
            progress_fn(stage)
        except (OSError, ValueError, TypeError, RuntimeError):
            pass

    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(4)
    runs_dir = target / ".git" / "naroth-runs"
    runs_existed = runs_dir.exists()
    try:
        run_dir = _new_run_dir(target, run_id)
    except OSError as exc:
        raise CliError(
            f"repository is read-only or run storage is not writable: {target} ({exc}); no files were changed"
        ) from exc
    report = {
        "format": FORMAT,
        "status": "running",
        "exit_code": None,
        "error": None,
        "goal": goal,
        "repo": str(target),
        "run_id": run_id,
        "run_dir": str(run_dir),
        "work_copy": str(run_dir / "repo"),
        "work_branch": f"naroth/{run_id}",
        "base_commit": None,
        "original_dirty": None,
        "dirty_overlay": None,
        "level": spec.name,
        "level_budgets": budgets,
        "full_access": {
            "enabled": bool(full_access),
            "root_requested": bool(root),
            "run_as_root": False,
            "outside_edits": [],
            "outside_patch": str(run_dir / "outside.patch"),
        },
        "apply": {
            "requested": bool(apply_patch),
            "status": "pending" if apply_patch else "not_requested",
            "evidence": None,
            "verified": False,
            "counts_as_self_development": False,
            "reason": None,
        },
        "planner": None,
        "changed_files": [],
        "diff": "",
        "diff_sha256": None,
        "before_patch_sha256": None,
        "after_patch_sha256": None,
        "all_after_tests_passed": False,
        "artifacts": {
            "task": str(run_dir / ("task.json" if plan is not None else "task.txt")),
            "before_patch": str(run_dir / "before.patch"),
            "changes_patch": str(run_dir / "changes.patch"),
            "after_patch": str(run_dir / "after.patch"),
            "outside_patch": str(run_dir / "outside.patch"),
            "report": str(run_dir / "report.json"),
        },
        "tests": {},
        "native_naroth_coding_model": bool(plan is None),
        "scope": (
            "No commit or push is made. Explicit plans and free-text tasks use no external "
            "service or network. Free-text tasks use Naroth's deterministic native planner. "
            "Docker reduces risk but is not a security guarantee. Full access and "
            "--apply-patch are explicit opt-ins."
        ),
    }
    tests_report = {
        "configured_command": list(config["test"]),
        "allow_tests_flag": bool(allow_tests),
        "full_access": bool(full_access),
        "root_requested": bool(root),
        "run_as_root": False,
        "test_timeout": budgets["test_timeout"],
        "runner": "not_selected",
        "sandbox": "none",
        "docker": None,
        "reason": None,
        "warning": None,
        "baseline": {"status": "not_run"},
        "after": {"status": "not_run"},
        "applied_test": {"status": "not_run"},
        "baseline_test": {"ran": False, "status": "not_run"},
    }
    planner_report = {
        "kind": ("test-run" if test_only else (
            "explicit-edit-plan" if plan is not None else "native-naroth-planner")),
        "native_naroth": not test_only,
        "model": None,
        "native_naroth_model": False,
        "status": "not_started",
        "summary": goal,
        "edit_count": 0 if test_only else (len(plan["edits"]) if plan is not None else None),
        "round_budget": budgets["round_budget"],
        "step_budget": budgets["step_budget"],
        "step_cap": (native_mod.plan_step_cap(budgets["step_budget"])
                     if plan is None and not test_only else None),
        "chain_cap": (native_mod.MAX_CHAIN_STEPS
                      if plan is None and not test_only else None),
        "retry_budget": effective_retry,
        "attempts": 0 if test_only else (None if plan is not None else 0),
        "strategy": None,
        "callers": list(caller_list),
        "memory": None,
        "steps": 0,
        "modules": list(native_mod.MODULES) if plan is None else [],
        "evidence": {},
        "note": native_mod.NATIVE_NOTE if plan is None else "Explicit edit plan; no planner or external service is used.",
    }
    patches = {"before": b"", "changes": b"", "after": b""}
    changed_files: list[str] = []
    planned_edit_applied: bool = False
    outside_changes: list[dict] = []
    outside_journal: dict = {}
    after_ready = False
    full_access_warned = False
    apply_started = False

    def finish(status: str, *, error=None, exit_code=None, write_patches=True) -> dict:
        # A run that leaves no changed files cannot report a pass or a diff.
        if planned_edit_applied and not changed_files and not outside_changes:
            patches["changes"] = b""
            patches["after"] = patches["before"]
            if status in runner_mod.PASS_STATUSES:
                status = "no_patch"
        if write_patches:
            _write_run_file(run_dir / "before.patch", patches["before"])
            _write_run_file(run_dir / "changes.patch", patches["changes"])
            _write_run_file(run_dir / "after.patch", patches["after"])
            outside_bytes = "".join(str(item.get("diff") or "") for item in outside_changes).encode("utf-8")
            _write_run_file(run_dir / "outside.patch", outside_bytes)
            report["full_access"]["outside_edits"] = [
                {"path": item.get("path"), "change": item.get("change", "modified")}
                for item in outside_changes
            ]
            report["outside_patch_sha256"] = hashlib.sha256(outside_bytes).hexdigest()
            report["changed_files"] = list(changed_files)
            report["diff"] = patches["changes"].decode("utf-8", "replace")
            report["before_patch_sha256"] = hashlib.sha256(patches["before"]).hexdigest()
            report["after_patch_sha256"] = hashlib.sha256(patches["after"]).hexdigest()
            report["diff_sha256"] = hashlib.sha256(patches["changes"]).hexdigest()
        if report["apply"]["requested"] and report["apply"]["status"] == "pending":
            report["apply"].update(
                status="not_applied",
                evidence=status,
                verified=status == runner_mod.PASS_VERIFIED,
                reason="--apply-patch requires a reported pass; task status is " + status,
            )
        if exit_code is None:
            exit_code = (EXIT_PASSED if status in runner_mod.PASS_STATUSES
                         else EXIT_TESTS_NOT_RUN if status == "tests_not_run" else EXIT_FAILED)
        report["status"] = status
        report["evidence"] = status
        report["exit_code"] = exit_code
        report["error"] = error
        report["planner"] = planner_report
        report["tests"] = tests_report
        report["all_after_tests_passed"] = (
            tests_report.get("after", {}).get("status") in runner_mod.PASS_STATUSES
            and bool(report["apply"].get("requested"))
            and report["apply"].get("status") == "applied"
        )
        report["apply"]["counts_as_self_development"] = False
        if report["apply"].get("evidence") is None:
            report["apply"]["evidence"] = status
            report["apply"]["verified"] = status == runner_mod.PASS_VERIFIED
        _write_run_file(run_dir / "report.json", (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        return report

    try:
        note("thinking")
        if plan is not None:
            (run_dir / "task.json").write_bytes(plan["raw"])
        else:
            (run_dir / "task.txt").write_text(goal + "\n", encoding="utf-8")
        prepared = _prepare_work_copy(target, run_dir, run_id)
        work = prepared["work"]
        head = prepared["head"]
        report["base_commit"] = head
        report["original_dirty"] = prepared["original_dirty"]
        report["dirty_overlay"] = prepared["overlay"]

        if not config.get("implicit"):
            config_in_work = _work_path(work, CONFIG_NAME)
            if config_in_work.is_dir():
                raise CliError("working copy .naroth.json is a directory")
            if config_in_work.is_symlink() or not config_in_work.is_file() or config_in_work.read_bytes() != config["raw"]:
                if config_in_work.is_symlink():
                    raise CliError("working copy .naroth.json is a symlink")
                _atomic_write_bytes(config_in_work, config["raw"], stat.S_IMODE((target / CONFIG_NAME).stat().st_mode))
            if not _config_matches(work, config):
                raise CliError("working copy .naroth.json does not match the target repository")

        before_tree = _tree_snapshot(work, run_dir, "before")
        patches["before"] = _diff(work, head, before_tree)

        selection = runner_mod.choose_runner(
            allow_tests, config["docker_image"], full_access=full_access, root_requested=bool(root)
        )
        tests_report.update({
            "runner": selection["name"],
            "sandbox": selection["sandbox"],
            "isolation": selection.get("isolation"),
            "docker": selection["docker"],
            "reason": selection["reason"],
            "full_access": bool(full_access),
            "run_as_root": bool(selection.get("run_as_root")),
            "root_requested": bool(root),
        })
        report["full_access"]["run_as_root"] = bool(selection.get("run_as_root"))
        if full_access:
            warning = runner_mod.full_access_warning(
                config["test"], run_as_root=bool(selection.get("run_as_root")),
                root_requested=bool(root), euid=selection.get("euid"),
            )
            tests_report["warning"] = warning
            print(warning, file=sys.stderr, flush=True)
            full_access_warned = True
        effective_timeout = min(budgets["test_timeout"], TEST_RUN_CAP_SECONDS)
        note("reading")
        if test_only:
            report["test_only"] = True
            tests_report["mode"] = "test-only"
            planner_report["status"] = "tests_only"
            note("running tests")
            if selection["name"] == "skipped":
                print("naroth: " + selection["reason"], file=sys.stderr, flush=True)
                return finish("tests_not_run", error=None)
            after = _run_phase_tests(
                work, run_dir, selection, config["test"], effective_timeout, "after", run_id,
                require_test_evidence=True,
            )
            tests_report["after"] = after
            if runner_mod.is_verified_evidence(after):
                status, error = runner_mod.PASS_VERIFIED, None
            elif after.get("status") in runner_mod.PASS_STATUSES:
                # A missing evidence label is treated as unverified.
                status, error = runner_mod.PASS_UNVERIFIED, runner_mod.IN_BAND_NO_SKILL_LINE
            elif after["status"] == "passed_untrusted":
                status = "passed_untrusted"
                error = (
                    "the tests reported a pass, but the run is not verified: "
                    "a test file that runs code in the test process can forge an in-band proof"
                )
            elif after["status"] == "failed":
                status = "tests_failed"
                reason = after.get("reason")
                error = "configured tests ended with status failed"
                if planner_report.get("status") in ("planned", "applied", "validated"):
                    report["probe_mismatch"] = {
                        "probe": "pass",
                        "pinned_test": "fail",
                        "planner_status": planner_report.get("status"),
                        "strategy": planner_report.get("strategy"),
                        "failing_test": (after.get("reason") or "pinned test"),
                    }
                if reason:
                    error += ": " + str(reason)
                if full_access:
                    error += f"; left: full-access tests may have changed {target}; run directory {run_dir}"
                else:
                    error += f"; left: original checkout unchanged; work copy {work}; run directory {run_dir}"
            elif after["status"] == "timeout":
                status, error = "test_timeout", "configured tests timed out"
            elif after["status"] == "tests_skipped":
                status, error = "tests_skipped", "configured tests skipped; a pass requires executed tests with 0 failures, 0 errors, and 0 skipped: " + str(after.get("reason") or "skipped tests")
            elif after["status"] == "no_tests":
                status, error = "no_tests", "configured tests ran no tests; a pass requires at least 1 executed test: " + str(after.get("reason") or "0 tests")
            elif after["status"] == "incomplete_tests":
                status, error = "incomplete_tests", "configured tests did not finish with a complete pass summary: " + str(after.get("reason") or "incomplete output")
            else:
                status, error = "test_runner_error", "test runner reported " + after["status"]
            return finish(status, error=error)

        pre_baseline = None
        failure_context = None
        try:
            native_mod._PLAN_DEADLINE = budgets.get("plan_deadline", 45)
            native_mod._PLAN_START = __import__("time").monotonic()
            native_mod._PLAN_ACTIVE = True
        except Exception:
            pass
        try:
            _runs_baseline = (
                plan is None and selection["name"] != "skipped"
                and (native_mod.task_requires_failure_discovery(
                        work, goal, named_paths=named_inside or None)
                     or native_mod.task_names_target_function(
                        work, goal, named_paths=named_inside or None))
            )
        except native_mod.PlanDeadlineReached:
            _runs_baseline = False
        if _runs_baseline:
            if not full_access_warned:
                warning = (
                    runner_mod.docker_warning(selection["docker"]["image_id"], config["test"])
                    if selection["name"] == "docker"
                    else runner_mod.direct_warning(config["test"])
                )
                tests_report["warning"] = warning
                print(warning, file=sys.stderr, flush=True)
                full_access_warned = True
            if selection.get("run_as_root") and os.geteuid() != 0:
                try:
                    selection["sudo_path"] = runner_mod.preauthenticate_sudo()
                except runner_mod.RunnerUnavailable as exc:
                    tests_report["baseline"] = {
                        "phase": "baseline", "runner": "direct-unsandboxed", "sandbox": "none",
                        "command": list(config["test"]), "status": "runner_error", "exit_code": None,
                        "seconds": 0.0, "output": str(exc), "log_path": None,
                        "warning": tests_report.get("warning"),
                        "full_access": True, "run_as_root": True,
                    }
                    planner_report["status"] = "not_started"
                    patches["changes"] = b""
                    patches["after"] = patches["before"]
                    return finish(
                        "baseline_test_error",
                        error="root authentication failed; no tests or edits were applied: " + str(exc),
                    )
            note("running tests")
            pre_baseline = _run_phase_tests(
                work, run_dir, selection, config["test"], effective_timeout, "baseline", run_id
            )
            tests_report["baseline"] = pre_baseline
            tests_report["baseline_test"] = {"ran": True, "status": pre_baseline.get("status")}
            if pre_baseline["status"] in ("timeout", "runner_error"):
                planner_report["status"] = "not_started"
                patches["changes"] = b""
                patches["after"] = patches["before"]
                return finish("baseline_test_error", error="baseline test runner " + pre_baseline["status"] + "; no patch was applied")
            if pre_baseline["status"] in runner_mod.PASS_STATUSES:
                planner_report.update({
                    "status": "not_run",
                    "summary": "configured tests passed; nothing needs to change",
                    "strategy": None,
                    "steps": 0,
                    "attempts": 0,
                    "target": None,
                    "evidence": {},
                })
                patches["changes"] = b""
                patches["after"] = patches["before"]
                return finish("refused", error="configured tests passed; nothing needs to change", exit_code=EXIT_FAILED)
            if pre_baseline["status"] == "failed":
                _t0 = time.monotonic() if timing else None
                failure_context = gap_discovery.parse_failing_test_context(
                    str(pre_baseline.get("output") or ""), work,
                )
                if timing:
                    print("timing attempt 1 resolve %.3fs" % (time.monotonic() - _t0), file=sys.stderr, flush=True)
                if failure_context is None:
                    reason = (
                        "failing test output could not be parsed into a test id, frames, "
                        "assertion, and error line; refusing to guess an oracle"
                    )
                    planner_report.update({
                        "status": "refused", "summary": reason, "strategy": None,
                        "steps": 0, "attempts": 0, "target": None, "evidence": {},
                    })
                    patches["changes"] = b""
                    patches["after"] = patches["before"]
                    return finish("refused", error=reason, exit_code=EXIT_FAILED)
                if failure_context.get("refusal_reason"):
                    reason = str(failure_context["refusal_reason"])
                    planner_report.update({
                        "status": "refused", "summary": reason, "strategy": None,
                        "steps": 0, "attempts": 0, "target": None,
                        "evidence": {"failure": failure_context},
                    })
                    patches["changes"] = b""
                    patches["after"] = patches["before"]
                    return finish("refused", error=reason, exit_code=EXIT_FAILED)
            else:
                reason = (
                    f"configured tests ended with status {pre_baseline['status']}; "
                    "no failing test and no honest oracle to repair from"
                )
                planner_report.update({
                    "status": "refused", "summary": reason, "strategy": None,
                    "steps": 0, "attempts": 0, "target": None, "evidence": {},
                })
                patches["changes"] = b""
                patches["after"] = patches["before"]
                return finish("refused", error=reason, exit_code=EXIT_FAILED)
        staged = None
        plan_changed: list[str] = []
        outside_staged = {}
        outside_plan_changed: list[str] = []
        active_plan = plan
        if plan is not None:
            try:
                staged, plan_changed, outside_staged, outside_plan_changed = _validate_plan_edits(
                    work, plan, full_access=full_access, original_repo=target
                )
            except CliError as exc:
                planner_report["status"] = "rejected"
                patches["changes"] = b""
                patches["after"] = patches["before"]
                status = "no_patch" if str(exc).startswith("no_patch:") else "task_rejected"
                return finish(status, error=str(exc))
            planner_report["status"] = "validated"
        else:
            _round_cap = ROUND_WALL_CLOCK_CAP_SECONDS
            _round_timed_out = False
            def _round_alarm_handler(signum, frame):
                raise TimeoutError("round wall-clock cap exceeded")
            _prev_handler = signal.signal(signal.SIGALRM, _round_alarm_handler)
            signal.alarm(_round_cap)
            try:
                _t0 = time.monotonic() if timing else None
                native_result = native_mod.plan(
                work, goal, step_budget=budgets["step_budget"],
                retry_budget=effective_retry, emit=emit,
                test_command=config["test"], memory_hint=hint or None,
                named_paths=named_inside or None, callers=caller_list or None,
                test_failure_context=failure_context,
                attempt_budget=budgets.get("attempt_budget", 40),
                plan_deadline=budgets.get("plan_deadline", 45),
                hide_pinned_test=hide_pinned_test,
            )
                if timing:
                    try:
                        _st = native_mod._STRATEGY_TIMING
                        for _n, (_tot, _hits) in sorted(_st.items(), key=lambda kv: -kv[1][0]):
                            print("strategy %s %.1fs hits %d" % (_n, _tot, _hits), file=sys.stderr, flush=True)
                    except Exception:
                        pass
                    print("timing attempt 1 plan %.3fs" % (time.monotonic() - _t0), file=sys.stderr, flush=True)
            except TimeoutError:
                _round_timed_out = True
                native_result = {"status": "round_timeout", "summary": "round wall-clock cap exceeded", "plan": None}
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, _prev_handler)
            if _round_timed_out:
                print("naroth: round wall-clock cap exceeded (" + str(_round_cap) + "s); stopping", file=sys.stderr, flush=True)
            planner_report.update({
                "status": native_result.get("status", "unsupported"),
                "summary": native_result.get("summary", ""),
                "strategy": native_result.get("strategy"),
                "steps": native_result.get("steps", 0),
                "attempts": native_result.get("attempts", 0),
                "mutations_tried": native_result.get("mutations_tried"),
                "candidates_tried": native_result.get("candidates_tried"),
            "probes": discovery_context.probe_count(),
                "step_budget": budgets["step_budget"],
                "step_cap": native_result.get(
                    "step_cap", native_mod.plan_step_cap(budgets["step_budget"])
                ),
                "chain_cap": native_result.get("chain_cap", native_mod.MAX_CHAIN_STEPS),
                "retry_budget": native_result.get("retry_budget", effective_retry),
                "callers": list(native_result.get("callers", caller_list)),
                "memory": native_result.get("memory"),
                "evidence": native_result.get("evidence", {}),
                "modules": native_result.get("modules", list(native_mod.MODULES)),
                "note": native_result.get("note", native_mod.NATIVE_NOTE),
                "target": native_result.get("target"),
            })
            active_plan = native_result.get("plan")
            if active_plan is None:
                if native_result.get("status") == "no_candidate":
                    return finish("no_candidate", error=native_result.get("summary") or "attempt cap reached")
                if named_inside:
                    raise TaskPathRefused(
                        voice_mod.task_path_mismatch_reply(spec.name, named_inside, None),
                        kind="named_path", named=named_inside, planned=[],
                    )
                planner_report["edit_count"] = 0
                patches["changes"] = b""
                patches["after"] = patches["before"]
                try:
                    from . import selfdev as selfdev_mod
                    selfdev_mod.record_abstention(
                        goal, target, named_inside, "planner_failed",
                    )
                except Exception:
                    pass
                return finish(
                    "planner_failed",
                    error=native_result.get("summary") or (
                        "Naroth native planner could not plan this task; use --task-file PLAN.json"
                    ),
                )
            planned_paths = []
            for edit in active_plan.get("edits", []):
                path = str(edit.get("path") or "")
                if path and path not in planned_paths:
                    planned_paths.append(path)
            related_paths = {
                str(item) for item in (native_result.get("related_paths") or [])
            }
            if named_inside:
                disallowed = [
                    path for path in planned_paths
                    if path not in named_inside and path not in related_paths
                ]
                if disallowed:
                    raise TaskPathRefused(
                        voice_mod.task_path_mismatch_reply(spec.name, named_inside, planned_paths),
                        kind="mismatch", named=named_inside, planned=planned_paths,
                    )
            planner_report["edit_count"] = len(active_plan["edits"])
            try:
                staged, plan_changed, outside_staged, outside_plan_changed = _validate_plan_edits(
                    work, active_plan, full_access=full_access, original_repo=target
                )
            except CliError as exc:
                planner_report["status"] = "rejected"
                patches["changes"] = b""
                patches["after"] = patches["before"]
                return finish(
                    "planner_failed",
                    error="native planner edit could not be validated: " + str(exc),
                )
            planner_report["status"] = "validated"
        if selection["name"] != "skipped" and pre_baseline is not None:
            baseline = pre_baseline
        if selection["name"] != "skipped" and pre_baseline is None:
            if not full_access_warned:
                warning = (
                    runner_mod.docker_warning(selection["docker"]["image_id"], config["test"])
                    if selection["name"] == "docker"
                    else runner_mod.isolated_warning(config["test"])
                    if selection["name"] == "isolated-local"
                    else runner_mod.direct_warning(config["test"])
                )
                tests_report["warning"] = warning
                print(warning, file=sys.stderr, flush=True)
            if selection.get("run_as_root") and os.geteuid() != 0:
                try:
                    selection["sudo_path"] = runner_mod.preauthenticate_sudo()
                except runner_mod.RunnerUnavailable as exc:
                    tests_report["baseline"] = {
                        "phase": "baseline", "runner": "direct-unsandboxed", "sandbox": "none",
                        "command": list(config["test"]), "status": "runner_error", "exit_code": None,
                        "seconds": 0.0, "output": str(exc), "log_path": None,
                        "warning": tests_report.get("warning"),
                        "full_access": True, "run_as_root": True,
                    }
                    planner_report["status"] = "not_applied" if active_plan is not None else "not_started"
                    patches["changes"] = b""
                    patches["after"] = patches["before"]
                    return finish(
                        "baseline_test_error",
                        error="root authentication failed; no tests or edits were applied: " + str(exc),
                    )
            note("running tests")
            baseline = _run_phase_tests(
                work, run_dir, selection, config["test"], effective_timeout, "baseline", run_id
            )
            tests_report["baseline"] = baseline
            if baseline["status"] in ("timeout", "runner_error"):
                planner_report["status"] = "not_applied" if plan is not None else "not_started"
                patches["changes"] = b""
                patches["after"] = patches["before"]
                return finish("baseline_test_error", error="baseline test runner " + baseline["status"] + "; no patch was applied")

        if active_plan is not None:
            note("editing")
            try:
                outside_changes = _write_plan_edits(
                    work, staged, plan_changed,
                    outside_staged=outside_staged, outside_changed=outside_plan_changed,
                    journal_repo=target, journal_state=outside_journal,
                )
            except CliError as exc:
                planner_report["status"] = "rejected"
                patches["changes"] = b""
                patches["after"] = patches["before"]
                return finish("task_rejected" if plan is not None else "planner_failed", error=str(exc))
            planner_report["status"] = "applied"
            planned_edit_applied = True
        config_unchanged = _config_matches(work, config)
        after_tree = _tree_snapshot(work, run_dir, "after")
        patches["changes"] = _diff(work, before_tree, after_tree)
        patches["after"] = _diff(work, head, after_tree)
        changed_files = _changed_files(work, before_tree, after_tree)
        after_ready = True

        if not config_unchanged:
            return finish("task_rejected", error="the task changed .naroth.json; tests were not run")
        if planner_report.get("status") != "applied":
            return finish("planner_failed", error=planner_report.get("summary") or "planner did not finish")
        if (not patches["changes"] or not changed_files) and not outside_changes:
            return finish("no_patch", error="planner produced no file change")
        if selection["name"] == "skipped":
            print("naroth: " + selection["reason"], file=sys.stderr, flush=True)
            return finish("tests_not_run", error=None)

        note("running tests")
        _t0 = time.monotonic() if timing else None
        after = _run_phase_tests(
            work, run_dir, selection, config["test"], effective_timeout, "after", run_id
        )
        tests_report["after"] = after
        if timing:
            print("timing attempt 1 verify %.3fs" % (time.monotonic() - _t0), file=sys.stderr, flush=True)
        if runner_mod.is_verified_evidence(after):
            status, error = runner_mod.PASS_VERIFIED, None
        elif after.get("status") in runner_mod.PASS_STATUSES:
            # A missing evidence label is treated as unverified.
            status, error = runner_mod.PASS_UNVERIFIED, runner_mod.IN_BAND_NO_SKILL_LINE
        elif after["status"] == "passed_untrusted":
            status = "passed_untrusted"
            error = (
                "the tests reported a pass, but the run is not verified: "
                "a test file that runs code in the test process can forge an in-band proof"
            )
        elif after["status"] == "failed":
            status = "tests_failed"
            reason = after.get("reason")
            error = "configured tests ended with status failed"
            # Record a probe/pinned-test mismatch when the planner claimed a pass.
            if planner_report.get("status") in ("planned", "applied", "validated"):
                report["probe_mismatch"] = {
                    "probe": "pass",
                    "pinned_test": "fail",
                    "planner_status": planner_report.get("status"),
                    "strategy": planner_report.get("strategy"),
                    "failing_test": (after.get("reason") or "pinned test"),
                }
            if reason:
                error += ": " + str(reason)
            if full_access:
                error += f"; left: full-access tests may have changed {target}; run directory {run_dir}"
            else:
                error += (
                    f"; left: original checkout unchanged; work copy {work}; run directory {run_dir}"
                )
        elif after["status"] == "timeout":
            status, error = "test_timeout", "configured tests timed out"
        elif after["status"] == "tests_skipped":
            status, error = "tests_skipped", "configured tests skipped; a pass requires executed tests with 0 failures, 0 errors, and 0 skipped: " + str(after.get("reason") or "skipped tests")
        elif after["status"] == "no_tests":
            status, error = "no_tests", "configured tests ran no tests; a pass requires at least 1 executed test: " + str(after.get("reason") or "0 tests")
        elif after["status"] == "incomplete_tests":
            status, error = "incomplete_tests", "configured tests did not finish with a complete pass summary: " + str(after.get("reason") or "incomplete output")
        else:
            status, error = "test_runner_error", "test runner reported " + after["status"]
        # Apply rule: an in-band pass (passed_unverified) may apply the patch,
        # because the user asked for a code change. An applied patch is NOT proof
        # that tests passed. It never commits or pushes, never promotes a skill,
        # and never counts as self-development evidence. Only passed_verified
        # evidence may do those things.
        if status in runner_mod.PASS_STATUSES and apply_patch and report["apply"]["status"] == "pending":
            _edit_t0 = time.monotonic() if timing else None
            if not changed_files or not patches["changes"]:
                report["apply"].update(
                    status="not_applied", evidence=status,
                    verified=status == runner_mod.PASS_VERIFIED,
                    reason="no repository patch to apply",
                )
            else:
                patch_path = run_dir / "changes.patch"
                _write_run_file(patch_path, patches["changes"])
                undo_turn_id = None
                previous_turn_id = outside_journal.get("turn_id") if isinstance(outside_journal, dict) else None
                try:
                    entries = undo_journal.capture_patch_entries(target, work, changed_files)
                    if previous_turn_id:
                        if not undo_journal.extend_turn(previous_turn_id, entries):
                            raise ValueError("could not update undo journal; no changes applied")
                        undo_turn_id = previous_turn_id
                    else:
                        undo_turn_id = undo_journal.record_turn(target, entries)
                        if undo_turn_id is None:
                            raise ValueError("could not write undo journal; no changes applied")
                    apply_started = True
                    repo_mod.git(target, "apply", "--check", str(patch_path))
                    repo_mod.git(target, "apply", str(patch_path))
                    if timing:
                        print("timing attempt 1 edit %.3fs" % (time.monotonic() - _edit_t0), file=sys.stderr, flush=True)
                except (ValueError, OSError) as exc:
                    if undo_turn_id is not None and undo_turn_id != previous_turn_id:
                        undo_journal.remove_turn(undo_turn_id)
                    report["apply"].update(
                        status="failed", evidence=status,
                        verified=status == runner_mod.PASS_VERIFIED,
                        reason=str(exc)[:1000],
                    )
                    return finish("apply_failed", error="could not apply patch to the original checkout: " + str(exc)[:500])
                report["apply"].update(
                    status="applied",
                    evidence=status,
                    verified=status == runner_mod.PASS_VERIFIED,
                    counts_as_self_development=False,
                    reason=(
                        "changes.patch applied to the original checkout; no commit or push was made. "
                        "An applied patch is a code change, not proof that tests passed"
                    ),
                )
                # Run the pinned test in the target repo after apply, and record
                # it as applied_test next to tests.baseline and tests.after.
                try:
                    if hide_pinned_test:
                        applied_result = {"phase": "applied", "status": "hidden", "reason": "pinned test hidden", "output": ""}
                    else:
                        applied_result = runner_mod.run_test_command(
                        argv=list(config["test"]), work=target, run_dir=run_dir,
                        selection=selection, timeout=effective_timeout,
                        phase="applied", run_id=run_id,
                        require_test_evidence=False,
                    )
                except (OSError, ValueError, subprocess.SubprocessError, UnicodeError, KeyError, TypeError) as exc:
                    applied_result = {
                        "phase": "applied", "status": "runner_error",
                        "reason": str(exc)[:500], "output": "",
                    }
                tests_report["applied_test"] = applied_result
                _applied_status = applied_result.get("status")
                if _applied_status != "hidden" and _applied_status not in runner_mod.PASS_STATUSES:
                    status = "tests_failed"
                    error = "applied repository test failed: " + str(_applied_status)
        if report["apply"]["requested"] and report["apply"].get("status") == "pending":
            report["apply"].update(
                status="not_applied", evidence=status,
                verified=status == runner_mod.PASS_VERIFIED,
                reason="--apply-patch requires a reported pass; task status is " + status,
            )
        return finish(status, error=error)
    except KeyboardInterrupt:
        target_maybe_changed = (
            bool(full_access) or bool(outside_changes) or apply_started
            or report["apply"]["status"] in ("applied", "failed")
        )
        if target_maybe_changed:
            leftovers = []
            if full_access:
                leftovers.append(f"full-access tests may have changed {target}; review it for changes")
            if apply_started or report["apply"]["status"] in ("applied", "failed"):
                leftovers.append(f"target repository {target} may have changed during --apply-patch")
            for item in outside_changes:
                leftovers.append(f"outside edit {item.get('path')}")
            leftovers.append(f"run directory {run_dir}")
            detail = "Left: " + "; ".join(leftovers)
            try:
                finish("interrupted", error=detail, exit_code=130)
            except (CliError, OSError, ValueError):
                pass
            raise KeyboardInterrupt(detail)
        problems = _remove_interrupted_run(run_dir, runs_dir, runs_existed)
        if problems:
            leftovers = [f"run directory {run_dir}"] + problems
            detail = "Left: " + "; ".join(leftovers)
            try:
                finish("interrupted", error=detail, exit_code=130)
            except (CliError, OSError, ValueError):
                pass
            raise KeyboardInterrupt(detail)
        raise
    except TaskPathRefused:
        if not after_ready:
            patches["changes"] = b""
            patches["after"] = patches["before"]
        try:
            _remove_interrupted_run(run_dir, runs_dir, runs_existed)
        except (CliError, OSError, ValueError):
            pass
        raise
    except (CliError, ValueError, OSError, subprocess.SubprocessError, UnicodeError, KeyError, TypeError) as exc:
        if not after_ready:
            patches["changes"] = b""
            patches["after"] = patches["before"]
        return finish("error", error=str(exc), write_patches=True)


def apply_approved_patch(session, report: dict) -> None:
    """Apply the saved patch to the original checkout after approval.

    Apply rule: an in-band pass (passed_unverified) may apply the patch because
    the user asked for a code change, but an applied patch is never proof that
    tests passed. It never commits or pushes, never promotes a skill, and never
    counts as self-development evidence; only passed_verified may do those.
    """
    if not isinstance(report, dict):
        return
    apply_info = report.get("apply")
    if not isinstance(apply_info, dict):
        apply_info = {}
        report["apply"] = apply_info
    apply_info["requested"] = True
    artifacts = report.get("artifacts") if isinstance(report.get("artifacts"), dict) else {}
    status = str(report.get("status") or "unknown")
    if status not in runner_mod.PASS_STATUSES:
        apply_info.update(
            status="not_applied", evidence=status, verified=False,
            counts_as_self_development=False,
            reason="--apply-patch requires a reported pass; task status is " + status,
        )
        session._update_report_file(report, artifacts)
        return
    patch_path = artifacts.get("changes_patch")
    changed = report.get("changed_files")
    diff = report.get("diff")
    has_changes = (
        (isinstance(changed, (list, tuple)) and any(str(item).strip() for item in changed))
        or (isinstance(diff, str) and diff.strip())
    )
    verified = status == runner_mod.PASS_VERIFIED
    if not has_changes or not isinstance(patch_path, str) or not patch_path.strip():
        apply_info.update(
            status="not_applied", evidence=status, verified=verified,
            counts_as_self_development=False, reason="no repository patch to apply",
        )
        session._update_report_file(report, artifacts)
        return
    changed_paths = list(changed) if isinstance(changed, (list, tuple)) else []
    work_text = report.get("work_copy")
    work_dir = Path(work_text) if isinstance(work_text, str) and work_text.strip() else None
    undo_turn_id = None
    snapshots = None
    try:
        if work_dir is not None and work_dir.is_dir():
            entries = undo_journal.capture_patch_entries(session.repo, work_dir, changed_paths)
            undo_turn_id = undo_journal.record_turn(session.repo, entries, session.home)
            if undo_turn_id is None:
                raise ValueError("could not write undo journal; no changes applied")
        else:
            snapshots = undo_journal.capture_old_snapshots(session.repo, changed_paths)
        repo_mod.git(session.repo, "apply", "--check", patch_path)
        repo_mod.git(session.repo, "apply", patch_path)
    except (ValueError, OSError) as exc:
        if undo_turn_id is not None:
            undo_journal.remove_turn(undo_turn_id, session.home)
        apply_info.update(
            status="failed", evidence=status, verified=verified,
            counts_as_self_development=False, reason=str(exc)[:1000],
        )
        report["status"] = "apply_failed"
        report["evidence"] = "apply_failed"
        report["error"] = "could not apply patch to the original checkout: " + str(exc)[:500]
        report["exit_code"] = EXIT_FAILED
    else:
        if undo_turn_id is None:
            try:
                entries = undo_journal.entries_after_apply(session.repo, snapshots or [])
                undo_journal.record_turn(session.repo, entries, session.home)
            except (ValueError, OSError, TypeError):
                pass
        apply_info.update(
            status="applied", evidence=status, verified=verified,
            counts_as_self_development=False,
            reason=(
                "changes.patch applied to the original checkout; no commit or push was made. "
                "An applied patch is a code change, not proof that tests passed"
            ),
        )
    session._update_report_file(report, artifacts)


def format_human(report: dict, *, color: bool = False) -> str:
    """Render the Omnivareth human report. Plain output is the default."""
    return theme.render_human(report, level=report.get("level") or levels.DEFAULT_LEVEL, color=color)
