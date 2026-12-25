"""Opt-in full-access path helpers and local workspace.

Default mode never imports this behavior into its path guards. Full access is
only enabled by an explicit launch flag. It lifts the repository boundary for
existing regular text files and external path tools, while the original target
checkout stays untouched unless the separate --apply-patch flag is used after
tests pass. Protected names and paths with any symlink component stay refused
before any read or write.
"""
from __future__ import annotations

import difflib
import os
from pathlib import Path
import stat

from . import repo
from .config import CliError


def _has_symlink_component(path: Path) -> bool:
    """Return True when the path or any parent directory is a symlink."""
    current = Path(os.path.abspath(str(path)))
    while True:
        try:
            if current.is_symlink():
                return True
        except OSError:
            return True
        parent = current.parent
        if parent == current:
            return False
        current = parent


def _raw_has_symlink_component(path: Path, base: Path) -> bool:
    """Check raw path components for symlinks before lexical normalization."""
    if path.is_absolute():
        current = Path(path.anchor)
        parts = path.parts[1:] if path.anchor else path.parts
    else:
        current = Path(base)
        parts = path.parts
    for part in parts:
        if part in ("", ".", path.anchor):
            continue
        if part == "..":
            current = current.parent
            continue
        current = current / part
        try:
            if current.is_symlink():
                return True
        except OSError:
            return True
    return False


def resolve_external_path(raw_path: str, *, original_repo: Path, work: Path):
    """Resolve an absolute or parent-escaping path.

    Returns ("work", relative_path) when it points inside the target repo or
    working copy, otherwise ("outside", resolved_absolute_path).
    Raises ValueError for invalid paths or normal relative paths that failed
    the default guard (for example protected files).
    """
    if (not isinstance(raw_path, str) or not raw_path or len(raw_path) > 1000
            or "\0" in raw_path or any(ord(c) < 32 for c in raw_path)):
        raise ValueError("invalid path")
    path = Path(raw_path)
    if not path.is_absolute() and ".." not in path.parts:
        raise ValueError("invalid or protected path inside the working copy")
    original = Path(original_repo).resolve()
    root = Path(work).resolve()
    raw = path if path.is_absolute() else original / path
    if _raw_has_symlink_component(path, original):
        raise ValueError("outside symlink path refused: " + str(raw))
    candidate = Path(os.path.abspath(str(raw)))
    if repo.has_protected_path(candidate):
        raise ValueError("protected outside path refused: " + str(candidate))
    if _has_symlink_component(candidate):
        raise ValueError("outside symlink path refused: " + str(candidate))
    resolved = candidate.resolve(strict=False)
    if repo.has_protected_path(resolved):
        raise ValueError("protected outside path refused: " + str(resolved))
    if _has_symlink_component(resolved):
        raise ValueError("outside symlink path refused: " + str(resolved))
    if resolved.is_relative_to(root):
        return "work", resolved.relative_to(root).as_posix()
    if resolved.is_relative_to(original):
        return "work", resolved.relative_to(original).as_posix()
    return "outside", resolved


def unified_diff_for(path, old_text: str, new_text: str, *, created: bool = False) -> str:
    """Return a readable unified diff for an outside file change."""
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    path_text = str(path)
    fromfile = "/dev/null" if created else (f"a{path_text}" if path_text.startswith("/") else f"a/{path_text}")
    tofile = f"b{path_text}" if path_text.startswith("/") else f"b/{path_text}"
    lines = list(difflib.unified_diff(old_lines, new_lines, fromfile=fromfile, tofile=tofile, lineterm=""))
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


