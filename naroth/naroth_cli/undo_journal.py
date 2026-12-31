"""Small per-turn undo/redo journal stored under the CLI's own state folder.

The journal keeps the old bytes and the new file hash for files Naroth wrote.
Undo restores only files whose current bytes still match the recorded new
hash, then keeps the undone turn with its new bytes for redo. Redo restores
only files whose current bytes still match the hash after undo. It never
deletes files and never touches .git.
"""
from __future__ import annotations

import base64
import contextlib
import contextvars
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import stat
import tempfile
import time

UNDO_JOURNAL_FILE = "undo.json"
UNDO_VERSION = 1
MAX_UNDO_TURNS = 10
MAX_TURN_ENTRIES = 64
MAX_ENTRY_OLD_BYTES = 256 * 1024
MAX_ENTRY_NEW_BYTES = 256 * 1024
MAX_TOTAL_OLD_BYTES = 2 * 1024 * 1024
MAX_TOTAL_REDO_BYTES = 2 * 1024 * 1024
MAX_JOURNAL_BYTES = 4 * 1024 * 1024
MAX_PATH_TEXT = 4096
_ACTIVE_HOME = contextvars.ContextVar("naroth_undo_home", default=None)


@contextlib.contextmanager
def use_home(home=None):
    """Use a specific home for journal calls made inside this context."""
    token = _ACTIVE_HOME.set(home)
    try:
        yield
    finally:
        _ACTIVE_HOME.reset(token)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _inside_git_repo(path: Path) -> bool:
    current = path
    while True:
        try:
            (current / ".git").lstat()
            return True
        except FileNotFoundError:
            pass
        except OSError:
            return True
        parent = current.parent
        if parent == current:
            return False
        current = parent


def _safe_home(home=None) -> Path | None:
    if home is None:
        home = _ACTIVE_HOME.get()
    try:
        base = Path.home() if home is None else Path(home)
        if not base.is_absolute():
            return None
        resolved = base.resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    if not resolved.is_dir() or resolved == Path(resolved.anchor):
        return None
    if _inside_git_repo(resolved):
        return None
    return resolved


def undo_journal_path(home=None) -> Path:
    """Return the undo journal path, safely outside any repository."""
    base = _safe_home(home)
    if base is None:
        raise TypeError("HOME must be an absolute directory other than / and outside any Git repository")
    return base / ".naroth" / UNDO_JOURNAL_FILE


def _empty_journal(dropped: int = 0, invalid: bool = False) -> dict:
    return {"turns": [], "redo": [], "dropped": int(dropped), "invalid": bool(invalid)}


def _clean_entry(item) -> dict | None:
    if type(item) is not dict:
        return None
    path = item.get("path")
    if (not isinstance(path, str) or not path or len(path) > MAX_PATH_TEXT
            or "\0" in path):
        return None
    existed = item.get("existed", True) is True
    old_b64 = item.get("old_bytes_b64", "")
    if not isinstance(old_b64, str):
        return None
    try:
        old = base64.b64decode(old_b64.encode("ascii"), validate=True) if old_b64 else b""
    except (ValueError, UnicodeError):
        return None
    if len(old) > MAX_ENTRY_OLD_BYTES:
        return None
    old_sha = item.get("old_sha256", "")
    if existed:
        if old_sha and old_sha != _sha(old):
            return None
        old_sha = _sha(old)
    else:
        old = b""
        old_sha = ""
    new_sha = item.get("new_sha256", "")
    if not isinstance(new_sha, str) or len(new_sha) > 64:
        return None
    if new_sha and (len(new_sha) != 64 or any(c not in "0123456789abcdef" for c in new_sha)):
        return None
    new_exists = item.get("new_exists", True) is True
    mode = item.get("mode_bits", 0o644)
    if type(mode) is not int:
        mode = 0o644
    cleaned = {
        "path": path,
        "existed": existed,
        "old_bytes_b64": base64.b64encode(old).decode("ascii") if existed else "",
        "old_sha256": old_sha,
        "new_sha256": new_sha,
        "new_exists": new_exists,
        "mode": mode & 0o777,
    }
    if "new_bytes_b64" in item:
        new_b64 = item.get("new_bytes_b64")
        if not isinstance(new_b64, str):
            return None
        try:
            new_raw = base64.b64decode(new_b64.encode("ascii"), validate=True) if new_b64 else b""
        except (ValueError, UnicodeError):
            return None
        if len(new_raw) > MAX_ENTRY_NEW_BYTES:
            return None
        if new_exists and new_sha and _sha(new_raw) != new_sha:
            return None
        if not new_exists and new_raw:
            return None
        cleaned["new_bytes_b64"] = base64.b64encode(new_raw).decode("ascii")
    if "restored_sha256" in item:
        restored_sha = item.get("restored_sha256")
        if (not isinstance(restored_sha, str) or len(restored_sha) not in (0, 64)
                or any(c not in "0123456789abcdef" for c in restored_sha)):
            return None
        cleaned["restored_sha256"] = restored_sha
    return cleaned


