"""Naroth-owned, stdlib-only Git and text workspace helpers.

These are the same local path, Git, snapshot, and text guards used by the
coding CLI in default mode. No network, model service, or third-party package
is imported or called here.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile

MAX_FILE = 256 * 1024
MAX_OUTPUT = 16000
MAX_PATCH = 4 * 1024 * 1024
MAX_FILES = 64
_PROTECTED_NAMES = frozenset({
    ".git", ".env", ".ssh", ".gnupg", ".aws", ".netrc", ".npmrc", ".pypirc",
    "credentials", "secrets",
})
_PRIVATE_KEY_NAMES = frozenset({
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "id_ecdsa_sk", "id_ed25519_sk",
    "ssh_host_rsa_key", "ssh_host_dsa_key", "ssh_host_ecdsa_key", "ssh_host_ed25519_key",
})


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git_env() -> dict:
    return {
        "PATH": os.defpath,
        "HOME": "/nonexistent",
        "LANG": "C.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_LFS_SKIP_SMUDGE": "1",
    }


def git(root, *args, limit=MAX_PATCH) -> bytes:
    proc = subprocess.run(
        [
            "git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
            "-c", "protocol.ext.allow=never", "-C", str(root), *args,
        ],
        env=git_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=90,
        check=False,
    )
    if proc.returncode:
        raise ValueError("Git: " + proc.stderr.decode("utf-8", "replace")[-2000:])
    if len(proc.stdout) > limit:
        raise ValueError("Git output exceeds budget")
    return proc.stdout


def clip(text: str, n: int = MAX_OUTPUT) -> str:
    return text if len(text) < n else text[: n // 2] + "\n[output truncated]\n" + text[-n // 2 :]


def _protected_part(part: str) -> bool:
    low = part.lower()
    return (
        low in _PROTECTED_NAMES
        or low in _PRIVATE_KEY_NAMES
        or low.startswith(".env.")
        or low.endswith((".pem", ".key", ".p12", ".pfx", ".ppk"))
    )


def has_protected_path(path) -> bool:
    """Return True when any path component is a protected secret or key name."""
    parts = Path(str(path)).parts
    return any(part not in ("", "/", ".") and _protected_part(part) for part in parts)


def relpath(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or len(value) > 400 or "\\" in value or any(ord(c) < 32 for c in value):
        raise ValueError("invalid relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", "..", ".") for part in value.split("/")):
        raise ValueError("relative path required")
    for part in path.parts:
        if _protected_part(part):
            raise ValueError("protected path")
    return path


def path_matches(path: str, prefix: str) -> bool:
    return not prefix or path == prefix or path.startswith(prefix)


def safe_path(root, value: str, create: bool = False) -> Path:
    rel = relpath(value)
    current = Path(root)
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("symlink access refused")
    root_path = Path(root).resolve()
    if not current.resolve().is_relative_to(root_path):
        raise ValueError("outside project")
    if not create:
        if not current.is_file():
            raise ValueError("not a regular file")
    elif current.exists():
        raise ValueError("file already exists")
    return current


def read_text(path) -> tuple[bytes, str]:
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("not a regular file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE or b"\0" in raw:
        raise ValueError("binary or oversized file")
    return raw, raw.decode("utf-8")


def write_atomic(path, text: str, old_mode: int = 0o644) -> None:
    if not isinstance(text, str):
        raise ValueError("content must be text")
    raw = text.encode("utf-8")
    if len(raw) > MAX_FILE or b"\0" in raw:
        raise ValueError("invalid file content")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".naroth-write-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp, old_mode & 0o777)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def snapshot(source, dest) -> tuple[Path, str, bool]:
    root = Path(git(source, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    head = git(root, "rev-parse", "HEAD").decode().strip()
    if not re.fullmatch("[0-9a-f]{40,64}", head):
        raise ValueError("invalid Git revision")
    dirty = bool(git(root, "status", "--porcelain", "--untracked-files=normal"))
    git(
        Path(dest).parent,
        "clone", "--no-local", "--no-checkout", "--no-recurse-submodules",
        "--", str(root), str(dest),
    )
    git(dest, "checkout", "--detach", head)
    return root, head, dirty


class Workspace:
    """Bounded local file workspace. Default guards match the original CLI rules."""

    def __init__(self, root, tests=(), timeout: int = 120):
        self.root = Path(root).resolve()
        self.tests = list(tests)
        self.timeout = timeout
        self.changed = set()
        self.events = []
        raw = git(self.root, "ls-files", "-z")
        self.tracked = set(raw.decode("utf-8", "surrogateescape").strip("\0").split("\0")) - {""}

    def files(self, prefix: str = "") -> list[str]:
        prefix = "" if prefix == "" else relpath(prefix.rstrip("/")).as_posix()
        out = []
        for path in sorted(self.tracked | self.changed):
            try:
                relpath(path)
            except ValueError:
                continue
            if path_matches(path, prefix):
                out.append(path)
        return out

    def edit_allowed(self, path: str) -> None:
        if path not in self.changed and len(self.changed) >= MAX_FILES:
            raise ValueError("changed-file budget exhausted")

    def dispatch(self, action: dict) -> dict:
        if not isinstance(action, dict):
            raise ValueError("tool request must be an object")
        tool = action.get("tool")
        if tool == "list":
            offset = action.get("offset", 0)
            if type(offset) is not int or not 0 <= offset <= 100000:
                raise ValueError("invalid offset")
            files = self.files(action.get("prefix", ""))
            return {
                "total": len(files),
                "paths": files[offset : offset + 200],
                "next": offset + 200 if offset + 200 < len(files) else None,
            }
        if tool == "search":
            query = action.get("query")
            if not isinstance(query, str) or not 1 <= len(query) <= 200:
                raise ValueError("invalid search query")
            hits = []
            files = self.files(action.get("prefix", ""))
            scanned = 0
            for name in files[:1500]:
                try:
                    _raw, text = read_text(safe_path(self.root, name))
                except (OSError, ValueError, UnicodeError):
                    continue
                scanned += 1
                for index, line in enumerate(text.splitlines(), 1):
                    if query.casefold() in line.casefold():
                        hits.append({"path": name, "line": index, "text": line[:300]})
                        if len(hits) >= 40:
                            return {"matches": hits, "scanned": scanned, "truncated": True}
            return {"matches": hits, "scanned": scanned, "truncated": len(files) > 1500}
        if tool == "read":
            path = action["path"]
            if path not in self.tracked | self.changed:
                raise ValueError("only tracked or agent-created files may be read")
            raw, text = read_text(safe_path(self.root, path))
            start, end = action.get("start", 1), action.get("end", 100)
            if type(start) is not int or type(end) is not int or not 1 <= start <= end or end - start > 199:
                raise ValueError("invalid line range")
            lines = text.splitlines()
            return {
                "path": path,
                "sha256": sha(raw),
                "total_lines": len(lines),
                "text": clip("\n".join(f"{i}: {lines[i - 1]}" for i in range(start, min(end, len(lines)) + 1))),
            }
        if tool == "replace":
            path = action["path"]
            if path not in self.tracked | self.changed:
                raise ValueError("only tracked or agent-created files may be edited")
            self.edit_allowed(path)
            target = safe_path(self.root, path)
            raw, text = read_text(target)
            if action.get("sha256") != sha(raw):
                raise ValueError("stale source; read again")
            old, new = action["old"], action["new"]
            if not isinstance(old, str) or not old or not isinstance(new, str) or text.count(old) != 1:
                raise ValueError("old text must occur exactly once")
            updated = text.replace(old, new, 1)
            if updated == text:
                raise ValueError("no change")
            write_atomic(target, updated, target.stat().st_mode)
            self.changed.add(path)
            return {"path": path, "sha256": sha(updated.encode("utf-8")), "status": "edited"}
        if tool == "create":
            path = action["path"]
            self.edit_allowed(path)
            target = safe_path(self.root, path, True)
            content = action.get("content")
            write_atomic(target, content)
            try:
                git(self.root, "add", "-N", "--", path)
            except Exception:
                target.unlink()
                raise
            self.changed.add(path)
            return {"path": path, "status": "created"}
        if tool == "diff":
            return {"patch": clip(self.patch().decode("utf-8", "replace"))}
        if tool == "finish":
            summary = action.get("summary")
            if not isinstance(summary, str) or not summary.strip():
                raise ValueError("summary required")
            return {"status": "finished", "summary": clip(summary, 3000)}
        raise ValueError("unknown tool")

    def patch(self) -> bytes:
        return git(
            self.root, "diff", "--binary", "--no-ext-diff", "--no-textconv", "HEAD", "--",
            limit=MAX_PATCH,
        )


def hidden_arg_order_helper(a, b):
    return a - b


def hidden_arg_order(x, y):
    return hidden_arg_order_helper(x, y)


def hidden_wrong_var(a, b):
    x = a + 1
    y = b + 2
    return x


def hidden_missing_return(cond, x):
    if cond:
        pass
    return x


def hidden_set_to_list(a, b):
    return {a, b}


def hidden_wrong_key(d):
    return d["foo"]


def hidden_wrong_attr(obj):
    return obj.foo


def hidden_t_strconcat():
    return "a" + "b"


def hidden_t_bool(x, y):
    return x and y


def hidden_t_int(x):
    return x + 1


def hidden_t_method(s):
    return s.lower()


def hidden_t_varname(a, b):
    x = a + 1
    y = b + 2
    return x


def hidden_t_argorder_helper(a, b):
    return a - b


def hidden_t_argorder(x, y):
    return hidden_t_argorder_helper(x, y)


def hidden_t_arith(a, b):
    return a + b


def hidden_t_index(items):
    return items[0]
