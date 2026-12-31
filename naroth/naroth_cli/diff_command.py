"""Read-only /diff command handler for the Naroth chat.

The handler compares the current repository against the base commit Naroth
recorded for the latest task. It uses only read-only Git commands, never starts
a pager, never waits for input, and falls back to the recorded task diff after
an undo or redo when the working tree is back at the base state.
"""
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile

from . import repo as repo_mod, theme, undo_journal, voice

MAX_PATH_TEXT = 4096
_BASE_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")


def _clean_quote(text: str) -> str:
    if len(text) > 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _classify_path(repo_root: Path, raw_path: str):
    """Return (kind, value): ok with repo-relative path, outside, or protected."""
    if (not isinstance(raw_path, str) or not raw_path or len(raw_path) > MAX_PATH_TEXT
            or "\0" in raw_path):
        return "outside", str(raw_path)
    if "\\" in raw_path:
        return "protected", raw_path
    while raw_path.startswith("./"):
        raw_path = raw_path[2:]
    if not raw_path:
        return "outside", raw_path
    candidate_path = Path(raw_path)
    if candidate_path.is_absolute():
        candidate = Path(os.path.abspath(str(candidate_path)))
        try:
            rel_parts = candidate.relative_to(repo_root).parts
        except ValueError:
            return "outside", str(candidate)
        display = raw_path
    else:
        parts = raw_path.split("/")
        if any(part in ("", ".", "..") for part in parts):
            return "outside", raw_path
        rel_parts = tuple(parts)
        candidate = repo_root.joinpath(*rel_parts)
        display = raw_path
    if not rel_parts:
        return "outside", display
    for part in rel_parts:
        try:
            if repo_mod.has_protected_path(Path(part)):
                return "protected", display
        except (OSError, ValueError, TypeError):
            return "protected", display
    current = repo_root
    for part in rel_parts:
        current = current / part
        try:
            if current.is_symlink():
                return "protected", display
        except OSError:
            return "protected", display
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        return "protected", display
    if not resolved.is_relative_to(repo_root):
        return "outside", display
    return "ok", PurePosixPath(*rel_parts).as_posix()


def _is_git_repo(root: Path) -> bool:
    try:
        out = repo_mod.git(root, "rev-parse", "--is-inside-work-tree")
    except (ValueError, OSError, UnicodeError):
        return False
    return out.strip() == b"true"


def _has_head(root: Path) -> bool:
    try:
        repo_mod.git(root, "rev-parse", "--verify", "HEAD^{commit}")
    except (ValueError, OSError, UnicodeError):
        return False
    return True


def _base_valid(root: Path, base) -> bool:
    if not isinstance(base, str) or not _BASE_RE.fullmatch(base):
        return False
    try:
        repo_mod.git(root, "cat-file", "-e", base + "^{commit}")
    except (ValueError, OSError, UnicodeError):
        return False
    return True


def _read_only_git(root: Path, args: list[str], *, limit: int = repo_mod.MAX_PATCH) -> bytes:
    """Run a read-only Git command with a temporary index copy outside .git.

    The copy keeps the source index mtime so Git's racy-clean check still
    re-reads a same-size file changed within the same timestamp second.
    """
    with tempfile.TemporaryDirectory(prefix="naroth-diff-") as temp_dir:
        env = repo_mod.git_env()
        env["PAGER"] = "cat"
        env["GIT_PAGER"] = "cat"
        index_raw = None
        index_stat = None
        try:
            index_text = repo_mod.git(
                root, "rev-parse", "--git-path", "index"
            ).decode("utf-8", "strict").strip()
            index_path = Path(index_text)
            if not index_path.is_absolute():
                index_path = root / index_path
            info = index_path.lstat()
            if stat.S_ISREG(info.st_mode):
                index_raw = index_path.read_bytes()
                index_stat = info
        except (ValueError, OSError, UnicodeError, UnicodeDecodeError):
            index_raw = None
            index_stat = None
        if index_raw is not None and index_stat is not None:
            temp_index = Path(temp_dir) / "index"
            temp_index.write_bytes(index_raw)
            try:
                os.utime(
                    temp_index,
                    ns=(index_stat.st_atime_ns, index_stat.st_mtime_ns),
                )
            except OSError as exc:
                raise ValueError(
                    "Git: could not preserve temporary index timestamp: " + str(exc)
                ) from exc
            env["GIT_INDEX_FILE"] = str(temp_index)
        try:
            proc = subprocess.run(
                [
                    "git", "--no-pager", "-c", "core.hooksPath=/dev/null",
                    "-c", "core.fsmonitor=false", "-c", "protocol.ext.allow=never",
                    "-C", str(root), *args,
                ],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=90,
                check=False,
            )
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise ValueError("Git: " + str(exc)) from exc
        if proc.returncode:
            raise ValueError("Git: " + proc.stderr.decode("utf-8", "replace")[-2000:])
        if len(proc.stdout) > limit:
            raise ValueError("Git output exceeds budget")
        return proc.stdout