def _clean_turn(item, *, redo: bool = False) -> dict | None:
    if type(item) is not dict:
        return None
    turn_id = item.get("id")
    if not isinstance(turn_id, str) or not turn_id or len(turn_id) > 80:
        return None
    repo = item.get("repo")
    if (not isinstance(repo, str) or not repo or len(repo) > MAX_PATH_TEXT
            or "\0" in repo or not Path(repo).is_absolute()):
        return None
    entries_raw = item.get("entries")
    if not isinstance(entries_raw, list) or not entries_raw:
        return None
    entries = []
    seen = set()
    for raw in entries_raw:
        entry = _clean_entry(raw)
        if entry is None:
            return None
        if redo:
            if (not entry.get("existed", False) or not entry.get("new_exists", True)
                    or "new_bytes_b64" not in entry
                    or not entry.get("restored_sha256")
                    or entry.get("restored_sha256") != entry.get("old_sha256")):
                return None
        if entry["path"] in seen:
            continue
        seen.add(entry["path"])
        entries.append(entry)
    if not entries or len(entries) > MAX_TURN_ENTRIES:
        return None
    created = item.get("created", 0)
    if type(created) is not int:
        created = 0
    return {"id": turn_id, "repo": repo, "created": created, "entries": entries}


def _read_journal(home=None) -> dict:
    try:
        path = undo_journal_path(home)
    except (ValueError, OSError, TypeError):
        return _empty_journal()
    try:
        parent = path.parent
        parent_info = parent.lstat()
        if not stat.S_ISDIR(parent_info.st_mode):
            return _empty_journal()
        resolved_parent = parent.resolve(strict=True)
        if resolved_parent != parent:
            return _empty_journal(invalid=True)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_JOURNAL_BYTES:
            return _empty_journal(invalid=True)
        resolved_path = path.resolve(strict=True)
        if not resolved_path.is_relative_to(resolved_parent):
            return _empty_journal(invalid=True)
        raw = path.read_bytes()
    except FileNotFoundError:
        return _empty_journal()
    except (OSError, RuntimeError, ValueError, TypeError):
        return _empty_journal()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        return _empty_journal(invalid=True)
    if type(data) is not dict or data.get("version") != UNDO_VERSION:
        return _empty_journal(invalid=True)
    turns_raw = data.get("turns")
    if not isinstance(turns_raw, list):
        return _empty_journal(invalid=True)
    redo_raw = data.get("redo", [])
    invalid = not isinstance(redo_raw, list)
    if not isinstance(redo_raw, list):
        redo_raw = []
    dropped = data.get("dropped", 0)
    if type(dropped) is not int or dropped < 0:
        dropped = 0
    turns = []
    for item in turns_raw:
        turn = _clean_turn(item)
        if turn is None:
            invalid = True
            continue
        turns.append(turn)
    redo = []
    for item in redo_raw:
        turn = _clean_turn(item, redo=True)
        if turn is None:
            invalid = True
            continue
        redo.append(turn)
    if len(turns) > MAX_UNDO_TURNS:
        dropped += len(turns) - MAX_UNDO_TURNS
        turns = turns[-MAX_UNDO_TURNS:]
    if len(redo) > MAX_UNDO_TURNS:
        dropped += len(redo) - MAX_UNDO_TURNS
        redo = redo[-MAX_UNDO_TURNS:]
    return {"turns": turns, "redo": redo, "dropped": dropped, "invalid": invalid}


