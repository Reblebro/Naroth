"""Interactive Omnivareth chat loop for the Naroth local coding CLI.

The chat uses only Naroth code and the Python standard library. It runs the
real CLI task flow with the same guards and opt-in flags, keeps the chosen
level for the session, remembers the last level and repo in a small user-level
state file, and makes no network or external model calls.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import re
import select
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

from . import core, diff_command, levels, repo as repo_mod, runner, session_resume, talk, theme, undo_command, undo_journal, voice
from .config import CliError, config_missing, load_config
from .init_generator import generate_project_instruction
from .presenter import SessionPresenter

PROMPT_NAME = "OMNIVARETH"
USER_STATE_DIR = ".naroth"
USER_STATE_FILE = "state.json"
SESSION_FILE = USER_SESSION_FILE = "session.json"
MAX_USER_STATE_BYTES = 8 * 1024
MAX_USER_SESSION_BYTES = 1024 * 1024
MAX_SESSION_TURNS = 100
SESSION_TEXT_LIMIT = 4000
TURN_BUDGET = voice.CONTEXT_TURN_BUDGET
COMPACT_KEEP_TURNS = MAX_CONTEXT_TURNS = TURN_BUDGET
COMMON_REPO_DIRS = (
    "repos", "repo", "repositories", "src", "source", "code", "projects",
    "project", "workspace", "work", "dev", "Developer", "git", "Documents",
    "Desktop",
)
SCAN_SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__",
    "site-packages", "Library", "Applications", "Downloads",
})
MAX_SCAN_PARENTS = 4
MAX_SCAN_ENTRIES = 300
MAX_SCAN_DIRS = 300
MAX_SCAN_REPOS = 50
MAX_DIFF_LINES = 200
MAX_DIFF_FILES = 20
MAX_DIFF_BYTES = 4 * 1024 * 1024 + 64 * 1024
MAX_RECORDED_REPORT_BYTES = 16 * 1024 * 1024
PROJECT_INSTRUCTION_NAME = "NAROTH.md"
MAX_INSTRUCTION_BYTES = 64 * 1024
MAX_INIT_ENTRIES = 500
MAX_INIT_DEPTH = 4
MAX_INIT_LINES = 40
INIT_SKIP_DIRS = set(SCAN_SKIP_DIRS) | {
    "vendor", "dist", "build", "out", ".next", ".tox", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", ".idea", ".vscode",
}
SLASH_COMPLETIONS = ("/approve", "/clear", "/compact", "/diff", "/exit", "/help", "/init", "/level", "/new", "/quit", "/redo", "/repo", "/repos", "/resume", "/sessions", "/status", "/undo")
READLINE_DELIMS = " \t\n"
READLINE_TAB_COMPLETE = "tab: complete"
READLINE_TAB_DEFAULT = "tab: self-insert"
MAX_DEF_FILES = 160
MAX_DEF_BYTES = 256 * 1024
_WORD = re.compile(r"[a-z0-9]+")
_CHUNK = re.compile(r"[a-z0-9][a-z0-9_-]*")
_TASK_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "for", "from",
    "in", "into", "is", "it", "its", "me", "my", "of", "on", "or", "please",
    "so", "that", "the", "this", "to", "use", "with", "fix", "make", "change",
    "update", "add", "remove", "repair", "rename", "refactor", "implement",
    "correct", "replace", "create", "write", "edit", "patch", "return", "set",
})


def slash_command_matches(text: str, line: str | None = None) -> list[str]:
    """Return sorted slash-command matches for the first input token only."""
    if not isinstance(text, str):
        return []
    if line is None:
        line = text
    elif not isinstance(line, str):
        line = str(line)
    if not line:
        line = text
    stripped = line.lstrip()
    if not stripped.startswith("/") or not text.startswith("/"):
        return []
    if " " in stripped or "\t" in stripped:
        return []
    return [command for command in SLASH_COMPLETIONS if command.startswith(text)]


def _is_bare_git_dir(path: Path) -> bool:
    try:
        return (
            (path / "HEAD").is_file()
            and (path / "objects").is_dir()
            and ((path / "refs").is_dir() or (path / "packed-refs").is_file())
        )
    except OSError:
        return True


def _inside_git_repo(path: Path) -> bool:
    """Return True when path is inside a normal or bare Git repository."""
    current = path
    while True:
        try:
            (current / ".git").lstat()
            return True
        except FileNotFoundError:
            pass
        except OSError:
            return True
        if _is_bare_git_dir(current):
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
    if _inside_git_repo(resolved):
        return None
    return resolved


def user_state_path(home=None) -> Path:
    """Return the user-level state file path, outside any repository."""
    base = _safe_home(home)
    if base is None:
        raise CliError("HOME must be an absolute directory other than / and outside any Git repository")
    return base / USER_STATE_DIR / USER_STATE_FILE


def load_user_state(home=None) -> dict:
    """Read saved level, approval, and last repo; ignore absent, unsafe, or bad state."""
    try:
        path = user_state_path(home)
    except CliError:
        return {}
    try:
        parent = path.parent
        parent_info = parent.lstat()
        if not stat.S_ISDIR(parent_info.st_mode):
            return {}
        resolved_parent = parent.resolve(strict=True)
        if resolved_parent != parent:
            return {}
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_USER_STATE_BYTES:
            return {}
        resolved_path = path.resolve(strict=True)
        if not resolved_path.is_relative_to(resolved_parent):
            return {}
        raw = path.read_bytes()
    except (OSError, RuntimeError, ValueError):
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        return {}
    if type(data) is not dict:
        return {}
    clean = {}
    level = data.get("level")
    if type(level) is str and level in levels.LEVEL_NAMES:
        clean["level"] = level
    approve = data.get("approve")
    if type(approve) is not bool:
        approve = data.get("approval")
    if type(approve) is bool:
        clean["approve"] = approve
        clean["approval"] = approve
    last_repo = data.get("last_repo")
    if (type(last_repo) is str and 1 <= len(last_repo) <= 4096
            and "\0" not in last_repo and Path(last_repo).is_absolute()):
        clean["last_repo"] = last_repo
    return clean


def save_user_state(state: dict, home=None) -> None:
    """Atomically write the small user-level state file with owner-only perms."""
    try:
        path = user_state_path(home)
    except CliError:
        return
    clean = {}
    if state.get("level") in levels.LEVEL_NAMES:
        clean["level"] = state["level"]
    approve = state.get("approve")
    if type(approve) is not bool:
        approve = state.get("approval")
    if type(approve) is bool:
        clean["approve"] = approve
        clean["approval"] = approve
    last_repo = state.get("last_repo")
    if type(last_repo) is str and last_repo and "\0" not in last_repo:
        clean["last_repo"] = last_repo
    parent = path.parent
    tmp = None
    try:
        if parent.is_symlink():
            return
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if parent.is_symlink() or not parent.is_dir():
            return
        home_real = path.parents[1]
        resolved_parent = parent.resolve(strict=True)
        if resolved_parent != parent or not resolved_parent.is_relative_to(home_real):
            return
        fd, tmp = tempfile.mkstemp(prefix=".state-", dir=str(parent))
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(clean, sort_keys=True) + "\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def user_session_path(home=None) -> Path:
    """Return the user-level chat session file path, outside any repository."""
    base = _safe_home(home)
    if base is None:
        raise CliError("HOME must be an absolute directory other than / and outside any Git repository")
    return base / USER_STATE_DIR / USER_SESSION_FILE


def _clean_session_turn(item) -> dict | None:
    """Return one bounded session turn, or None for malformed entries."""
    if type(item) is not dict:
        return None
    text = item.get("text", item.get("user", ""))
    reply = item.get("reply", item.get("assistant", ""))
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    if not isinstance(reply, str):
        reply = "" if reply is None else str(reply)
    text = text.replace("\0", "").strip()[:SESSION_TEXT_LIMIT]
    reply = reply.replace("\0", "").strip()[:SESSION_TEXT_LIMIT]
    if not text and not reply:
        return None
    kind = item.get("kind")
    if kind not in ("task", "chat"):
        kind = "task" if item.get("status") else "chat"
    turn = {"kind": kind, "text": text, "reply": reply}
    status = item.get("status")
    if isinstance(status, str) and status.strip():
        turn["status"] = status.replace("\0", "").strip()[:80]
    changed = item.get("changed")
    if isinstance(changed, (list, tuple)):
        cleaned = [str(entry).replace("\0", "").strip()[:300]
                   for entry in changed if str(entry).strip()][:20]
        if cleaned:
            turn["changed"] = cleaned
    return turn


def _session_turns(raw) -> list[dict]:
    if not isinstance(raw, (list, tuple)):
        return []
    turns = []
    for item in list(raw)[-MAX_SESSION_TURNS:]:
        turn = _clean_session_turn(item)
        if turn is not None:
            turns.append(turn)
    return turns


def load_user_session(home=None) -> dict:
    """Read saved chat turns, folded count, and summary; ignore bad state."""
    try:
        path = user_session_path(home)
    except CliError:
        return {}
    try:
        parent = path.parent
        parent_info = parent.lstat()
        if not stat.S_ISDIR(parent_info.st_mode):
            return {}
        resolved_parent = parent.resolve(strict=True)
        if resolved_parent != parent:
            return {}
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_USER_SESSION_BYTES:
            return {}
        resolved_path = path.resolve(strict=True)
        if not resolved_path.is_relative_to(resolved_parent):
            return {}
        raw = path.read_bytes()
    except (OSError, RuntimeError, ValueError):
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        return {}
    if type(data) is not dict:
        return {}
    turns = _session_turns(data.get("turns"))
    folded = data.get("folded")
    if type(folded) is not int or folded < 0 or folded > 1_000_000:
        folded = 0
    summary = data.get("summary")
    if not isinstance(summary, str):
        summary = ""
    summary = summary.replace("\0", "").strip()[:500]
    if folded > 0 and not summary:
        summary = f"Summary: folded {folded} earlier turns."

    def nonneg(name: str) -> int:
        value = data.get(name)
        return value if type(value) is int and 0 <= value <= 1_000_000 else 0

    last_status = data.get("last_folded_status")
    if not isinstance(last_status, str):
        last_status = ""
    last_status = last_status.replace("\0", "").strip()[:80]
    return {
        "turns": turns,
        "kept": len(turns),
        "folded": folded,
        "summary": summary,
        "folded_tasks": nonneg("folded_tasks"),
        "folded_chat": nonneg("folded_chat"),
        "last_folded_status": last_status,
        "budget": TURN_BUDGET,
    }


def save_user_session(state: dict, home=None) -> None:
    """Atomically write chat session context with owner-only perms."""
    try:
        path = user_session_path(home)
    except CliError:
        return
    if type(state) is not dict:
        state = {}
    turns = _session_turns(state.get("turns"))
    folded = state.get("folded", 0)
    if type(folded) is not int or folded < 0 or folded > 1_000_000:
        folded = 0
    summary = state.get("summary", "")
    if not isinstance(summary, str):
        summary = ""
    summary = summary.replace("\0", "").strip()[:500]
    clean = session_resume.scrub_mapping({
        "budget": TURN_BUDGET,
        "folded": folded,
        "kept": len(turns),
        "summary": summary,
        "turns": turns,
    })
    for name in ("folded_tasks", "folded_chat"):
        value = state.get(name, 0)
        clean[name] = value if type(value) is int and 0 <= value <= 1_000_000 else 0
    last_status = state.get("last_folded_status", "")
    clean["last_folded_status"] = (last_status.replace("\0", "").strip()[:80]
                                   if isinstance(last_status, str) else "")
    repo_text = state.get("repo")
    if isinstance(repo_text, str) and 1 <= len(repo_text) <= 4096 and "\0" not in repo_text:
        clean["repo"] = repo_text
    try:
        encoded = json.dumps(clean, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    except (TypeError, ValueError, RecursionError):
        return
    raw = encoded.encode("utf-8")
    if len(raw) > MAX_USER_SESSION_BYTES:
        return
    parent = path.parent
    tmp = None
    try:
        if parent.is_symlink():
            return
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if parent.is_symlink() or not parent.is_dir():
            return
        home_real = path.parents[1]
        resolved_parent = parent.resolve(strict=True)
        if resolved_parent != parent or not resolved_parent.is_relative_to(home_real):
            return
        fd, tmp = tempfile.mkstemp(prefix=".session-", dir=str(parent))
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(encoded)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def session_path(home=None) -> Path:
    """Alias for user_session_path."""
    return user_session_path(home)


def load_session(home=None) -> dict:
    """Alias for load_user_session."""
    return load_user_session(home)


def save_session(state: dict, home=None) -> None:
    """Alias for save_user_session."""
    save_user_session(state, home)


def project_instruction_path(repo) -> Path:
    """Return the project instruction file path at a repository root."""
    return Path(repo) / PROJECT_INSTRUCTION_NAME


_ENTRY_POINT_NAMES = frozenset({
    "main.py", "app.py", "cli.py", "run.py", "serve.py", "start.py",
    "__main__.py", "manage.py", "wsgi.py", "asgi.py",
    "main.js", "index.js", "server.js", "app.js",
    "main.ts", "index.ts", "main.go", "main.rs",
    "Main.java", "Program.cs",
})
_SOURCE_LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".go": "Go",
    ".rs": "Rust", ".java": "Java", ".c": "C", ".h": "C",
    ".cpp": "C++", ".hpp": "C++", ".cs": "C#", ".rb": "Ruby",
    ".php": "PHP", ".swift": "Swift", ".kt": "Kotlin", ".sh": "Shell",
}
_README_NAMES = ("README.md", "README.txt", "README.rst", "README")
_INIT_COMMON_FILES = (
    ".naroth.json", "pyproject.toml", "package.json", "Cargo.toml",
    "go.mod", "Makefile", "README.md", ".gitignore", "setup.cfg",
    "tox.ini", "pytest.ini",
)
_INIT_LAYOUT_DIRS = ("src", "lib", "pkg", "app", "docs", "scripts", "bin")


def _read_init_text(path, limit: int) -> str | None:
    """Read a regular UTF-8 text file read-only for /init scanning."""
    try:
        candidate = Path(path)
        info = candidate.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        raw = candidate.read_bytes()
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    if len(raw) > limit or b"\0" in raw:
        return None
    return raw.decode("utf-8", "replace")


def _clean_init_line(value, limit: int = 160) -> str:
    text = theme.sanitize_text(str(value))
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ").replace("\0", " ")
    return " ".join(text.split())[:limit].strip()


def _scan_init_files(repo_path: Path) -> tuple[list[str], list[str], bool]:
    """Return bounded relative files, dirs, and a cap flag for /init."""
    files: list[str] = []
    dirs: set[str] = set()
    truncated = False
    stack = [(repo_path, "", 0)]
    while stack:
        current, prefix, depth = stack.pop()
        try:
            entries = sorted(os.scandir(current), key=lambda entry: entry.name)
        except OSError:
            continue
        subdirs = []
        for entry in entries:
            if len(files) >= MAX_INIT_ENTRIES or len(dirs) >= MAX_INIT_ENTRIES:
                truncated = True
                break
            name = entry.name
            if not prefix and name == PROJECT_INSTRUCTION_NAME:
                continue
            try:
                if entry.is_symlink():
                    continue
                rel = name if not prefix else prefix + "/" + name
                if entry.is_dir(follow_symlinks=False):
                    if name in INIT_SKIP_DIRS or name.startswith("."):
                        continue
                    dirs.add(rel)
                    if depth < MAX_INIT_DEPTH:
                        subdirs.append((Path(entry.path), rel, depth + 1))
                elif entry.is_file(follow_symlinks=False):
                    files.append(rel)
            except OSError:
                continue
        for item in reversed(subdirs):
            stack.append(item)
    return sorted(set(files)), sorted(dirs), truncated


def _init_readme_description(repo_path: Path, root_files: list[str]) -> tuple[str | None, str | None]:
    root_lookup = {name.casefold(): name for name in root_files}
    for wanted in _README_NAMES:
        actual = root_lookup.get(wanted.casefold())
        if actual is None:
            continue
        text = _read_init_text(repo_path / actual, 16 * 1024)
        if text is None:
            continue
        for raw_line in text.splitlines()[:40]:
            line = raw_line.strip()
            if not line or line.startswith(("```", "~~~", "---", "===")):
                continue
            if line.startswith(("[![", "![", "<", "<!--", "| ")):
                continue
            cleaned = _clean_init_line(line.lstrip("#").strip().rstrip("#").strip(), 140)
            if cleaned:
                return cleaned, actual
    return None, None


def _init_manifest_name(repo_path: Path, root_files: list[str]) -> tuple[str | None, str | None]:
    root_lookup = {name.casefold(): name for name in root_files}
    for wanted in ("package.json", "pyproject.toml", "cargo.toml", "go.mod"):
        actual = root_lookup.get(wanted)
        if actual is None:
            continue
        text = _read_init_text(repo_path / actual, 32 * 1024)
        if text is None:
            continue
        name = None
        if actual.casefold() == "package.json":
            try:
                data = json.loads(text)
            except (ValueError, RecursionError):
                data = None
            if isinstance(data, dict) and isinstance(data.get("name"), str):
                name = data.get("name").strip()
        elif actual.casefold() == "go.mod":
            match = re.search(r"(?m)^\s*module\s+(\S+)", text)
            if match:
                name = match.group(1).strip()
        else:
            match = re.search(r"(?m)^\s*name\s*=\s*['\"]([^'\"]+)['\"]", text)
            if match:
                name = match.group(1).strip()
        if name:
            cleaned = _clean_init_line(name, 100)
            if cleaned:
                return cleaned, actual
    return None, None


def _home_boundary(home=None) -> Path | None:
    try:
        base = Path.home() if home is None else Path(home)
        if not base.is_absolute():
            return None
        resolved = base.resolve(strict=True)
        if not resolved.is_dir() or resolved == Path(resolved.anchor):
            return None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    return resolved


def _resolved_directory(path) -> Path | None:
    try:
        resolved = Path(path).resolve(strict=True)
        if not resolved.is_dir():
            return None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    return resolved


def _normal_git_marker(path: Path) -> bool:
    try:
        info = (path / ".git").lstat()
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode)


def _cwd_repo(start, home_boundary: Path | None = None) -> Path | None:
    current = _resolved_directory(start)
    if current is None:
        return None
    parents = 0
    while True:
        if home_boundary is not None and current == home_boundary:
            return None
        if _normal_git_marker(current):
            try:
                return core.resolve_repo(current)
            except (CliError, ValueError, RuntimeError, OSError, TypeError):
                pass
        if parents >= MAX_SCAN_PARENTS:
            return None
        parent = current.parent
        if parent == current:
            return None
        if home_boundary is not None and parent == home_boundary:
            return None
        current = parent
        parents += 1


LAUNCH_GIT_TIMEOUT = 1.0


def launch_git_status(repo) -> dict:
    """Return a bounded Git branch and tree summary for the launch panel."""
    if repo is None:
        return {"status": "none"}
    try:
        path = Path(repo)
        if not path.exists():
            return {"status": "path-gone"}
        if not path.is_dir():
            return {"status": "not-git"}
    except (OSError, RuntimeError, ValueError, TypeError):
        return {"status": "path-gone"}
    git_bin = shutil.which("git")
    if not git_bin:
        return {"status": "missing-git"}
    try:
        proc = subprocess.run(
            [
                git_bin,
                "--no-optional-locks",
                "-c", "core.hooksPath=/dev/null",
                "-c", "core.fsmonitor=false",
                "-c", "protocol.ext.allow=never",
                "-C", str(path),
                "status", "--porcelain=v2", "--branch", "--untracked-files=normal",
            ],
            env=repo_mod.git_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=LAUNCH_GIT_TIMEOUT,
            check=False,
        )
    except FileNotFoundError:
        return {"status": "missing-git"}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"status": "unavailable"}
    if proc.returncode != 0:
        try:
            if not path.exists():
                return {"status": "path-gone"}
            if not path.is_dir():
                return {"status": "not-git"}
        except OSError:
            return {"status": "path-gone"}
        return {"status": "not-git"}
    try:
        text = proc.stdout.decode("utf-8", "replace")
    except (AttributeError, UnicodeError):
        return {"status": "unavailable"}
    branch = ""
    dirty = False
    for line in text.splitlines():
        if line.startswith("# branch.head "):
            branch = line[len("# branch.head "):].strip()
        elif line and not line.startswith("#"):
            dirty = True
    if not branch or branch == "(detached)":
        branch = "detached HEAD"
    return {"status": "git", "branch": branch, "dirty": dirty}


def scan_repos(home=None, cwd=None) -> tuple[list[Path], list[str]]:
    """Scan bounded places from cwd and home for valid Git repositories.

    The search checks cwd upward to the nearest repo, stopping at home or
    after MAX_SCAN_PARENTS parents. It then checks immediate child directories
    of cwd, immediate children of home, and immediate children of its common
    folders. Hidden and skipped directories are ignored, symlinks are never
    followed, and the total number of visited directory entries is capped by
    MAX_SCAN_ENTRIES. Repositories are returned nearest-first: cwd upward,
    cwd children, home children, then common-folder children. Home candidates
    must resolve inside home.
    """
    try:
        base = Path.home() if home is None else Path(home)
    except (OSError, RuntimeError, ValueError, TypeError):
        return [], []
    home_real = _safe_home(base)
    if home_real is None:
        try:
            if base.is_absolute() and base != Path(base.anchor):
                return [], [str(base)]
        except (OSError, RuntimeError, ValueError):
            pass
        return [], []
    if cwd is None:
        try:
            cwd_path = Path.cwd()
        except (OSError, RuntimeError, ValueError):
            cwd_path = None
    else:
        cwd_path = Path(cwd)
    cwd_real = _resolved_directory(cwd_path) if cwd_path is not None else None
    repos: list[Path] = []
    seen: set[Path] = set()
    scanned: list[str] = []
    scanned_set: set[str] = set()
    entries_visited = 0
    dirs_listed = 0
    scan_depth: dict[Path, int] = {}

    def note_scanned(path: Path) -> None:
        text = str(path)
        if text not in scanned_set:
            scanned_set.add(text)
            scanned.append(text)

    def add_repo(path: Path, *, allow_outside_home: bool = False) -> bool:
        if not _normal_git_marker(path):
            return False
        try:
            target = core.resolve_repo(path)
        except (CliError, ValueError, RuntimeError, OSError, TypeError):
            return False
        if not allow_outside_home and not target.is_relative_to(home_real):
            return True
        if target in seen:
            return True
        if len(repos) >= MAX_SCAN_REPOS:
            return True
        seen.add(target)
        repos.append(target)
        return True

    def scan_dir(
        directory: Path,
        depth: int,
        *,
        allow_outside_home: bool = False,
        common_children: bool = False,
    ) -> None:
        nonlocal entries_visited, dirs_listed
        if (entries_visited >= MAX_SCAN_ENTRIES or dirs_listed >= MAX_SCAN_DIRS
                or len(repos) >= MAX_SCAN_REPOS
                or scan_depth.get(directory, -1) >= depth):
            return
        try:
            with os.scandir(directory) as entries_iter:
                scan_depth[directory] = depth
                dirs_listed += 1
                entries = []
                while entries_visited < MAX_SCAN_ENTRIES:
                    try:
                        entry = next(entries_iter)
                    except StopIteration:
                        break
                    entries_visited += 1
                    entries.append(entry)
        except OSError:
            return
        entries.sort(key=lambda item: item.name)
        common_dirs: list[Path] = []
        for entry in entries:
            if len(repos) >= MAX_SCAN_REPOS:
                break
            if entry.name.startswith(".") or entry.name in SCAN_SKIP_DIRS:
                continue
            try:
                if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
                    continue
                resolved = Path(entry.path).resolve(strict=True)
            except (OSError, RuntimeError, ValueError):
                continue
            if resolved == directory or resolved == home_real:
                continue
            if not allow_outside_home and not resolved.is_relative_to(home_real):
                continue
            if add_repo(resolved, allow_outside_home=allow_outside_home):
                continue
            if common_children and entry.name in COMMON_REPO_DIRS:
                note_scanned(resolved)
                common_dirs.append(resolved)
            elif depth > 0:
                scan_dir(resolved, depth - 1, allow_outside_home=allow_outside_home)
        for resolved in common_dirs:
            if len(repos) >= MAX_SCAN_REPOS:
                break
            scan_dir(resolved, 0, allow_outside_home=allow_outside_home)

    if cwd_real is not None:
        target = _cwd_repo(cwd_real, home_real)
        if target is not None:
            if target not in seen and len(repos) < MAX_SCAN_REPOS:
                seen.add(target)
                repos.append(target)
        if cwd_real != home_real:
            scan_dir(cwd_real, 0, allow_outside_home=True)
    note_scanned(home_real)
    scan_dir(home_real, 0, common_children=True)
    return repos, scanned


def task_keywords(text: str) -> set[str]:
    """Return lower-case task keywords usable for repo matching."""
    value = str(text).casefold()
    words = {word for word in _WORD.findall(value)
             if len(word) >= 2 and word not in _TASK_STOPWORDS}
    chunks = {chunk for chunk in _CHUNK.findall(value)
              if len(chunk) >= 2 and chunk not in _TASK_STOPWORDS}
    return words | chunks


def repo_keyword_score(text: str, repo) -> int:
    """Score how well a task text matches a repository path name."""
    name = Path(repo).name.casefold()
    if not name:
        return 0
    score = 0
    if len(name) >= 2 and name in str(text).casefold():
        score += 5
    name_tokens = {token for token in _WORD.findall(name) if len(token) >= 2}
    score += 2 * len(name_tokens & task_keywords(text))
    return score


def choose_repo_for_task(text: str, repos, *, last_repo=None):
    """Pick the best keyword match, breaking ties by last-repo memory."""
    scored = []
    for repo in repos:
        score = repo_keyword_score(text, repo)
        if score > 0:
            scored.append((score, Path(repo)))
    if not scored:
        return None
    best_score = max(score for score, _repo in scored)
    tied = sorted((repo for score, repo in scored if score == best_score), key=str)
    if last_repo:
        try:
            saved = Path(last_repo).resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            saved = None
        if saved is not None:
            for repo in tied:
                if repo.resolve() == saved:
                    return repo
    return tied[0]


class ChatSession:
    """Interactive task and command loop around the real CLI task flow."""

    def __init__(
        self,
        *,
        repo=None,
        level: str | None = None,
        continue_session: bool = False,
        allow_tests: bool = False,
        full_access: bool = False,
        root: bool = False,
        apply_patch: bool = False,
        approve: bool | None = None,
        test_timeout=None,
        rounds=None,
        plain: bool = False,
        color: bool = False,
        stream=None,
        err=None,
        input_fn=None,
        emit=None,
        run_task_fn=None,
        clock=None,
        writer=None,
        env=None,
        width=None,
        presenter=None,
        cwd=None,
        home=None,
        readline_module=None,
    ):
        self.home = _safe_home(home)
        self.home_boundary = _home_boundary(home)
        if cwd is None:
            try:
                self.cwd = Path.cwd()
            except (OSError, RuntimeError, ValueError):
                self.cwd = None
        else:
            try:
                self.cwd = Path(cwd)
            except (TypeError, ValueError):
                self.cwd = None
        saved = load_user_state(self.home) if self.home is not None else {}
        if level is None:
            level = saved.get("level", levels.DEFAULT_LEVEL)
            save_level = False
        else:
            save_level = True
        try:
            spec = levels.get_level(level)
        except (ValueError, TypeError) as exc:
            raise CliError("level must be one of: " + ", ".join(levels.LEVEL_NAMES)) from exc
        if root and not full_access:
            raise CliError("--root requires --full-access; default mode stays limited")
        self.level = spec.name
        self.allow_tests = bool(allow_tests)
        self.full_access = bool(full_access)
        self.root = bool(root)
        self.apply_patch = bool(apply_patch)
        self.approve = (bool(saved.get("approve", False))
                        if approve is None else bool(approve))
        self.test_timeout = test_timeout
        self.rounds = rounds
        self.plain = bool(plain)
        self.color = bool(color)
        self.stream = sys.stdout if stream is None else stream
        self.err = sys.stderr if err is None else err
        self.input_fn = input_fn
        self.emit = emit
        self.run_task_fn = core.run_task if run_task_fn is None else run_task_fn
        self.clock = clock
        self.writer = writer
        self.env = env
        self.width = width
        self.repo = None
        self.repo_source = None
        self.repo_choice = None
        self.repo_candidates: list[Path] = []
        self.repo_list: list[Path] | None = None
        self.repo_list_pick = False
        self.scanned_locations: list[str] = []
        self.last_task = None
        self.last_report = None
        self._approval_pending = False
        self._command_running = False
        self.turns: list[dict] = []
        self.folded = 0
        self.summary = ""
        self.folded_tasks = 0
        self.folded_chat = 0
        self.last_folded_status = ""
        self.readline_module = readline_module
        if save_level or approve is not None:
            self._remember(
                level=self.level if (save_level or approve is not None) else None,
                approve=self.approve if approve is not None else None,
            )
        if repo is not None:
            try:
                self.repo = core.resolve_repo(Path(repo))
            except CliError:
                raise
            except (ValueError, RuntimeError, OSError, TypeError) as exc:
                raise CliError("repository path is not accessible: " + str(exc)) from exc
            self.repo_source = "explicit"
            self.repo_choice = "explicit"
            self._remember(last_repo=str(self.repo))
        else:
            current = (_cwd_repo(self.cwd, self.home_boundary)
                       if self.cwd is not None else None)
            if current is not None:
                self.repo = current
                self.repo_source = "cwd"
                self.repo_choice = "scan"
                self._remember(last_repo=str(self.repo))
            else:
                repos, scanned = (scan_repos(self.home, cwd=self.cwd)
                                  if self.home is not None else ([], []))
                self.repo_candidates = repos
                self.scanned_locations = scanned
                if repos:
                    saved_last = saved.get("last_repo")
                    self.repo = self._pick_startup_repo(repos, saved_last)
                    self.repo_source = "auto"
                    self.repo_choice = ("remembered" if self._saved_repo_matches(self.repo, saved_last)
                                        else "scan")
                    self._remember(last_repo=str(self.repo))
        self._load_project_instruction()
        self.state = "unknown"
        session_resume.start_session(self, continue_session, save_level)
        if presenter is not None:
            self.presenter = presenter
        else:
            self.presenter = SessionPresenter(
                level=self.level,
                repo=self.repo,
                stream=self.stream,
                writer=writer,
                clock=clock,
                plain=self.plain,
                force_color=self.color,
                env=env,
                width=width,
            )

    @property
    def approval(self) -> bool:
        return self.approve

    @property
    def kept(self) -> int:
        return len(self.turns)

    @property
    def kept_count(self) -> int:
        return len(self.turns)

    @property
    def kept_turns(self) -> list[dict]:
        return list(self.turns)

    @property
    def folded_count(self) -> int:
        return self.folded

    @property
    def context_counts(self) -> tuple[int, int]:
        return self.folded, len(self.turns)

    def _remember(self, *, level=None, last_repo=None, approve=None) -> None:
        if self.home is None:
            return
        state = load_user_state(self.home)
        if level is not None:
            state["level"] = level
        if last_repo is not None:
            state["last_repo"] = str(last_repo)
        if approve is not None:
            state["approve"] = bool(approve)
        save_user_state(state, self.home)

    @staticmethod
    def _saved_repo_matches(repo, saved_last) -> bool:
        if repo is None or not saved_last:
            return False
        try:
            saved = Path(saved_last).resolve(strict=True)
            return Path(repo).resolve() == saved
        except (OSError, RuntimeError, ValueError, TypeError):
            return False

    @staticmethod
    def _pick_startup_repo(repos, saved_last=None):
        if saved_last:
            for repo in repos:
                if ChatSession._saved_repo_matches(repo, saved_last):
                    return repo
        return repos[0]

    def _repo_choice_text(self) -> str:
        if self.repo is None:
            return "none"
        if self.repo_source == "explicit":
            return "explicit"
        if self.repo_choice in ("remembered", "scan", "explicit"):
            return self.repo_choice
        return "scan"

    @staticmethod
    def _summarize_task(report: dict) -> dict:
        status = str(report.get("status") or "unknown")
        goal = " ".join(session_resume.scrub_text(str(report.get("goal") or "")).split())
        if len(goal) > 120:
            goal = goal[:117] + "..."
        changed_raw = report.get("changed_files")
        changed = []
        if isinstance(changed_raw, (list, tuple)):
            changed = [str(item) for item in changed_raw if str(item).strip()]
        tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
        after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
        after_status = str(after.get("status") or "not_run")
        return {
            "status": status,
            "goal": goal,
            "changed": changed,
            "tests": after_status,
        }

    def _out(self, text: str = "") -> None:
        self.presenter.write(str(text) + "\n")

    @property
    def undo_steps(self) -> int:
        return undo_journal.available_steps(self.repo, self.home)

    @property
    def undo_available(self) -> int:
        return self.undo_steps

    @property
    def redo_steps(self) -> int:
        return undo_journal.available_redo(self.repo, self.home)

    @property
    def redo_available(self) -> int:
        return self.redo_steps

    @property
    def diff_files(self) -> int:
        return diff_command.changed_count(self)

    def _color(self) -> bool:
        return self.presenter.color_enabled()

    def _out_panel(self, title: str, lines: list[str]) -> None:
        safe_lines = [theme.sanitize_text(line) for line in lines]
        panel = theme.render_panel(title, safe_lines, color=self._color(), level=self.level)
        self._out("\n".join(panel))

    def _say(self, text: str) -> None:
        self._out_panel(f"NAROTH // {self.level}", [text])

    def _show_status(self, state: str = "ready") -> None:
        self.presenter.set_level(self.level)
        self.presenter.set_repo(self.repo)
        self.presenter.status(state)

    def _show_error(self, message: str) -> None:
        self._out("naroth: error: " + theme.sanitize_text(message))

    def _config_state(self) -> tuple[str, str | None]:
        if self.repo is None:
            return "needs-repo", None
        try:
            load_config(self.repo, allow_implicit=self.repo_source == "auto")
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            return "needs-config", str(exc)
        return "ready", None

    def _show_config_problem(self, error: str | None) -> None:
        if error is None:
            return
        if config_missing(self.repo):
            name = Path(self.repo).name if self.repo is not None else None
            self._say(voice.no_config_startup_reply(self.level, name))
        else:
            self._show_error(error)

    def _show_hint(self) -> None:
        self._out("hint: type a task, /help for commands, /level to switch voice.")

    def _show_banner(self, *, animate: bool = True) -> None:
        self.presenter.set_level(self.level)
        self.presenter.set_repo(self.repo)
        self.presenter.banner(animate=animate)

    def _prompt(self) -> str:
        self.presenter.set_level(self.level)
        self.presenter.set_repo(self.repo)
        return self.presenter.prompt()

    def _read(self, prompt: str) -> str:
        if self.input_fn is not None:
            return self.input_fn(prompt)
        if self.stream is sys.stdout:
            return input(prompt)
        self.presenter.write(prompt)
        line = sys.stdin.readline()
        if line == "":
            raise EOFError
        return line.rstrip("\n")

    def _readline_enabled(self, *, stdin=None) -> bool:
        if self.plain:
            return False
        if self.input_fn is not None and self.readline_module is None:
            return False
        env = os.environ if self.env is None else self.env
        if "NO_COLOR" in env or env.get("TERM") == "dumb":
            return False
        try:
            if not self.stream.isatty():
                return False
        except (AttributeError, OSError, ValueError):
            return False
        stream_in = sys.stdin if stdin is None else stdin
        try:
            if not stream_in.isatty():
                return False
        except (AttributeError, OSError, ValueError):
            return False
        return True

    @staticmethod
    def _make_completer(module):
        def complete(text, state):
            if state < 0:
                return None
            try:
                line = module.get_line_buffer()
            except (AttributeError, OSError, ValueError, TypeError):
                line = text
            matches = slash_command_matches(text, line)
            if state < len(matches):
                return matches[state]
            return None

        return complete

    def _activate_readline(self):
        if self.readline_module is False:
            return None
        module = self.readline_module
        if module is None:
            try:
                import readline as module
            except (ImportError, OSError):
                return None
        if module is None:
            return None
        previous_completer = None
        previous_delims = None
        history_snapshot = None
        try:
            getter = getattr(module, "get_completer", None)
            if callable(getter):
                previous_completer = getter()
        except (AttributeError, OSError, ValueError, RuntimeError):
            previous_completer = None
        try:
            getter = getattr(module, "get_completer_delims", None)
            if callable(getter):
                previous_delims = getter()
        except (AttributeError, OSError, ValueError, RuntimeError):
            previous_delims = None
        get_len = getattr(module, "get_current_history_length", None)
        get_item = getattr(module, "get_history_item", None)
        if callable(get_len) and callable(get_item):
            try:
                count = int(get_len())
                items = []
                for index in range(1, count + 1):
                    item = get_item(index)
                    if isinstance(item, str):
                        items.append(item)
                history_snapshot = items
            except (TypeError, ValueError, OSError, RuntimeError):
                history_snapshot = None
        state = {
            "module": module,
            "completer": previous_completer,
            "delims": previous_delims,
            "history": history_snapshot,
        }
        try:
            setter = getattr(module, "set_completer", None)
            if not callable(setter):
                return None
            setter(self._make_completer(module))
            set_delims = getattr(module, "set_completer_delims", None)
            if callable(set_delims):
                set_delims(READLINE_DELIMS)
            parse = getattr(module, "parse_and_bind", None)
            if callable(parse):
                parse(READLINE_TAB_COMPLETE)
            clear = getattr(module, "clear_history", None)
            if history_snapshot is not None and callable(clear):
                clear()
        except (AttributeError, OSError, ValueError, RuntimeError):
            self._deactivate_readline(state)
            return None
        return state

    def _deactivate_readline(self, state) -> None:
        if not isinstance(state, dict):
            return
        module = state.get("module")
        if module is None:
            return
        parse = getattr(module, "parse_and_bind", None)
        if callable(parse):
            try:
                parse(READLINE_TAB_DEFAULT)
            except (AttributeError, OSError, ValueError, RuntimeError):
                pass
        setter = getattr(module, "set_completer", None)
        if callable(setter):
            try:
                setter(state.get("completer"))
            except (AttributeError, OSError, ValueError, RuntimeError):
                pass
        set_delims = getattr(module, "set_completer_delims", None)
        if callable(set_delims) and state.get("delims") is not None:
            try:
                set_delims(state.get("delims"))
            except (AttributeError, OSError, ValueError, RuntimeError):
                pass
        history = state.get("history")
        if history is not None:
            clear = getattr(module, "clear_history", None)
            add = getattr(module, "add_history", None)
            if callable(clear) and callable(add):
                try:
                    clear()
                    for item in history:
                        add(item)
                except (AttributeError, OSError, ValueError, RuntimeError):
                    pass

    @contextlib.contextmanager
    def _readline_context(self):
        state = None
        if self._readline_enabled():
            try:
                state = self._activate_readline()
            except (ImportError, OSError, AttributeError, ValueError, RuntimeError):
                state = None
        try:
            yield
        finally:
            self._deactivate_readline(state)

    def _startup(self) -> None:
        self._show_banner(animate=True)
        repo_text = str(self.repo) if self.repo is not None else "(none; use /repo <path>)"
        repo_name = None
        if self.repo is not None:
            repo_name = Path(self.repo).name or str(self.repo)
        git_info = launch_git_status(self.repo)
        state, error = self._config_state()
        self.state = state
        missing_config = state == "needs-config" and config_missing(self.repo)
        if state == "ready":
            state_help = "Type /help for commands, or enter a task. Ctrl+D or /exit leaves."
        elif missing_config:
            state_help = "No .naroth.json yet. Repo questions work now; add one to run tests or changes. /help lists commands; Ctrl+D or /exit leaves."
        elif state == "needs-config":
            state_help = "Fix the repo config below or use /repo <path>. /help lists commands; Ctrl+D or /exit leaves."
        else:
            state_help = "Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or /exit leaves."
        title, lines = voice.launch_panel(
            self.level,
            repo_text=repo_text,
            repo_name=repo_name,
            git_info=git_info,
            state_text=state,
            state_help=state_help,
            version=theme.VERSION,
        )
        self._out_panel(title, lines)
        self._show_status(state)
        if self.instruction_loaded:
            self._out(voice.project_instruction_line(
                self.instruction_name or PROJECT_INSTRUCTION_NAME,
                self.instruction_lines,
            ))
        if self.folded > 0:
            if self.summary:
                self._out(theme.sanitize_text(self.summary))
            self._out(voice.context_line(self.folded, len(self.turns)))
        if self.repo_source == "auto" and self.repo is not None:
            self._say(voice.repo_picked_reply(self.repo, self.level))
        if missing_config:
            self._say(voice.no_config_startup_reply(self.level, repo_name))
        elif error is not None:
            self._show_error(error)

    def _show_repo(self) -> None:
        repo_text = str(self.repo) if self.repo is not None else "(none)"
        self._out("repo: " + theme.sanitize_text(repo_text))

    def _show_repos(self) -> None:
        if self.home is not None:
            repos, scanned = scan_repos(self.home, cwd=self.cwd)
            self.repo_candidates = repos
            self.scanned_locations = scanned
        else:
            repos = []
        self.repo_list = list(repos)
        title, lines = voice.repos_panel(self.level, self.repo_list, current=self.repo)
        self._out_panel(title, lines)

    def _select_repo_number(self, token: str) -> None:
        if self.repo_list is None:
            self._say(voice.repo_number_error(self.level, "no-list", token))
            return
        try:
            number = int(token)
        except (TypeError, ValueError):
            number = 0
        entries = self.repo_list
        if number < 1 or number > len(entries):
            self._say(voice.repo_number_error(
                self.level, "unknown", token, count=len(entries)))
            return
        entry = Path(entries[number - 1])
        try:
            resolved = entry.resolve(strict=True)
            if resolved != entry:
                raise ValueError("path changed")
            target = core.resolve_repo(resolved)
            if not _normal_git_marker(target):
                raise ValueError("not a normal Git repository")
        except (CliError, ValueError, RuntimeError, OSError, TypeError):
            self._say(voice.repo_number_error(
                self.level, "stale", token, count=len(entries), path=str(entry)))
            return
        session_resume.clear_last_run_for_repo(self, target)
        self.repo = target
        self.repo_source = "auto"
        self.repo_choice = "scan"
        self.repo_list_pick = True
        self._remember(last_repo=str(target))
        self._load_project_instruction()
        self._out("repo: " + theme.sanitize_text(str(target)))
        state, error = self._config_state()
        self.state = state
        self._show_status(state)
        self._say(voice.repo_selected_reply(number, target, self.level))
        self._show_config_problem(error)

    def _set_repo(self, value: str) -> None:
        raw = value.strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
            raw = raw[1:-1]
        if not raw:
            self._out("naroth: /repo needs a path")
            return
        try:
            target = core.resolve_repo(Path(raw))
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            self._out("naroth: invalid repo: " + theme.sanitize_text(str(exc)))
            return
        session_resume.clear_last_run_for_repo(self, target)
        self.repo = target
        self.repo_source = "explicit"
        self.repo_choice = "explicit"
        self.repo_list_pick = False
        self._remember(last_repo=str(target))
        self._load_project_instruction()
        self._out("repo: " + theme.sanitize_text(str(target)))
        state, error = self._config_state()
        self.state = state
        self._show_status(state)
        self._show_config_problem(error)

    def _show_help(self) -> None:
        title, lines = voice.help_panel(self.level, approve=self.approve)
        self._out_panel(title, lines)

    @staticmethod
    def _read_bounded_text(path, limit: int) -> str | None:
        try:
            candidate = Path(path)
            info = candidate.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                return None
            raw = candidate.read_bytes()
        except (OSError, RuntimeError, ValueError, TypeError):
            return None
        if len(raw) > limit or b"\0" in raw:
            return None
        return raw.decode("utf-8", "replace")

    def _recorded_report(self) -> dict | None:
        if self.repo is None:
            return None
        try:
            repo_path = Path(self.repo).resolve(strict=True)
            runs = repo_path / ".git" / "naroth-runs"
            info = runs.lstat()
            if not stat.S_ISDIR(info.st_mode) or runs.is_symlink():
                return None
            with os.scandir(runs) as entries:
                directories = []
                for entry in entries:
                    try:
                        if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
                            continue
                    except OSError:
                        continue
                    directories.append(Path(entry.path))
                    if len(directories) >= 500:
                        break
        except (OSError, RuntimeError, ValueError, TypeError):
            return None
        for run_dir in sorted(directories, key=lambda item: item.name, reverse=True):
            text = self._read_bounded_text(
                run_dir / "report.json", MAX_RECORDED_REPORT_BYTES
            )
            if not text:
                continue
            try:
                data = json.loads(text)
            except (ValueError, RecursionError):
                continue
            if isinstance(data, dict):
                return data
        return None

    @classmethod
    def _last_diff_text(cls, report: dict) -> str:
        if not isinstance(report, dict):
            return ""
        diff = report.get("diff")
        if isinstance(diff, str) and diff.strip():
            return diff
        artifacts = report.get("artifacts")
        if isinstance(artifacts, dict):
            patch_path = artifacts.get("changes_patch")
            if isinstance(patch_path, str) and patch_path.strip():
                text = cls._read_bounded_text(patch_path, MAX_DIFF_BYTES)
                if text and text.strip():
                    return text
        return ""

    @staticmethod
    def _limit_diff_lines(diff_text: str) -> tuple[list[str], bool]:
        lines = str(diff_text).splitlines()
        has_git_headers = any(line.startswith("diff --git ") for line in lines)
        shown: list[str] = []
        files_seen = 0
        cut = False
        for line in lines:
            if has_git_headers:
                new_file = line.startswith("diff --git ")
            else:
                new_file = (line.startswith("+++ ")
                            and line.strip() != "+++ /dev/null")
            if new_file:
                files_seen += 1
                if files_seen > MAX_DIFF_FILES:
                    cut = True
                    break
            if len(shown) >= MAX_DIFF_LINES:
                cut = True
                break
            shown.append(line)
        return shown, cut

    def _write_diff_block(self, diff_text: str, header: str) -> None:
        shown, cut = self._limit_diff_lines(diff_text)
        self._out(header)
        color = self._color()
        for line in shown:
            self._out(theme._diff_line(line, self.level, color))
        if cut:
            self._out(voice.diff_cut_reply(self.level))

    def _show_last_diff(self, value: str = "") -> None:
        diff_command.handle_diff(self, value)

    @staticmethod
    def _report_has_changes(report: dict) -> bool:
        if not isinstance(report, dict):
            return False
        changed = report.get("changed_files")
        if isinstance(changed, (list, tuple)) and any(str(item).strip() for item in changed):
            return True
        diff = report.get("diff")
        if isinstance(diff, str) and diff.strip():
            return True
        full_access = report.get("full_access")
        if isinstance(full_access, dict):
            outside = full_access.get("outside_edits")
            if isinstance(outside, (list, tuple)) and outside:
                return True
        return False

    @classmethod
    def _proposed_diff_text(cls, report: dict) -> str:
        text = cls._last_diff_text(report)
        if text.strip():
            return text
        if not isinstance(report, dict):
            return ""
        artifacts = report.get("artifacts") if isinstance(report.get("artifacts"), dict) else {}
        full_access = report.get("full_access") if isinstance(report.get("full_access"), dict) else {}
        for path in (artifacts.get("outside_patch"), full_access.get("outside_patch")):
            if isinstance(path, str) and path.strip():
                outside = cls._read_bounded_text(path, MAX_DIFF_BYTES)
                if outside and outside.strip():
                    return outside
        return ""

    def _discard_cancelled_run(self, report: dict) -> None:
        try:
            if not isinstance(report, dict) or self.repo is None:
                return
            run_text = report.get("run_dir")
            if not isinstance(run_text, str) or not run_text.strip():
                return
            repo_path = Path(self.repo).resolve(strict=True)
            runs = repo_path / ".git" / "naroth-runs"
            if runs.is_symlink() or not runs.is_dir():
                return
            resolved_runs = runs.resolve(strict=True)
            run_path = Path(run_text)
            info = run_path.lstat()
            if not stat.S_ISDIR(info.st_mode) or run_path.is_symlink():
                return
            resolved_run = run_path.resolve(strict=True)
            if resolved_run.parent != resolved_runs:
                return
            shutil.rmtree(resolved_run)
            try:
                if not any(resolved_runs.iterdir()):
                    resolved_runs.rmdir()
            except OSError:
                pass
        except (OSError, RuntimeError, ValueError, TypeError):
            return

    @staticmethod
    def _stdin_has_buffered_input(stream_in) -> bool:
        """Return True when non-TTY stdin has data ready without waiting."""
        if isinstance(stream_in, io.StringIO):
            return True
        try:
            fileno = stream_in.fileno()
        except (AttributeError, OSError, ValueError, TypeError):
            return False
        try:
            ready, _, _ = select.select([fileno], [], [], 0)
        except (OSError, ValueError, TypeError):
            try:
                ready, _, _ = select.select([stream_in], [], [], 0)
            except (OSError, ValueError, TypeError):
                return False
        return bool(ready)

    @staticmethod
    def _stream_is_tty(stream) -> bool:
        try:
            return bool(stream.isatty())
        except (AttributeError, OSError, ValueError):
            return False

    def _ask_confirm(self, question: str) -> tuple[bool | None, str]:
        self._approval_pending = True
        try:
            while True:
                result = self._ask_confirm_prompt(question)
                if result[0] != "clear":
                    return result
        finally:
            self._approval_pending = False

    def _ask_confirm_prompt(self, question: str) -> tuple[bool | None, str]:
        """Ask a yes/no question without hanging; only y or yes is true."""
        self._out(question)
        if self.input_fn is not None:
            try:
                answer = self._read(question)
            except (EOFError, StopIteration):
                return None, "eof"
            except KeyboardInterrupt:
                return None, "interrupted"
        else:
            stream_in = sys.stdin
            stdin_interactive = self._stream_is_tty(stream_in)
            output_interactive = self._stream_is_tty(self.stream)
            if not stdin_interactive:
                if not self._stdin_has_buffered_input(stream_in):
                    return None, "noninteractive"
            elif not output_interactive:
                return None, "noninteractive"
            try:
                answer = self._read("")
            except (EOFError, StopIteration):
                return None, "eof"
            except KeyboardInterrupt:
                return None, "interrupted"
            except (OSError, ValueError):
                return None, "noninteractive"
        text = str(answer).strip()
        parts = text.split(None, 1)
        if parts and parts[0].lower() == "/clear":
            self._clear_conversation(parts[1].strip() if len(parts) > 1 else "")
            return "clear", ""
        if not text:
            return None, "empty"
        if text.lower() in ("y", "yes"):
            return True, "approved"
        return None, "declined"

    def _ask_approval(self) -> tuple[bool | None, str]:
        return self._ask_confirm(voice.approve_question(self.level))

    def _update_report_file(self, report: dict, artifacts: dict) -> None:
        report_path = artifacts.get("report")
        if not isinstance(report_path, str) or not report_path.strip():
            return
        try:
            path = Path(report_path)
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                return
            run_text = report.get("run_dir")
            if isinstance(run_text, str) and run_text.strip():
                run_path = Path(run_text).resolve(strict=True)
                if not path.resolve(strict=True).is_relative_to(run_path):
                    return
            path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
        except (OSError, RuntimeError, ValueError, TypeError):
            return

    def _apply_approved_patch(self, report: dict) -> None:
        """Apply the saved patch to the original checkout after approval."""
        if not isinstance(report, dict):
            return
        apply_info = report.get("apply")
        if not isinstance(apply_info, dict):
            apply_info = {}
            report["apply"] = apply_info
        apply_info["requested"] = True
        artifacts = report.get("artifacts") if isinstance(report.get("artifacts"), dict) else {}
        status = str(report.get("status") or "unknown")
        # Apply rule: an in-band pass (passed_unverified) may apply the patch,
        # because the user asked for a code change. An applied patch is NOT proof
        # that tests passed. It never commits or pushes, never promotes a skill,
        # and never counts as self-development evidence.
        if status not in runner.PASS_STATUSES:
            apply_info["status"] = "not_applied"
            apply_info["evidence"] = status
            apply_info["verified"] = False
            apply_info["counts_as_self_development"] = False
            apply_info["reason"] = "--apply-patch requires a reported pass; task status is " + status
            self._update_report_file(report, artifacts)
            return
        patch_path = artifacts.get("changes_patch")
        changed = report.get("changed_files")
        diff = report.get("diff")
        has_changes = (
            (isinstance(changed, (list, tuple)) and any(str(item).strip() for item in changed))
            or (isinstance(diff, str) and diff.strip())
        )
        if not has_changes or not isinstance(patch_path, str) or not patch_path.strip():
            apply_info["status"] = "not_applied"
            apply_info["evidence"] = status
            apply_info["verified"] = status == runner.PASS_VERIFIED
            apply_info["counts_as_self_development"] = False
            apply_info["reason"] = "no repository patch to apply"
            self._update_report_file(report, artifacts)
            return
        changed_paths = list(changed) if isinstance(changed, (list, tuple)) else []
        work_text = report.get("work_copy")
        work_dir = Path(work_text) if isinstance(work_text, str) and work_text.strip() else None
        undo_turn_id = None
        snapshots = None
        try:
            if work_dir is not None and work_dir.is_dir():
                entries = undo_journal.capture_patch_entries(self.repo, work_dir, changed_paths)
                undo_turn_id = undo_journal.record_turn(self.repo, entries, self.home)
                if undo_turn_id is None:
                    raise ValueError("could not write undo journal; no changes applied")
            else:
                snapshots = undo_journal.capture_old_snapshots(self.repo, changed_paths)
            repo_mod.git(self.repo, "apply", "--check", patch_path)
            repo_mod.git(self.repo, "apply", patch_path)
        except (ValueError, OSError) as exc:
            if undo_turn_id is not None:
                undo_journal.remove_turn(undo_turn_id, self.home)
            apply_info["status"] = "failed"
            apply_info["evidence"] = status
            apply_info["verified"] = status == runner.PASS_VERIFIED
            apply_info["counts_as_self_development"] = False
            apply_info["reason"] = str(exc)[:1000]
            report["status"] = "apply_failed"
            report["evidence"] = "apply_failed"
            report["error"] = "could not apply patch to the original checkout: " + str(exc)[:500]
            report["exit_code"] = getattr(core, "EXIT_FAILED", 1)
        else:
            if undo_turn_id is None:
                try:
                    entries = undo_journal.entries_after_apply(self.repo, snapshots or [])
                    undo_journal.record_turn(self.repo, entries, self.home)
                except (ValueError, OSError, TypeError):
                    pass
            apply_info["status"] = "applied"
            apply_info["evidence"] = status
            apply_info["verified"] = status == runner.PASS_VERIFIED
            apply_info["counts_as_self_development"] = False
            apply_info["reason"] = (
                "changes.patch applied to the original checkout; no commit or push was made. "
                "An applied patch is a code change, not proof that tests passed"
            )
        self._update_report_file(report, artifacts)

    def _show_session_status(self) -> None:
        title, lines = voice.status_panel(
            self.level,
            level_name=self.level,
            repo_text=str(self.repo) if self.repo is not None else "(none)",
            chosen_text=self._repo_choice_text(),
            state_text=self.state,
            last_task=self.last_task,
            approve=self.approve,
            kept=len(self.turns),
            folded=self.folded,
            instruction=(voice.project_instruction_line(
                self.instruction_name or PROJECT_INSTRUCTION_NAME,
                self.instruction_lines,
            ) if self.instruction_loaded else None),
            undo=voice.undo_status_line(self.undo_steps, self.redo_steps),
            diff=voice.diff_status_line(diff_command.changed_count(self)),
            history=len(self.turns),
        )
        self._out_panel(title, lines)

    def _session_dict(self) -> dict:
        return {
            "repo": str(self.repo) if self.repo is not None else "",
            "turns": self.turns,
            "folded": self.folded,
            "summary": self.summary,
            "folded_tasks": self.folded_tasks,
            "folded_chat": self.folded_chat,
            "last_folded_status": self.last_folded_status,
        }

    def _save_session(self) -> None:
        if self.home is not None:
            save_user_session(self._session_dict(), self.home)
        session_resume.save_session(self)

    def _record_turn(self, kind: str, text: str, reply: str, *, status=None,
                     changed=None, evidence=None) -> None:
        turn = {
            "kind": "task" if kind == "task" else "chat",
            "text": str(text).strip(),
            "reply": str(reply).strip(),
        }
        if status is not None:
            turn["status"] = str(status)
        if evidence is not None:
            turn["evidence"] = str(evidence)
        elif status is not None:
            # A missing evidence label is treated as unverified.
            turn["evidence"] = runner.PASS_UNVERIFIED
        if changed:
            cleaned = [str(item) for item in changed if str(item).strip()]
            if cleaned:
                turn["changed"] = cleaned
        self.turns.append(turn)
        self._save_session()

    @staticmethod
    def _task_turn_info(report: dict) -> tuple[str, str, list[str]]:
        status = str(report.get("status") or "unknown")
        tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
        after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
        tests_status = str(after.get("status") or "not_run")
        raw_changed = report.get("changed_files")
        changed = []
        if isinstance(raw_changed, (list, tuple)):
            changed = [str(item) for item in raw_changed if str(item).strip()]
        shown = ", ".join(changed[:10]) if changed else "none"
        if len(changed) > 10:
            shown += f" +{len(changed) - 10} more"
        reply = f"result: {status} | tests={tests_status} | changed={shown}"
        return reply, status, changed

    def _compact(self) -> None:
        total = len(self.turns)
        if total <= TURN_BUDGET:
            self._say(voice.compact_nothing_reply(self.level, total))
            return
        folded_now = total - TURN_BUDGET
        to_fold = self.turns[:folded_now]
        self.turns = self.turns[folded_now:]
        self.folded += folded_now
        for turn in to_fold:
            info = turn if isinstance(turn, dict) else {}
            if info.get("kind") == "task":
                self.folded_tasks += 1
                status = str(info.get("status") or "").strip()
                if status:
                    self.last_folded_status = status
            else:
                self.folded_chat += 1
        self.summary = voice.compact_summary_line(
            folded_now, self.folded, self.folded_tasks, self.folded_chat,
            self.last_folded_status,
        )
        self._save_session()
        self._say(voice.compact_reply(self.level, folded_now, len(self.turns)))
        self._out(self.summary)
        self._out(voice.context_line(self.folded, len(self.turns)))

    def _new_conversation(self) -> None:
        if not (self.turns or self.folded or self.folded_tasks
                or self.folded_chat or self.summary or self.last_folded_status):
            self._say(voice.new_nothing_reply(self.level))
            return
        self.turns = []
        self.folded = 0
        self.summary = ""
        self.folded_tasks = 0
        self.folded_chat = 0
        self.last_folded_status = ""
        self.last_task = None
        self.last_report = None
        self._save_session()
        self._say(voice.new_reply(self.level))

    def _clear_conversation(self, value: str = "") -> None:
        if value.strip():
            self._say(voice.clear_usage_reply(self.level))
            return
        if self._approval_pending:
            self._say(voice.clear_approval_waiting_reply(self.level))
            return
        if self._command_running:
            self._say(voice.clear_command_running_reply(self.level))
            return
        if (self.turns or self.folded or self.folded_tasks or self.folded_chat
                or self.summary or self.last_folded_status
                or self.last_task is not None or self.last_report is not None):
            self.turns = []
            self.folded = 0
            self.summary = ""
            self.folded_tasks = 0
            self.folded_chat = 0
            self.last_folded_status = ""
            self.last_task = None
            self.last_report = None
            self._save_session()
        self._say(voice.clear_reply(self.level))

    def _load_project_instruction(self) -> None:
        self.instruction_path = None
        self.instruction_name = None
        self.instruction_text = ""
        self.instruction_lines = 0
        self.instruction_loaded = False
        self.project_instruction_path = None
        self.project_instruction_name = None
        self.project_instruction_text = ""
        self.project_instruction = ""
        self.project_instruction_lines = 0
        self.project_instruction_loaded = False
        if self.repo is None:
            return
        try:
            path = project_instruction_path(Path(self.repo).resolve(strict=True))
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_INSTRUCTION_BYTES:
                return
            raw = path.read_bytes()
        except (OSError, RuntimeError, ValueError, TypeError):
            return
        if len(raw) > MAX_INSTRUCTION_BYTES or b"\0" in raw:
            return
        text = raw.decode("utf-8", "replace")
        self.instruction_path = path
        self.instruction_name = PROJECT_INSTRUCTION_NAME
        self.instruction_text = text
        self.instruction_lines = len(text.splitlines())
        self.instruction_loaded = True
        self.project_instruction_path = path
        self.project_instruction_name = PROJECT_INSTRUCTION_NAME
        self.project_instruction_text = text
        self.project_instruction = text
        self.project_instruction_lines = self.instruction_lines
        self.project_instruction_loaded = True

    def _init_project(self) -> None:
        """Scan the repo, ask before overwriting NAROTH.md, and write it."""
        if self.repo is None:
            self._say(voice.init_no_repo_reply(self.level))
            return
        try:
            repo_path = Path(self.repo).resolve(strict=True)
        except (OSError, RuntimeError, ValueError, TypeError) as exc:
            self._say(voice.init_error_reply(self.level, str(exc)))
            return
        path = project_instruction_path(repo_path)
        overwrite = False
        try:
            info = path.lstat()
        except FileNotFoundError:
            info = None
        except OSError as exc:
            self._say(voice.init_error_reply(self.level, str(exc)))
            return
        if info is not None:
            if not stat.S_ISREG(info.st_mode):
                self._say(voice.init_error_reply(
                    self.level, "existing NAROTH.md is not a regular file"))
                return
            confirmed, reason = self._ask_confirm(
                voice.init_overwrite_question(self.level))
            if confirmed is not True:
                self._say(voice.init_cancel_reply(self.level, reason))
                return
            overwrite = True
        content = generate_project_instruction(repo_path)
        old_bytes = None
        mode = 0o644
        if info is not None:
            try:
                mode = stat.S_IMODE(info.st_mode)
                old_bytes = path.read_bytes()
            except OSError as exc:
                self._say(voice.init_error_reply(self.level, str(exc)))
                return
        try:
            entry = undo_journal.build_entry(
                PROJECT_INSTRUCTION_NAME, old_bytes, content.encode("utf-8"), mode=mode)
            undo_turn_id = undo_journal.record_turn(repo_path, [entry], self.home)
        except (ValueError, OSError, TypeError) as exc:
            self._say(voice.init_error_reply(
                self.level, "could not write undo journal: " + str(exc)))
            return
        if undo_turn_id is None:
            self._say(voice.init_error_reply(
                self.level, "could not write undo journal"))
            return
        try:
            if overwrite:
                path.write_text(content, encoding="utf-8", newline="\n")
            else:
                fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                    stream.write(content)
        except FileExistsError:
            undo_journal.remove_turn(undo_turn_id, self.home)
            self._say(voice.init_error_reply(
                self.level, "NAROTH.md appeared; run /init again"))
            return
        except OSError as exc:
            undo_journal.remove_turn(undo_turn_id, self.home)
            self._say(voice.init_error_reply(self.level, str(exc)))
            return
        self._load_project_instruction()
        if overwrite:
            self._say(voice.init_updated_reply(self.level))
        else:
            self._say(voice.init_written_reply(self.level))

    def _set_approve(self, value: str) -> None:
        raw = value.strip().lower()
        if not raw:
            self._say(voice.approve_status_reply(self.level, self.approve))
            return
        if raw not in ("on", "off"):
            self._say(voice.approve_usage_reply(self.level))
            return
        enabled = raw == "on"
        self.approve = enabled
        self._remember(level=self.level, approve=enabled)
        self._say(voice.approve_set_reply(self.level, enabled))

    def _set_level(self, value: str) -> None:
        if not value:
            self._out("level: " + self.level)
            return
        try:
            spec = levels.get_level(value)
        except CliError:
            self._out(
                "invalid level: " + theme.sanitize_text(value) + ". Use one of: " + ", ".join(levels.LEVEL_NAMES)
            )
            return
        self.level = spec.name
        self._remember(level=self.level)
        self._show_banner(animate=True)
        self._out("level: " + self.level)
        state, error = self._config_state()
        self.state = state
        self._show_status(state)
        self._show_config_problem(error)

    def _undo(self) -> None:
        undo_command.handle_undo(self)

    def _redo(self) -> None:
        undo_command.handle_redo(self)

    def _command(self, line: str) -> bool:
        parts = line.split(None, 1)
        name = parts[0].lower() if parts else ""
        value = parts[1].strip() if len(parts) > 1 else ""
        if name in ("/exit", "/quit"):
            self._out("naroth: goodbye.")
            return True
        if name == "/help" or name == "/":
            self._show_help()
            return False
        if name == "/status":
            self._show_session_status()
            return False
        if name == "/compact":
            self._compact()
            return False
        if name == "/new":
            self._new_conversation()
            return False
        if name == "/clear":
            self._clear_conversation(value)
            return False
        if name in ("/resume", "/sessions"):
            return session_resume.handle_chat_command(self, name, value)
        if name == "/init":
            self._init_project()
            return False
        if name == "/undo":
            self._undo()
            return False
        if name == "/redo":
            self._redo()
            return False
        if name == "/diff":
            self._show_last_diff(value)
            return False
        if name == "/approve":
            self._set_approve(value)
            return False
        if name == "/repo":
            if value:
                token = session_resume.repo_number_token(value)
                if token is not None:
                    self._select_repo_number(token)
                else:
                    self._set_repo(value)
            else:
                self._show_repo()
            return False
        if name == "/repos":
            self._show_repos()
            return False
        if name == "/level":
            self._set_level(value)
            return False
        self._out("unknown command: " + theme.sanitize_text(name) + ". Use /help.")
        return False

    def _select_repo_for_task(self, goal: str) -> None:
        if self.repo_source != "auto" or self.repo_list_pick or len(self.repo_candidates) < 2:
            return
        saved_last = (load_user_state(self.home).get("last_repo")
                      if self.home is not None else None)
        picked = choose_repo_for_task(goal, self.repo_candidates, last_repo=saved_last)
        if picked is None or self.repo is None or Path(picked) == Path(self.repo):
            return
        session_resume.clear_last_run_for_repo(self, picked)
        self.repo = picked
        self.repo_choice = "scan"
        self._remember(last_repo=str(picked))
        self._load_project_instruction()
        self._out("repo: " + theme.sanitize_text(str(picked)))
        state, _error = self._config_state()
        self.state = state
        self._show_status(state)
        self._say(voice.repo_picked_reply(picked, self.level))

    def _missing_repo_reply(self) -> None:
        if self.scanned_locations:
            locations = self.scanned_locations
        elif self.home is not None:
            locations = [str(self.home)]
        else:
            locations = []
        self._say(voice.no_repo_reply(locations, self.level))

    def _handle_task(self, goal: str, test_only: bool = False) -> None:
        goal = session_resume.scrub_text(goal)
        self._select_repo_for_task(goal)
        if self.repo is None:
            self._missing_repo_reply()
            return
        self._remember(last_repo=str(self.repo))
        self._run_task(goal, test_only=test_only)

    def _run_task(self, goal: str, test_only: bool = False) -> dict | None:
        if self.repo is None:
            self._missing_repo_reply()
            return
        state, error = self._config_state()
        if error is not None:
            if self.state != state:
                self.state = state
                self._show_status(state)
            self._show_error(error)
            return
        if self.state != "ready":
            self.state = "ready"
            self._show_status("ready")
        label = f"running task at level {self.level} in {self.repo}"
        color = self._color()
        approval_on = bool(self.approve)
        kwargs = dict(
            task=goal,
            allow_tests=self.allow_tests,
            test_timeout=self.test_timeout,
            rounds=self.rounds,
            level=self.level,
            full_access=self.full_access,
            root=self.root,
            apply_patch=self.apply_patch and not approval_on,
            allow_implicit_config=(self.repo_source == "auto"),
            emit=self.emit,
            **talk.task_hooks(self, goal, test_only),
        )
        self._command_running = True
        try:
            with self.presenter.working(label, background=True):
                with undo_journal.use_home(self.home):
                    report = self.run_task_fn(self.repo, **kwargs)
        except KeyboardInterrupt as exc:
            self._out("")
            detail = str(exc).strip()
            message = "naroth: task interrupted; chat is still open."
            if detail:
                message += " " + detail
            self._out(message)
            return
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            self._show_error(str(exc))
            return
        finally:
            self._command_running = False
        if not isinstance(report, dict):
            self._out("naroth: error: task returned no report")
            return
        if approval_on and self._report_has_changes(report):
            proposed = self._proposed_diff_text(report)
            self._write_diff_block(proposed, voice.approve_diff_header(self.level))
            approved, reason = self._ask_approval()
            if approved is not True:
                self._discard_cancelled_run(report)
                self._say(voice.approve_cancel_reply(self.level, reason))
                return
            if self.apply_patch:
                self._apply_approved_patch(report)
        self.last_task = self._summarize_task(report)
        self.last_report = report
        for line in theme.render_step_lines(report, level=self.level, color=color):
            self._out(line)
        self._out("")
        self.presenter.set_level(self.level)
        self.presenter.set_repo(self.repo)
        self.presenter.finish(
            report,
            include_steps=False,
            include_banner=False,
        )
        self._out(talk.task_explanation(self.level, report))
        talk.record_task(self, goal, report, test_only)
        reply_text, status, changed = self._task_turn_info(report)
        evidence = report.get("evidence") if isinstance(report.get("evidence"), str) else None
        if evidence is None:
            evidence = runner.PASS_UNVERIFIED
        self._record_turn(
            "task", goal, reply_text, status=status, changed=changed, evidence=evidence,
        )
        return report

    def _repo_defines_named_target(self, text: str) -> bool:
        name = voice.candidate_target_name(text)
        if name is None or self.repo is None:
            return False
        return self._repo_defines_function(name)

    def _repo_defines_function(self, name: str) -> bool:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            return False
        pattern = re.compile(r"^def\s+" + re.escape(name) + r"\s*\(", re.M)
        root = Path(self.repo)
        files = 0
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(
                item for item in dirnames if item not in SCAN_SKIP_DIRS
            )
            for filename in sorted(filenames):
                if not filename.endswith(".py"):
                    continue
                path = Path(dirpath) / filename
                if path.is_symlink():
                    continue
                files += 1
                if files > MAX_DEF_FILES:
                    return False
                try:
                    if path.stat().st_size > MAX_DEF_BYTES:
                        continue
                    data = path.read_bytes()
                except OSError:
                    continue
                if pattern.search(data.decode("utf-8", "replace")):
                    return True
        return False

    def run(self) -> int:
        with self._readline_context():
            rc = self._run_session_loop()
        return session_resume.finish_session(self, rc)

    def _run_session_loop(self) -> int:
        try:
            self._startup()
            while True:
                try:
                    raw = self._read(self._prompt())
                except (EOFError, StopIteration):
                    self._out("")
                    self._out("naroth: chat closed.")
                    return 0
                except KeyboardInterrupt:
                    self._out("")
                    self._out("naroth: interrupted. Type /exit or press Ctrl+D to leave.")
                    continue
                if raw is None:
                    continue
                text = str(raw).strip()
                if not text:
                    self._show_hint()
                    continue
                routed = session_resume.scrub_text(text)
                if text.startswith("/"):
                    if self._command(text):
                        return 0
                else:
                    talk.route_chat(self, text, routed)
        except KeyboardInterrupt:
            self._out("")
            self._out("naroth: interrupted; chat closed.")
            return 130
        except BrokenPipeError:
            return 0