def _worktree_dirty(root: Path) -> bool:
    try:
        changed = _read_only_git(
            root, ["diff", "--name-only", "--no-renames", "HEAD", "--"]
        )
        others = _read_only_git(
            root, ["ls-files", "--others", "--exclude-standard", "-z"]
        )
    except (ValueError, OSError, UnicodeError):
        return False
    return bool(changed.strip() or others.strip(b"\0"))


def _report_matches(report: dict, root: Path) -> bool:
    repo_text = report.get("repo")
    if not isinstance(repo_text, str) or not repo_text.strip():
        return True
    try:
        return Path(repo_text).resolve(strict=False) == root
    except (OSError, RuntimeError, ValueError, TypeError):
        return False


def _report_for_repo(session, root: Path):
    report = getattr(session, "last_report", None)
    if isinstance(report, dict):
        return report
    recorded_fn = getattr(session, "_recorded_report", None)
    if callable(recorded_fn):
        try:
            recorded = recorded_fn()
        except (OSError, RuntimeError, ValueError, TypeError):
            recorded = None
        if isinstance(recorded, dict) and (_report_matches(recorded, root)
                                           or not recorded.get("repo")):
            return recorded
    return None


def _report_diff_text(session, report) -> str:
    if not isinstance(report, dict):
        return ""
    getter = getattr(session, "_last_diff_text", None)
    if callable(getter):
        try:
            text = getter(report)
        except (OSError, RuntimeError, ValueError, TypeError):
            text = ""
        if isinstance(text, str):
            return text
    diff = report.get("diff")
    if isinstance(diff, str):
        return diff
    return ""


def _clean_diff_path(text: str) -> str:
    value = _clean_quote(text.strip())
    if value.startswith(("a/", "b/")):
        value = value[2:]
    return value


def _section_path(lines: list[str]) -> str:
    first = lines[0].strip() if lines else ""
    if first.startswith("diff --git "):
        rest = first[len("diff --git "):].strip()
        if " b/" in rest:
            return _clean_diff_path(rest.rsplit(" b/", 1)[1])
        tokens = rest.split()
        if len(tokens) >= 2:
            return _clean_diff_path(tokens[-1])
        return _clean_diff_path(rest)
    for line in lines:
        if line.startswith("+++ "):
            value = line[4:].strip()
            if value != "/dev/null":
                return _clean_diff_path(value)
    for line in lines:
        if line.startswith("--- "):
            value = line[4:].strip()
            if value != "/dev/null":
                return _clean_diff_path(value)
    return ""


def _split_diff_sections(text: str) -> list[tuple[str, str]]:
    lines = str(text).splitlines()
    raw_sections: list[list[str]] = []
    has_git_headers = any(line.startswith("diff --git ") for line in lines)
    if has_git_headers:
        current: list[str] | None = None
        for line in lines:
            if line.startswith("diff --git "):
                if current is not None:
                    raw_sections.append(current)
                current = [line]
            elif current is not None:
                current.append(line)
        if current is not None:
            raw_sections.append(current)
    else:
        current = None
        index = 0
        while index < len(lines):
            if (lines[index].startswith("--- ") and index + 1 < len(lines)
                    and lines[index + 1].startswith("+++ ")):
                if current is not None:
                    raw_sections.append(current)
                current = [lines[index], lines[index + 1]]
                index += 2
                continue
            if current is not None:
                current.append(lines[index])
            index += 1
        if current is not None:
            raw_sections.append(current)
    return [(_section_path(section), "\n".join(section)) for section in raw_sections]


