"""Bounded numbered session save/resume support for naroth chat."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import tempfile

from . import core, levels, runner, undo_journal, voice
from .config import CliError

RESUME_DIR = "Naroth"
SESSIONS_DIR = "sessions"
LEGACY_FILE = ".naroth-session.json"
INDEX_FILE = ".naroth-sessions.json"
LEGACY_DISPLAY = "~/Naroth/.naroth-session.json"
SESSIONS_DISPLAY = "~/Naroth/sessions/"
INDEX_DISPLAY = "~/Naroth/.naroth-sessions.json"
RESUME_VERSION = 1
REDACTED = "[redacted]"
MAX_SESSIONS = 20
MAX_SESSIONS_LIST = 10
MAX_SESSIONS_INDEX_BYTES = 4 * 1024
MAX_RESUME_BYTES = 16 * 1024
MAX_LEGACY_USER_SESSION_BYTES = 1024 * 1024
MAX_RESUME_HISTORY = 6
MAX_RESUME_PROMPT_CHARS = 240
MAX_RESUME_REPLY_CHARS = 300
MAX_RESUME_PATH_CHARS = 4096
MAX_SESSION_LINE_CHARS = 60
_SESSION_FILE_RE = re.compile(r"^session-([1-9][0-9]{0,8})\.json$")
_SECRET_KEY_MARKERS = (
    "SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "APIKEY",
    "PRIVATE_KEY", "CREDENTIAL", "AUTH",
)
_ANSI_ESCAPE = re.compile(
    r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\)|[@-Z\\-_])"
)
_PEM_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
    r"(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)",
    re.DOTALL | re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[^\s,;]+")
_JWT_RE = re.compile(
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{2,}\.[A-Za-z0-9_-]{2,}"
    r"\.[A-Za-z0-9_-]{2,}={0,2}(?![A-Za-z0-9_-])"
)
_GITHUB_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:gh[pous]_|github_pat_)[A-Za-z0-9_]{6,}(?![A-Za-z0-9_])"
)
_AWS_KEY_RE = re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{8,}(?![A-Za-z0-9])")
_SLACK_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])xox[A-Za-z0-9_-]{6,}")
_STRIPE_KEY_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:sk|rk)_live_[A-Za-z0-9]{4,}"
)
_GOOGLE_KEY_RE = re.compile(
    r"(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{8,}"
)
_KEY_SEP_RE = re.compile(
    r"(?i)(?P<q>[\"']?)(?P<key>[A-Za-z0-9_.-]+)(?P=q)(?P<sep>\s*[:=]\s*)"
)
_SECRET_KEY_MARKERS = (
    "SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "APIKEY",
    "API-KEY", "PRIVATE_KEY", "PRIVATEKEY", "PRIVATE-KEY", "CREDENTIAL",
    "ACCESS_KEY", "ACCESSKEY", "ACCESS-KEY",
)
_BENIGN_ENV_KEYS = frozenset({
    "PATH", "HOME", "PWD", "OLDPWD", "SHELL", "USER", "LOGNAME",
    "TERM", "COLORTERM", "LANG", "LANGUAGE", "HOSTNAME", "TMPDIR",
    "TEMP", "TMP", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE",
    "PYTHONUNBUFFERED", "PYTHONHASHSEED", "PYTHONIOENCODING",
    "VIRTUAL_ENV", "CONDA_PREFIX", "COLUMNS", "LINES", "SHLVL",
    "_", "DISPLAY", "WAYLAND_DISPLAY",
})


def _home_in_git_repo(path: Path) -> bool:
    current = path
    while True:
        try:
            (current / ".git").lstat()
            return True
        except FileNotFoundError:
            pass
        except OSError:
            return True
        try:
            bare = (
                (current / "HEAD").is_file()
                and (current / "objects").is_dir()
                and ((current / "refs").is_dir()
                     or (current / "packed-refs").is_file())
            )
        except OSError:
            bare = True
        if bare:
            return True
        parent = current.parent
        if parent == current:
            return False
        current = parent


def _safe_home(home=None) -> Path | None:
    try:
        base = Path.home() if home is None else Path(home)
        if not base.is_absolute():
            return None
        resolved = base.resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    if not resolved.is_dir() or resolved == Path(resolved.anchor):
        return None
    if _home_in_git_repo(resolved):
        return None
    return resolved


def resume_session_path(home=None) -> Path:
    """Return the legacy ~/Naroth/.naroth-session.json path for a safe home."""
    base = _safe_home(home)
    if base is None:
        raise ValueError(
            "HOME must be an absolute directory other than / and outside any Git repository"
        )
    return base / RESUME_DIR / LEGACY_FILE


def sessions_folder_path(home=None) -> Path:
    """Return ~/Naroth/sessions for a safe home directory."""
    base = _safe_home(home)
    if base is None:
        raise ValueError(
            "HOME must be an absolute directory other than / and outside any Git repository"
        )
    return base / RESUME_DIR / SESSIONS_DIR


def session_file_path(home, number: int) -> Path:
    """Return ~/Naroth/sessions/session-<n>.json for a safe home."""
    return sessions_folder_path(home) / f"session-{int(number)}.json"


def sessions_index_path(home=None) -> Path:
    """Return ~/Naroth/.naroth-sessions.json for a safe home directory."""
    base = _safe_home(home)
    if base is None:
        raise ValueError(
            "HOME must be an absolute directory other than / and outside any Git repository"
        )
    return base / RESUME_DIR / INDEX_FILE


def _plain_text(value, limit: int) -> str:
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = value
    else:
        text = str(value)
    text = text.replace("\x00", "")
    text = _ANSI_ESCAPE.sub("", text)
    text = "".join(
        ch if ch in "\n\t" or (32 <= ord(ch) != 127) else " "
        for ch in text
    )
    text = text.strip()
    if len(text) > limit:
        if limit <= 3:
            return text[:limit]
        text = text[:limit - 3].rstrip() + "..."
    return text


def _single_line(value, limit: int = 1000) -> str:
    text = str(value or "").replace("\x00", "")
    text = _ANSI_ESCAPE.sub("", text)
    text = "".join(ch if ch >= " " and ch != "\x7f" else " " for ch in text)
    return " ".join(text.split())[:limit].strip()


def _error(reason: str, detail: str = "") -> dict:
    return {"ok": False, "reason": reason, "detail": str(detail or "")}


def _folder_status(base: Path, folder: Path, *, create: bool = False) -> str:
    """Return ok/missing/unsafe for a folder below base without symlink escapes."""
    try:
        relative = folder.relative_to(base)
    except (ValueError, TypeError):
        return "unsafe"
    if not relative.parts:
        return "ok"
    current = base
    for part in relative.parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if not create:
                return "missing"
            try:
                current.mkdir(mode=0o700)
            except FileExistsError:
                pass
            except OSError:
                return "unsafe"
            try:
                info = current.lstat()
            except OSError:
                return "unsafe"
        except OSError:
            return "unsafe"
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            return "unsafe"
        try:
            resolved = current.resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            return "unsafe"
        if resolved != current or not resolved.is_relative_to(base):
            return "unsafe"
    return "ok"


def _valid_number(value) -> int | None:
    if type(value) is int and 1 <= value <= 999_999_999:
        return value
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,8}", value.strip()):
        return int(value.strip())
    return None


def _list_session_numbers(base: Path) -> list[int]:
    folder = base / RESUME_DIR / SESSIONS_DIR
    if _folder_status(base, folder) != "ok":
        return []
    numbers = []
    try:
        entries = list(folder.iterdir())
    except OSError:
        return []
    for entry in entries:
        match = _SESSION_FILE_RE.fullmatch(entry.name)
        if match is None:
            continue
        number = int(match.group(1))
        try:
            info = entry.lstat()
        except OSError:
            continue
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            continue
        numbers.append(number)
    return sorted(numbers)


def _read_bounded_file(path: Path, limit: int) -> tuple[str, bytes | None]:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "missing", None
    except OSError:
        return "read_error", None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return "shape", None
    if info.st_size > limit:
        return "too_large", None
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(str(path), flags)
        try:
            with os.fdopen(fd, "rb") as stream:
                raw = stream.read(limit + 1)
        except OSError:
            return "read_error", None
    except OSError:
        return "read_error", None
    if len(raw) > limit:
        return "too_large", None
    return "ok", raw


def _load_history(data: dict, key: str) -> tuple[list[dict] | None, bool]:
    raw = data.get(key)
    if not isinstance(raw, list) or len(raw) > 100:
        return None, False
    raw_prompts = []
    raw_replies = []
    raw_statuses = []
    raw_evidences = []
    for item in raw:
        if type(item) is not dict:
            return None, False
        if key == "history":
            prompt = item.get("prompt")
            reply = item.get("reply")
        else:
            prompt = item.get("prompt", item.get("text"))
            reply = item.get("reply")
        if not isinstance(prompt, str) or not isinstance(reply, str):
            return None, False
        if len(prompt) > 4096 or len(reply) > 4096:
            return None, False
        raw_prompts.append(prompt)
        raw_replies.append(reply)
        status = item.get("status")
        evidence = item.get("evidence")
        raw_statuses.append(status if isinstance(status, str) else "")
        raw_evidences.append(evidence if isinstance(evidence, str) else "")
    prompts = scrub_lines(raw_prompts)
    replies = scrub_lines(raw_replies)
    items = []
    for prompt, reply, status, evidence in zip(
            prompts, replies, raw_statuses, raw_evidences):
        prompt = _plain_text(prompt, 4000)
        reply = _plain_text(reply, 4000)
        if not prompt and not reply:
            continue
        item = {"prompt": prompt, "reply": reply}
        if status:
            item["status"] = _plain_text(scrub_text(status), 120)
            # Missing evidence labels are treated as unverified.
            if evidence:
                item["evidence"] = _plain_text(scrub_text(evidence), 120)
            else:
                item["evidence"] = runner.PASS_UNVERIFIED
        items.append(item)
    return items, True


def _load_session_path(path: Path, base: Path, *, number=None,
                       check_repo: bool = True) -> dict:
    parent_status = _folder_status(base, path.parent)
    if parent_status == "missing":
        return _error("missing", "" if number is None else str(number))
    if parent_status != "ok":
        return _error("unsafe", "saved session folder is not safe")
    status, raw = _read_bounded_file(path, MAX_RESUME_BYTES)
    if status == "too_large":
        return _error("too_large", str(MAX_RESUME_BYTES))
    if status == "shape":
        return _error("shape", "saved session file is not a regular file")
    if status != "ok":
        return _error(status)
    try:
        text = raw.decode("utf-8")
        data = json.loads(text)
    except (UnicodeError, ValueError, RecursionError):
        return _error("corrupt")
    if type(data) is not dict:
        return _error("shape")
    if "version" in data:
        version = data.get("version")
        if type(version) is not int or version != RESUME_VERSION:
            return _error("shape")
    level_raw = data.get("level")
    if not isinstance(level_raw, str) or "\x00" in level_raw:
        return _error("shape")
    try:
        spec = levels.get_level(level_raw)
    except (CliError, ValueError, TypeError):
        return _error("shape")
    repo_raw = data.get("repo")
    if (not isinstance(repo_raw, str) or not repo_raw
            or len(repo_raw) > MAX_RESUME_PATH_CHARS or "\x00" in repo_raw):
        return _error("shape")
    try:
        if not Path(repo_raw).is_absolute():
            return _error("shape")
    except (OSError, RuntimeError, ValueError, TypeError):
        return _error("shape")
    journal_raw = data.get("undo_journal")
    if (not isinstance(journal_raw, str) or not journal_raw.strip()
            or len(journal_raw) > MAX_RESUME_PATH_CHARS or "\x00" in journal_raw):
        return _error("shape")
    if "history" in data:
        history, history_ok = _load_history(data, "history")
    elif "turns" in data:
        history, history_ok = _load_history(data, "turns")
    else:
        history, history_ok = None, False
    if not history_ok:
        return _error("shape")
    counts = {"undo": 0, "redo": 0}
    for name, fallback in (("undo", "undo_steps"), ("redo", "redo_steps")):
        if name in data:
            value = data.get(name)
        elif fallback in data:
            value = data.get(fallback)
        else:
            value = 0
        if type(value) is not int or value < 0 or value > 1_000_000:
            return _error("shape")
        counts[name] = value
    repo_value = repo_raw
    if check_repo:
        repo_path = Path(repo_raw)
        try:
            if not repo_path.exists():
                return _error("repo_missing", repo_raw)
            if not repo_path.is_dir():
                return _error("repo_not_git", repo_raw)
        except (OSError, RuntimeError, ValueError, TypeError):
            return _error("repo_missing", repo_raw)
        try:
            resolved_repo = core.resolve_repo(repo_path)
        except (CliError, ValueError, RuntimeError, OSError, TypeError):
            try:
                if not repo_path.exists():
                    return _error("repo_missing", repo_raw)
            except (OSError, RuntimeError, ValueError, TypeError):
                return _error("repo_missing", repo_raw)
            return _error("repo_not_git", repo_raw)
        if resolved_repo is None:
            return _error("repo_not_git", repo_raw)
        repo_value = resolved_repo
    result = {
        "ok": True,
        "level": spec.name,
        "repo": repo_value,
        "repo_text": repo_raw,
        "undo_journal": journal_raw,
        "undo": counts["undo"],
        "redo": counts["redo"],
        "history": history,
        "path": path,
    }
    if number is not None:
        result["number"] = number
    return result


def _read_index(base: Path) -> dict | None:
    folder = base / RESUME_DIR
    if _folder_status(base, folder) != "ok":
        return None
    path = folder / INDEX_FILE
    status, raw = _read_bounded_file(path, MAX_SESSIONS_INDEX_BYTES)
    if status != "ok":
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        return None
    if type(data) is not dict:
        return None
    if "version" in data:
        version = data.get("version")
        if type(version) is not int or version != RESUME_VERSION:
            return None
    count = data.get("count")
    last = data.get("last")
    if type(count) is not int or type(last) is not int:
        return None
    if count < 0 or count > 10_000 or last < 0 or last > 999_999_999:
        return None
    return {"version": RESUME_VERSION, "count": count, "last": last}


def _write_index(base: Path, *, count: int, last: int) -> bool:
    folder = base / RESUME_DIR
    if _folder_status(base, folder, create=True) != "ok":
        return False
    path = folder / INDEX_FILE
    document = {"version": RESUME_VERSION, "count": int(count), "last": int(last)}
    raw = (json.dumps(document, indent=2, ensure_ascii=False, sort_keys=True)
           + "\n").encode("utf-8")
    if len(raw) > MAX_SESSIONS_INDEX_BYTES:
        return False
    tmp = None
    try:
        try:
            info = path.lstat()
        except FileNotFoundError:
            info = None
        if info is not None and (stat.S_ISLNK(info.st_mode)
                                 or not stat.S_ISREG(info.st_mode)):
            return False
        fd, tmp = tempfile.mkstemp(prefix=".naroth-sessions-", dir=str(folder))
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
    finally:
        if tmp is not None and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _sync_index(base: Path, *, last_hint: int = 0) -> bool:
    numbers = _list_session_numbers(base)
    previous = _read_index(base) or {}
    last = max(
        int(previous.get("last", 0) or 0),
        int(last_hint or 0),
        max(numbers, default=0),
    )
    return _write_index(base, count=len(numbers), last=last)


def _write_session_file(base: Path, number: int, document: dict) -> bool:
    folder = base / RESUME_DIR / SESSIONS_DIR
    if _folder_status(base, folder, create=True) != "ok":
        return False
    path = folder / f"session-{number}.json"
    raw = b""
    while True:
        encoded = json.dumps(
            document, indent=2, ensure_ascii=False, sort_keys=True
        ) + "\n"
        raw = encoded.encode("utf-8")
        if len(raw) <= MAX_RESUME_BYTES:
            break
        if document.get("history"):
            document["history"] = document["history"][1:]
            continue
        return False
    tmp = None
    try:
        try:
            info = path.lstat()
        except FileNotFoundError:
            info = None
        if info is not None and (stat.S_ISLNK(info.st_mode)
                                 or not stat.S_ISREG(info.st_mode)):
            return False
        fd, tmp = tempfile.mkstemp(prefix=".session-", dir=str(folder))
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
    finally:
        if tmp is not None and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _write_migrated(base: Path, document: dict) -> bool:
    if not _write_session_file(base, 1, document):
        return False
    _sync_index(base, last_hint=1)
    return True


def _migrate_legacy(base: Path, secrets: list[str], session=None) -> tuple[str, dict | None]:
    folder = base / RESUME_DIR / SESSIONS_DIR
    folder_status = _folder_status(base, folder)
    if folder_status == "unsafe":
        return "none", None
    folder_empty = folder_status == "missing"
    if folder_status == "ok":
        try:
            folder_empty = not any(folder.iterdir())
        except OSError:
            folder_empty = False
    index_path = base / RESUME_DIR / INDEX_FILE
    try:
        index_path.lstat()
        index_exists = True
    except FileNotFoundError:
        index_exists = False
    except OSError:
        index_exists = True
    if not folder_empty or index_exists:
        return "none", None
    legacy = base / RESUME_DIR / LEGACY_FILE
    parent_status = _folder_status(base, legacy.parent)
    if parent_status == "ok":
        try:
            legacy_info = legacy.lstat()
        except FileNotFoundError:
            legacy_info = None
        except OSError:
            return "error", _error("read_error")
        if legacy_info is not None:
            if stat.S_ISLNK(legacy_info.st_mode) or not stat.S_ISREG(legacy_info.st_mode):
                return "error", _error("shape", "saved session file is not a regular file")
            result = _load_session_path(legacy, base, number=1, check_repo=True)
            if not result.get("ok"):
                return "error", result
            history = []
            for item in list(result.get("history") or [])[-MAX_RESUME_HISTORY:]:
                history.append({
                    "prompt": _plain_text(
                        _scrub(item.get("prompt", ""), secrets),
                        MAX_RESUME_PROMPT_CHARS,
                    ),
                    "reply": _plain_text(
                        _scrub(item.get("reply", ""), secrets),
                        MAX_RESUME_REPLY_CHARS,
                    ),
                })
            document = {
                "version": RESUME_VERSION,
                "level": result["level"],
                "repo": result["repo_text"],
                "undo_journal": result["undo_journal"],
                "undo": result["undo"],
                "redo": result["redo"],
                "history": history,
            }
            document = _scrub_structure(document, secrets)
            if not _write_migrated(base, document):
                return "error", _error("read_error")
            return "migrated", result
    elif parent_status != "missing":
        return "none", None
    user_path = base / ".naroth" / "session.json"
    if _folder_status(base, user_path.parent) != "ok":
        return "none", None
    status, raw = _read_bounded_file(user_path, MAX_LEGACY_USER_SESSION_BYTES)
    if status == "missing":
        return "none", None
    if status == "shape":
        return "error", _error("shape", "saved session file is not a regular file")
    if status == "too_large":
        return "error", _error("too_large", str(MAX_LEGACY_USER_SESSION_BYTES))
    if status != "ok":
        return "error", _error("read_error")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        return "error", _error("corrupt")
    if type(data) is not dict:
        return "error", _error("shape")
    turns = data.get("turns", [])
    if not isinstance(turns, list):
        return "error", _error("shape")
    raw_prompts = []
    raw_replies = []
    for item in turns:
        if type(item) is not dict:
            continue
        prompt = item.get("text", item.get("user", ""))
        reply = item.get("reply", item.get("assistant", ""))
        if not isinstance(prompt, str):
            prompt = "" if prompt is None else str(prompt)
        if not isinstance(reply, str):
            reply = "" if reply is None else str(reply)
        raw_prompts.append(prompt)
        raw_replies.append(reply)
    prompts = scrub_lines(raw_prompts, secrets)
    replies = scrub_lines(raw_replies, secrets)
    history = []
    for prompt, reply in zip(prompts, replies):
        prompt = _plain_text(prompt, MAX_RESUME_PROMPT_CHARS)
        reply = _plain_text(reply, MAX_RESUME_REPLY_CHARS)
        if not prompt and not reply:
            continue
        history.append({"prompt": prompt, "reply": reply})
    try:
        level_name = levels.get_level(getattr(session, "level", levels.DEFAULT_LEVEL)).name
    except (ValueError, TypeError, AttributeError):
        level_name = levels.DEFAULT_LEVEL
    repo_raw = data.get("repo")
    if not isinstance(repo_raw, str):
        repo_raw = ""
    try:
        if repo_raw and not Path(repo_raw).is_absolute():
            repo_raw = ""
    except (OSError, RuntimeError, ValueError, TypeError):
        repo_raw = ""
    if (not repo_raw or len(repo_raw) > MAX_RESUME_PATH_CHARS
            or "\0" in repo_raw):
        repo_obj = getattr(session, "repo", None)
        repo_raw = str(repo_obj) if repo_obj is not None else str(base)
    try:
        journal_text = str(undo_journal.undo_journal_path(base))
    except (ValueError, OSError, RuntimeError, TypeError):
        journal_text = str(base / ".naroth" / "undo.json")
    document = {
        "version": RESUME_VERSION,
        "level": level_name,
        "repo": repo_raw,
        "undo_journal": journal_text,
        "undo": 0,
        "redo": 0,
        "history": history[-MAX_RESUME_HISTORY:],
    }
    document = _scrub_structure(document, secrets)
    if not _write_migrated(base, document):
        return "error", _error("read_error")
    return "migrated", {"ok": True, "number": 1, "history": document["history"]}


def load_resume_session(home=None, number=None) -> dict:
    """Validate and load one saved session without changing anything."""
    try:
        base = _safe_home(home)
    except (OSError, RuntimeError, ValueError, TypeError):
        base = None
    if base is None:
        return _error("home")
    target = None
    if number is not None:
        target = _valid_number(number)
        if target is None:
            return _error("bad_number", str(number))
    numbers = _list_session_numbers(base)
    if target is None:
        if not numbers:
            return _error("missing")
        target = max(numbers)
    path = base / RESUME_DIR / SESSIONS_DIR / f"session-{target}.json"
    return _load_session_path(path, base, number=target, check_repo=True)


def refusal_line(result: dict, *, inside_chat: bool = False) -> str:
    """Return one plain refusal message that explains why resume was skipped."""
    suffix = "current chat unchanged" if inside_chat else "starting fresh"
    reason = result.get("reason") if isinstance(result, dict) else ""
    detail = _single_line((result or {}).get("detail", ""), MAX_RESUME_PATH_CHARS)
    if reason == "missing":
        if detail.isdigit():
            cause = f"no saved session {detail} found at {SESSIONS_DISPLAY}"
        else:
            cause = (
                f"no saved session found at {SESSIONS_DISPLAY} "
                f"or legacy {LEGACY_DISPLAY}"
            )
    elif reason == "bad_number":
        cause = f"invalid session number: {detail or '(none)'}"
    elif reason == "corrupt":
        cause = "saved session file is corrupt (invalid JSON)"
    elif reason == "shape":
        cause = "saved session file is invalid: wrong shape or missing fields"
    elif reason == "too_large":
        cause = f"saved session file is too large (over {MAX_RESUME_BYTES} bytes limit)"
    elif reason == "repo_missing":
        cause = f"saved repository path is missing or does not exist: {detail or '(unknown)'}"
    elif reason == "repo_not_git":
        cause = f"saved repository path is not a Git repository: {detail or '(unknown)'}"
    elif reason == "home":
        cause = "HOME is not a safe location for the saved session"
    elif reason == "unsafe":
        cause = "saved session file is not in a safe regular location"
    elif reason == "read_error":
        cause = "saved session file could not be read"
    else:
        cause = "saved session could not be loaded"
    return f"naroth: session not resumed: {cause}; {suffix}."


def _write_line(session, text: str, *, presenter_ready: bool = False) -> None:
    line = str(text).rstrip("\n") + "\n"
    if presenter_ready:
        presenter = getattr(session, "presenter", None)
        write = getattr(presenter, "write", None)
        if callable(write):
            try:
                write(line)
                return
            except (OSError, ValueError):
                pass
    writer = getattr(session, "writer", None)
    if writer is not None:
        try:
            if callable(writer):
                writer(line)
            else:
                write = getattr(writer, "write", None)
                if callable(write):
                    write(line)
            flush = getattr(writer, "flush", None)
            if callable(flush):
                flush()
            return
        except (OSError, ValueError):
            pass
    stream = getattr(session, "stream", None)
    if stream is not None:
        try:
            stream.write(line)
            flush = getattr(stream, "flush", None)
            if callable(flush):
                flush()
        except (OSError, ValueError):
            pass


def _looks_like_secret_key(key: str) -> bool:
    upper = str(key or "").upper()
    if not upper:
        return False
    if any(marker in upper for marker in _SECRET_KEY_MARKERS):
        return True
    if "AUTH" in upper:
        if upper in ("AUTHOR", "AUTHORS", "AUTHORITY"):
            return False
        if upper.startswith(("AUTHOR_", "AUTHOR.", "AUTHOR-")):
            return False
        return True
    return False


def _env_values(mapping) -> list[str]:
    items = getattr(mapping, "items", None)
    if not callable(items):
        return []
    values = set()
    for key, value in items():
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if len(value) < 6:
            continue
        upper = key.upper()
        benign = upper in _BENIGN_ENV_KEYS or upper.startswith(("LC_", "XDG_"))
        if benign and not _looks_like_secret_key(key):
            continue
        values.add(value)
    return sorted(values, key=len, reverse=True)


def _scrub_key_values(text: str) -> str:
    pieces = []
    position = 0
    for match in _KEY_SEP_RE.finditer(text):
        if match.start() < position:
            continue
        if not _looks_like_secret_key(match.group("key")):
            continue
        start = match.end()
        if start >= len(text):
            continue
        if text[start] in "\"'":
            quote = text[start]
            end = text.find(quote, start + 1)
            end = len(text) if end == -1 else end + 1
        else:
            end = start
            while end < len(text) and text[end] not in " \t\r\n,;":
                end += 1
        if end <= start:
            continue
        pieces.append(text[position:start])
        pieces.append(REDACTED)
        position = end
    if not pieces:
        return text
    pieces.append(text[position:])
    return "".join(pieces)


def scrub_text(value, secrets=None) -> str:
    """Redact credential shapes and env values from one text value."""
    if not isinstance(value, str):
        value = "" if value is None else str(value)
    text = _PEM_PRIVATE_KEY_RE.sub(REDACTED, value)
    text = _BEARER_RE.sub("Bearer " + REDACTED, text)
    text = _JWT_RE.sub(REDACTED, text)
    text = _GITHUB_TOKEN_RE.sub(REDACTED, text)
    text = _AWS_KEY_RE.sub(REDACTED, text)
    text = _SLACK_TOKEN_RE.sub(REDACTED, text)
    text = _STRIPE_KEY_RE.sub(REDACTED, text)
    text = _GOOGLE_KEY_RE.sub(REDACTED, text)
    text = _scrub_key_values(text)
    if secrets is None:
        secrets = _env_values(os.environ)
    for secret in secrets:
        if isinstance(secret, str) and len(secret) >= 6 and secret in text:
            text = text.replace(secret, REDACTED)
    return text


def scrub_lines(values, secrets=None) -> list[str]:
    """Scrub stored text lines as one joined block so split PEM blocks are redacted."""
    if secrets is None:
        secrets = _env_values(os.environ)
    texts = [value if isinstance(value, str) else ("" if value is None else str(value))
             for value in values]
    if not texts:
        return []
    joined = "\n".join(texts)
    spans = [match.span() for match in _PEM_PRIVATE_KEY_RE.finditer(joined)]
    if not spans:
        return [scrub_text(text, secrets) for text in texts]
    result = []
    start = 0
    for text in texts:
        end = start + len(text)
        pieces = []
        pos = 0
        for match_start, match_end in spans:
            if match_end <= start or match_start >= end:
                continue
            local_start = max(match_start, start) - start
            local_end = min(match_end, end) - start
            if local_end <= pos:
                continue
            if local_start > pos:
                pieces.append(text[pos:local_start])
            pieces.append(REDACTED)
            pos = max(pos, local_end)
        if not pieces:
            result.append(scrub_text(text, secrets))
        else:
            if pos < len(text):
                pieces.append(text[pos:])
            result.append(scrub_text("".join(pieces), secrets))
        start = end + 1
    return result


def _scrub_entry_list(items, fields, secrets=None):
    cleaned = []
    for item in items:
        if isinstance(item, dict):
            row = {}
            for key, value in item.items():
                if key in fields and isinstance(value, str):
                    row[key] = value
                else:
                    row[key] = _scrub_structure(value, secrets)
            cleaned.append(row)
        else:
            cleaned.append(_scrub_structure(item, secrets))
    for field in fields:
        indices = [index for index, item in enumerate(cleaned)
                   if isinstance(item, dict) and isinstance(item.get(field), str)]
        values = scrub_lines([cleaned[index][field] for index in indices], secrets)
        for index, value in zip(indices, values):
            cleaned[index][field] = value
    return cleaned


def _scrub_structure(value, secrets=None):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key == "turns" and isinstance(item, list):
                result[key] = _scrub_entry_list(
                    item, ("text", "reply", "user", "assistant"), secrets,
                )
            elif key == "history" and isinstance(item, list):
                result[key] = _scrub_entry_list(item, ("prompt", "reply"), secrets)
            else:
                result[key] = _scrub_structure(item, secrets)
        return result
    if isinstance(value, list):
        return [_scrub_structure(item, secrets) for item in value]
    if isinstance(value, str):
        return scrub_text(value, secrets)
    return value


def scrub_mapping(value):
    """Scrub all string values in a dict/list in place and return it."""
    cleaned = _scrub_structure(value)
    if isinstance(value, dict) and isinstance(cleaned, dict):
        value.clear()
        value.update(cleaned)
        return value
    if isinstance(value, list) and isinstance(cleaned, list):
        value[:] = cleaned
        return value
    return cleaned


def _secret_values(session) -> list[str]:
    values = set(_env_values(os.environ))
    env = getattr(session, "env", None)
    if isinstance(env, dict):
        values.update(_env_values(env))
    return sorted(values, key=len, reverse=True)


def _scrub(value, secrets: list[str]):
    return scrub_text(value, secrets)


def _atomic_private_write(path: Path, raw: bytes) -> bool:
    tmp = None
    try:
        try:
            info = path.lstat()
        except FileNotFoundError:
            info = None
        if info is not None and (stat.S_ISLNK(info.st_mode)
                                 or not stat.S_ISREG(info.st_mode)):
            return False
        fd, tmp = tempfile.mkstemp(
            prefix="." + path.name + "-", dir=str(path.parent),
        )
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
    finally:
        if tmp is not None and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _scrub_json_file(path: Path, base: Path, secrets, limit: int,
                     *, backup: bool = False) -> tuple[bool, bool]:
    if _folder_status(base, path.parent) != "ok":
        return False, False
    status, raw = _read_bounded_file(path, limit)
    if status != "ok":
        return False, False
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        return False, False
    if not isinstance(data, (dict, list)):
        return False, False
    cleaned = _scrub_structure(data, secrets)
    if cleaned == data:
        return False, True
    try:
        encoded = json.dumps(
            cleaned, indent=2, ensure_ascii=False, sort_keys=True,
        ) + "\n"
        out_raw = encoded.encode("utf-8")
    except (UnicodeError, ValueError, TypeError, RecursionError):
        return False, False
    if len(out_raw) > limit:
        return False, False
    if backup:
        backup_path = path.with_name(path.name + ".bak")
        if not _atomic_private_write(backup_path, out_raw):
            return False, False
    if not _atomic_private_write(path, out_raw):
        return False, False
    return True, True


def _clean_saved_files(base: Path, secrets: list[str]) -> tuple[bool, bool]:
    """Scrub old-format files and existing saved files in place."""
    old_changed = False
    saved_changed = False
    old_targets = (
        (base / ".naroth" / "session.json", MAX_LEGACY_USER_SESSION_BYTES),
        (base / RESUME_DIR / LEGACY_FILE, MAX_RESUME_BYTES),
    )
    for path, limit in old_targets:
        try:
            changed, _ok = _scrub_json_file(
                path, base, secrets, limit, backup=True,
            )
        except (OSError, RuntimeError, ValueError, TypeError):
            changed = False
        if changed:
            old_changed = True
    numbered = [
        base / RESUME_DIR / SESSIONS_DIR / f"session-{number}.json"
        for number in _list_session_numbers(base)
    ]
    numbered.append(base / RESUME_DIR / INDEX_FILE)
    for path in numbered:
        limit = (MAX_SESSIONS_INDEX_BYTES if path.name == INDEX_FILE
                 else MAX_RESUME_BYTES)
        try:
            changed, _ok = _scrub_json_file(path, base, secrets, limit)
        except (OSError, RuntimeError, ValueError, TypeError):
            changed = False
        if changed:
            saved_changed = True
    return old_changed, saved_changed


def _scrub_session_memory(session, secrets: list[str]) -> None:
    turns = getattr(session, "turns", None)
    if isinstance(turns, list):
        for field in ("text", "reply"):
            indices = [index for index, turn in enumerate(turns)
                       if isinstance(turn, dict) and isinstance(turn.get(field), str)]
            cleaned = scrub_lines([turns[index][field] for index in indices], secrets)
            for index, value in zip(indices, cleaned):
                turns[index][field] = value
        for turn in turns:
            if not isinstance(turn, dict):
                continue
            value = turn.get("status")
            if isinstance(value, str):
                turn["status"] = scrub_text(value, secrets)
            value = turn.get("evidence")
            if isinstance(value, str):
                turn["evidence"] = scrub_text(value, secrets)
            changed = turn.get("changed")
            if isinstance(changed, list):
                turn["changed"] = [
                    scrub_text(item, secrets) if isinstance(item, str) else item
                    for item in changed
                ]
    for name in ("summary", "last_folded_status"):
        value = getattr(session, name, None)
        if isinstance(value, str):
            try:
                setattr(session, name, scrub_text(value, secrets))
            except (AttributeError, ValueError, TypeError):
                pass


def _history_for_save(session) -> list[dict]:
    turns = getattr(session, "turns", None)
    if not isinstance(turns, list):
        return []
    secrets = _secret_values(session)
    rows = [raw for raw in turns if type(raw) is dict]
    raw_prompts = [
        raw.get("text", raw.get("prompt", raw.get("user", ""))) for raw in rows
    ]
    raw_replies = [raw.get("reply", raw.get("assistant", "")) for raw in rows]
    prompts = scrub_lines(raw_prompts, secrets)
    replies = scrub_lines(raw_replies, secrets)
    items = []
    for raw, prompt, reply in zip(rows, prompts, replies):
        prompt = _plain_text(prompt, MAX_RESUME_PROMPT_CHARS)
        reply = _plain_text(reply, MAX_RESUME_REPLY_CHARS)
        if not prompt and not reply:
            continue
        item = {"prompt": prompt, "reply": reply}
        status = raw.get("status")
        evidence = raw.get("evidence")
        if isinstance(status, str) and status.strip():
            item["status"] = _plain_text(scrub_text(status, secrets), 120)
            if isinstance(evidence, str) and evidence.strip():
                item["evidence"] = _plain_text(scrub_text(evidence, secrets), 120)
            else:
                # A missing evidence label is treated as unverified.
                item["evidence"] = runner.PASS_UNVERIFIED
        elif isinstance(evidence, str) and evidence.strip():
            item["evidence"] = _plain_text(scrub_text(evidence, secrets), 120)
        items.append(item)
    return items[-MAX_RESUME_HISTORY:]


def _safe_count(session, name: str) -> int:
    try:
        value = getattr(session, name)
    except (AttributeError, ValueError, RuntimeError, OSError, TypeError):
        return 0
    return value if type(value) is int and 0 <= value <= 1_000_000 else 0


def _build_document(session, home: Path) -> dict:
    try:
        level_name = levels.get_level(getattr(session, "level", levels.DEFAULT_LEVEL)).name
    except (ValueError, TypeError):
        level_name = levels.DEFAULT_LEVEL
    repo = getattr(session, "repo", None)
    repo_text = str(repo) if repo is not None else ""
    try:
        journal_text = str(undo_journal.undo_journal_path(home))
    except (ValueError, OSError, RuntimeError, TypeError):
        journal_text = str(home / ".naroth" / "undo.json")
    document = {
        "version": RESUME_VERSION,
        "level": level_name,
        "repo": repo_text,
        "undo_journal": journal_text,
        "undo": _safe_count(session, "undo_steps"),
        "redo": _safe_count(session, "redo_steps"),
        "history": _history_for_save(session),
    }
    return _scrub_structure(document, _secret_values(session))


def _limit_refusal(session, home: Path, free_number: int) -> None:
    if getattr(session, "_resume_limit_refused", False):
        return
    try:
        level = getattr(session, "level", levels.DEFAULT_LEVEL)
        line = voice.sessions_limit_reply(level, free_number)
    except (ValueError, TypeError, AttributeError):
        line = (
            f"Session limit {MAX_SESSIONS} reached; session not saved. "
            f"Run /sessions remove {free_number} to free a slot."
        )
    _write_line(session, line, presenter_ready=True)
    session._resume_limit_refused = True


def save_session(session) -> bool:
    """Atomically write one bounded numbered session file; never raise or leak secrets."""
    try:
        home = _safe_home(getattr(session, "home", None))
        if home is None:
            return False
        folder = home / RESUME_DIR / SESSIONS_DIR
        if _folder_status(home, folder, create=True) != "ok":
            return False
        secrets = _secret_values(session)
        try:
            _scrub_json_file(
                home / ".naroth" / "session.json", home, secrets,
                MAX_LEGACY_USER_SESSION_BYTES,
            )
        except (OSError, RuntimeError, ValueError, TypeError):
            pass
        document = _build_document(session, home)
        numbers = _list_session_numbers(home)
        target = getattr(session, "_resume_session_number", None)
        if type(target) is not int or target <= 0:
            if len(numbers) >= MAX_SESSIONS:
                _limit_refusal(session, home, min(numbers) if numbers else 1)
                return False
            previous = _read_index(home) or {}
            last = max(int(previous.get("last", 0) or 0),
                       max(numbers, default=0))
            target = last + 1
            while target in numbers or (folder / f"session-{target}.json").exists():
                target += 1
        elif target not in numbers and len(numbers) >= MAX_SESSIONS:
            _limit_refusal(session, home, min(numbers) if numbers else 1)
            return False
        if not _write_session_file(home, target, document):
            return False
        session._resume_session_number = target
        session._resume_touched = True
        session._resume_limit_refused = False
        session._resume_refused = False
        session._resume_refusal_reason = ""
        previous = _read_index(home) or {}
        last_hint = max(int(previous.get("last", 0) or 0), target)
        _sync_index(home, last_hint=last_hint)
        return True
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
        return False


def _apply_result(session, result: dict, *, at_startup: bool) -> None:
    session.level = result["level"]
    session.repo = result["repo"]
    session.repo_source = "explicit"
    session.repo_choice = "explicit"
    session.repo_list_pick = False
    session._remember(level=session.level, last_repo=str(session.repo))
    restored = []
    for item in result.get("history", []):
        prompt = _plain_text(item.get("prompt", ""), 4000)
        reply = _plain_text(item.get("reply", ""), 4000)
        if not prompt and not reply:
            continue
        turn = {"kind": "chat", "text": prompt, "reply": reply}
        status = item.get("status")
        if isinstance(status, str) and status.strip():
            turn["status"] = status
            evidence = item.get("evidence")
            turn["evidence"] = evidence if isinstance(evidence, str) and evidence.strip() else runner.PASS_UNVERIFIED
        restored.append(turn)
    session.turns = restored
    session._repo_topic_reset = True
    session.folded = 0
    session.summary = ""
    session.folded_tasks = 0
    session.folded_chat = 0
    session.last_folded_status = ""
    try:
        session.undo_steps = int(result.get("undo", 0) or 0)
        session.redo_steps = int(result.get("redo", 0) or 0)
    except (AttributeError, ValueError, TypeError):
        pass
    session._resume_session_number = result.get("number")
    session._resume_active = True
    session._resume_touched = True
    session._resume_refused = False
    session._resume_refusal_reason = ""
    session._resume_limit_refused = False
    session._load_project_instruction()
    try:
        state, error = session._config_state()
        session.state = state
    except (AttributeError, ValueError, RuntimeError, OSError, TypeError):
        state, error = "unknown", None
    presenter = getattr(session, "presenter", None)
    if presenter is not None:
        presenter.set_level(session.level)
        presenter.set_repo(session.repo)
        if error is not None and hasattr(session, "_show_error"):
            session._show_error(error)


def repo_number_token(value: str) -> str | None:
    """Return a signed integer token for /repo NUMBER, or None for a path."""
    raw = value.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        raw = raw[1:-1].strip()
    if re.fullmatch(r"[+-]?\d+", raw):
        return raw
    return None


def clear_last_run_for_repo(session, target) -> None:
    """Clear last-run context when the active repository changes."""
    current = getattr(session, "repo", None)
    if current is not None and Path(target) == Path(current):
        return
    session.last_task = None
    session.last_report = None


def _fresh_reset(session, level_explicit: bool) -> None:
    session._resume_session_number = None
    session._resume_active = False
    session._resume_touched = False
    session._resume_limit_refused = False
    if not level_explicit:
        try:
            session.level = levels.DEFAULT_LEVEL
        except (AttributeError, ValueError, TypeError):
            pass
    session.turns = []
    session._repo_topic_reset = True
    session.folded = 0
    session.summary = ""
    session.folded_tasks = 0
    session.folded_chat = 0
    session.last_folded_status = ""
    session.last_task = None
    session.last_report = None


def _parse_continue(value) -> tuple[bool, int | None, bool]:
    if value is True:
        return True, None, False
    if type(value) is int:
        if 1 <= value <= 999_999_999:
            return True, value, False
        return True, None, True
    text = str(value or "").strip()
    if text.lower() in ("", "last", "true"):
        return True, None, False
    number = _valid_number(text)
    if number is None:
        return True, None, True
    return True, number, False


def _migration_notice() -> str:
    return "naroth: migrated old session file to session 1; old file kept."


def _cleanup_notice() -> str:
    return (
        "naroth: cleaned old session file: redacted secret values; backup kept."
    )


def _saved_cleanup_notice() -> str:
    return "naroth: cleaned saved session file: redacted secret values."


def start_session(session, continue_requested=False, level_explicit: bool = False) -> None:
    """Handle migration and --continue [N] at startup with plain result lines."""
    session._resume_session_number = None
    session._resume_active = False
    session._resume_touched = False
    session._resume_limit_refused = False
    session._resume_refused = False
    session._resume_refusal_reason = ""
    session._resume_started_empty = True
    session._repo_topic_reset = True
    home_arg = getattr(session, "home", None)
    try:
        home = _safe_home(home_arg) if home_arg is not None else None
    except (OSError, RuntimeError, ValueError, TypeError):
        home = None
    migration_error = None
    if home is not None:
        secrets = _secret_values(session)
        old_changed = False
        saved_changed = False
        try:
            old_changed, saved_changed = _clean_saved_files(home, secrets)
        except (OSError, RuntimeError, ValueError, TypeError):
            old_changed = saved_changed = False
        try:
            _scrub_session_memory(session, secrets)
        except (AttributeError, ValueError, TypeError, OSError, RuntimeError):
            pass
        if old_changed:
            _write_line(session, _cleanup_notice())
        elif saved_changed:
            _write_line(session, _saved_cleanup_notice())
        try:
            migration_state, migration_result = _migrate_legacy(
                home, secrets, session,
            )
        except (OSError, RuntimeError, ValueError, TypeError):
            migration_state, migration_result = "error", _error("read_error")
        if migration_state == "migrated":
            _write_line(session, _migration_notice())
        elif migration_state == "error":
            migration_error = migration_result
            session._resume_refused = True
            session._resume_refusal_reason = str((migration_result or {}).get("reason") or "")
        try:
            session._resume_started_empty = not _list_session_numbers(home)
        except (OSError, RuntimeError, ValueError, TypeError):
            session._resume_started_empty = True
    if not continue_requested:
        return
    if migration_error is not None:
        _fresh_reset(session, level_explicit)
        session._resume_refused = True
        session._resume_refusal_reason = str(migration_error.get("reason") or "")
        _write_line(session, refusal_line(migration_error, inside_chat=False))
        return
    _requested, number, bad = _parse_continue(continue_requested)
    if bad:
        result = _error("bad_number", str(continue_requested))
    elif home is None:
        result = _error("home")
    else:
        try:
            result = load_resume_session(home, number=number)
        except (OSError, RuntimeError, ValueError, TypeError):
            result = _error("read_error")
    if result.get("ok"):
        try:
            _apply_result(session, result, at_startup=True)
        except (AttributeError, ValueError, RuntimeError, OSError, TypeError):
            result = _error("shape")
        else:
            _write_line(session, voice.resume_reply(session.level, str(session.repo)))
            return
    _fresh_reset(session, level_explicit)
    session._resume_refused = True
    session._resume_refusal_reason = str(result.get("reason") or "")
    _write_line(session, refusal_line(result, inside_chat=False))


def _pending_message(session, action: str) -> bool:
    if (getattr(session, "_approval_pending", False)
            or getattr(session, "_command_running", False)):
        try:
            level = getattr(session, "level", levels.DEFAULT_LEVEL)
            line = voice.sessions_pending_reply(level)
        except (ValueError, TypeError, AttributeError):
            line = (
                "naroth: finish the pending approval or running command first; "
                "current chat unchanged."
            )
        _write_line(session, line, presenter_ready=True)
        return True
    return False


def _resume_result_in_chat(session, result: dict) -> bool:
    if not result.get("ok"):
        _write_line(session, refusal_line(result, inside_chat=True),
                    presenter_ready=True)
        return False
    try:
        _apply_result(session, result, at_startup=False)
    except (AttributeError, ValueError, RuntimeError, OSError, TypeError):
        _write_line(session, refusal_line(_error("read_error"), inside_chat=True),
                    presenter_ready=True)
        return False
    _write_line(session, voice.resume_reply(session.level, str(session.repo)),
                presenter_ready=True)
    return False


def handle_resume(session, value: str = "") -> bool:
    """Handle /resume inside an open chat; restore the last saved session."""
    if str(value or "").strip():
        _write_line(
            session,
            "naroth: session not resumed: /resume takes no arguments; current chat unchanged.",
            presenter_ready=True,
        )
        return False
    if _pending_message(session, "resume"):
        return False
    home_arg = getattr(session, "home", None)
    try:
        result = load_resume_session(home_arg)
    except Exception:
        result = _error("read_error")
    return _resume_result_in_chat(session, result)


def _repo_name_text(repo_raw: str) -> str:
    try:
        name = Path(repo_raw).name
    except (OSError, RuntimeError, ValueError, TypeError):
        name = ""
    text = scrub_text(name or repo_raw or "(no repo)")
    return _single_line(text, 80) or "(no repo)"


def _first_prompt_line(history) -> str:
    if not isinstance(history, list) or not history:
        return "(no prompt)"
    first = history[0] if isinstance(history[0], dict) else {}
    text = str(first.get("prompt") or "")
    lines = text.splitlines()
    line = lines[0] if lines else ""
    line = _single_line(line, MAX_SESSION_LINE_CHARS)
    if len(line) > MAX_SESSION_LINE_CHARS:
        line = line[:MAX_SESSION_LINE_CHARS].rstrip()
    return line or "(no prompt)"


def _list_sessions(session) -> bool:
    try:
        level = getattr(session, "level", levels.DEFAULT_LEVEL)
    except (ValueError, TypeError):
        level = levels.DEFAULT_LEVEL
    home_arg = getattr(session, "home", None)
    try:
        base = _safe_home(home_arg) if home_arg is not None else None
    except (OSError, RuntimeError, ValueError, TypeError):
        base = None
    lines = []
    if base is not None:
        numbers = sorted(_list_session_numbers(base), reverse=True)
        for number in numbers:
            if len(lines) >= MAX_SESSIONS_LIST:
                break
            path = base / RESUME_DIR / SESSIONS_DIR / f"session-{number}.json"
            result = _load_session_path(path, base, number=number, check_repo=False)
            if not result.get("ok"):
                continue
            repo_name = _repo_name_text(result.get("repo_text", ""))
            prompt = _first_prompt_line(result.get("history"))
            try:
                line = voice.sessions_line(
                    level, number, result["level"], repo_name, prompt,
                )
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
            lines.append(line)
    if not lines:
        try:
            text = voice.sessions_empty_reply(level)
        except (ValueError, TypeError, KeyError, AttributeError):
            text = "No saved sessions yet."
        _write_line(session, text, presenter_ready=True)
        return False
    for line in lines:
        _write_line(session, line, presenter_ready=True)
    return False


def _parse_session_arg(token: str) -> int | None:
    return _valid_number(str(token or "").strip())


def _remove_session(session, number: int) -> bool:
    try:
        level = getattr(session, "level", levels.DEFAULT_LEVEL)
    except (ValueError, TypeError):
        level = levels.DEFAULT_LEVEL
    if getattr(session, "_resume_session_number", None) == number:
        try:
            line = voice.sessions_in_use_reply(level, number)
        except (ValueError, TypeError, KeyError, AttributeError):
            line = (
                f"Session {number} is in use. Start a new session or resume "
                "another one before removing it."
            )
        _write_line(session, line, presenter_ready=True)
        return False
    home_arg = getattr(session, "home", None)
    try:
        base = _safe_home(home_arg) if home_arg is not None else None
    except (OSError, RuntimeError, ValueError, TypeError):
        base = None
    missing = False
    if base is None:
        missing = True
    folder = base / RESUME_DIR / SESSIONS_DIR if base is not None else None
    if base is not None and _folder_status(base, folder) != "ok":
        missing = True
    path = folder / f"session-{number}.json" if folder is not None else None
    if not missing:
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                missing = True
        except FileNotFoundError:
            missing = True
        except OSError:
            missing = True
    if missing:
        try:
            line = voice.sessions_missing_reply(level, number)
        except (ValueError, TypeError, KeyError, AttributeError):
            line = f"Session {number} does not exist; nothing removed."
        _write_line(session, line, presenter_ready=True)
        return False
    previous = _read_index(base) or {}
    last_keep = max(int(previous.get("last", 0) or 0), number,
                    max(_list_session_numbers(base), default=0))
    try:
        path.unlink()
    except OSError:
        _write_line(
            session,
            f"Could not remove session {number}; nothing removed.",
            presenter_ready=True,
        )
        return False
    _sync_index(base, last_hint=last_keep)
    session._resume_limit_refused = False
    try:
        line = voice.sessions_removed_reply(level, number)
    except (ValueError, TypeError, KeyError, AttributeError):
        line = f"Removed session {number}."
    _write_line(session, line, presenter_ready=True)
    return False


def _resume_number_in_chat(session, number: int) -> bool:
    if _pending_message(session, "sessions"):
        return False
    home_arg = getattr(session, "home", None)
    try:
        result = load_resume_session(home_arg, number=number)
    except Exception:
        result = _error("read_error")
    return _resume_result_in_chat(session, result)


def handle_sessions(session, value: str = "") -> bool:
    """Handle /sessions, /sessions <n>, and /sessions remove <n>."""
    try:
        level = getattr(session, "level", levels.DEFAULT_LEVEL)
    except (ValueError, TypeError):
        level = levels.DEFAULT_LEVEL
    text = str(value or "").strip()
    if not text:
        return _list_sessions(session)
    parts = text.split()
    if parts[0].lower() == "remove":
        if len(parts) != 2:
            _write_usage(session, level)
            return False
        number = _parse_session_arg(parts[1])
        if number is None:
            _write_usage(session, level)
            return False
        if _pending_message(session, "remove"):
            return False
        return _remove_session(session, number)
    if len(parts) == 1:
        number = _parse_session_arg(parts[0])
        if number is None:
            _write_usage(session, level)
            return False
        return _resume_number_in_chat(session, number)
    _write_usage(session, level)
    return False


def _write_usage(session, level: str) -> None:
    try:
        line = voice.sessions_usage_reply(level)
    except (ValueError, TypeError, KeyError, AttributeError):
        line = "Use /sessions, /sessions <n>, or /sessions remove <n>."
    _write_line(session, line, presenter_ready=True)


def handle_chat_command(session, name: str, value: str = "") -> bool:
    """Dispatch /resume and /sessions from chat without extra chat state."""
    command = str(name or "").strip().lower()
    if command == "/resume":
        return handle_resume(session, value)
    if command == "/sessions":
        return handle_sessions(session, value)
    return False


def finish_session(session, rc: int) -> int:
    """Save the current numbered session on a clean exit."""
    if rc == 0:
        active = bool(getattr(session, "_resume_active", False))
        touched = bool(getattr(session, "_resume_touched", False))
        started_empty = bool(getattr(session, "_resume_started_empty", True))
        refused = bool(getattr(session, "_resume_refused", False))
        reason = str(getattr(session, "_resume_refusal_reason", "") or "")
        if active or touched or (started_empty and (not refused or reason == "missing")):
            save_session(session)
    return rc