def _turn_old_bytes(turn: dict) -> int:
    total = 0
    for entry in turn.get("entries") or []:
        old_b64 = entry.get("old_bytes_b64") or ""
        if old_b64:
            try:
                total += len(base64.b64decode(old_b64.encode("ascii"), validate=True))
            except (ValueError, UnicodeError):
                return MAX_TOTAL_OLD_BYTES + 1
    return total


def _turn_redo_bytes(turn: dict) -> int:
    total = 0
    for entry in turn.get("entries") or []:
        for key in ("old_bytes_b64", "new_bytes_b64"):
            value = entry.get(key) or ""
            if not value:
                continue
            try:
                total += len(base64.b64decode(value.encode("ascii"), validate=True))
            except (ValueError, UnicodeError):
                return MAX_TOTAL_REDO_BYTES + 1
    return total


def _encode_journal(dropped: int, turns: list[dict], redo: list[dict] | None = None) -> bytes | None:
    payload = {
        "version": UNDO_VERSION,
        "dropped": max(0, int(dropped)),
        "turns": turns,
        "redo": list(redo or []),
    }
    try:
        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")) + "\n"
        return encoded.encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        return None


def _write_journal(dropped: int, turns: list[dict], home=None,
                   redo: list[dict] | None = None) -> bool:
    turns = list(turns)
    redo = list(redo or [])
    raw = _encode_journal(dropped, turns, redo)
    if raw is None:
        return False
    while len(raw) > MAX_JOURNAL_BYTES and (turns or redo):
        if turns:
            turns.pop(0)
        else:
            redo.pop(0)
        dropped += 1
        raw = _encode_journal(dropped, turns, redo)
        if raw is None:
            return False
    if len(raw) > MAX_JOURNAL_BYTES:
        return False
    try:
        path = undo_journal_path(home)
    except (ValueError, OSError, TypeError):
        return False
    parent = path.parent
    tmp = None
    try:
        if parent.is_symlink():
            return False
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if parent.is_symlink() or not parent.is_dir():
            return False
        home_real = path.parents[1]
        resolved_parent = parent.resolve(strict=True)
        if resolved_parent != parent or not resolved_parent.is_relative_to(home_real):
            return False
        try:
            info = path.lstat()
        except FileNotFoundError:
            pass
        else:
            if path.is_symlink() or not stat.S_ISREG(info.st_mode):
                return False
        fd, tmp = tempfile.mkstemp(prefix=".undo-", dir=str(parent))
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        return True
    except (OSError, RuntimeError, ValueError, TypeError):
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        return False


def build_entry(path: str, old_bytes, new_bytes, *, mode: int = 0o644) -> dict:
    """Build one journal entry with old bytes and the new file hash."""
    if (not isinstance(path, str) or not path or len(path) > MAX_PATH_TEXT
            or "\0" in path):
        raise ValueError("invalid journal path")
    if old_bytes is None:
        existed = False
        old = b""
    else:
        if not isinstance(old_bytes, (bytes, bytearray)):
            raise ValueError("old bytes must be bytes or None")
        existed = True
        old = bytes(old_bytes)
    if len(old) > MAX_ENTRY_OLD_BYTES:
        raise ValueError("old file is too large for the undo journal")
    new_exists = new_bytes is not None
    new_sha = ""
    if new_exists:
        if not isinstance(new_bytes, (bytes, bytearray)):
            raise ValueError("new bytes must be bytes or None")
        new_sha = _sha(bytes(new_bytes))
    if type(mode) is not int:
        mode = 0o644
    return {
        "path": path,
        "existed": existed,
        "old_bytes_b64": base64.b64encode(old).decode("ascii") if existed else "",
        "old_sha256": _sha(old) if existed else "",
        "new_sha256": new_sha,
        "new_exists": new_exists,
        "mode": mode & 0o777,
    }