def _filter_diff_path(text: str, rel_path: str) -> str:
    sections = _split_diff_sections(text)
    if not sections:
        return ""
    chosen = [section for path, section in sections if path == rel_path]
    if not chosen:
        return ""
    joined = "\n".join(chosen)
    if str(text).endswith("\n"):
        joined += "\n"
    return joined


def _diff_counts(text: str) -> list[tuple[str, int, int, bool]]:
    entries = []
    for path, section in _split_diff_sections(text)[:-1]:
        added = 0
        removed = 0
        binary = False
        for line in section.splitlines():
            if line.startswith(("Binary files ", "GIT binary patch")):
                binary = True
                continue
            if binary:
                continue
            if line.startswith((
                "diff --git ", "index ", "--- ", "+++ ", "@@", "new file mode ",
                "deleted file mode ", "old mode ", "new mode ", "similarity index ",
                "dissimilarity index ", "rename from ", "rename to ", "copy from ",
                "copy to ", "\\ No newline",
            )):
                continue
            if line.startswith("+"):
                added += 1
            elif line.startswith("-"):
                removed += 1
        entries.append((path, added, removed, binary))
    return entries


def _file_count(text: str) -> int:
    sections = _split_diff_sections(text)
    if sections:
        return len(sections)
    return 1 if str(text).strip() else 0


def _plural_summary(files: int, added: int, removed: int) -> str:
    file_part = "1 file changed" if files == 1 else f"{files} files changed"
    ins_part = "1 insertion(+)" if added == 1 else f"{added} insertions(+)"
    del_part = "1 deletion(-)" if removed == 1 else f"{removed} deletions(-)"
    return f" {file_part}, {ins_part}, {del_part}"


def _format_stat_from_diff(text: str) -> str:
    entries = _diff_counts(text)
    if not entries:
        return ""
    width = max(len(path) for path, _added, _removed, _binary in entries)
    count_width = max((len(str(added + removed))
                       for _path, added, removed, binary in entries if not binary),
                      default=0)
    if any(binary for _path, _a, _r, binary in entries):
        count_width = max(count_width, 3)
    lines = []
    for path, added, removed, binary in entries:
        if binary:
            lines.append(f" {path.ljust(width)} | {'Bin'.rjust(count_width)}")
        else:
            total = added + removed
            graph = "+" * added + "-" * removed
            count_text = str(total).rjust(count_width) if count_width else str(total)
            lines.append(f" {path.ljust(width)} | {count_text} {graph}")
    total_files = len(entries)
    total_added = sum(item[1] for item in entries)
    total_removed = sum(item[2] for item in entries)
    lines.append(_plural_summary(total_files, total_added, total_removed))
    return "\n".join(lines)


def _resolve_diff(session, raw_path: str | None = None) -> dict:
    repo_text = getattr(session, "repo", None)
    if repo_text is None:
        return {"outcome": "no_repo"}
    try:
        root = Path(repo_text).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return {"outcome": "no_repo"}
    if not root.is_dir():
        return {"outcome": "no_repo"}
    rel_path = None
    if raw_path is not None:
        kind, value = _classify_path(root, raw_path)
        if kind != "ok":
            return {"outcome": kind, "path": value}
        rel_path = value
    if not _is_git_repo(root):
        return {"outcome": "not_git"}
    report = _report_for_repo(session, root)
    report_diff = _report_diff_text(session, report)
    head_ok = _has_head(root)
    if not head_ok:
        return {"outcome": "no_base"}
    home = getattr(session, "home", None)
    journal_changes = False
    try:
        journal_changes = (
            undo_journal.available_steps(root, home) > 0
            or undo_journal.available_redo(root, home) > 0
        )
    except (OSError, RuntimeError, ValueError, TypeError):
        journal_changes = False
    has_report_change = bool(report_diff.strip())
    if not has_report_change and not journal_changes and not _worktree_dirty(root):
        if report is not None:
            return {"outcome": "no_change"}
        return {"outcome": "no_task"}
    base = report.get("base_commit") if isinstance(report, dict) else None
    if not _base_valid(root, base):
        return {"outcome": "no_base"}
    diff_args = [
        "diff", "--no-ext-diff", "--no-textconv", "--no-color",
        "--no-renames", base, "--",
    ]
    if rel_path is not None:
        diff_args.append(rel_path)
    try:
        worktree_diff = _read_only_git(root, diff_args).decode("utf-8", "replace")
    except (ValueError, OSError, UnicodeError) as exc:
        return {"outcome": "error", "detail": str(exc)}
    source = "worktree"
    if not worktree_diff.strip():
        source = "report"
        if rel_path is not None:
            chosen = _filter_diff_path(report_diff, rel_path)
            if not chosen.strip():
                return {"outcome": "path_no_change", "path": rel_path}
        else:
            chosen = report_diff
        if not chosen.strip():
            if rel_path is not None:
                return {"outcome": "path_no_change", "path": rel_path}
            return {"outcome": "no_change"}
    else:
        chosen = worktree_diff
    stat_text = ""
    if source == "worktree":
        stat_args = [
            "diff", "--stat", "--no-ext-diff", "--no-textconv",
            "--no-color", "--no-renames", base, "--",
        ]
        if rel_path is not None:
            stat_args.append(rel_path)
        try:
            stat_text = _read_only_git(root, stat_args).decode("utf-8", "replace")
        except (ValueError, OSError, UnicodeError):
            stat_text = ""
        if not stat_text.strip():
            stat_text = _format_stat_from_diff(chosen)
    else:
        stat_text = _format_stat_from_diff(chosen)
    return {
        "outcome": "ok",
        "diff": chosen,
        "stat": stat_text,
        "count": _file_count(chosen),
        "source": source,
    }


