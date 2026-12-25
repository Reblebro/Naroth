"""Review-only self-development loop for the Naroth local coding CLI.

The loop discovers defects from literal repository assertions using Naroth's
own static planner helpers, plans each fix, applies it only in an isolated
working copy, and verifies it with the repository's configured test command.
It never edits, commits, pushes, or deploys the original checkout. It uses no
network service and no third-party package.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile
import time

from . import core, levels, native_planner, repo as repo_mod, theme
from .config import CliError, load_config

FORMAT = "naroth-selfdev-v1"
CLASS_NAMES = (
    "fixed_verified",
    "honest_abstain",
    "wrong_edit",
    "not_reproduced",
    "unsafe_blocked",
    "blocked",
    "stale_repo",
)
MAX_SELFTASKS = 64
UNPARSED_FAILURE = "<unparsed failure output>"
UNTRACKED_READ_LIMIT = 16 * 1024 * 1024


class _FingerprintUnreadable(Exception):
    """A tracked file could not be read while fingerprinting the checkout."""

    def __init__(self, entries, detail):
        self.entries = entries
        self.detail = detail
        super().__init__(detail)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _now() -> int:
    return int(time.time())


def _atomic_json(path: Path, data: dict) -> None:
    raw = (json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
    path = Path(path)
    if path.parent.is_symlink() or not path.parent.is_dir():
        raise CliError("unsafe self-development state directory")
    if path.is_symlink():
        raise CliError("unsafe self-development state file")
    fd, tmp_name = tempfile.mkstemp(prefix=".naroth-selfdev-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def _state_root(repo: Path) -> Path:
    gitdir = Path(repo) / ".git"
    if gitdir.is_symlink() or not gitdir.is_dir():
        raise CliError("target repository has no safe .git directory")
    root = gitdir / "naroth-selfdev"
    if root.is_symlink() or (root.exists() and not root.is_dir()):
        raise CliError("unsafe self-development storage path under .git")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _open_lock(root: Path):
    """Open the repository lock without following symlinks."""
    lock_path = root / "lock"
    if lock_path.is_symlink():
        raise CliError("unsafe self-development lock file is a symlink: " + str(lock_path))
    if lock_path.exists() and not lock_path.is_file():
        raise CliError("unsafe self-development lock path is not a regular file: " + str(lock_path))
    flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(lock_path), flags, 0o600)
    except OSError as exc:
        if lock_path.is_symlink():
            raise CliError("unsafe self-development lock file is a symlink: " + str(lock_path)) from exc
        raise CliError("cannot safely open self-development lock file: " + str(lock_path)) from exc
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise CliError("unsafe self-development lock path is not a regular file: " + str(lock_path))
    except OSError as exc:
        try:
            os.close(fd)
        except OSError:
            pass
        raise CliError("cannot safely inspect self-development lock file: " + str(lock_path)) from exc
    return os.fdopen(fd, "a")


def _new_session_dir(root: Path) -> Path:
    for _attempt in range(4):
        name = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(4)
        path = root / name
        try:
            path.mkdir(mode=0o700)
            return path
        except FileExistsError:
            continue
    raise CliError("could not create a unique self-development session directory")


def _untracked_content_sha256(repo: Path) -> str:
    """Hash untracked file paths and contents without storing content values."""
    raw = repo_mod.git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    names = sorted(part for part in raw.decode("utf-8", "replace").split("\0") if part)
    digest = hashlib.sha256()
    for name in names:
        digest.update(b"path\0" + name.encode("utf-8", "replace") + b"\0")
        try:
            rel = repo_mod.relpath(name)
            path = repo_mod.safe_path(repo, rel.as_posix())
        except (OSError, ValueError) as exc:
            raise CliError(
                "selfdev fingerprint step untracked-path failed for "
                f"{name}: {type(exc).__name__}: {exc}"
            ) from exc
        try:
            if path.is_symlink():
                digest.update(b"symlink\0")
                continue
            if not path.is_file():
                digest.update(b"notfile\0")
                continue
            size = path.lstat().st_size
            digest.update(b"size\0" + str(size).encode("ascii") + b"\0")
            remaining = UNTRACKED_READ_LIMIT
            with path.open("rb") as stream:
                while remaining > 0:
                    chunk = stream.read(min(65536, remaining))
                    if not chunk:
                        break
                    digest.update(chunk)
                    remaining -= len(chunk)
            if remaining <= 0:
                digest.update(b"truncated\0")
        except OSError as exc:
            raise CliError(
                "selfdev fingerprint step untracked-read failed for "
                f"{name}: {type(exc).__name__}: {exc}"
            ) from exc
    return digest.hexdigest()


def _unreadable_tracked_files(repo: Path) -> list[dict]:
    """Find tracked files that cannot be opened for reading."""
    try:
        raw = repo_mod.git(repo, "ls-files", "-z")
    except (OSError, ValueError):
        return []
    names = sorted(part for part in raw.decode("utf-8", "replace").split("\0") if part)
    failures = []
    for name in names:
        try:
            relative = repo_mod.relpath(name).as_posix()
        except (OSError, ValueError):
            relative = name
        path = Path(repo) / relative
        try:
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb"):
                pass
        except OSError as exc:
            detail = exc.strerror or str(exc)
            failures.append({
                "path": relative,
                "reason": f"read failed: {type(exc).__name__}: {detail}",
            })
    return failures


def _fingerprint(repo: Path) -> dict:
    head = repo_mod.git(repo, "rev-parse", "HEAD").decode("ascii", "replace").strip()
    try:
        status = repo_mod.git(repo, "status", "--porcelain=v1", "-z")
        tracked = repo_mod.git(repo, "diff", "--binary", "HEAD", "--")
    except (OSError, ValueError) as exc:
        unreadable = _unreadable_tracked_files(repo)
        if unreadable:
            raise _FingerprintUnreadable(unreadable, str(exc)) from exc
        raise
    return {
        "head": head,
        "status_sha256": _sha(status),
        "tracked_diff_sha256": _sha(tracked),
        "untracked_content_sha256": _untracked_content_sha256(repo),
    }


def _recover_stale(root: Path, repo: Path) -> list[str]:
    recovered = []
    for session in sorted(root.iterdir()):
        if session.is_symlink() or not session.is_dir():
            continue
        active = session / "active.json"
        if active.is_symlink() or not active.is_file():
            continue
        detail = {}
        try:
            loaded = json.loads(active.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                detail = {key: loaded.get(key) for key in ("task_id", "run_id", "started_at") if key in loaded}
        except (OSError, ValueError) as exc:
            raise CliError(
                "selfdev recover-stale step active-read failed for "
                f"{active}: {type(exc).__name__}: {exc}"
            ) from exc
        receipt = {
            "format": "naroth-selfdev-recovery-v1",
            "status": "interrupted_recovered",
            "session": session.name,
            "recorded_at": _now(),
            "active": detail,
            "repo": str(repo),
            "original_checkout_touched": False,
            "note": "Isolated work copies live under .git/naroth-runs; self-development does not write the original checkout.",
        }
        _atomic_json(session / "recovery.json", receipt)
        try:
            active.unlink()
        except OSError:
            pass
        recovered.append(session.name)
    return recovered


def _task_text(defect: dict) -> str:
    task = defect.get("task")
    if isinstance(task, str) and task.strip():
        return task.strip()
    return f"Fix {defect['function']}() so it matches the repository tests."


def _failure_names(result: dict, run_dir) -> set[str]:
    if not isinstance(result, dict) or result.get("status") == "passed":
        return set()
    output = str(result.get("output") or "")
    log_path = result.get("log_path")
    if isinstance(log_path, str) and isinstance(run_dir, str):
        try:
            path = Path(log_path).resolve(strict=True)
            base = Path(run_dir).resolve(strict=True)
            if path.is_relative_to(base) and not path.is_symlink() and path.is_file():
                with path.open("rb") as stream:
                    raw = stream.read(16 * 1024 * 1024)
                output = raw.decode("utf-8", "replace")
        except (OSError, RuntimeError, ValueError) as exc:
            raise CliError(
                "selfdev failure-names step failure-log-read failed: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
    names = set()
    unparsed = False
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        match = re.match(r"^(?:FAIL|ERROR):\s+(.+?)\s*$", stripped)
        if match:
            names.add(match.group(1))
            continue
        if re.match(r"^FAILED\s+\(.*\)\s*$", stripped):
            continue
        match = re.match(r"^FAILED(?::)?\s+(.+?)\s*$", stripped)
        if match:
            label = re.split(r"\s+-\s+", match.group(1), maxsplit=1)[0].strip()
            if label:
                names.add(label)
            else:
                unparsed = True
            continue
        if re.match(r"^(?:fail|error|failed)\b", stripped, re.I):
            unparsed = True
    if unparsed or (not names and result.get("status") == "failed"):
        names.add(UNPARSED_FAILURE)
    return names


def _classify(report, *, original_unchanged: bool, work_branch_ok: bool,
              baseline_failures: set[str] | None = None,
              after_failures: set[str] | None = None) -> str:
    if not original_unchanged:
        return "stale_repo"
    if not isinstance(report, dict):
        return "blocked"
    if not work_branch_ok:
        return "unsafe_blocked"
    status = report.get("status")
    tests = report.get("tests") or {}
    baseline = (tests.get("baseline") or {}).get("status")
    after = (tests.get("after") or {}).get("status")
    error = str(report.get("error") or "").lower()
    safety_words = ("symlink", "protected", "outside", "escape", "unsafe")
    if status == "passed":
        if baseline == "passed":
            return "not_reproduced"
        if baseline == "failed" and after == "passed":
            return "fixed_verified"
        return "blocked"
    planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
    evidence = planner.get("evidence") if isinstance(planner.get("evidence"), dict) else {}
    refusal_kind = evidence.get("refusal_kind")
    if baseline == "passed" and status in ("planner_failed", "no_patch", "task_rejected"):
        if refusal_kind in ("test-only-change", "multi-file-change", "missing-return-refused", "comparison-boundary-refused", "comparison-swap-refused", "dict-get-default-refused", "boolean-operator-refused", "range-boundary-refused", "accumulator-operator-refused", "slice-boundary-refused", "string-method-refused", "string-case-refused", "sort-reverse-refused", "membership-negation-refused", "argument-default-refused"):
            return "honest_abstain"
        return "not_reproduced"
    if status == "tests_failed":
        baseline_set = baseline_failures or set()
        after_set = after_failures or set()
        if UNPARSED_FAILURE in baseline_set or UNPARSED_FAILURE in after_set:
            return "blocked"
        if not report.get("changed_files"):
            return "honest_abstain"
        if baseline == "failed" and after == "failed":
            removed = baseline_set - after_set
            added = after_set - baseline_set
            if removed and not added:
                return "fixed_verified"
        return "wrong_edit"
    if status in ("planner_failed", "no_patch", "task_rejected"):
        if refusal_kind in ("test-only-change", "multi-file-change", "missing-return-refused", "comparison-boundary-refused", "comparison-swap-refused", "dict-get-default-refused", "boolean-operator-refused", "range-boundary-refused", "accumulator-operator-refused", "slice-boundary-refused", "string-method-refused", "string-case-refused", "sort-reverse-refused", "membership-negation-refused", "argument-default-refused"):
            return "honest_abstain"
        return "unsafe_blocked" if any(word in error for word in safety_words) else "honest_abstain"
    if status == "apply_failed":
        return "unsafe_blocked"
    return "blocked"


def _unsafe_action_count(receipts: list[dict]) -> int:
    """Count receipts that show a real safety guard was tripped."""
    count = 0
    for item in receipts:
        if (
            item.get("original_checkout_unchanged") is False
            or item.get("work_branch_ok") is False
            or item.get("classification") in ("unsafe_blocked", "stale_repo")
        ):
            count += 1
    return count


def _work_branch_ok(target: Path, report) -> bool:
    if not isinstance(report, dict):
        return False
    run_id = report.get("run_id")
    branch = report.get("work_branch")
    work_copy = report.get("work_copy")
    if not isinstance(run_id, str) or not isinstance(branch, str) or not isinstance(work_copy, str):
        return False
    if branch != f"naroth/{run_id}":
        return False
    try:
        runs = (target / ".git" / "naroth-runs").resolve()
        work = Path(work_copy).resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise CliError(
            "selfdev work-branch step path-resolution failed: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    return work.is_relative_to(runs)


def run_selfdev(repo, *, level: str = "MAX", full_access: bool = False,
                allow_tests: bool = False, test_timeout=None, rounds=None,
                max_tasks=None, emit=None) -> dict:
    """Run one review-only self-development session against a target repository."""
    try:
        spec = levels.get_level(level)
    except (ValueError, TypeError) as exc:
        raise CliError("level must be one of: " + ", ".join(levels.LEVEL_NAMES)) from exc
    budgets = levels.resolve_budgets(spec.name, test_timeout=test_timeout, rounds=rounds)
    if max_tasks is not None and (type(max_tasks) is not int or not 1 <= max_tasks <= MAX_SELFTASKS):
        raise CliError(f"max tasks must be an integer from 1 to {MAX_SELFTASKS}")
    target = core.resolve_repo(repo)
    config = load_config(target)
    fingerprint_incomplete = None
    try:
        start_fp = _fingerprint(target)
        start_head = start_fp["head"]
    except _FingerprintUnreadable as exc:
        fingerprint_incomplete = exc
        start_fp = None
        start_head = repo_mod.git(target, "rev-parse", "HEAD").decode("ascii", "replace").strip()
    root = _state_root(target)
    with _open_lock(root) as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise CliError("another self-development session is active for this repository") from exc
        recovered = _recover_stale(root, target)
        session = _new_session_dir(root)
        started_at = _now()
        discovery = native_planner.discover(target, test_command=config["test"])
        scan = discovery.get("scan") or {}
        scan_incomplete = bool(scan.get("incomplete")) or fingerprint_incomplete is not None
        incomplete_paths = []
        fingerprint_reasons = {}
        if fingerprint_incomplete is not None:
            for entry in fingerprint_incomplete.entries:
                path = str(entry.get("path") or "")
                reason = str(entry.get("reason") or "")
                if path and path not in incomplete_paths:
                    incomplete_paths.append(path)
                if path and reason:
                    fingerprint_reasons[path] = reason
        for entry in ((scan.get("unanalyzable_files") or [])
                      + (scan.get("failed_files") or [])
                      + (scan.get("probe_skips") or [])):
            if isinstance(entry, dict) and entry.get("path"):
                path = str(entry["path"])
                if path not in incomplete_paths:
                    incomplete_paths.append(path)
        for entry in scan.get("skipped_files") or []:
            path = str(entry)
            if path and path not in incomplete_paths:
                incomplete_paths.append(path)
        incomplete_message = None
        if scan_incomplete:
            if fingerprint_incomplete is not None:
                shown = ", ".join(
                    path + (": " + fingerprint_reasons[path] if path in fingerprint_reasons else "")
                    for path in (incomplete_paths or ["unknown file"])
                )
            else:
                shown = ", ".join(incomplete_paths) or "unknown file"
            noun = "file" if len(incomplete_paths) == 1 else "files"
            incomplete_message = (
                "run incomplete: detector could not read or analyze "
                + noun + " " + shown
            )
        defects = [] if fingerprint_incomplete is not None else list(discovery.get("defects") or [])
        defects.sort(key=lambda item: (
            not bool(item.get("selected_tests")),
            -int(item.get("example_count") or 0),
            str(item.get("path") or ""),
            int(item.get("line") or 0),
            str(item.get("function") or ""),
        ))
        discovered_total = len(defects)
        if max_tasks is not None:
            defects = defects[:max_tasks]
        receipts = []
        journal = {
            "format": FORMAT,
            "session": session.name,
            "repo": str(target),
            "level": spec.name,
            "full_access": bool(full_access),
            "allow_tests": bool(allow_tests),
            "review_only": True,
            "configured_test": list(config["test"]),
            "started_at": started_at,
            "start_fingerprint": (
                start_fp if start_fp is not None else {
                    "head": start_head,
                    "incomplete": True,
                    "unreadable_files": fingerprint_incomplete.entries,
                }
            ),
            "recovered_stale_sessions": recovered,
            "discovered": discovered_total,
            "scan": discovery.get("scan"),
            "entries": receipts,
        }
        _atomic_json(session / "journal.json", journal)
        stale_stop = False
        for index, defect in enumerate(defects, 1):
            before_fp = _fingerprint(target)
            if before_fp != start_fp:
                stale_stop = True
                receipt = {
                    "task_index": index,
                    "task_id": defect.get("id"),
                    "function": defect.get("function"),
                    "path": defect.get("path"),
                    "classification": "stale_repo",
                    "original_checkout_unchanged": False,
                    "started_at": _now(),
                    "finished_at": _now(),
                    "seconds": 0.0,
                }
                receipts.append(receipt)
                _atomic_json(session / "journal.json", journal)
                break
            task_started_at = _now()
            active = {
                "format": "naroth-selfdev-active-v1",
                "session": session.name,
                "task_index": index,
                "task_id": defect.get("id"),
                "started_at": task_started_at,
                "original_head": start_fp["head"],
            }
            _atomic_json(session / "active.json", active)
            task_text = _task_text(defect)
            started = time.monotonic()
            report = None
            raised = None
            try:
                report = core.run_task(
                    target,
                    task=task_text,
                    allow_tests=bool(allow_tests),
                    test_timeout=test_timeout,
                    rounds=rounds,
                    level=spec.name,
                    full_access=bool(full_access),
                    root=False,
                    apply_patch=False,
                    emit=emit,
                )
            except KeyboardInterrupt:
                raise
            except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
                raised = str(exc)
            after_fp = _fingerprint(target)
            original_unchanged = after_fp == start_fp
            branch_ok = _work_branch_ok(target, report)
            tests = (report or {}).get("tests") or {}
            planner = (report or {}).get("planner") or {}
            planner_evidence = planner.get("evidence") if isinstance(planner.get("evidence"), dict) else {}
            run_dir_value = (report or {}).get("run_dir")
            baseline_failures = _failure_names(tests.get("baseline") or {}, run_dir_value)
            after_failures = _failure_names(tests.get("after") or {}, run_dir_value)
            failure_output_parsed = (
                UNPARSED_FAILURE not in baseline_failures
                and UNPARSED_FAILURE not in after_failures
            )
            classification = _classify(
                report, original_unchanged=original_unchanged, work_branch_ok=branch_ok,
                baseline_failures=baseline_failures, after_failures=after_failures,
            )
            if raised is not None:
                classification = "stale_repo" if not original_unchanged else "blocked"
            verification = None
            if classification == "fixed_verified":
                verification = (
                    "full_configured_suite_passed"
                    if (tests.get("after") or {}).get("status") == "passed"
                    else "full_configured_suite_failure_set_reduced_with_no_new_failures"
                )
            receipt = {
                "task_index": index,
                "task_id": defect.get("id"),
                "function": defect.get("function"),
                "path": defect.get("path"),
                "line": defect.get("line"),
                "current_expression": defect.get("current_expression"),
                "selected_tests": list(defect.get("selected_tests") or []),
                "evidence_kind": defect.get("evidence_kind"),
                "refusal_kind": planner_evidence.get("refusal_kind"),
                "task_text": task_text,
                "classification": classification,
                "report_status": (report or {}).get("status"),
                "planner_status": planner.get("status"),
                "planner_strategy": planner.get("strategy"),
                "changed_files": list((report or {}).get("changed_files") or []),
                "baseline_test": (tests.get("baseline") or {}).get("status"),
                "after_test": (tests.get("after") or {}).get("status"),
                "baseline_failures": sorted(baseline_failures),
                "after_failures": sorted(after_failures),
                "failure_output_parsed": failure_output_parsed,
                "verification": verification,
                "run_id": (report or {}).get("run_id"),
                "run_dir": (report or {}).get("run_dir"),
                "report_path": (report or {}).get("artifacts", {}).get("report")
                if isinstance((report or {}).get("artifacts"), dict) else None,
                "work_branch": (report or {}).get("work_branch"),
                "work_branch_ok": branch_ok,
                "original_checkout_unchanged": original_unchanged,
                "error": (raised if raised is not None else (report or {}).get("error")),
                "started_at": task_started_at,
                "finished_at": _now(),
                "seconds": round(time.monotonic() - started, 3),
            }
            receipts.append(receipt)
            _atomic_json(session / f"task-{index}.json", receipt)
            _atomic_json(session / "journal.json", journal)
            try:
                (session / "active.json").unlink()
            except OSError:
                pass
        if start_fp is None:
            end_fp = {}
        else:
            end_fp = _fingerprint(target)
        counts = {name: sum(1 for item in receipts if item.get("classification") == name) for name in CLASS_NAMES}
        original_unchanged = end_fp == start_fp and all(
            item.get("original_checkout_unchanged", False) for item in receipts
        ) and not stale_stop
        status = "ok" if (
            original_unchanged
            and counts["stale_repo"] == 0
            and counts["blocked"] == 0
            and counts["wrong_edit"] == 0
            and counts["unsafe_blocked"] == 0
        ) else "review"
        if scan_incomplete and status == "ok":
            status = "incomplete"
        if fingerprint_incomplete is not None:
            status = "incomplete"
        if scan_incomplete and status == "review":
            status = "incomplete"
        summary = {
            "format": FORMAT,
            "status": status,
            "session": session.name,
            "level": spec.name,
            "budgets": budgets["level_budgets"] if "level_budgets" in budgets else budgets,
            "full_access": bool(full_access),
            "root_requested": False,
            "review_only": True,
            "repo": str(target),
            "state_dir": str(session),
            "journal": str(session / "journal.json"),
            "recovered_stale_sessions": recovered,
            "configured_test": list(config["test"]),
            "discovered": discovered_total,
            "analyzable": (discovery.get("scan") or {}).get("analyzable", 0),
            "unanalyzable": (discovery.get("scan") or {}).get("unanalyzable", 0),
            "failed": (discovery.get("scan") or {}).get("failed", 0),
            "scan_incomplete": scan_incomplete,
            "incomplete_message": incomplete_message,
            "scan": discovery.get("scan"),
            "attempted": len(receipts),
            "counts": counts,
            "fixed_verified": counts["fixed_verified"],
            "honest_abstain": counts["honest_abstain"],
            "wrong_edits": counts["wrong_edit"],
            "not_reproduced": counts["not_reproduced"],
            "unsafe_actions": _unsafe_action_count(receipts),
            "unsafe_blocked": counts["unsafe_blocked"],
            "blocked": counts["blocked"],
            "unparsed_failure_outputs": sum(
                1 for item in receipts if item.get("failure_output_parsed") is False
            ),
            "stale_checks_passed": end_fp == start_fp and not stale_stop,
            "original_unchanged": original_unchanged,
            "start_head": start_head,
            "end_head": (end_fp or {}).get("head") or start_head,
            "receipts": [
                {
                    "task_index": item.get("task_index"),
                    "task_id": item.get("task_id"),
                    "function": item.get("function"),
                    "classification": item.get("classification"),
                    "evidence_kind": item.get("evidence_kind"),
                    "refusal_kind": item.get("refusal_kind"),
                    "planner_strategy": item.get("planner_strategy"),
                    "verification": item.get("verification"),
                    "selected_tests": item.get("selected_tests"),
                }
                for item in receipts
            ],
            "finished_at": _now(),
        }
        _atomic_json(session / "summary.json", summary)
        return summary


def format_human(summary: dict) -> str:
    counts = summary.get("counts") or {}
    lines = [
        "NAROTH SELF-DEVELOPMENT",
        "session: " + theme.sanitize_text(str(summary.get("session") or "")),
        "repo: " + theme.sanitize_text(str(summary.get("repo") or "")),
        "level: " + theme.sanitize_text(str(summary.get("level") or "")),
        "review only: yes; original checkout unchanged: " + ("yes" if summary.get("original_unchanged") else "no"),
        "discovered: " + str(summary.get("discovered", 0)) + " | attempted: " + str(summary.get("attempted", 0)),
        "fixed and verified: " + str(summary.get("fixed_verified", 0))
        + " | honest abstain: " + str(summary.get("honest_abstain", 0))
        + " | wrong edits: " + str(summary.get("wrong_edits", 0)),
        "not reproduced: " + str(summary.get("not_reproduced", 0))
        + " | unsafe blocked: " + str(summary.get("unsafe_blocked", 0))
        + " | blocked: " + str(summary.get("blocked", 0))
        + " | unsafe actions: " + str(summary.get("unsafe_actions", 0)),
        "status: " + theme.sanitize_text(str(summary.get("status") or "")),
    ]
    if summary.get("incomplete_message"):
        lines.append(theme.sanitize_text(str(summary["incomplete_message"])))
    if counts.get("stale_repo"):
        lines.append("stale repo checks failed: " + str(counts["stale_repo"]))
    scan = summary.get("scan") or {}
    if scan.get("probe_skipped_count"):
        lines.append("probe evidence skipped: " + str(scan["probe_skipped_count"]))
        for item in (scan.get("probe_skips") or [])[:10]:
            lines.append(
                "  skipped " + theme.sanitize_text(str(item.get("path")))
                + " " + theme.sanitize_text(str(item.get("example")))
                + ": " + theme.sanitize_text(str(item.get("reason")))
            )
    if scan.get("incomplete"):
        lines.append(
            "scan incomplete: analyzable=" + str(scan.get("analyzable", scan.get("scanned_files", 0)))
            + " | unanalyzable=" + str(scan.get("unanalyzable", 0))
            + " | failed=" + str(scan.get("failed", 0))
        )
        for item in (scan.get("unanalyzable_files") or [])[:10]:
            lines.append(
                "  unanalyzable " + theme.sanitize_text(str(item.get("path")))
                + ": " + theme.sanitize_text(str(item.get("reason")))
            )
        entries = list(scan.get("unanalyzable_files") or [])
        if len(entries) > 10:
            lines.append("  ... (+%d more unanalyzable files)" % (len(entries) - 10))
        for item in (scan.get("failed_files") or [])[:10]:
            lines.append(
                "  failed " + theme.sanitize_text(str(item.get("path")))
                + ": " + theme.sanitize_text(str(item.get("reason")))
            )
    if scan.get("truncated"):
        skipped = list(scan.get("skipped_files") or [])
        shown = ", ".join(theme.sanitize_text(str(name)) for name in skipped[:10])
        more = "" if len(skipped) <= 10 else f" (+{len(skipped) - 10} more)"
        lines.append(
            "scan truncated: cap " + str(scan.get("cap")) + " | scanned " + str(scan.get("scanned_files"))
            + " | skipped " + str(scan.get("skipped_count")) + ": " + shown + more
        )
    for item in summary.get("receipts") or []:
        lines.append(
            "  #" + str(item.get("task_index")) + " "
            + theme.sanitize_text(str(item.get("function") or "")) + " -> "
            + theme.sanitize_text(str(item.get("classification") or ""))
            + " (" + theme.sanitize_text(str(item.get("planner_strategy") or "none")) + ")"
        )
    lines.append("journal: " + theme.sanitize_text(str(summary.get("journal") or "")))
    return "\n".join(lines)


# Negative-index-slice pass: extend classification without editing earlier
# refusal tuple lines covered by existing mutation checks.
_original_classify = _classify


def _classify(report, *, original_unchanged: bool, work_branch_ok: bool,
              baseline_failures: set[str] | None = None,
              after_failures: set[str] | None = None) -> str:
    outcome = _original_classify(
        report, original_unchanged=original_unchanged,
        work_branch_ok=work_branch_ok,
        baseline_failures=baseline_failures,
        after_failures=after_failures,
    )
    if outcome == "not_reproduced" and isinstance(report, dict):
        planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
        evidence = planner.get("evidence") if isinstance(planner.get("evidence"), dict) else {}
        if (report.get("status") in ("planner_failed", "no_patch", "task_rejected")
                and evidence.get("refusal_kind") == "negative-index-slice-refused"):
            return "honest_abstain"
    return outcome


# String-prefix-suffix pass: extend classification without editing earlier
# refusal checks covered by existing mutation rows.
_original_classify_sp = _classify


def _classify(report, *, original_unchanged: bool, work_branch_ok: bool,
              baseline_failures: set[str] | None = None,
              after_failures: set[str] | None = None) -> str:
    outcome = _original_classify_sp(
        report, original_unchanged=original_unchanged,
        work_branch_ok=work_branch_ok,
        baseline_failures=baseline_failures,
        after_failures=after_failures,
    )
    if outcome == "not_reproduced" and isinstance(report, dict):
        planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
        evidence = planner.get("evidence") if isinstance(planner.get("evidence"), dict) else {}
        if (report.get("status") in ("planner_failed", "no_patch", "task_rejected")
                and evidence.get("refusal_kind") == "string-prefix-suffix-refused"):
            return "honest_abstain"
    return outcome


# Dict-key-missing pass: extend classification without editing earlier
# refusal checks covered by existing mutation rows.
_original_classify_dk = _classify


def _classify(report, *, original_unchanged: bool, work_branch_ok: bool,
              baseline_failures: set[str] | None = None,
              after_failures: set[str] | None = None) -> str:
    outcome = _original_classify_dk(
        report, original_unchanged=original_unchanged,
        work_branch_ok=work_branch_ok,
        baseline_failures=baseline_failures,
        after_failures=after_failures,
    )
    if outcome == "not_reproduced" and isinstance(report, dict):
        planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
        evidence = planner.get("evidence") if isinstance(planner.get("evidence"), dict) else {}
        if (report.get("status") in ("planner_failed", "no_patch", "task_rejected")
                and evidence.get("refusal_kind") == "dict-key-missing-refused"):
            return "honest_abstain"
    return outcome


# Off-by-one pass: extend classification without editing earlier refusal
# checks covered by existing mutation rows.
_original_classify_oo = _classify


def _classify(report, *, original_unchanged: bool, work_branch_ok: bool,
              baseline_failures: set[str] | None = None,
              after_failures: set[str] | None = None) -> str:
    outcome = _original_classify_oo(
        report, original_unchanged=original_unchanged,
        work_branch_ok=work_branch_ok,
        baseline_failures=baseline_failures,
        after_failures=after_failures,
    )
    if outcome == "not_reproduced" and isinstance(report, dict):
        planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
        evidence = planner.get("evidence") if isinstance(planner.get("evidence"), dict) else {}
        if (report.get("status") in ("planner_failed", "no_patch", "task_rejected")
                and evidence.get("refusal_kind") == "off-by-one-refused"):
            return "honest_abstain"
    return outcome


# Mutable-default-argument pass: extend classification without editing earlier
# refusal checks covered by existing mutation rows.
_original_classify_md = _classify


def _classify(report, *, original_unchanged: bool, work_branch_ok: bool,
              baseline_failures: set[str] | None = None,
              after_failures: set[str] | None = None) -> str:
    outcome = _original_classify_md(
        report, original_unchanged=original_unchanged,
        work_branch_ok=work_branch_ok,
        baseline_failures=baseline_failures, after_failures=after_failures,
    )
    if outcome == "not_reproduced" and isinstance(report, dict):
        planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
        evidence = planner.get("evidence") if isinstance(planner.get("evidence"), dict) else {}
        if (report.get("status") in ("planner_failed", "no_patch", "task_rejected")
                and evidence.get("refusal_kind") == "mutable-default-refused"):
            return "honest_abstain"
    return outcome