def record_turn(repo, entries, home=None) -> str | None:
    """Append one journal turn with one entry per edited file."""
    if not isinstance(entries, (list, tuple)) or not entries:
        return None
    try:
        repo_root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    if not repo_root.is_dir():
        return None
    clean_entries = []
    seen = set()
    total_old = 0
    for raw in entries:
        if type(raw) is not dict:
            return None
        path = raw.get("path")
        if (not isinstance(path, str) or not path or len(path) > MAX_PATH_TEXT
                or "\0" in path):
            return None
        if path in seen:
            continue
        existed = raw.get("existed") is True
        old_b64 = raw.get("old_bytes_b64", "")
        if not isinstance(old_b64, str):
            return None
        try:
            old = base64.b64decode(old_b64.encode("ascii"), validate=True) if old_b64 else b""
        except (ValueError, UnicodeError):
            return None
        if len(old) > MAX_ENTRY_OLD_BYTES:
            return None
        total_old += len(old)
        old_sha = raw.get("old_sha256", "")
        if existed:
            if old_sha and old_sha != _sha(old):
                return None
            old_sha = _sha(old)
        else:
            old = b""
            old_sha = ""
        new_sha = raw.get("new_sha256", "")
        if not isinstance(new_sha, str) or len(new_sha) > 64:
            return None
        if new_sha and (len(new_sha) != 64 or any(c not in "0123456789abcdef" for c in new_sha)):
            return None
        mode = raw.get("mode", 0o644)
        if type(mode) is not int:
            mode = 0o644
        seen.add(path)
        clean_entries.append({
            "path": path,
            "existed": existed,
            "old_bytes_b64": base64.b64encode(old).decode("ascii") if existed else "",
            "old_sha256": old_sha,
            "new_sha256": new_sha,
            "new_exists": raw.get("new_exists", True) is True,
            "mode": mode & 0o777,
        })
    if not clean_entries or len(clean_entries) > MAX_TURN_ENTRIES:
        return None
    if total_old > MAX_TOTAL_OLD_BYTES:
        return None
    journal = _read_journal(home)
    turns = list(journal["turns"])
    redo = list(journal["redo"])
    dropped = journal["dropped"]
    existing_old = sum(_turn_old_bytes(turn) for turn in turns)
    while turns and (len(turns) >= MAX_UNDO_TURNS
                     or existing_old + total_old > MAX_TOTAL_OLD_BYTES):
        dropped_turn = turns.pop(0)
        existing_old -= max(0, _turn_old_bytes(dropped_turn))
        dropped += 1
    turn = {
        "id": secrets.token_hex(8),
        "repo": str(repo_root),
        "created": int(time.time()),
        "entries": clean_entries,
    }
    turns.append(turn)
    while redo and len(turns) + len(redo) > MAX_UNDO_TURNS:
        redo.pop(0)
        dropped += 1
    if not _write_journal(dropped, turns, home, redo):
        return None
    return turn["id"]


def extend_turn(turn_id: str, entries, home=None) -> bool:
    """Add entries to an existing journal turn, keeping one entry per path."""
    if not isinstance(turn_id, str) or not turn_id:
        return False
    if not isinstance(entries, (list, tuple)) or not entries:
        return False
    clean_entries = []
    seen = set()
    total_old = 0
    for raw in entries:
        if type(raw) is not dict:
            return False
        path = raw.get("path")
        if (not isinstance(path, str) or not path or len(path) > MAX_PATH_TEXT
                or "\0" in path):
            return False
        if path in seen:
            continue
        existed = raw.get("existed") is True
        old_b64 = raw.get("old_bytes_b64", "")
        if not isinstance(old_b64, str):
            return False
        try:
            old = base64.b64decode(old_b64.encode("ascii"), validate=True) if old_b64 else b""
        except (ValueError, UnicodeError):
            return False
        if len(old) > MAX_ENTRY_OLD_BYTES:
            return False
        total_old += len(old)
        old_sha = raw.get("old_sha256", "")
        if existed:
            if old_sha and old_sha != _sha(old):
                return False
            old_sha = _sha(old)
        else:
            old = b""
            old_sha = ""
        new_sha = raw.get("new_sha256", "")
        if not isinstance(new_sha, str) or len(new_sha) > 64:
            return False
        if new_sha and (len(new_sha) != 64 or any(c not in "0123456789abcdef" for c in new_sha)):
            return False
        mode = raw.get("mode", 0o644)
        if type(mode) is not int:
            mode = 0o644
        seen.add(path)
        clean_entries.append({
            "path": path,
            "existed": existed,
            "old_bytes_b64": base64.b64encode(old).decode("ascii") if existed else "",
            "old_sha256": old_sha,
            "new_sha256": new_sha,
            "new_exists": raw.get("new_exists", True) is True,
            "mode": mode & 0o777,
        })
    if not clean_entries or total_old > MAX_TOTAL_OLD_BYTES:
        return False
    journal = _read_journal(home)
    turns = journal["turns"]
    target = None
    for turn in turns:
        if turn.get("id") == turn_id:
            target = turn
            break
    if target is None:
        return False
    existing = list(target.get("entries") or [])
    existing_paths = {item.get("path") for item in existing}
    for entry in clean_entries:
        if entry["path"] in existing_paths:
            continue
        existing_paths.add(entry["path"])
        existing.append(entry)
    if len(existing) > MAX_TURN_ENTRIES:
        return False
    target["entries"] = existing
    if sum(_turn_old_bytes(turn) for turn in turns) > MAX_TOTAL_OLD_BYTES:
        return False
    return _write_journal(journal["dropped"], turns, home, journal["redo"])


