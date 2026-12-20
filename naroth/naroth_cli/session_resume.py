"""Bounded session save/resume support for naroth --continue and /resume."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import tempfile

from . import core, levels, undo_journal, voice
from .config import CliError

RESUME_DIR = "Naroth"
RESUME_FILE = ".naroth-session.json"
RESUME_DISPLAY = "~/Naroth/.naroth-session.json"
RESUME_VERSION = 1
MAX_RESUME_BYTES = 16 * 1024
MAX_RESUME_HISTORY = 6
MAX_RESUME_PROMPT_CHARS = 240
MAX_RESUME_REPLY_CHARS = 300
MAX_RESUME_PATH_CHARS = 4096
_SECRET_KEY_MARKERS = (
    "SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "APIKEY",
    "PRIVATE_KEY", "CREDENTIAL", "AUTH",
)
_ANSI_ESCAPE = re.compile(
    r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\)|[@-Z\\-_])"
)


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
    """Return ~/Naroth/.naroth-session.json for a safe home directory."""
    base = _safe_home(home)
    if base is None:
        raise ValueError(
            "HOME must be an absolute directory other than / and outside any Git repository"
        )
    return base / RESUME_DIR / RESUME_FILE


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


def _resume_file_present(home=None) -> bool:
    try:
        base = _safe_home(home)
        if base is None:
            return False
        path = base / RESUME_DIR / RESUME_FILE
        info = path.lstat()
    except (OSError, RuntimeError, ValueError, TypeError):
        return False
    return stat.S_ISREG(info.st_mode)


def _load_history(data: dict, key: str) -> tuple[list[dict] | None, bool]:
    raw = data.get(key)
    if not isinstance(raw, list) or len(raw) > 100:
        return None, False
    items = []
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
        prompt = _plain_text(prompt, 4000)
        reply = _plain_text(reply, 4000)
        if not prompt and not reply:
            continue
        items.append({"prompt": prompt, "reply": reply})
    return items, True


def load_resume_session(home=None) -> dict:
    """Validate and load the saved session file without changing anything."""
    try:
        base = _safe_home(home)
    except (OSError, RuntimeError, ValueError, TypeError):
        base = None
    if base is None:
        return _error("home")
    path = base / RESUME_DIR / RESUME_FILE
    parent = path.parent
    try:
        parent_info = parent.lstat()
    except FileNotFoundError:
        return _error("missing")
    except OSError:
        return _error("read_error")
    if not stat.S_ISDIR(parent_info.st_mode):
        return _error("unsafe", "saved session folder is not a directory")
    try:
        resolved_parent = parent.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return _error("read_error")
    if resolved_parent != parent or not resolved_parent.is_relative_to(base):
        return _error("unsafe", "saved session folder is not safe")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return _error("missing")
    except OSError:
        return _error("read_error")
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return _error("shape", "saved session file is not a regular file")
    if info.st_size > MAX_RESUME_BYTES:
        return _error("too_large", str(MAX_RESUME_BYTES))
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(str(path), flags)
        try:
            with os.fdopen(fd, "rb") as stream:
                raw = stream.read(MAX_RESUME_BYTES + 1)
        except OSError:
            return _error("read_error")
    except OSError:
        return _error("read_error")
    if len(raw) > MAX_RESUME_BYTES:
        return _error("too_large", str(MAX_RESUME_BYTES))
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
    return {
        "ok": True,
        "level": spec.name,
        "repo": resolved_repo,
        "repo_text": repo_raw,
        "undo_journal": journal_raw,
        "undo": counts["undo"],
        "redo": counts["redo"],
        "history": history,
        "path": path,
    }


def refusal_line(result: dict, *, inside_chat: bool = False) -> str:
    """Return one plain refusal message that explains why resume was skipped."""
    suffix = "current chat unchanged" if inside_chat else "starting fresh"
    reason = result.get("reason") if isinstance(result, dict) else ""
    detail = _single_line((result or {}).get("detail", ""), MAX_RESUME_PATH_CHARS)
    if reason == "missing":
        cause = f"no saved session found at {RESUME_DISPLAY}"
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


def _secret_values(session) -> list[str]:
    mappings = []
    env = getattr(session, "env", None)
    if isinstance(env, dict):
        mappings.append(env)
    mappings.append(os.environ)
    values = set()
    for mapping in mappings:
        for key, value in mapping.items():
            if not isinstance(key, str) or not isinstance(value, str):
                continue
            if len(value) < 6:
                continue
            upper = key.upper()
            if any(marker in upper for marker in _SECRET_KEY_MARKERS):
                values.add(value)
    return sorted(values, key=len, reverse=True)


def _scrub(value, secrets: list[str]):
    if not isinstance(value, str):
        value = "" if value is None else str(value)
    for secret in secrets:
        if secret in value:
            value = value.replace(secret, "[redacted]")
    return value


def _history_for_save(session) -> list[dict]:
    turns = getattr(session, "turns", None)
    if not isinstance(turns, list):
        return []
    secrets = _secret_values(session)
    items = []
    for raw in turns[-MAX_RESUME_HISTORY * 2:]:
        if type(raw) is not dict:
            continue
        prompt = raw.get("text", raw.get("prompt", raw.get("user", "")))
        reply = raw.get("reply", raw.get("assistant", ""))
        prompt = _plain_text(_scrub(prompt, secrets), MAX_RESUME_PROMPT_CHARS)
        reply = _plain_text(_scrub(reply, secrets), MAX_RESUME_REPLY_CHARS)
        if not prompt and not reply:
            continue
        items.append({"prompt": prompt, "reply": reply})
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
    return {
        "version": RESUME_VERSION,
        "level": level_name,
        "repo": repo_text,
        "undo_journal": journal_text,
        "undo": _safe_count(session, "undo_steps"),
        "redo": _safe_count(session, "redo_steps"),
        "history": _history_for_save(session),
    }


def save_session(session) -> bool:
    """Atomically write the bounded session file; never raise or write secrets."""
    try:
        home = _safe_home(getattr(session, "home", None))
        if home is None:
            return False
        path = home / RESUME_DIR / RESUME_FILE
        document = _build_document(session, home)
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
        parent = path.parent
        if parent.is_symlink():
            return False
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if parent.is_symlink() or not parent.is_dir():
            return False
        resolved_parent = parent.resolve(strict=True)
        if resolved_parent != parent or not resolved_parent.is_relative_to(home):
            return False
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(prefix=".naroth-session-", dir=str(parent))
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        finally:
            if tmp is not None and os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        session._resume_existed = True
        session._resume_touched = True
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
        restored.append({"kind": "chat", "text": prompt, "reply": reply})
    session.turns = restored
    session.folded = 0
    session.summary = ""
    session.folded_tasks = 0
    session.folded_chat = 0
    session.last_folded_status = ""
    session._resume_active = True
    session._resume_touched = True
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


def start_session(session, continue_requested: bool, level_explicit: bool = False) -> None:
    """Handle --continue at startup, printing one plain result line."""
    session._resume_active = False
    session._resume_touched = False
    try:
        session._resume_existed = _resume_file_present(getattr(session, "home", None))
    except (OSError, RuntimeError, ValueError, TypeError):
        session._resume_existed = False
    if not continue_requested:
        return
    try:
        result = load_resume_session(getattr(session, "home", None))
    except Exception:
        result = _error("read_error")
    if result.get("ok"):
        try:
            _apply_result(session, result, at_startup=True)
        except (AttributeError, ValueError, RuntimeError, OSError, TypeError):
            result = _error("shape")
        else:
            _write_line(session, voice.resume_reply(session.level, str(session.repo)))
            return
    if not level_explicit:
        try:
            session.level = levels.DEFAULT_LEVEL
        except (AttributeError, ValueError, TypeError):
            pass
    session.turns = []
    session.folded = 0
    session.summary = ""
    session.folded_tasks = 0
    session.folded_chat = 0
    session.last_folded_status = ""
    session.last_task = None
    session.last_report = None
    _write_line(session, refusal_line(result, inside_chat=False))


def handle_resume(session, value: str = "") -> bool:
    """Handle /resume inside an open chat; return False to keep the chat open."""
    if str(value or "").strip():
        _write_line(
            session,
            "naroth: session not resumed: /resume takes no arguments; current chat unchanged.",
            presenter_ready=True,
        )
        return False
    if (getattr(session, "_approval_pending", False)
            or getattr(session, "_command_running", False)):
        _write_line(
            session,
            "naroth: session not resumed: finish the pending approval or running "
            "command first; current chat unchanged.",
            presenter_ready=True,
        )
        return False
    try:
        result = load_resume_session(getattr(session, "home", None))
    except Exception:
        result = _error("read_error")
    if not result.get("ok"):
        _write_line(session, refusal_line(result, inside_chat=True), presenter_ready=True)
        return False
    try:
        _apply_result(session, result, at_startup=False)
    except (AttributeError, ValueError, RuntimeError, OSError, TypeError):
        _write_line(
            session,
            refusal_line(_error("read_error"), inside_chat=True),
            presenter_ready=True,
        )
        return False
    _write_line(session, voice.resume_reply(session.level, str(session.repo)),
                presenter_ready=True)
    return False


def finish_session(session, rc: int) -> int:
    """Save the session file on a clean exit; preserve an untouched old file."""
    if rc == 0:
        active = bool(getattr(session, "_resume_active", False))
        touched = bool(getattr(session, "_resume_touched", False))
        existed = bool(getattr(session, "_resume_existed", False))
        if active or touched or not existed:
            save_session(session)
    return rc