class FullAccessWorkspace(repo.Workspace):
    """Workspace subclass that allows explicit read/replace/create outside the repo.

    Tools without an explicit external path use the original Naroth guards.
    Relative normal paths stay inside the working copy. Absolute paths, or
    relative paths with '..', can address files outside the target repository.
    Paths that resolve into the original target checkout are redirected to the
    matching working-copy path so the owner's checkout stays untouched.
    """

    def __init__(self, root, *, original_repo, tests=(), timeout=120):
        super().__init__(root, tests=tests, timeout=timeout)
        self.original_repo = Path(original_repo).resolve()
        self.outside = {}
        self.outside_paths = set()

    def edit_allowed(self, path):
        if path not in self.changed and path not in self.outside_paths:
            if len(self.changed) + len(self.outside_paths) >= repo.MAX_FILES:
                raise ValueError("changed-file budget exhausted")

    def _resolve(self, raw_path):
        path = Path(raw_path) if isinstance(raw_path, str) else None
        if path is not None and (path.is_absolute() or ".." in path.parts):
            return resolve_external_path(raw_path, original_repo=self.original_repo, work=self.root)
        try:
            return resolve_external_path(raw_path, original_repo=self.original_repo, work=self.root)
        except ValueError:
            return "work", raw_path

    def _outside_change(self, key: str, original: str | None, mode: int):
        if key not in self.outside:
            self.outside[key] = {"original": original, "mode": mode, "created": original is None}
        self.outside_paths.add(key)

    def dispatch(self, action):
        if not isinstance(action, dict):
            return super().dispatch(action)
        tool = action.get("tool")
        if tool not in ("read", "replace", "create"):
            return super().dispatch(action)
        raw_path = action.get("path")
        if not isinstance(raw_path, str):
            return super().dispatch(action)
        kind, value = self._resolve(raw_path)
        if kind == "work":
            if value != raw_path:
                action = dict(action)
                action["path"] = value
            return super().dispatch(action)

        target = Path(value)
        if repo.has_protected_path(target):
            raise ValueError("protected path refused")
        if tool == "read":
            if target.is_symlink() or not target.is_file():
                raise ValueError("not a regular file")
            raw, text = repo.read_text(target)
            start, end = action.get("start", 1), action.get("end", 100)
            if type(start) is not int or type(end) is not int or not 1 <= start <= end or end - start > 199:
                raise ValueError("invalid line range")
            lines = text.splitlines()
            return {
                "path": str(target),
                "sha256": repo.sha(raw),
                "total_lines": len(lines),
                "text": repo.clip("\n".join(f"{i}: {lines[i - 1]}" for i in range(start, min(end, len(lines)) + 1))),
            }
        if tool == "replace":
            if target.is_symlink() or not target.is_file():
                raise ValueError("not a regular file")
            self.edit_allowed(str(target))
            raw, text = repo.read_text(target)
            if action.get("sha256") != repo.sha(raw):
                raise ValueError("stale source; read again")
            old, new = action.get("old"), action.get("new")
            if not isinstance(old, str) or not old or not isinstance(new, str) or text.count(old) != 1:
                raise ValueError("old text must occur exactly once")
            updated = text.replace(old, new, 1)
            if updated == text:
                raise ValueError("no change")
            mode = stat.S_IMODE(target.stat().st_mode)
            self._outside_change(str(target), text, mode)
            repo.write_atomic(target, updated, mode)
            return {"path": str(target), "sha256": repo.sha(updated.encode("utf-8")), "status": "edited"}
        # create
        self.edit_allowed(str(target))
        if target.exists() or target.is_symlink():
            raise ValueError("file already exists")
        content = action.get("content")
        if not isinstance(content, str):
            raise ValueError("content must be text")
        self._outside_change(str(target), None, 0o644)
        try:
            repo.write_atomic(target, content, 0o644)
        except Exception:
            self.outside.pop(str(target), None)
            self.outside_paths.discard(str(target))
            raise
        return {"path": str(target), "status": "created"}

    def outside_changes(self) -> list[dict]:
        changes = []
        for key in sorted(self.outside):
            info = self.outside[key]
            target = Path(key)
            try:
                current = target.read_text(encoding="utf-8") if target.is_file() else ""
            except (OSError, UnicodeError) as exc:
                raise CliError(
                    "full-access outside-changes step read failed for "
                    f"{key}: {type(exc).__name__}: {exc}"
                ) from exc
            diff = unified_diff_for(key, info["original"] or "", current, created=info["created"])
            changes.append({
                "path": key,
                "change": "created" if info["created"] else "modified",
                "diff": diff,
            })
        return changes

    def patch(self) -> bytes:
        base = super().patch()
        extras = "".join(item["diff"] for item in self.outside_changes()).encode("utf-8")
        return base + extras