def remove_turn(turn_id: str, home=None) -> bool:
    """Remove one journal turn by id."""
    if not isinstance(turn_id, str) or not turn_id:
        return False
    journal = _read_journal(home)
    turns = journal["turns"]
    kept = [turn for turn in turns if turn.get("id") != turn_id]
    if len(kept) == len(turns):
        return False
    return _write_journal(journal["dropped"], kept, home, journal["redo"])


def capture_patch_entries(repo, work, paths) -> list[dict]:
    """Capture old bytes from the repo and new bytes from the task work copy."""
    try:
        repo_root = Path(repo).resolve(strict=True)
        work_root = Path(work).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        raise ValueError("repository or work copy is not accessible") from exc
    if not isinstance(paths, (list, tuple)):
        raise ValueError("invalid changed-file list")
    entries = []
    seen = set()
    for raw in paths:
        if not isinstance(raw, str) or not raw or len(raw) > MAX_PATH_TEXT or "\0" in raw:
            raise ValueError("invalid changed path")
        if "\\" in raw or raw.startswith("/"):
            raise ValueError("invalid changed path: " + raw)
        parts = raw.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise ValueError("invalid changed path: " + raw)
        rel = PurePosixPath(*parts).as_posix()
        if rel in seen:
            continue
        seen.add(rel)
        current = repo_root
        for part in parts:
            current = current / part
            if current.is_symlink():
                raise ValueError("symlink access refused: " + rel)
        target = repo_root.joinpath(*parts)
        old_bytes = None
        mode = 0o644
        try:
            info = target.lstat()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise ValueError("cannot inspect " + rel) from exc
        else:
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("target is not a regular file: " + rel)
            mode = stat.S_IMODE(info.st_mode)
            old_bytes = target.read_bytes()
        work_current = work_root
        for part in parts:
            work_current = work_current / part
            if work_current.is_symlink():
                raise ValueError("symlink access refused in work copy: " + rel)
        work_path = work_root.joinpath(*parts)
        new_bytes = None
        try:
            winfo = work_path.lstat()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise ValueError("cannot inspect work copy file " + rel) from exc
        else:
            if not stat.S_ISREG(winfo.st_mode):
                raise ValueError("work copy file is not regular: " + rel)
            new_bytes = work_path.read_bytes()
        entries.append(build_entry(rel, old_bytes, new_bytes, mode=mode))
    return entries


def capture_old_snapshots(repo, paths) -> list[dict]:
    """Capture old bytes from the repo when no work copy is available."""
    try:
        repo_root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        raise ValueError("repository is not accessible") from exc
    if not isinstance(paths, (list, tuple)):
        raise ValueError("invalid changed-file list")
    snapshots = []
    seen = set()
    for raw in paths:
        if not isinstance(raw, str) or not raw or len(raw) > MAX_PATH_TEXT or "\0" in raw:
            raise ValueError("invalid changed path")
        if "\\" in raw or raw.startswith("/"):
            raise ValueError("invalid changed path: " + raw)
        parts = raw.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise ValueError("invalid changed path: " + raw)
        rel = PurePosixPath(*parts).as_posix()
        if rel in seen:
            continue
        seen.add(rel)
        target = repo_root.joinpath(*parts)
        old_bytes = None
        mode = 0o644
        try:
            info = target.lstat()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise ValueError("cannot inspect " + rel) from exc
        else:
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("target is not a regular file: " + rel)
            mode = stat.S_IMODE(info.st_mode)
            old_bytes = target.read_bytes()
        snapshots.append({"path": rel, "old_bytes": old_bytes, "mode": mode})
    return snapshots