def changed_count(session) -> int:
    """Return the number of changed files for the /status diff row."""
    try:
        result = _resolve_diff(session, None)
    except (OSError, RuntimeError, ValueError, TypeError):
        return 0
    if result.get("outcome") != "ok":
        return 0
    return int(result.get("count", 0))


def _say(session, text: str) -> None:
    say = getattr(session, "_say", None)
    if callable(say):
        say(text)
        return
    out = getattr(session, "_out", None)
    if callable(out):
        out(text)


def _emit_stat(session, text: str) -> None:
    out = getattr(session, "_out", None)
    if not callable(out):
        return
    for line in str(text).splitlines():
        out(theme.sanitize_text(line))


def handle_diff(session, value: str = "") -> None:
    """Handle /diff [PATH] and /diff --stat for a chat session."""
    level = getattr(session, "level", "Smart")
    raw = value.strip() if isinstance(value, str) else ""
    stat_mode = False
    path_arg = None
    if raw:
        if raw.startswith("--"):
            parts = raw.split(None, 1)
            if parts[0].lower() != "--stat":
                _say(session, voice.diff_usage_reply(level))
                return
            stat_mode = True
            if len(parts) > 1 and parts[1].strip():
                rest = parts[1].strip()
                if rest.startswith("--"):
                    _say(session, voice.diff_usage_reply(level))
                    return
                path_arg = _clean_quote(rest)
        else:
            path_arg = _clean_quote(raw)
    result = _resolve_diff(session, path_arg)
    outcome = result.get("outcome")
    if outcome == "ok":
        if stat_mode:
            _emit_stat(session, result.get("stat", ""))
            return
        writer = getattr(session, "_write_diff_block", None)
        if callable(writer):
            writer(result.get("diff", ""), voice.diff_header(level))
            return
        out = getattr(session, "_out", None)
        if callable(out):
            for line in str(result.get("diff", "")).splitlines():
                out(theme._diff_line(line, level, False))
        return
    if outcome == "no_repo":
        _say(session, voice.diff_no_repo_reply(level))
    elif outcome == "not_git":
        _say(session, voice.diff_not_git_reply(level))
    elif outcome == "no_base":
        _say(session, voice.diff_no_base_reply(level))
    elif outcome == "outside":
        _say(session, voice.diff_outside_repo_reply(level, result.get("path", "")))
    elif outcome == "protected":
        _say(session, voice.diff_protected_reply(level, result.get("path", "")))
    elif outcome == "path_no_change":
        _say(session, voice.diff_path_no_change_reply(level, result.get("path", "")))
    elif outcome == "no_task":
        _say(session, voice.diff_no_task_reply(level))
    elif outcome == "no_change":
        _say(session, voice.diff_no_change_reply(level))
    else:
        _say(session, voice.diff_error_reply(level, result.get("detail", "diff failed")))