def entries_after_apply(repo, snapshots) -> list[dict]:
    """Build journal entries by reading new bytes after an apply fallback."""
    try:
        repo_root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        raise ValueError("repository is not accessible") from exc
    entries = []
    for item in snapshots or []:
        if not isinstance(item, dict):
            continue
        rel = item.get("path")
        if not isinstance(rel, str) or not rel:
            continue
        target = repo_root / rel
        new_bytes = None
        try:
            info = target.lstat()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise ValueError("cannot inspect " + rel) from exc
        else:
            if stat.S_ISREG(info.st_mode):
                new_bytes = target.read_bytes()
            elif stat.S_ISLNK(info.st_mode):
                raise ValueError("symlink access refused: " + rel)
        entries.append(build_entry(rel, item.get("old_bytes"), new_bytes,
                                   mode=int(item.get("mode", 0o644))))
    return entries


def _classify_entry(repo_root: Path, raw_path):
    if (not isinstance(raw_path, str) or not raw_path or len(raw_path) > MAX_PATH_TEXT
            or "\0" in raw_path):
        return "outside", str(raw_path)
    path = Path(raw_path)
    if path.is_absolute():
        candidate = Path(os.path.abspath(str(path)))
        try:
            rel_parts = candidate.relative_to(repo_root).parts
        except ValueError:
            return "outside", str(candidate)
    else:
        if "\\" in raw_path:
            return "protected", raw_path
        parts = raw_path.split("/")
        if any(part in ("", ".", "..") for part in parts):
            return "outside", raw_path
        rel_parts = tuple(parts)
        candidate = repo_root.joinpath(*rel_parts)
    if not rel_parts:
        return "outside", raw_path
    if any(part.lower() == ".git" for part in rel_parts):
        return "protected", raw_path
    current = repo_root
    for part in rel_parts:
        current = current / part
        try:
            if current.is_symlink():
                return "protected", raw_path
        except OSError:
            return "protected", raw_path
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        return "protected", raw_path
    if not resolved.is_relative_to(repo_root):
        return "outside", raw_path
    return "ok", candidate


def _display_outside(turn: dict) -> str:
    entries = turn.get("entries") or []
    for entry in entries:
        path = entry.get("path") if isinstance(entry, dict) else None
        if isinstance(path, str) and path:
            if Path(path).is_absolute():
                return path
            repo = turn.get("repo") or ""
            return str(Path(repo) / path) if repo else path
    return str(turn.get("repo") or "")


def _atomic_restore(path: Path, raw: bytes, mode: int) -> None:
    parent = path.parent
    if parent.is_symlink() or not parent.is_dir():
        raise ValueError("parent directory is not safe")
    fd, tmp = tempfile.mkstemp(prefix=".naroth-undo-", dir=str(parent))
    return
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp, mode & 0o777)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def available_steps(repo, home=None) -> int:
    """Return how many recent journal turns can be undone for this repo."""
    if repo is None:
        return 0
    try:
        repo_root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return 0
    journal = _read_journal(home)
    count = 0
    for turn in reversed(journal["turns"]):
        try:
            turn_repo = Path(turn.get("repo") or "").resolve(strict=True)
        except (OSError, RuntimeError, ValueError, TypeError):
            break
        if turn_repo != repo_root:
            break
        entries = turn.get("entries") or []
        if not entries:
            break
        if any(_classify_entry(repo_root, entry.get("path"))[0] != "ok"
               for entry in entries):
            break
        count += 1
    return count


def available_redo(repo, home=None) -> int:
    """Return how many recent undone turns can be redone for this repo."""
    if repo is None:
        return 0
    try:
        repo_root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return 0
    journal = _read_journal(home)
    count = 0
    for turn in reversed(journal["redo"]):
        try:
            turn_repo = Path(turn.get("repo") or "").resolve(strict=True)
        except (OSError, RuntimeError, ValueError, TypeError):
            break
        if turn_repo != repo_root:
            break
        entries = turn.get("entries") or []
        if not entries:
            break
        if any(_classify_entry(repo_root, entry.get("path"))[0] != "ok"
               for entry in entries):
            break
        count += 1
    return count


def undo_latest(repo, home=None) -> dict:
    """Undo the most recent journal turn for the current repository."""
    if repo is None:
        return {"outcome": "error", "detail": "no repository selected"}
    try:
        repo_root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return {"outcome": "error", "detail": "repository path is not accessible"}
    if not repo_root.is_dir():
        return {"outcome": "error", "detail": "repository path is not a directory"}
    journal = _read_journal(home)
    turns = journal["turns"]
    if not turns:
        if journal.get("dropped", 0) > 0 or journal.get("invalid", False):
            return {"outcome": "too_old"}
        return {"outcome": "empty"}
    turn = turns[-1]
    turn_id = turn.get("id", "")
    entries = turn.get("entries") or []
    if not turn_id or not entries:
        return {"outcome": "too_old"}
    try:
        turn_repo = Path(turn.get("repo") or "").resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return {"outcome": "outside", "path": _display_outside(turn)}
    if turn_repo != repo_root:
        return {"outcome": "outside", "path": _display_outside(turn)}
    first_outside = None
    first_protected = None
    resolved_entries = []
    for entry in entries:
        kind, candidate = _classify_entry(repo_root, entry.get("path"))
        if kind == "outside" and first_outside is None:
            first_outside = candidate
        elif kind == "protected" and first_protected is None:
            first_protected = candidate
        resolved_entries.append((entry, candidate))
    if first_outside is not None:
        return {"outcome": "outside", "path": first_outside}
    if first_protected is not None:
        return {"outcome": "protected", "path": first_protected}
    events = []
    redo_by_path = {}
    for entry, path in reversed(resolved_entries):
        rel = path.relative_to(repo_root).as_posix()
        if not entry.get("existed", False):
            events.append({"path": rel, "restored": False, "reason": "created"})
            continue
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                events.append({"path": rel, "restored": False, "reason": "not_regular"})
                continue
            disk = path.read_bytes()
        except FileNotFoundError:
            events.append({"path": rel, "restored": False, "reason": "missing"})
            continue
        except (OSError, RuntimeError, ValueError):
            events.append({"path": rel, "restored": False, "reason": "missing"})
            continue
        if _sha(disk) != entry.get("new_sha256"):
            events.append({"path": rel, "restored": False, "reason": "changed"})
            continue
        try:
            old_b64 = entry.get("old_bytes_b64", "")
            old = base64.b64decode(old_b64.encode("ascii"), validate=True) if old_b64 else b""
            if entry.get("old_sha256") and _sha(old) != entry.get("old_sha256"):
                raise ValueError("journal old bytes mismatch")
            _atomic_restore(path, old, int(entry.get("mode", 0o644)))
        except (OSError, RuntimeError, ValueError, TypeError, UnicodeError):
            events.append({"path": rel, "restored": False, "reason": "write_error"})
            continue
        redo_entry = dict(entry)
        redo_entry["new_bytes_b64"] = base64.b64encode(disk).decode("ascii")
        redo_entry["restored_sha256"] = entry.get("old_sha256") or _sha(old)
        redo_by_path[entry["path"]] = redo_entry
        events.append({"path": rel, "restored": True, "lines": len(old.splitlines())})
    turns = list(turns)
    if turns and turns[-1].get("id") == turn_id:
        turns.pop()
    else:
        turns = [item for item in turns if item.get("id") != turn_id]
    redo = list(journal["redo"])
    dropped = journal["dropped"]
    if redo_by_path:
        redo_entries = [redo_by_path[entry["path"]] for entry, _path in resolved_entries
                        if entry["path"] in redo_by_path]
        redo.append({
            "id": turn_id,
            "repo": turn.get("repo", ""),
            "created": turn.get("created", 0),
            "entries": redo_entries,
        })
        while redo and (len(redo) > MAX_UNDO_TURNS
                        or sum(_turn_redo_bytes(item) for item in redo) > MAX_TOTAL_REDO_BYTES):
            redo.pop(0)
            dropped += 1
    _write_journal(dropped, turns, home, redo)
    return {
        "outcome": "done",
        "events": events,
        "restored_count": sum(1 for item in events if item.get("restored")),
        "skipped_count": sum(1 for item in events if not item.get("restored")),
    }


def redo_latest(repo, home=None) -> dict:
    """Redo the most recently undone journal turn for the current repository."""
    if repo is None:
        return {"outcome": "error", "detail": "no repository selected"}
    try:
        repo_root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return {"outcome": "error", "detail": "repository path is not accessible"}
    if not repo_root.is_dir():
        return {"outcome": "error", "detail": "repository path is not a directory"}
    journal = _read_journal(home)
    redo = journal["redo"]
    if not redo:
        return {"outcome": "empty"}
    turn = redo[-1]
    turn_id = turn.get("id", "")
    entries = turn.get("entries") or []
    if not turn_id or not entries:
        return {"outcome": "empty"}
    try:
        turn_repo = Path(turn.get("repo") or "").resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return {"outcome": "outside", "path": _display_outside(turn)}
    if turn_repo != repo_root:
        return {"outcome": "outside", "path": _display_outside(turn)}
    first_outside = None
    first_protected = None
    resolved_entries = []
    for entry in entries:
        kind, candidate = _classify_entry(repo_root, entry.get("path"))
        if kind == "outside" and first_outside is None:
            first_outside = candidate
        elif kind == "protected" and first_protected is None:
            first_protected = candidate
        resolved_entries.append((entry, candidate))
    if first_outside is not None:
        return {"outcome": "outside", "path": first_outside}
    if first_protected is not None:
        return {"outcome": "protected", "path": first_protected}
    planned = []
    for entry, path in reversed(resolved_entries):
        rel = path.relative_to(repo_root).as_posix()
        if (not entry.get("existed", False) or not entry.get("new_exists", True)
                or "new_bytes_b64" not in entry
                or not entry.get("restored_sha256", "")):
            return {"outcome": "error", "detail": "undo journal has no redo bytes for " + rel}
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                return {"outcome": "changed", "path": rel}
            disk = path.read_bytes()
        except (OSError, RuntimeError, ValueError):
            return {"outcome": "changed", "path": rel}
        if _sha(disk) != entry.get("restored_sha256"):
            return {"outcome": "changed", "path": rel}
        try:
            new_b64 = entry.get("new_bytes_b64", "")
            new_bytes = base64.b64decode(new_b64.encode("ascii"), validate=True) if new_b64 else b""
            if len(new_bytes) > MAX_ENTRY_NEW_BYTES:
                raise ValueError("new bytes too large")
            if entry.get("new_sha256") and _sha(new_bytes) != entry.get("new_sha256"):
                raise ValueError("journal new bytes mismatch")
            mode = int(entry.get("mode", 0o644))
        except (ValueError, TypeError, UnicodeError) as exc:
            return {"outcome": "error", "detail": "undo journal cannot redo " + rel + ": " + str(exc)}
        planned.append((path, rel, new_bytes, mode))
    events = []
    for path, rel, new_bytes, mode in planned:
        try:
            _atomic_restore(path, new_bytes, mode)
        except (OSError, RuntimeError, ValueError, TypeError):
            return {"outcome": "error", "detail": "could not redo " + rel}
        events.append({"path": rel, "restored": True, "lines": len(new_bytes.splitlines())})
    active_entries = []
    for entry in entries:
        active_entries.append({
            key: entry[key]
            for key in ("path", "existed", "old_bytes_b64", "old_sha256",
                        "new_sha256", "new_exists", "mode")
        })
    turns = list(journal["turns"])
    turns.append({
        "id": turn_id,
        "repo": turn.get("repo", ""),
        "created": turn.get("created", 0),
        "entries": active_entries,
    })
    dropped = journal["dropped"]
    existing_old = sum(_turn_old_bytes(item) for item in turns)
    while turns and (len(turns) > MAX_UNDO_TURNS
                     or existing_old > MAX_TOTAL_OLD_BYTES):
        removed = turns.pop(0)
        existing_old -= max(0, _turn_old_bytes(removed))
        dropped += 1
    redo = list(redo)
    redo.pop()
    _write_journal(dropped, turns, home, redo)
    return {"outcome": "done", "events": events, "restored_count": len(events), "skipped_count": 0}
