"""Small readable self-development memory and self-check for Naroth CLI.

The memory is a bounded owner-only JSON file at ~/Naroth/self-development.json.
It records real task/test outcomes, failures, lessons, and skills. Every run,
failure, skill, and derived ("descended") record carries an evidence label.
A missing label is treated as unverified. Only explicitly ``passed_verified``
evidence may increment a skill count or promote a skill to known. A failed
task type supplies an avoid-strategy lesson to the next native planner run.
No progress is faked.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata

from . import gap_discovery, levels, runner, session_resume, skills, symbol_graph, theme

DATA_DIR = "Naroth"
ABSTAINED_DIR = ".naroth"
ABSTAINED_FILE = "abstained-tasks.jsonl"
MEMORY_FILE = "self-development.json"
CI_RECEIPT_FILE = "ci-verification.json"
VERIFIED_EVIDENCE_FILE = "verified-evidence.json"
MEMORY_VERSION = 1
VERIFIED_EVIDENCE_VERSION = 1
MAX_MEMORY_BYTES = 64 * 1024
MAX_CI_RECEIPT_BYTES = 16 * 1024
MAX_VERIFIED_EVIDENCE_BYTES = 64 * 1024
MAX_VERIFIED_RECEIPTS = 200
_EVIDENCE_REF_RE = re.compile(r"[0-9a-f]{32}\Z")
MAX_RUNS = 40
MAX_SKILLS = 40
MAX_FAILURES = 40
KNOWN_SKILL_THRESHOLD = 2
MAX_GOAL_CHARS = 200
MAX_LESSON_CHARS = 240
_STRATEGY_TYPES = {
    "rename-function": "rename-function",
    "add-helper": "add-helper",
    "add-guard": "guard-branch",
    "missing-branch": "guard-branch",
    "missing-import": "missing-import",
    "default-value": "default-value",
    "exception-type": "exception-type",
    "argument-handling": "argument-handling",
    "explicit-return": "explicit-return",
    "example-repair": "expression-repair",
    "boundary-repair": "expression-repair",
    "symbolic65-list": "expression-repair",
    "keyword-operator": "expression-repair",
    "keyword-absolute-difference": "expression-repair",
    "keyword-average": "expression-repair",
    "keyword-double": "expression-repair",
    "keyword-negated": "expression-repair",
}


def _clean_text(value, limit: int) -> str:
    text = session_resume.scrub_text("" if value is None else str(value))
    text = theme.sanitize_text(text)
    text = "".join(ch if ch >= " " and ch != "\x7f" else " " for ch in text)
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[: limit - 3].rstrip() + "..." if limit > 3 else text[:limit]
    return text


def memory_path(home=None) -> Path:
    """Return ~/Naroth/self-development.json for a safe home directory."""
    base = session_resume._safe_home(home)
    if base is None:
        raise ValueError(
            "HOME must be an absolute directory other than / and outside any Git repository"
        )
    return base / DATA_DIR / MEMORY_FILE


def _empty_state() -> dict:
    return {"version": MEMORY_VERSION, "runs": [], "skills": {}, "failures": {}}


def verified_evidence_path(home=None) -> Path:
    """Return ~/Naroth/verified-evidence.json for a safe home directory."""
    path = memory_path(home)
    return path.with_name(VERIFIED_EVIDENCE_FILE)


def _clean_evidence_ref(value):
    if isinstance(value, str) and _EVIDENCE_REF_RE.fullmatch(value):
        return value
    return None


def _kind_key(value):
    if not isinstance(value, str):
        return None
    return value.strip().casefold()


_ESCAPED_CONTROL_RE = re.compile(r"\\x[0-9a-fA-F]{2}")


def _verify_ci_key(value):
    """Normalize a raw or sanitized label for the verify-ci check."""
    if not isinstance(value, str):
        return None
    text = _ESCAPED_CONTROL_RE.sub("", value)
    text = "".join(
        ch for ch in text
        if not ch.isspace() and not unicodedata.category(ch).startswith("C")
    )
    return unicodedata.normalize("NFKC", text).casefold()


def _is_verify_ci_kind(value) -> bool:
    return _verify_ci_key(value) == "verify-ci"


_VERIFIED_TYPE_RE = re.compile(r"[a-z0-9]+([._-][a-z0-9]+)*\Z")
_VERIFIED_TYPE_MAX = 64


def _verified_type_refusal(value):
    """Return the rule that refuses a run type, or None when it is valid."""
    if not isinstance(value, str):
        return "type must be a string"
    if not value.isascii():
        return "type must be ASCII text"
    text = value.strip()
    if not text:
        return "type must not be empty"
    if len(text) > _VERIFIED_TYPE_MAX:
        return "type must be at most 64 characters after outer whitespace is stripped"
    if "\\" in text:
        return "type must not contain a backslash"
    if not _VERIFIED_TYPE_RE.fullmatch(text.lower()):
        return "type must use letters, digits, and single '.', '_' or '-' separators"
    if _is_verify_ci_kind(text):
        return "type must not be verify-ci"
    return None


def _verified_type_key(value):
    """Return the stripped type, or None when it may not be backed.

    Outer whitespace is stripped first, then the 64-character limit applies.
    Inner whitespace and separators are not changed. A valid type is
    returned stripped but otherwise unchanged so it is never cut or merged.
    """
    if _verified_type_refusal(value) is not None:
        return None
    return value.strip()


def _stored_type(value):
    """Return the outer-whitespace-stripped type text, otherwise empty."""
    return value.strip() if isinstance(value, str) else ""


def _load_verified_ledger(home=None) -> dict:
    """Load CLI-written backing receipts; return {} when missing or invalid."""
    try:
        path = verified_evidence_path(home)
    except (ValueError, OSError, TypeError):
        return {}
    try:
        base = path.parents[1]
        if session_resume._folder_status(base, path.parent) != "ok":
            return {}
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            return {}
        if info.st_mode & 0o077 or info.st_size > MAX_VERIFIED_EVIDENCE_BYTES:
            return {}
        status, raw = session_resume._read_bounded_file(path, MAX_VERIFIED_EVIDENCE_BYTES)
        if status != "ok" or raw is None:
            return {}
        data = json.loads(raw.decode("utf-8"))
    except (OSError, RuntimeError, ValueError, TypeError, UnicodeError, RecursionError):
        return {}
    if type(data) is not dict or data.get("version") != VERIFIED_EVIDENCE_VERSION:
        return {}
    receipts = data.get("receipts")
    if type(receipts) is not dict:
        return {}
    clean = {}
    for ref, entry in list(receipts.items())[:MAX_VERIFIED_RECEIPTS]:
        if _clean_evidence_ref(ref) is None or type(entry) is not dict:
            continue
        kind = entry.get("kind")
        type_name = _verified_type_key(entry.get("type"))
        if entry.get("id") != ref or entry.get("status") != runner.PASS_VERIFIED:
            continue
        if not isinstance(kind, str) or type_name is None:
            continue
        if _is_verify_ci_kind(kind):
            continue
        item = {
            "id": ref,
            "kind": _clean_text(kind, 30),
            "type": type_name,
            "status": runner.PASS_VERIFIED,
        }
        successes = entry.get("successes")
        if type(successes) is int and successes >= 0:
            item["successes"] = min(successes, 1_000_000)
        clean[ref] = item
    return clean


def _write_verified_ledger(home, receipts) -> bool:
    """Atomically write CLI-created backing receipts with owner-only mode."""
    try:
        path = verified_evidence_path(home)
        base = path.parents[1]
        if session_resume._folder_status(base, path.parent, create=True) != "ok":
            return False
        kept = list(receipts.items())[-MAX_VERIFIED_RECEIPTS:]
        encoded = json.dumps(
            {"version": VERIFIED_EVIDENCE_VERSION, "receipts": dict(kept)},
            indent=2, ensure_ascii=False, sort_keys=True,
        ) + "\n"
        raw = encoded.encode("utf-8")
        if len(raw) > MAX_VERIFIED_EVIDENCE_BYTES:
            return False
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                return False
        except FileNotFoundError:
            pass
        fd, tmp = tempfile.mkstemp(prefix=".verified-evidence-", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(encoded)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return True
    except (OSError, RuntimeError, ValueError, TypeError):
        return False


def _verify_ci_backing_ok(home, commit) -> bool:
    """Validate the verify-ci receipt for a commit; it never backs verified."""
    wanted = commit.strip().lower() if isinstance(commit, str) else ""
    if not re.fullmatch(r"[0-9a-f]{40}", wanted):
        return False
    try:
        path = ci_receipt_path(home)
        base = path.parents[1]
        if session_resume._folder_status(base, path.parent) != "ok":
            return False
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            return False
        if info.st_mode & 0o077 or info.st_size > MAX_CI_RECEIPT_BYTES:
            return False
        status, raw = session_resume._read_bounded_file(path, MAX_CI_RECEIPT_BYTES)
        if status != "ok" or raw is None:
            return False
        receipt = json.loads(raw.decode("utf-8"))
    except (OSError, RuntimeError, ValueError, TypeError, UnicodeError, RecursionError):
        return False
    if type(receipt) is not dict or not _is_verify_ci_kind(receipt.get("kind")):
        return False
    if not isinstance(receipt.get("status"), str) or not isinstance(receipt.get("evidence"), str):
        return False
    if not isinstance(receipt.get("workflow"), str) or not isinstance(receipt.get("verified"), bool):
        return False
    receipt_commit = receipt.get("commit")
    if not isinstance(receipt_commit, str) or receipt_commit.strip().lower() != wanted:
        return False
    # verify-ci reads only caller-supplied input, so no receipt can prove a pass.
    return runner.ci_receipt_verified(receipt)


def _run_verified_backed(ledger, ref, kind, type_name, home, commit,
                         *, raw_kind=None, raw_type=None) -> bool:
    entry = ledger.get(ref) if ref else None
    if not isinstance(entry, dict) or entry.get("status") != runner.PASS_VERIFIED:
        return False
    if _kind_key(kind) is None or _kind_key(entry.get("kind")) != _kind_key(kind):
        return False
    type_key = _verified_type_key(type_name)
    entry_type_key = _verified_type_key(entry.get("type"))
    # Only a plain-ASCII run type may back a verified run; verify-ci and
    # look-alike types never back a run under any kind.
    if type_key is None or entry_type_key is None or type_key != entry_type_key:
        return False
    if raw_type is not None and _verified_type_key(raw_type) is None:
        return False
    if _is_verify_ci_kind(kind) or _is_verify_ci_kind(raw_kind):
        return _verify_ci_backing_ok(home, commit)
    return True


def _skill_verified_backed(ledger, ref, name, successes) -> bool:
    if _is_verify_ci_kind(name):
        return False
    entry = ledger.get(ref) if ref else None
    if not isinstance(entry, dict) or entry.get("status") != runner.PASS_VERIFIED:
        return False
    if _is_verify_ci_kind(entry.get("kind")):
        return False
    name_key = _verified_type_key(name)
    entry_key = _verified_type_key(entry.get("type"))
    if name_key is None or entry_key is None or name_key != entry_key:
        return False
    return entry.get("successes") == successes


def _prepare_verified_ledger(state: dict, home=None):
    """Collect CLI-minted refs from state into the backing ledger."""
    ledger = _load_verified_ledger(home)
    changed = False
    runs = state.get("runs")
    if isinstance(runs, list):
        for item in runs:
            if type(item) is not dict or item.get("evidence") != runner.PASS_VERIFIED:
                continue
            ref = _clean_evidence_ref(item.get("evidence_ref"))
            raw_kind = item.get("kind")
            raw_type = item.get("type")
            kind = _clean_text(raw_kind, 30)
            type_name = _verified_type_key(raw_type)
            if (ref is None or _is_verify_ci_kind(raw_kind)
                    or type_name is None or not kind):
                continue
            existing = ledger.get(ref)
            if not isinstance(existing, dict):
                ledger[ref] = {
                    "id": ref, "kind": kind, "type": type_name,
                    "status": runner.PASS_VERIFIED,
                }
                changed = True
            elif _kind_key(existing.get("kind")) != _kind_key(kind) or existing.get("type") != type_name:
                continue
    skills = state.get("skills")
    if isinstance(skills, dict):
        for name, item in skills.items():
            if not isinstance(name, str) or type(item) is not dict:
                continue
            if item.get("evidence") != runner.PASS_VERIFIED:
                continue
            ref = _clean_evidence_ref(item.get("evidence_ref"))
            clean_name = _verified_type_key(name)
            successes = item.get("successes")
            if ref is None or clean_name is None or _is_verify_ci_kind(name):
                continue
            if type(successes) is not int or successes < 0:
                continue
            successes = min(successes, 1_000_000)
            existing = ledger.get(ref)
            if not isinstance(existing, dict) or existing.get("type") != clean_name:
                continue
            if _is_verify_ci_kind(existing.get("kind")):
                continue
            if existing.get("successes") != successes:
                ledger[ref]["successes"] = successes
                changed = True
    return ledger, changed


def _downgrades_present(data, home, ledger) -> bool:
    """Return True when the raw memory claims verified without valid backing."""
    if type(data) is not dict:
        return False
    runs = data.get("runs")
    if isinstance(runs, list):
        for item in runs[-MAX_RUNS:]:
            if type(item) is not dict:
                continue
            raw_evidence = item.get("evidence")
            evidence = (raw_evidence.strip() if isinstance(raw_evidence, str)
                        and raw_evidence.strip() else runner.PASS_UNVERIFIED)
            if evidence != runner.PASS_VERIFIED:
                continue
            kind = item.get("kind")
            task_type = item.get("type")
            if not isinstance(kind, str) or not isinstance(task_type, str):
                continue
            ref = _clean_evidence_ref(item.get("evidence_ref"))
            commit = item.get("commit")
            commit_text = commit.strip() if isinstance(commit, str) else ""
            if not _run_verified_backed(
                ledger, ref, _clean_text(kind, 30), task_type,
                home, commit_text, raw_kind=kind, raw_type=task_type,
            ):
                return True
    skills = data.get("skills")
    if isinstance(skills, dict):
        for name, item in list(skills.items())[:MAX_SKILLS]:
            if not isinstance(name, str) or type(item) is not dict:
                continue
            if item.get("evidence") != runner.PASS_VERIFIED:
                continue
            successes = item.get("successes")
            if type(successes) is not int or successes < 0:
                successes = 0
            successes = min(successes, 1_000_000)
            ref = _clean_evidence_ref(item.get("evidence_ref"))
            if not _skill_verified_backed(ledger, ref, name, successes):
                return True
    failures = data.get("failures")
    if isinstance(failures, dict):
        for name, item in list(failures.items())[:MAX_FAILURES]:
            if not isinstance(name, str) or type(item) is not dict:
                continue
            raw_evidence = item.get("evidence")
            evidence = (raw_evidence.strip() if isinstance(raw_evidence, str)
                        and raw_evidence.strip() else runner.PASS_UNVERIFIED)
            if evidence == runner.PASS_VERIFIED:
                return True
    return False


def _normalize_state(data, home=None, ledger=None) -> dict | None:
    if type(data) is not dict or data.get("version") != MEMORY_VERSION:
        return None
    if ledger is None:
        ledger = _load_verified_ledger(home) if home is not None else {}
    state = _empty_state()
    runs = data.get("runs")
    if isinstance(runs, list):
        for item in runs[-MAX_RUNS:]:
            if type(item) is not dict:
                continue
            kind = item.get("kind")
            task_type = item.get("type")
            if not isinstance(kind, str) or not isinstance(task_type, str):
                continue
            clean_kind = _clean_text(kind, 30)
            clean_type = _stored_type(task_type)
            passed = item.get("passed")
            raw_evidence = item.get("evidence")
            evidence = (raw_evidence.strip() if isinstance(raw_evidence, str)
                        and raw_evidence.strip() else runner.PASS_UNVERIFIED)
            status = _clean_text(item.get("status"), 60)
            ref = _clean_evidence_ref(item.get("evidence_ref"))
            commit = item.get("commit")
            commit_text = commit.strip() if isinstance(commit, str) else ""
            backed = (evidence == runner.PASS_VERIFIED
                      and _run_verified_backed(
                          ledger, ref, clean_kind, clean_type, home, commit_text,
                          raw_kind=kind, raw_type=task_type,
                      ))
            # A passed_verified label needs a CLI-written backing record.
            # A memory file edited by hand is downgraded to passed_unverified.
            if evidence == runner.PASS_VERIFIED and not backed:
                evidence = runner.PASS_UNVERIFIED
                if status == runner.PASS_VERIFIED:
                    status = runner.PASS_UNVERIFIED
            run = {
                "kind": clean_kind,
                "type": clean_type,
                "goal": _clean_text(item.get("goal"), MAX_GOAL_CHARS),
                "status": status,
                "evidence": evidence,
                "strategy": _clean_text(item.get("strategy"), 60),
                "tests": _clean_text(item.get("tests"), 60),
                "passed": bool(passed) and evidence == runner.PASS_VERIFIED and backed,
                "lesson": _clean_text(item.get("lesson"), MAX_LESSON_CHARS),
            }
            if backed and ref:
                run["evidence_ref"] = ref
            for extra_key, limit in (("run_id", 64), ("commit", 64),
                                     ("workflow", 120), ("conclusion", 40)):
                extra_value = item.get(extra_key)
                if isinstance(extra_value, bool) or extra_value is None:
                    continue
                if type(extra_value) is int:
                    run[extra_key] = extra_value
                elif isinstance(extra_value, str) and extra_value.strip():
                    run[extra_key] = _clean_text(extra_value, limit)
            state["runs"].append(run)
    skills = data.get("skills")
    if isinstance(skills, dict):
        for name, item in list(skills.items())[:MAX_SKILLS]:
            if not isinstance(name, str) or type(item) is not dict:
                continue
            clean_name = _stored_type(name)
            raw_evidence = item.get("evidence")
            evidence = (runner.PASS_VERIFIED
                        if raw_evidence == runner.PASS_VERIFIED
                        else runner.PASS_UNVERIFIED)
            successes = item.get("successes")
            if type(successes) is not int or successes < 0:
                successes = 0
            successes = min(successes, 1_000_000)
            ref = _clean_evidence_ref(item.get("evidence_ref"))
            backed = (evidence == runner.PASS_VERIFIED
                      and _skill_verified_backed(ledger, ref, clean_name, successes))
            # A skill or a promotion to known needs passed_verified evidence
            # backed by a CLI-written record; missing labels award nothing.
            if not backed:
                evidence = runner.PASS_UNVERIFIED
                successes = 0
            skill = {
                "successes": successes,
                "known": bool(backed and successes >= KNOWN_SKILL_THRESHOLD),
                "evidence": evidence,
                "last_success": (_clean_text(item.get("last_success"), MAX_GOAL_CHARS)
                                 if successes else ""),
            }
            if backed and ref:
                skill["evidence_ref"] = ref
            state["skills"][clean_name] = skill
    failures = data.get("failures")
    if isinstance(failures, dict):
        for name, item in list(failures.items())[:MAX_FAILURES]:
            if not isinstance(name, str) or type(item) is not dict:
                continue
            fail_key = _verified_type_key(name)
            if fail_key is None:
                continue
            count = item.get("count")
            if type(count) is not int or count < 0:
                count = 0
            raw_evidence = item.get("evidence")
            evidence = (raw_evidence.strip() if isinstance(raw_evidence, str)
                        and raw_evidence.strip() else runner.PASS_UNVERIFIED)
            # A failure record never carries a verified label.
            if evidence == runner.PASS_VERIFIED:
                evidence = runner.PASS_UNVERIFIED
            state["failures"][fail_key] = {
                "count": min(count, 1_000_000),
                "avoid_strategy": _clean_text(item.get("avoid_strategy"), 60) or None,
                "lesson": _clean_text(item.get("lesson"), MAX_LESSON_CHARS),
                "last_status": _clean_text(item.get("last_status"), 60),
                "evidence": evidence,
                "resolved": bool(item.get("resolved")),
            }
    return state


def load_memory(home=None) -> dict:
    """Load the small memory state; return empty state for absent/bad files."""
    try:
        path = memory_path(home)
    except (ValueError, OSError, TypeError):
        return _empty_state()
    try:
        base = path.parents[1]
        folder_status = session_resume._folder_status(base, path.parent)
        if folder_status != "ok":
            return _empty_state()
        status, raw = session_resume._read_bounded_file(path, MAX_MEMORY_BYTES)
        if status != "ok" or raw is None:
            return _empty_state()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, RuntimeError, ValueError, TypeError, UnicodeError, RecursionError):
        return _empty_state()
    ledger = _load_verified_ledger(home)
    normalized = _normalize_state(data, home=home, ledger=ledger)
    if normalized is None:
        return _empty_state()
    if _downgrades_present(data, home, ledger):
        try:
            save_memory(normalized, home)
        except (OSError, RuntimeError, ValueError, TypeError):
            pass
    return normalized


def save_memory(state: dict, home=None) -> bool:
    """Atomically write the bounded memory JSON with owner-only permissions."""
    if not isinstance(state, dict):
        return False
    try:
        path = memory_path(home)
    except (ValueError, OSError, TypeError):
        return False
    try:
        ledger, ledger_changed = _prepare_verified_ledger(state, home)
        clean = _normalize_state(state, home=home, ledger=ledger)
        if clean is None:
            return False
        base = path.parents[1]
        if session_resume._folder_status(base, path.parent, create=True) != "ok":
            return False
        if ledger_changed and not _write_verified_ledger(home, ledger):
            return False
        encoded = json.dumps(clean, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        raw = encoded.encode("utf-8")
        if len(raw) > MAX_MEMORY_BYTES:
            return False
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                return False
        except FileNotFoundError:
            pass
        fd, tmp = tempfile.mkstemp(prefix=".selfdev-", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(encoded)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return True
    except (OSError, RuntimeError, ValueError, TypeError):
        return False


def abstention_path(home=None) -> Path:
    """Return ~/.naroth/abstained-tasks.jsonl for a safe home directory."""
    base = session_resume._safe_home(home)
    if base is None:
        raise ValueError(
            "HOME must be an absolute directory other than / and outside any Git repository"
        )
    return base / ABSTAINED_DIR / ABSTAINED_FILE


def record_abstention(task, repo_root, files, reason, home=None) -> bool:
    """Append one sanitized abstention line; cap the bounded owner-only log."""
    signature = gap_discovery.normalize_abstention_task(task)
    if not signature:
        return False
    safe_files = gap_discovery.safe_repo_files(
        repo_root, files, limit=gap_discovery.MAX_ABSTAIN_FILES,
    )
    reason_code = re.sub(r"[^a-z0-9_-]+", "-", str(reason or "").strip().lower()).strip("-")
    reason_code = (reason_code or "unknown")[:40]
    entry = {
        "task": signature,
        "files": safe_files,
        "reason": reason_code,
        "day": time.strftime("%Y-%m-%d", time.gmtime()),
    }
    line = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    try:
        path = abstention_path(home)
        base = path.parents[1]
        if session_resume._folder_status(base, path.parent, create=True) != "ok":
            return False
        lines: list[str] = []
        status, raw = session_resume._read_bounded_file(path, gap_discovery.MAX_ABSTENTION_BYTES)
        if status == "ok" and raw:
            lines = raw.decode("utf-8", "replace").splitlines()
        elif status not in ("ok", "missing"):
            return False
        lines.append(line)
        lines = lines[-gap_discovery.MAX_ABSTENTION_LINES:]
        encoded = ("\n".join(lines) + "\n").encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=".abstained-", dir=str(path.parent))
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return True
    except (OSError, RuntimeError, ValueError, TypeError):
        return False


def classify_task_type(text: str, strategy: str | None = None) -> str:
    """Return a stable task type used to group lessons and skills."""
    if strategy and strategy in _STRATEGY_TYPES:
        return _STRATEGY_TYPES[strategy]
    value = " ".join(str(text or "").casefold().split())
    if re.search(r"\brename\b", value):
        return "rename-function"
    if re.search(r"\b(?:helper|extract|factor out)\b", value):
        return "add-helper"
    if re.search(r"\b(?:guard|divide|division|modulo|zero)\b", value):
        return "guard-branch"
    if re.search(r"\bimport\b", value):
        return "missing-import"
    if re.search(r"\bdefault\b", value):
        return "default-value"
    if re.search(r"\b(?:raise|exception|error type)\b", value):
        return "exception-type"
    if re.search(r"\b(?:branch|condition|when .* is|missing case)\b", value):
        return "guard-branch"
    if re.search(r"\b(?:argument|parameter|swap)\b", value):
        return "argument-handling"
    if re.search(r"\breturn\b", value) and not re.search(r"\b(?:test|tests)\b", value):
        return "explicit-return"
    if re.search(r"\b(?:run|start|execute)\b.*\btests?\b", value):
        return "tests"
    if re.search(
            r"\b(?:compute\w*|calculat\w*|sum|product|difference|quotient|average|mean|"
            r"double|twice|negat\w*|operator|expression|add|adds|adding|subtract\w*|"
            r"multipl\w*|divid\w*)\b|[+\-*/%]", value):
        return "expression-repair"
    return "unknown"


def _apply_outcome(state: dict, *, kind: str, task_type: str, strategy: str | None,
                   success: bool, status: str, goal: str, tests_status: str,
                   lesson: str, failure: bool = True,
                   evidence: str | None = None, extra: dict | None = None) -> None:
    label = (evidence.strip() if isinstance(evidence, str) and evidence.strip()
             else runner.PASS_UNVERIFIED)
    # A skill, a promotion to a known skill, and every derived ("descended")
    # record count only with passed_verified evidence. A missing label arrives
    # here as passed_unverified and can never count as success.
    success = bool(success and label == runner.PASS_VERIFIED)
    evidence_ref = os.urandom(16).hex() if success else None
    status_text = _clean_text(status, 60) or label
    run = {
        "kind": _clean_text(kind, 30),
        "type": _stored_type(task_type),
        "goal": _clean_text(goal, MAX_GOAL_CHARS),
        "status": status_text,
        "evidence": label,
        "strategy": _clean_text(strategy or "", 60),
        "tests": _clean_text(tests_status, 60),
        "passed": bool(success),
        "lesson": _clean_text(lesson, MAX_LESSON_CHARS) if not success else "",
    }
    if evidence_ref:
        run["evidence_ref"] = evidence_ref
    if isinstance(extra, dict):
        for extra_key, limit in (("run_id", 64), ("commit", 64),
                                 ("workflow", 120), ("conclusion", 40)):
            extra_value = extra.get(extra_key)
            if isinstance(extra_value, bool) or extra_value is None:
                continue
            if type(extra_value) is int:
                run[extra_key] = extra_value
            elif isinstance(extra_value, str) and extra_value.strip():
                run[extra_key] = _clean_text(extra_value, limit)
    state["runs"].append(run)
    state["runs"] = state["runs"][-MAX_RUNS:]
    name = _verified_type_key(run["type"])
    if success and name is not None:
        previous = state["skills"].get(name) if isinstance(state["skills"].get(name), dict) else {}
        prior = int(previous.get("successes", 0))
        if prior < 0 or previous.get("evidence") != runner.PASS_VERIFIED:
            prior = 0
        successes = prior + 1
        state["skills"][name] = {
            "successes": successes,
            "known": successes >= KNOWN_SKILL_THRESHOLD,
            "evidence": runner.PASS_VERIFIED,
            "last_success": run["goal"],
        }
        if evidence_ref:
            state["skills"][name]["evidence_ref"] = evidence_ref
        if len(state["skills"]) > MAX_SKILLS:
            drop = sorted(state["skills"].items(), key=lambda item: item[1].get("successes", 0))[0][0]
            state["skills"].pop(drop, None)
        failure = state["failures"].get(name)
        if isinstance(failure, dict):
            avoid = failure.get("avoid_strategy")
            if avoid and strategy and strategy != avoid:
                failure["resolved"] = True
    elif failure and name is not None:
        failure = state["failures"].get(name) if isinstance(state["failures"].get(name), dict) else {}
        avoid = strategy or failure.get("avoid_strategy")
        state["failures"][name] = {
            "count": int(failure.get("count", 0)) + 1,
            "avoid_strategy": _clean_text(avoid, 60) if avoid else None,
            "lesson": run["lesson"],
            "last_status": run["status"],
            "evidence": label,
            "resolved": False,
        }
        if len(state["failures"]) > MAX_FAILURES:
            drop = sorted(state["failures"].items(), key=lambda item: item[1].get("count", 0))[0][0]
            state["failures"].pop(drop, None)


def _lesson(task_type: str, status: str, strategy: str | None, error: str) -> str:
    subject = task_type or "task"
    why = _clean_text(error, 120)
    if status == "planner_failed" and not strategy:
        base = f"{subject} could not be planned; next time use a backup plan with a different strategy."
    elif strategy:
        base = f"{subject} failed with {strategy}; next time avoid {strategy} and try a different plan."
    else:
        base = f"{subject} failed with status {status}; next time try a different plan."
    return base + (f" Last error: {why}" if why else "")


def _reported_test_pass(phase: dict) -> bool:
    """Return True when a phase reports a real unittest pass with tests."""
    if not isinstance(phase, dict) or phase.get("status") not in runner.PASS_STATUSES:
        return False
    command = phase.get("command")
    if not isinstance(command, (list, tuple)) or not command:
        return False
    if not runner._is_unittest_command([str(part) for part in command]):
        return False
    counts = phase.get("unittest")
    if not isinstance(counts, dict):
        return False
    ran = counts.get("ran")
    if type(ran) is not int or ran < 1:
        return False
    for key in ("failures", "errors", "skipped"):
        value = counts.get(key, 0)
        if type(value) is not int or value != 0:
            return False
    return True


def _verified_test_pass(phase: dict) -> bool:
    """Return True only for a unittest pass carrying the passed_verified label."""
    return (
        isinstance(phase, dict)
        and runner.is_verified_evidence(phase)
        and _reported_test_pass(phase)
    )


def record_report(home, repo, goal: str, report: dict, kind: str | None = None) -> bool:
    """Record one real task or test-run report and update skills/lessons."""
    if not isinstance(report, dict):
        return False
    status = str(report.get("status") or "")
    if not status or status == "running":
        return False
    planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
    tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
    test_only = bool(report.get("test_only")) or planner.get("kind") == "test-run"
    chosen_kind = kind or ("test-run" if test_only else "task")
    strategy = planner.get("strategy")
    if strategy is not None:
        strategy = str(strategy)
    verified_report = runner.is_verified_evidence(report)
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    if test_only:
        task_type = "tests"
        phase = after or (tests.get("baseline") if isinstance(tests.get("baseline"), dict) else {})
        tests_status = str(phase.get("status") or "not_run")
        success = (
            verified_report and tests_status == runner.PASS_VERIFIED
            and _verified_test_pass(after)
        )
        strategy = strategy or "test-run"
    else:
        task_type = classify_task_type(goal, strategy)
        tests_status = str(after.get("status") or "not_run")
        success = (
            verified_report and tests_status == runner.PASS_VERIFIED
            and _verified_test_pass(after)
        )
    recorded_status = status
    if status == runner.PASS_VERIFIED and not (verified_report and _verified_test_pass(after)):
        # Missing evidence labels are treated as unverified.
        recorded_status = runner.PASS_UNVERIFIED
    if success:
        lesson = ""
    elif recorded_status == runner.PASS_UNVERIFIED:
        lesson = runner.IN_BAND_NO_SKILL_LINE
    elif recorded_status == "passed_untrusted":
        lesson = (
            f"{task_type} tests reported a pass, but the run is not verified; "
            "test code can forge an in-band proof, so do not count this as a verified pass."
        )
    elif recorded_status == runner.PASS_VERIFIED:
        lesson = (
            f"{task_type} was labelled passed_verified without a real verified unittest result; "
            "the run is not verified."
        )
    elif recorded_status == "passed":
        recorded_status = "tests_unverified"
        lesson = (
            f"{task_type} claimed a pass without real unittest output with at least one test; "
            "next time run a real unittest command."
        )
    else:
        lesson = _lesson(task_type, recorded_status, strategy, str(report.get("error") or ""))
    state = load_memory(home)
    _apply_outcome(
        state, kind=chosen_kind, task_type=task_type, strategy=strategy,
        success=success, status=recorded_status, goal=goal, tests_status=tests_status,
        lesson=lesson, evidence=recorded_status,
        failure=recorded_status not in ("passed_untrusted", runner.PASS_UNVERIFIED),
    )
    return save_memory(state, home)


_GOAL_REQUEST_VERBS = frozenset({
    "fix", "make", "change", "update", "modify", "repair", "correct", "ensure",
    "get", "have", "let", "help", "please", "rewrite", "implement", "set", "turn",
})
_GOAL_FILLER = frozenset({
    "to", "so", "that", "it", "please", "now", "from", "the", "a", "an", "of", "in",
})
_GOAL_WORDS = {
    "returns": "return", "returning": "return", "returned": "return",
    "computes": "compute", "computing": "compute", "computed": "compute",
    "calculate": "compute", "calculates": "compute", "calculating": "compute",
    "calculated": "compute",
}


def _goal_key(goal: str) -> str:
    """Normalize a goal so reworded prompts for the same change share a task."""
    text = str(goal or "").casefold().replace("()", " ")
    tokens = re.findall(r"[a-z0-9_]+", text)
    while tokens and tokens[0] in _GOAL_REQUEST_VERBS:
        tokens.pop(0)
    kept = []
    for token in tokens:
        if token in _GOAL_FILLER:
            continue
        kept.append(_GOAL_WORDS.get(token, token))
    return " ".join(sorted(kept))


def _hint_task_type(state: dict, goal: str, kind: str) -> str:
    """Use the recorded type for this goal so hints match recorded lessons."""
    if kind == "test-run":
        return "tests"
    wanted = _clean_text(goal, MAX_GOAL_CHARS).casefold()
    if wanted:
        for run in reversed(state.get("runs", [])):
            if not isinstance(run, dict) or run.get("kind") != "task":
                continue
            run_goal = _clean_text(run.get("goal"), MAX_GOAL_CHARS).casefold()
            run_type = run.get("type")
            if run_goal == wanted and isinstance(run_type, str) and run_type:
                return run_type
        wanted_key = _goal_key(goal)
        if wanted_key:
            for run in reversed(state.get("runs", [])):
                if not isinstance(run, dict) or run.get("kind") != "task":
                    continue
                run_type = run.get("type")
                if (isinstance(run_type, str) and run_type
                        and _goal_key(run.get("goal")) == wanted_key):
                    return run_type
    return classify_task_type(goal)


def plan_hint(home, goal: str, kind: str = "task") -> dict:
    """Return a memory hint for the next planner run of the same task type."""
    state = load_memory(home)
    task_type = _hint_task_type(state, goal, kind)
    failure = state["failures"].get(task_type)
    if isinstance(failure, dict) and not failure.get("resolved"):
        avoid = failure.get("avoid_strategy")
        hint = {
            "task_type": task_type,
            "lesson": failure.get("lesson") or "",
            "previous_status": failure.get("last_status") or "",
            "retry_floor": 0 if avoid else 1,
        }
        if avoid:
            hint["avoid_strategy"] = avoid
            hint["avoid_strategies"] = [avoid]
        return hint
    skill = state["skills"].get(task_type)
    if isinstance(skill, dict) and skill.get("successes", 0) >= KNOWN_SKILL_THRESHOLD:
        return {
            "task_type": task_type,
            "known_skill": True,
            "successes": skill["successes"],
            "lesson": f"Known skill from {skill['successes']} real passes.",
        }
    return {}


def record_self_check(home, outcome: dict, *, goal: str = "naroth self-check --run-tests") -> bool:
    """Record a real self-check test run; count the skill only on a real pass."""
    if not isinstance(outcome, dict):
        return False
    ran = outcome.get("ran")
    if type(ran) is not int or ran < 0:
        ran = 0
    reported_ok = bool(outcome.get("ok")) and ran > 0 and outcome.get("returncode") == 0
    raw_evidence = outcome.get("evidence")
    verified = (reported_ok and bool(outcome.get("verified"))
                and raw_evidence == runner.PASS_VERIFIED)
    status = (
        runner.PASS_VERIFIED if verified else runner.PASS_UNVERIFIED
        if reported_ok else "tests_failed"
    )
    if verified:
        lesson = ""
    elif reported_ok:
        lesson = runner.IN_BAND_NO_SKILL_LINE
    else:
        lesson = (
            f"self-check test run failed (exit {outcome.get('returncode')}, {ran} tests); "
            "next time inspect the failure before claiming a pass."
        )
    state = load_memory(home)
    _apply_outcome(
        state, kind="self-check", task_type="self-check", strategy="self-check-tests",
        success=verified, status=status, goal=goal, tests_status=status, lesson=lesson,
        failure=not reported_ok, evidence=status,
    )
    return save_memory(state, home)


def _clean_ci_receipt(receipt) -> dict | None:
    """Return one bounded verify-ci receipt carrying its evidence label."""
    if not isinstance(receipt, dict):
        return None
    verified = runner.ci_receipt_verified(receipt)
    raw_status = _clean_text(receipt.get("status") or "", 60)
    if verified:
        status = runner.PASS_VERIFIED
    elif raw_status == runner.PASS_VERIFIED:
        # A claimed verified receipt without a full verified label is unverified.
        status = runner.PASS_UNVERIFIED
    else:
        status = raw_status or "incomplete_tests"
    evidence = runner.PASS_VERIFIED if verified else status
    run_id = receipt.get("run_id")
    if isinstance(run_id, bool) or not isinstance(run_id, int):
        run_id = None
    refused = receipt.get("other_commit_runs_refused")
    if isinstance(refused, bool) or not isinstance(refused, int) or refused < 0:
        refused = 0
    head_refused = receipt.get("head_commit_runs_refused")
    if isinstance(head_refused, bool) or not isinstance(head_refused, int) or head_refused < 0:
        head_refused = 0
    return {
        "kind": "verify-ci",
        "status": status,
        "evidence": evidence,
        "verified": verified,
        "authenticated": False,
        "note": runner.CI_UNTRUSTED_NOTE,
        "commit": _clean_text(receipt.get("commit") or "", 64),
        "workflow": _clean_text(receipt.get("workflow") or "", 120),
        "run_id": run_id,
        "run_commit": _clean_text(receipt.get("run_commit") or "", 64),
        "run_status": _clean_text(receipt.get("run_status") or "", 40),
        "conclusion": _clean_text(receipt.get("conclusion") or "", 40),
        "other_commit_runs_refused": refused,
        "head_commit_runs_refused": head_refused,
        "reason": _clean_text(receipt.get("reason"), 240) if receipt.get("reason") else None,
    }


def ci_receipt_path(home=None) -> Path:
    """Return ~/Naroth/ci-verification.json for a safe home directory."""
    path = memory_path(home)
    return path.with_name(CI_RECEIPT_FILE)


def save_ci_receipt(home, receipt) -> bool:
    """Atomically save the latest bounded verify-ci receipt with owner-only mode."""
    clean = _clean_ci_receipt(receipt)
    if clean is None:
        return False
    try:
        path = ci_receipt_path(home)
        base = path.parents[1]
        if session_resume._folder_status(base, path.parent, create=True) != "ok":
            return False
        encoded = json.dumps(clean, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        raw = encoded.encode("utf-8")
        if len(raw) > MAX_CI_RECEIPT_BYTES:
            return False
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                return False
        except FileNotFoundError:
            pass
        fd, tmp = tempfile.mkstemp(prefix=".ci-receipt-", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(encoded)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return True
    except (OSError, RuntimeError, ValueError, TypeError):
        return False


def record_ci_verification(home, receipt, *, goal: str | None = None) -> bool:
    """Record one verify-ci receipt; caller-supplied CI evidence never awards a skill."""
    clean = _clean_ci_receipt(receipt)
    if clean is None:
        return False
    verified = clean["verified"]
    status = clean["status"]
    workflow = clean["workflow"]
    commit = clean["commit"]
    if not isinstance(goal, str) or not goal.strip():
        goal = "verify CI " + (workflow or "workflow") + " for " + (commit or "commit")
    if verified:
        lesson = ""
    elif status == runner.PASS_UNVERIFIED:
        lesson = runner.IN_BAND_NO_SKILL_LINE
    else:
        lesson = clean.get("reason") or ("CI verification ended with status " + status)
    state = load_memory(home)
    _apply_outcome(
        state, kind="verify-ci", task_type="verify-ci", strategy="github-actions",
        success=verified, status=status, goal=goal, tests_status=status, lesson=lesson,
        failure=not verified, evidence=clean["evidence"],
        extra={
            "run_id": clean.get("run_id"),
            "commit": commit,
            "workflow": workflow,
            "conclusion": clean.get("conclusion"),
        },
    )
    saved_memory = save_memory(state, home)
    saved_receipt = save_ci_receipt(home, clean)
    return bool(saved_memory and saved_receipt)


def _skill_lists(state: dict) -> tuple[list[str], list[str]]:
    known: list[str] = []
    pending: list[str] = []
    for name, item in sorted(state.get("skills", {}).items()):
        if not isinstance(item, dict):
            continue
        successes = item.get("successes", 0)
        if type(successes) is not int:
            continue
        if successes >= KNOWN_SKILL_THRESHOLD:
            known.append(f"{name} ({successes} passes)")
        elif successes > 0:
            pending.append(f"{name} ({successes}/{KNOWN_SKILL_THRESHOLD} passes)")
    return known, pending


def _lesson_lines(state: dict) -> list[str]:
    lines: list[str] = []
    for name, item in sorted(state.get("failures", {}).items()):
        if not isinstance(item, dict):
            continue
        lesson = _clean_text(item.get("lesson"), MAX_LESSON_CHARS)
        if lesson:
            state_text = "resolved" if item.get("resolved") else "active"
            lines.append(f"{name} [{state_text}]: {lesson}")
    return lines[:5]


def _inspect_code(naroth_dir: Path, *, called_pairs=None) -> dict:
    package_dir = naroth_dir / "naroth_cli"
    test_file = naroth_dir / "tests" / "test_naroth_cli.py"
    modules: list[Path] = []
    code_lines = 0
    defined: list[tuple[str, str]] = []
    parse_errors: list[str] = []
    for path in sorted(package_dir.glob("*.py")):
        try:
            info = path.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(info.st_mode) or path.is_symlink():
            continue
        text = _safe_read(path)
        if text is None:
            parse_errors.append(f"{path.name}: unreadable source")
            continue
        modules.append(path)
        code_lines += len(text.splitlines())
        try:
            tree = ast.parse(text, filename=path.name)
        except (SyntaxError, ValueError, RecursionError) as exc:
            parse_errors.append(f"{path.name}: {type(exc).__name__}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("__"):
                defined.append((path.name, node.name))
    test_text = _safe_read(test_file) if test_file.is_file() else None
    test_lines = len(test_text.splitlines()) if test_text is not None else 0
    test_cases = 0
    test_parse_error = False
    test_tree = None
    if test_text is not None:
        try:
            test_tree = ast.parse(test_text, filename=test_file.name)
            test_cases = sum(
                1 for node in ast.walk(test_tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            )
        except (SyntaxError, ValueError, RecursionError):
            test_parse_error = True
    untested: list[str] = []
    call_sites = None
    if test_text is not None:
        if called_pairs is None:
            resolved_pairs = None
            try:
                parsed = (
                    (test_file, test_text, test_tree)
                    if test_tree is not None else None
                )
                resolved_pairs, resolved_sites = symbol_graph.gap_data(
                    naroth_dir, parsed_test=parsed,
                )
                call_sites = list(resolved_sites)
            except Exception:
                resolved_pairs = None
                call_sites = None
            if resolved_pairs is None:
                if test_tree is not None:
                    resolved_pairs = gap_discovery.called_functions(
                        naroth_dir, own_file=test_file, own_tree=test_tree,
                    )
                else:
                    resolved_pairs = gap_discovery.called_functions(naroth_dir)
            called_pairs = resolved_pairs
        called_set = set(called_pairs or ())
        for module_name, function_name in defined:
            stem = module_name[:-3] if module_name.endswith(".py") else module_name
            if (stem, function_name) not in called_set:
                label = f"{module_name}.{function_name}"
                if label not in untested:
                    untested.append(label)
    return {
        "module_count": len(modules),
        "code_lines": code_lines,
        "test_file": test_file,
        "test_file_exists": test_text is not None,
        "test_lines": test_lines,
        "test_cases": test_cases,
        "parse_errors": parse_errors,
        "test_parse_error": test_parse_error,
        "untested": untested,
        "test_tree": test_tree,
        "test_text": test_text,
        "called_pairs": set(called_pairs or ()),
        "call_sites": call_sites,
    }


def _safe_read(path: Path) -> str | None:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or path.is_symlink() or info.st_size > 2 * 1024 * 1024:  # test_naroth_cli.py grew past 1MB; real source file
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw:
        return None
    return raw.decode("utf-8", "replace")


def _run_own_tests(naroth_dir: Path, test_file: Path) -> dict:
    """Run the own test file through the unittest runner with source-count checks.

    The result is in-band unless the receipt itself carries ``passed_verified``;
    a direct host run is never proof that the test code ran.
    """
    started = time.monotonic()
    try:
        rel = Path(test_file).resolve().relative_to(Path(naroth_dir).resolve()).with_suffix("")
        parts = list(rel.parts)
        if not parts or not all(part.isidentifier() for part in parts):
            raise ValueError("test file is outside the package or not a Python module")
        module_name = ".".join(parts)
    except (OSError, RuntimeError, ValueError):
        return {
            "ok": False, "verified": False,
            "status": "tests_failed", "evidence": "tests_failed",
            "ran": 0, "returncode": 1, "seconds": time.monotonic() - started,
            "summary": "could not resolve the own test module",
        }
    argv = [sys.executable, "-B", "-m", "unittest", "-q", module_name]
    selection = {
        "name": "direct-unsandboxed", "sandbox": "none",
        "docker": {"available": False, "image": "", "image_id": None,
                   "reason": "self-check runs Naroth's own tests directly"},
        "reason": "self-check: direct host run of Naroth's own tests",
        "full_access": False, "root_requested": False,
        "run_as_root": bool(os.geteuid() == 0), "euid": os.geteuid(),
    }
    try:
        with tempfile.TemporaryDirectory(prefix="naroth-selfcheck-") as run_dir:
            receipt = runner.run_test_command(
                argv=argv, work=Path(naroth_dir), run_dir=Path(run_dir),
                selection=selection, timeout=1200, phase="self-check",
                run_id=os.urandom(8).hex(), require_test_evidence=True,
            )
    except (OSError, ValueError, RuntimeError, TypeError, subprocess.SubprocessError) as exc:
        return {
            "ok": False, "verified": False,
            "status": "tests_failed", "evidence": "tests_failed",
            "ran": 0, "returncode": 1, "seconds": time.monotonic() - started,
            "summary": "could not run own tests: " + _clean_text(exc, 140),
        }
    counts = receipt.get("unittest") if isinstance(receipt.get("unittest"), dict) else {}
    ran = counts.get("ran")
    if type(ran) is not int or ran < 0:
        ran = 0
    returncode = receipt.get("exit_code")
    if type(returncode) is not int:
        returncode = 1
    verified = _verified_test_pass(receipt)
    ok = _reported_test_pass(receipt) and ran > 0
    summary = f"Ran {ran} test(s), exit {returncode}"
    if not ok:
        failed = re.search(r"(?m)^FAILED \(([^)]*)\)", str(receipt.get("output") or ""))
        if failed:
            summary += f", {failed.group(1)}"
        elif receipt.get("reason"):
            summary += ", " + _clean_text(receipt.get("reason"), 140)
        else:
            summary += ", " + _clean_text(receipt.get("status") or "test run failed", 140)
    elif not verified:
        summary += ", " + runner.IN_BAND_NO_SKILL_LINE
    label = (runner.PASS_VERIFIED if verified else runner.PASS_UNVERIFIED
             if ok else "tests_failed")
    return {
        "ok": bool(ok), "verified": bool(verified),
        "status": label, "evidence": label,
        "ran": ran, "returncode": returncode,
        "seconds": time.monotonic() - started, "summary": summary,
    }


KNOWN_GAPS = (
    {
        "id": "repo-clip-nonpositive-limit",
        "file": "naroth_cli/repo.py",
        "description": (
            "repo.clip(text, n) returns the whole text plus a truncation marker for "
            "n <= 0 and n == 1 because text[-0:] is the whole string."
        ),
        "goal": (
            "Fix repo.clip so a limit of zero or less returns an empty string and a "
            "limit of one returns only the first character."
        ),
        "strategy": "selfdev-clip-boundary-guard",
        "mode": "plan",
    },
    {
        "id": "theme-fg-operator-regression",
        "file": "naroth_cli/theme.py",
        "description": (
            "theme._fg uses '-' instead of '+' when it combines the bright prefix "
            "and the truecolor escape sequence."
        ),
        "goal": "Fix theme._fg so it combines the prefix and truecolor escape sequence.",
        "strategy": "example-repair",
        "mode": "task",
    },
)


def _clip_gap_probe(base: Path) -> tuple[bool, str]:
    """Run the real repo.clip from this checkout on bounded inputs."""
    program = (
        "import json, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from naroth_cli.repo import clip\n"
        "values = [clip('abcdef', 0), clip('abcdef', 1), clip('abcdef', 3), clip('abcdef', 10)]\n"
        "print(json.dumps(values))\n"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-B", "-c", program, str(base)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return False, "could not run the clip probe: " + _clean_text(exc, 120)
    if proc.returncode != 0:
        return False, "could not import the checkout's repo.py"
    try:
        values = json.loads((proc.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError, TypeError):
        return False, "the clip probe gave no JSON result"
    expected = ["", "a", "a\n[output truncated]\nef", "abcdef"]
    if values == expected:
        return False, "repo.clip behaves as expected"
    return True, "repo.clip returned unexpected bounded values: " + _clean_text(values, 120)


def _theme_fg_gap_probe(base: Path) -> tuple[bool, str]:
    """Verify the known theme._fg operator regression from the real source."""
    text = _safe_read(base / "naroth_cli" / "theme.py")
    if text is None:
        return False, "theme.py is unreadable"
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return False, "theme.py has a syntax error"
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_fg":
            source = ast.get_source_segment(text, node) or ""
            if re.search(r"return\s+prefix\s*-\s*f", source):
                return True, "theme._fg subtracts the truecolor string from prefix"
            return False, "theme._fg uses a valid combination"
    return False, "theme._fg was not found"


_KNOWN_GAP_PROBES = {
    "repo-clip-nonpositive-limit": _clip_gap_probe,
    "theme-fg-operator-regression": _theme_fg_gap_probe,
}


def _open_known_gaps(base: Path) -> list[dict]:
    """Return open gaps from the fixed verified list for this Naroth checkout."""
    opened: list[dict] = []
    for gap in KNOWN_GAPS:
        probe = _KNOWN_GAP_PROBES.get(gap["id"])
        if not callable(probe):
            continue
        try:
            is_open, detail = probe(base)
        except Exception as exc:  # keep self-check free of raw tracebacks
            is_open, detail = False, "probe failed: " + _clean_text(exc, 120)
        if is_open:
            item = dict(gap)
            item["detail"] = _clean_text(detail, 160)
            opened.append(item)
    return opened


class GapQueue(list):
    """Open gaps plus the blocked gaps that were skipped from the queue."""

    def __init__(self):
        super().__init__()
        self.blocked = []


def _remember_gap(queue: GapQueue, seen: set, home, gap) -> None:
    if not isinstance(gap, dict):
        return
    gap_id = gap.get("id")
    if not isinstance(gap_id, str) or not gap_id or gap_id in seen:
        return
    avoid = _gap_blocked_strategy(home, gap)
    if avoid:
        queue.blocked.append((gap, avoid))
        return
    seen.add(gap_id)
    queue.append(gap)


def dynamic_gaps(base, home=None, *, called_pairs=None, graph=None,
                 inspect_result=None) -> GapQueue:
    """Build the open gap queue from fixed and live deterministic sources."""
    base = Path(base)
    repo_root = base.parent
    queue = GapQueue()
    seen: set = set()
    try:
        static_gaps = _open_known_gaps(base)
    except Exception:
        static_gaps = []
    for gap in static_gaps:
        _remember_gap(queue, seen, home, _gap_with_callers(gap, graph))
    try:
        test_output, work = gap_discovery.live_test_source(base, repo_root)
    except Exception:
        test_output, work = "", repo_root
    try:
        for gap in gap_discovery.mine_failing_tests(test_output, repo_root, work):
            _remember_gap(queue, seen, home, _gap_with_callers(gap, graph))
    except Exception:
        pass
    try:
        if inspect_result is None:
            inspect_result = _inspect_code(base, called_pairs=called_pairs)
        for gap in gap_discovery.scan_untested_functions(inspect_result, repo_root):
            _remember_gap(queue, seen, home, _gap_with_callers(gap, graph))
    except Exception:
        pass
    try:
        abstain_path = abstention_path(home)
    except (ValueError, OSError, TypeError):
        abstain_path = None
    if abstain_path is not None:
        try:
            for gap in gap_discovery.harvest_abstentions(abstain_path):
                _remember_gap(queue, seen, home, _gap_with_callers(gap, graph))
        except Exception:
            pass
    return queue


def _relative_base(base: Path, repo_root: Path) -> str:
    try:
        rel = base.resolve().relative_to(repo_root.resolve()).as_posix()
    except (OSError, RuntimeError, ValueError):
        return ""
    return "" if rel == "." else rel


def _clip_gap_edits(base: Path, repo_root: Path) -> list[dict] | None:
    rel_base = _relative_base(base, repo_root)
    rel_file = (rel_base + "/" if rel_base else "") + "naroth_cli/repo.py"
    old = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    return text if len(text) <= n else text[: n // 2] + \"\\n[output truncated]\\n\" + text[-n // 2 :]\n"
    )
    new = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    if n <= 0:\n"
        "        return \"\"\n"
        "    if len(text) <= n:\n"
        "        return text\n"
        "    half = n // 2\n"
        "    if half <= 0:\n"
        "        return text[:n]\n"
        "    return text[:half] + \"\\n[output truncated]\\n\" + text[-n // 2:]\n"
    )
    try:
        text = (repo_root / rel_file).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    if text.count(old) != 1:
        return None
    return [{"path": rel_file, "old": old, "new": new}]


def _report_real_pass(report: dict) -> bool:
    """Return True when the report shows a unittest pass, verified or unverified."""
    if not isinstance(report, dict) or report.get("status") not in runner.PASS_STATUSES:
        return False
    tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    return _reported_test_pass(after)


def _report_verified_pass(report: dict) -> bool:
    """Return True only when the report carries the passed_verified label."""
    if not isinstance(report, dict) or not runner.is_verified_evidence(report):
        return False
    tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    return _verified_test_pass(after)


_KNOWN_GAP_TARGETS = {
    "repo-clip-nonpositive-limit": ("repo", "clip"),
    "theme-fg-operator-regression": ("theme", "_fg"),
}


def _gap_function_target(gap, gap_key=None):
    """Return the (module, function) pair a gap targets, or None."""
    if not isinstance(gap, dict):
        return None
    function = gap.get("function_name")
    if (gap.get("source") == "untested" and isinstance(function, str)
            and isinstance(gap.get("file"), str) and function):
        stem = Path(gap["file"]).stem
        if stem:
            return stem, function
    if isinstance(gap_key, str) and gap_key in _KNOWN_GAP_TARGETS:
        return _KNOWN_GAP_TARGETS[gap_key]
    module = gap.get("module")
    if isinstance(module, str) and isinstance(function, str) and module and function:
        return module, function
    return None


def _gap_with_callers(gap, graph):
    """Attach who_calls callers from the run's graph to a gap copy."""
    if graph is None or not isinstance(gap, dict):
        return gap
    raw_id = gap.get("id")
    gap_key = _verified_type_key(raw_id)
    if gap_key is None:
        gap_key = gap_discovery.dynamic_gap_key(raw_id)
    target = _gap_function_target(gap, gap_key)
    if target is None:
        return gap
    item = dict(gap)
    item["callers"] = graph.who_calls(target[0], target[1])
    return item


def _call_count_gate(base, callers, target) -> tuple[bool, str]:
    """Run every caller test, then return (still_open, detail).

    Every caller test runs in its own unittest process; only a hard error can
    stop the run early.  A gap closes when any caller test passes with a
    counted call to the target.  A caller that fails, or that passes without a
    counted call, is ignored and reported with its reason; it does not keep
    the gap open by itself and it never closes the gap.  The detail names every
    caller: a counted pass, an ignored caller with its reason, or a caller not
    reached because a hard error stopped the run.  The gap stays open when no
    caller passes with a counted call.
    """
    module, function = target
    targets = [caller for caller in callers if isinstance(caller, str) and caller]
    if not targets:
        return True, "no unittest caller was found"
    counted_passes: list[str] = []
    ignored: list[str] = []
    for index, caller in enumerate(targets):
        try:
            passed, output = gap_discovery._run_unittest_targets(base, [caller])
            if not passed:
                clean = gap_discovery._ANSI_RE.sub("", str(output or ""))
                headers = [
                    line.strip() for line in clean.splitlines()
                    if gap_discovery._HEADER_RE.match(line)
                ]
                detail = gap_discovery._clean_text(
                    headers[0] if headers else clean, 160,
                )
                ignored.append(
                    f"{caller} ignored: did not pass"
                    + (": " + detail if detail else "")
                )
                continue
            counted, count_error = gap_discovery._run_unittest_count(
                base, [caller], module, function,
            )
            if counted is None:
                ignored.append(
                    f"{caller} ignored: the call-count check did not confirm the call"
                    + (": " + count_error if count_error else "")
                )
                continue
            if counted["error"]:
                ignored.append(
                    f"{caller} ignored: the call-count wrapper could not replace "
                    "the target: " + counted["error"]
                )
                continue
            if not counted["ok"] or counted["ran"] < 1:
                ignored.append(
                    f"{caller} ignored: did not pass with the call-count wrapper"
                )
                continue
            count = counted["count"]
            if count < 1:
                ignored.append(
                    f"{caller} ignored: the call-count wrapper saw no call to {function}"
                )
                continue
            counted_passes.append(
                f"{function} is called by {caller} and the test passes with {count} "
                f"counted call{'s' if count != 1 else ''}"
            )
        except Exception as exc:
            hard = gap_discovery._clean_text(exc, 120)
            ignored.append(
                f"{caller} ignored: hard error: " + (hard or type(exc).__name__)
            )
            for rest in targets[index + 1:]:
                ignored.append(
                    f"{rest} not reached: hard error stopped the call-count run"
                )
            break
    detail = "; ".join(counted_passes + ignored)
    if counted_passes:
        return False, detail
    if ignored:
        return True, detail
    return True, f"{function} call-count check found no counted call"


def skills_library_path(home, naroth_dir) -> Path:
    """Return the owner-only skill library path for one repository."""
    base = memory_path(home).parent
    try:
        root = str((Path(naroth_dir).resolve().parent))
    except (OSError, RuntimeError, ValueError):
        root = str(Path(naroth_dir).parent)
    digest = hashlib.sha256(root.encode("utf-8", "replace")).hexdigest()[:16]
    return base / "skills" / (digest + ".json")


def _open_skill_library(base, home):
    try:
        path = skills_library_path(home, base)
    except (OSError, RuntimeError, ValueError, TypeError):
        path = None
    return skills.SkillLibrary(path)


def _record_run_skills(library, report, apply_info) -> list[dict]:
    """Record source-change skills only for an applied run with real source changes."""
    if not isinstance(apply_info, dict) or apply_info.get("status") != "applied":
        return []
    return library.record(report)


def _gap_blocked_strategy(home, gap: dict) -> str | None:
    state = load_memory(home)
    raw_id = gap.get("id") if isinstance(gap, dict) else None
    gap_key = _verified_type_key(raw_id)
    if gap_key is None and isinstance(raw_id, str) and ":" in raw_id:
        gap_key = gap_discovery.dynamic_gap_key(raw_id)
    failure = state.get("failures", {}).get(gap_key) if gap_key else None
    if not isinstance(failure, dict) or failure.get("resolved"):
        return None
    avoid = failure.get("avoid_strategy")
    if isinstance(avoid, str) and avoid and avoid == gap.get("strategy"):
        return avoid
    return None


class _RecordRefusal(dict):
    """Falsy mapping that explains why a record attempt was refused."""

    def __bool__(self) -> bool:
        return False


def _gap_id_refusal(raw, step: str) -> dict:
    """Return one coded invalid_gap_id reason with step, raw value and rule."""
    rule = _verified_type_refusal(raw) or "gap id must be a valid run type"
    return {
        "status": "error", "error": "invalid_gap_id", "step": step,
        "raw": raw, "rule": rule,
    }


def record_self_develop(home, gap: dict, strategy: str, status: str,
                        success: bool, error: str = "", *, report: dict | None = None):
    """Record one self-development attempt; a skill grows only on a real verified pass."""
    tests = report.get("tests") if isinstance(report, dict) and isinstance(report.get("tests"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    tests_status = str(after.get("status") or "not_run")
    raw_gap_id = gap.get("id") if isinstance(gap, dict) else None
    gap_id = _verified_type_key(raw_gap_id)
    if gap_id is None:
        # Refuse an invalid or over-long gap id; never shorten it into a key.
        return _RecordRefusal(_gap_id_refusal(raw_gap_id, "record_self_develop"))
    goal = _clean_text(gap.get("goal"), MAX_GOAL_CHARS)
    safe_strategy = _clean_text(strategy or "known-gap-fix", 60)
    verified = _report_verified_pass(report) if isinstance(report, dict) else False
    reported = _report_real_pass(report) if isinstance(report, dict) else False
    skill_success = bool(success and verified)
    recorded_status = _clean_text(status, 60) or "error"
    if recorded_status == runner.PASS_VERIFIED and not verified:
        # Missing evidence labels are treated as unverified.
        recorded_status = runner.PASS_UNVERIFIED
    if skill_success:
        evidence = runner.PASS_VERIFIED
        lesson = ""
    elif success or reported or recorded_status == runner.PASS_UNVERIFIED:
        evidence = runner.PASS_UNVERIFIED
        if recorded_status == runner.PASS_VERIFIED:
            recorded_status = runner.PASS_UNVERIFIED
        lesson = runner.IN_BAND_NO_SKILL_LINE
    else:
        evidence = recorded_status
        lesson = (
            f"{gap_id} fix with {safe_strategy} did not pass; next time avoid "
            f"{safe_strategy} and try a different plan."
        )
        reason = _clean_text(error, 120)
        if reason:
            lesson += " Last error: " + reason
    state = load_memory(home)
    _apply_outcome(
        state, kind="self-develop", task_type=gap_id, strategy=safe_strategy,
        success=skill_success, status=recorded_status,
        goal=goal, tests_status=tests_status, lesson=lesson, evidence=evidence,
        failure=not (success or recorded_status == runner.PASS_UNVERIFIED),
    )
    return save_memory(state, home)


def _receipt_gap_record(gap: dict, target, callers, is_open: bool, detail: str) -> dict:
    """Return one stable gap record for a self-development receipt."""
    record = {
        "id": gap.get("id") if isinstance(gap, dict) else "",
        "source": gap.get("source") if isinstance(gap, dict) and isinstance(gap.get("source"), str) else "",
        "description": _clean_text(gap.get("description") if isinstance(gap, dict) else "", 400),
        "goal": _clean_text(gap.get("goal") if isinstance(gap, dict) else "", MAX_GOAL_CHARS),
        "strategy": _clean_text(gap.get("strategy") if isinstance(gap, dict) else "", 60),
        "file": _clean_text(gap.get("file") if isinstance(gap, dict) else "", 300),
        "function_name": _clean_text(gap.get("function_name") if isinstance(gap, dict) else "", 120),
        "target": list(target) if target else [],
        "callers": list(callers),
        "open": bool(is_open),
        "probe_detail": _clean_text(detail, 300),
    }
    return record


def _attempt_known_gap(base: Path, repo_root: Path, home, gap: dict, level: str,
                       *, allow_tests: bool = True, known_ids: list[str] | None = None,
                       graph=None, library=None) -> dict:
    from . import core  # local import avoids a module import cycle
    if library is None:
        library = _open_skill_library(base, home)
    raw_gap_id = gap.get("id") if isinstance(gap, dict) else None
    gap_key = _verified_type_key(raw_gap_id)
    record_gap = gap
    if gap_key is None and isinstance(gap, dict) and callable(gap.get("probe")):
        gap_key = gap_discovery.dynamic_gap_key(raw_gap_id)
        if gap_key is not None:
            record_gap = dict(gap)
            record_gap["id"] = gap_key
    if gap_key is None:
        refusal = _gap_id_refusal(raw_gap_id, "_attempt_known_gap")
        return {
            "status": "error", "evidence": "error", "level": level,
            "gap": raw_gap_id,
            "gap_description": gap.get("description") if isinstance(gap, dict) else None,
            "goal": gap.get("goal") if isinstance(gap, dict) else None,
            "strategy": None, "real_pass": False, "gap_closed": False,
            "applied": False, "tests_status": "not_run", "changed_files": [],
            "report_status": "error", "error": "invalid_gap_id",
            "step": refusal["step"], "raw": refusal["raw"], "rule": refusal["rule"],
            "known_gaps": list(known_ids or []),
            "skills": library.skills, "recorded_skills": [],
        }
    target = _gap_function_target(gap, gap_key)
    callers = []
    if graph is not None and target is not None:
        callers = graph.who_calls(target[0], target[1])
    probe = gap.get("probe") if callable(gap.get("probe")) else _KNOWN_GAP_PROBES.get(gap_key)
    existing_detail = gap.get("detail") if isinstance(gap, dict) else None
    if isinstance(existing_detail, str) and existing_detail.strip():
        before_open, before_detail = True, existing_detail
    else:
        before_open, before_detail = (
            True,
            "gap was open before the fix: "
            + str(gap.get("goal") or gap.get("id") or "gap"),
        )
    gap_before_record = _receipt_gap_record(
        gap, target, callers, before_open, before_detail,
    )
    report = None
    strategy = str(gap.get("strategy") or "known-gap-fix")
    error = ""
    try:
        if gap.get("mode") == "task" or (callable(gap.get("probe")) and gap.get("mode") != "plan"):
            report = core.run_task(
                repo_root, task=gap["goal"], allow_tests=bool(allow_tests),
                level="MAX", apply_patch=True, full_access=False, root=False,
                callers=list(callers),
            )
        else:
            edits = (_clip_gap_edits(base, repo_root)
                     if gap_key == "repo-clip-nonpositive-limit" else None)
            if not edits:
                raise ValueError("could not build the fixed known-gap plan against this checkout")
            with tempfile.TemporaryDirectory(prefix="naroth-selfdev-") as tmp:
                plan_path = Path(tmp) / "gap-plan.json"
                plan_path.write_text(
                    json.dumps({"goal": gap["goal"], "edits": edits}, indent=2) + "\n",
                    encoding="utf-8",
                )
                report = core.run_task(
                    repo_root, task_file=plan_path, allow_tests=bool(allow_tests),
                    level="MAX", apply_patch=True, full_access=False, root=False,
                    callers=list(callers),
                )
    except Exception as exc:  # keep the loop free of raw tracebacks
        error = _clean_text(exc, 200)
    if not isinstance(report, dict):
        error = error or "the self-development task returned no report"
        record_self_develop(home, record_gap, strategy, "error", False, error)
        return {
            "status": "error", "evidence": "error", "level": level, "gap": gap.get("id"),
            "gap_description": gap.get("description"), "goal": gap.get("goal"),
            "strategy": strategy, "real_pass": False, "gap_closed": False,
            "applied": False, "tests_status": "not_run", "changed_files": [],
            "report_status": "error",             "error": error or None, "known_gaps": [],
            "callers": list(callers), "probe_detail": None, "call_count_detail": None,
            "run_id": None, "report_path": None, "gap_target": list(target) if target else None,
            "gap_before": gap_before_record, "gap_after": None,
            "skills": library.skills, "recorded_skills": [],
        }
    planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
    actual_strategy = planner.get("strategy")
    if isinstance(actual_strategy, str) and actual_strategy:
        strategy = actual_strategy
    if callable(probe):
        try:
            still_open, detail = probe(base)
        except Exception as exc:
            still_open, detail = True, "probe failed: " + _clean_text(exc, 120)
    else:
        still_open, detail = True, "no probe for this gap"
    gap_after_record = _receipt_gap_record(
        gap, target, callers, still_open, detail,
    )
    call_count_detail = ""
    call_count_open = False
    if callers and target is not None:
        try:
            call_count_open, call_count_detail = _call_count_gate(base, callers, target)
        except Exception as exc:
            call_count_open = True
            call_count_detail = "call-count probe failed: " + _clean_text(exc, 120)
    gap_closed = (not still_open) and not call_count_open
    real_pass = _report_real_pass(report)
    verified_pass = _report_verified_pass(report)
    success = bool(real_pass and gap_closed)
    report_status = str(report.get("status") or "unknown")
    if success and verified_pass:
        final_status = runner.PASS_VERIFIED
        error = ""
    elif success:
        final_status = runner.PASS_UNVERIFIED
        error = runner.IN_BAND_NO_SKILL_LINE
    elif real_pass and not gap_closed:
        final_status = "gap_remains"
        remain = call_count_detail if call_count_open else str(detail)
        error = "tests passed but the known gap is still detected: " + str(remain)
    else:
        final_status = report_status
        remain = call_count_detail if call_count_open and not still_open else str(detail or "")
        error = str(report.get("error") or "") or str(remain)
    record_self_develop(home, record_gap, strategy, final_status, success, error, report=report)
    tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    apply_info = report.get("apply") if isinstance(report.get("apply"), dict) else {}
    recorded = _record_run_skills(library, report, apply_info)
    return {
        "status": final_status, "evidence": final_status, "level": level, "gap": gap.get("id"),
        "gap_description": gap.get("description"), "goal": gap.get("goal"),
        "strategy": strategy, "real_pass": bool(real_pass),
        "gap_closed": bool(gap_closed),
        "applied": apply_info.get("status") == "applied",
        "tests_status": str(after.get("status") or "not_run"),
        "changed_files": list(report.get("changed_files") or []),
        "report_status": report_status,
        "error": _clean_text(error, 240) if error else None,
        "known_gaps": list(known_ids or []),
        "callers": list(callers),
        "probe_detail": _clean_text(detail, 240) if detail else None,
        "call_count_detail": _clean_text(call_count_detail, 600) if call_count_detail else None,
        "run_id": report.get("run_id") if isinstance(report.get("run_id"), str) else None,
        "report_path": ((report.get("artifacts") or {}).get("report")
                        if isinstance(report.get("artifacts"), dict) else None),
        "gap_target": list(target) if target else None,
        "gap_before": gap_before_record,
        "gap_after": gap_after_record,
        "skills": library.skills,
        "recorded_skills": list(recorded),
    }


def self_develop(*, naroth_dir=None, home=None, level: str = "Smart",
                 allow_tests: bool = True) -> dict:
    """Find one open known gap, plan and apply a real fix, run real tests, record honestly."""
    base = Path(naroth_dir) if naroth_dir is not None else Path(__file__).resolve().parent.parent
    repo_root = base.parent
    chosen = levels.get_level(level).name if level in levels.LEVEL_NAMES else "Smart"
    # Repair any hand-edited verified label on disk before the loop starts.
    load_memory(home)
    library = _open_skill_library(base, home)
    inspect_result = None
    try:
        inspect_result = _inspect_code(base)
    except Exception:
        inspect_result = None
    graph = None
    called_pairs = None
    try:
        parsed_test = None
        if (isinstance(inspect_result, dict)
                and inspect_result.get("test_tree") is not None
                and inspect_result.get("test_file") is not None):
            parsed_test = (
                inspect_result["test_file"],
                inspect_result.get("test_text") or "",
                inspect_result["test_tree"],
            )
        called_pairs = inspect_result.get("called_pairs") if isinstance(inspect_result, dict) else None
        call_sites = inspect_result.get("call_sites") if isinstance(inspect_result, dict) else None
        if called_pairs is None or call_sites is None:
            called_pairs, call_sites = symbol_graph.gap_data(
                base, parsed_test=parsed_test,
            )
        graph = symbol_graph.build(
            base, called_pairs=called_pairs, call_sites=call_sites,
        )
    except Exception:
        called_pairs = None
        graph = None
    open_gaps = dynamic_gaps(
        base, home, called_pairs=called_pairs, graph=graph,
        inspect_result=inspect_result,
    )
    ids = [gap["id"] for gap in open_gaps]
    if not open_gaps:
        blocked_gaps = getattr(open_gaps, "blocked", None) or []
        if blocked_gaps:
            gap, avoid = blocked_gaps[0]
            return {
                "status": "blocked", "evidence": "blocked", "level": chosen, "gap": gap["id"],
                "gap_description": gap.get("description"), "goal": gap.get("goal"),
                "strategy": avoid, "real_pass": False, "gap_closed": False, "applied": False,
                "tests_status": "not_run", "changed_files": [], "report_status": "blocked",
                "error": f"the failed strategy {avoid} is not reused for {gap['id']}",
                "known_gaps": [item["id"] for item, _avoid in blocked_gaps],
                "skills": library.skills, "recorded_skills": [],
            }
        return {
            "status": "no_gap", "evidence": "no_gap", "level": chosen, "gap": None,
            "gap_description": None, "goal": None, "strategy": None,
            "real_pass": False, "gap_closed": False, "applied": False,
            "tests_status": "not_run", "changed_files": [], "report_status": "no_gap",
            "error": None, "known_gaps": ids,
            "skills": library.skills, "recorded_skills": [],
        }
    blocked = []
    for gap in open_gaps:
        avoid = _gap_blocked_strategy(home, gap)
        if avoid:
            blocked.append((gap, avoid))
            continue
        return _attempt_known_gap(
            base, repo_root, home, gap, chosen, allow_tests=allow_tests, known_ids=ids,
            graph=graph, library=library,
        )
    gap, avoid = blocked[0]
    return {
        "status": "blocked", "evidence": "blocked", "level": chosen, "gap": gap["id"],
        "gap_description": gap.get("description"), "goal": gap.get("goal"),
        "strategy": avoid, "real_pass": False, "gap_closed": False, "applied": False,
        "tests_status": "not_run", "changed_files": [], "report_status": "blocked",
        "error": f"the failed strategy {avoid} is not reused for {gap['id']}",
        "known_gaps": ids,
        "skills": library.skills, "recorded_skills": [],
    }


def self_check(*, naroth_dir=None, home=None, run_tests: bool = False,
               test_runner=None, level: str = "Smart") -> dict:
    """Inspect Naroth CLI source/tests, memory skills, gaps, and optionally run tests."""
    base = Path(naroth_dir) if naroth_dir is not None else Path(__file__).resolve().parent.parent
    code = _inspect_code(base)
    state = load_memory(home)
    known, pending = _skill_lists(state)
    lessons = _lesson_lines(state)
    try:
        path = memory_path(home)
        display_path = "~/" + str(path.relative_to(path.parents[1]))
    except (ValueError, OSError, TypeError):
        display_path = "(unavailable; HOME is not safe)"
    known_open = _open_known_gaps(base)
    gaps: list[str] = []
    if code["parse_errors"]:
        gaps.extend("parse error: " + item for item in code["parse_errors"][:5])
    if not code["test_file_exists"]:
        gaps.append("own test file naroth/tests/test_naroth_cli.py is missing")
    elif code["test_parse_error"]:
        gaps.append("own test file has a Python syntax error")
    if code["untested"]:
        shown = ", ".join(code["untested"][:8])
        if len(code["untested"]) > 8:
            shown += f", +{len(code['untested']) - 8} more"
        gaps.append(f"{len(code['untested'])} function(s) are not named in tests: {shown}")
    for gap in known_open:
        gaps.append("known gap " + gap["id"] + ": " + gap["description"])
    if not state.get("runs"):
        gaps.append("memory has no recorded real task or test runs yet")
    if not known:
        gaps.append(
            "no known skills yet; a skill becomes known only after "
            f"{KNOWN_SKILL_THRESHOLD} passed_verified task or test passes"
        )
    test_result = None
    if run_tests:
        if code["test_file_exists"]:
            test_call = test_runner if callable(test_runner) else _run_own_tests
            try:
                raw = test_call(base, code["test_file"])
            except Exception as exc:  # keep self-check free of raw tracebacks
                raw = {
                    "ok": False, "ran": 0, "returncode": 1, "seconds": 0.0,
                    "summary": "own test runner failed: " + _clean_text(exc, 140),
                }
            if isinstance(raw, dict):
                ran = raw.get("ran")
                if type(ran) is not int or ran < 0:
                    ran = 0
                returncode = raw.get("returncode")
                if type(returncode) is not int:
                    returncode = 1
                raw_ok = bool(raw.get("ok")) and ran > 0 and returncode == 0
                raw_evidence = raw.get("evidence")
                if not isinstance(raw_evidence, str) or not raw_evidence.strip():
                    raw_evidence = runner.PASS_UNVERIFIED if raw_ok else "tests_failed"
                verified = (raw_ok and bool(raw.get("verified"))
                            and raw_evidence == runner.PASS_VERIFIED)
                if raw_ok and not verified:
                    raw_evidence = runner.PASS_UNVERIFIED
                test_result = {
                    "ok": raw_ok, "verified": verified,
                    "status": raw_evidence, "evidence": raw_evidence,
                    "ran": ran, "returncode": returncode,
                    "seconds": float(raw.get("seconds", 0.0) or 0.0),
                    "summary": _clean_text(raw.get("summary"), 200),
                }
            else:
                test_result = {
                    "ok": False, "verified": False,
                    "status": "tests_failed", "evidence": "tests_failed",
                    "ran": 0, "returncode": 1, "seconds": 0.0,
                    "summary": "own test runner returned no result",
                }
            record_self_check(home, test_result)
            if not test_result["ok"]:
                gaps.append("own test run failed: " + (test_result["summary"] or "no summary"))
            state = load_memory(home)
            known, pending = _skill_lists(state)
            lessons = _lesson_lines(state)
            if state.get("runs"):
                gaps = [gap for gap in gaps if not gap.startswith("memory has no recorded")]
            if known:
                gaps = [gap for gap in gaps if not gap.startswith("no known skills yet")]
        else:
            test_result = {
                "ok": False, "verified": False,
                "status": "tests_failed", "evidence": "tests_failed",
                "ran": 0, "returncode": 1, "seconds": 0.0,
                "summary": "own test file is missing",
            }
            gaps.append("own test run skipped: own test file is missing")
    return {
        "level": levels.get_level(level).name if level in levels.LEVEL_NAMES else "Smart",
        "modules": code["module_count"],
        "code_lines": code["code_lines"],
        "test_lines": code["test_lines"],
        "test_cases": code["test_cases"],
        "memory_path": display_path,
        "known_skills": known,
        "pending_skills": pending,
        "lessons": lessons,
        "gaps": gaps,
        "known_gaps": [gap["id"] for gap in known_open],
        "tests": test_result,
        "run_count": len(state.get("runs", [])),
    }


def _voice_result(level: str, result: dict) -> str:
    tests = result.get("tests")
    if tests is not None:
        passed = bool(tests.get("ok")) and bool(tests.get("verified"))
        reported = bool(tests.get("ok")) and not passed
        if reported:
            return runner.IN_BAND_NO_SKILL_LINE
        templates = {
            "Simple": "Self-check done: real tests passed and recorded." if passed else "Self-check done: the real tests failed; no skill was recorded.",
            "Smart": "Self-check done. The real test run passed, so the pass was recorded." if passed else "Self-check done. The real test run failed, so no skill was recorded.",
            "Super": "Self-check finished. Real suite passed and counted." if passed else "Self-check finished. Real suite failed; nothing counted.",
            "Ultra": "Self-check complete: real suite passed; skill count updated." if passed else "Self-check complete: real suite failed; skill count unchanged.",
            "MAX": "MAX SELF-CHECK COMPLETE: REAL TESTS PASSED AND WERE RECORDED." if passed else "MAX SELF-CHECK COMPLETE: REAL TESTS FAILED. NO SKILL RECORDED.",
        }
        return templates[levels.get_level(level).name]
    templates = {
        "Simple": "Self-check inspected real code and tests. Use --run-tests to execute them.",
        "Smart": "Self-check inspected real code and tests; no test pass is recorded until --run-tests passes.",
        "Super": "Self-check read the real code and tests. Run --run-tests to execute the suite for real.",
        "Ultra": "Self-check inspection complete from source and tests; --run-tests executes the real suite.",
        "MAX": "MAX INSPECTED THE REAL CODE AND TESTS. USE --RUN-TESTS TO RUN THE SUITE FOR REAL.",
    }
    return templates[levels.get_level(level).name]


def format_self_check(result: dict, level: str = "Smart") -> str:
    """Return clean aligned text for naroth self-check."""
    chosen = levels.get_level(level).name if level in levels.LEVEL_NAMES else "Smart"
    known = ", ".join(result.get("known_skills", [])) or "none"
    pending = ", ".join(result.get("pending_skills", [])) or "none"
    lessons = result.get("lessons", [])
    lines = [
        f"SELF-CHECK // {chosen}",
        f"  {'code:':<14} {result.get('modules', 0)} modules, {result.get('code_lines', 0)} lines",
        f"  {'tests:':<14} {result.get('test_cases', 0)} test cases in {result.get('test_lines', 0)} lines",
        f"  {'memory:':<14} {result.get('memory_path', '(unavailable)')} ({result.get('run_count', 0)} runs)",
        f"  {'known skills:':<14} {known}",
        f"  {'pending:':<14} {pending}",
        f"  {'lessons:':<14} {len(lessons)} recorded",
    ]
    for lesson in lessons:
        lines.append("    - " + _clean_text(lesson, 200))
    gaps = result.get("gaps", [])
    lines.append(f"  {'gaps:':<14} {len(gaps)}")
    if gaps:
        for gap in gaps[:10]:
            lines.append("    - " + _clean_text(gap, 200))
    else:
        lines.append("    - none found in the inspected code and tests")
    known_open = result.get("known_gaps") or []
    lines.append(f"  {'known gaps:':<14} {len(known_open)} open from the fixed list")
    if known_open:
        by_id = {gap["id"]: gap for gap in KNOWN_GAPS}
        for gap_id in known_open[:10]:
            gap = by_id.get(gap_id) or {}
            lines.append("    - " + _clean_text(
                str(gap_id) + ": " + str(gap.get("description") or ""), 200,
            ))
    else:
        lines.append("    - none open from the fixed known-gap list")
    tests = result.get("tests")
    if tests is None:
        lines.append(f"  {'test run:':<14} not run (add --run-tests to execute the real CLI test suite)")
    else:
        if tests.get("verified"):
            state = "PASSED_VERIFIED"
        elif tests.get("ok"):
            state = "PASSED_UNVERIFIED"
        else:
            state = "FAILED"
        lines.append(
            f"  {'test run:':<14} {state} ({tests.get('ran', 0)} tests, exit {tests.get('returncode', 1)}, "
            f"{tests.get('seconds', 0.0):.1f}s)"
        )
        if tests.get("summary"):
            lines.append(f"  {'run detail:':<14} {_clean_text(tests.get('summary'), 180)}")
    lines.append(f"  {'result:':<14} {_voice_result(chosen, result)}")
    return "\n".join(theme.sanitize_text(line) for line in lines) + "\n"


def _develop_voice(level: str, status: str, gap: str, strategy: str, error: str) -> str:
    templates = {
        "passed_verified": {
            "Simple": f"Fixed the known gap {gap}. Verified isolated tests passed, the fix was applied, and the skill was recorded.",
            "Smart": f"Fixed the known gap {gap}. Verified isolated tests passed, the fix was applied, and the skill was recorded.",
            "Super": f"Closed {gap}; verified isolated tests passed, fix applied, skill counted.",
            "Ultra": f"Self-development complete for {gap}: verified isolated tests passed, fix applied, skill recorded.",
            "MAX": f"MAX FIXED THE KNOWN GAP {gap.upper()}. VERIFIED ISOLATED TESTS PASSED, THE FIX WAS APPLIED, AND THE SKILL WAS RECORDED.",
        },
        "passed_unverified": {
            "Simple": runner.IN_BAND_NO_SKILL_LINE,
            "Smart": runner.IN_BAND_NO_SKILL_LINE,
            "Super": runner.IN_BAND_NO_SKILL_LINE,
            "Ultra": runner.IN_BAND_NO_SKILL_LINE,
            "MAX": runner.IN_BAND_NO_SKILL_LINE,
        },
        "no_gap": {
            "Simple": "No open known gap from the fixed list was found.",
            "Smart": "No open known gap from the fixed list was found.",
            "Super": "The fixed known-gap list has nothing open right now.",
            "Ultra": "No open known gap from the fixed list remains.",
            "MAX": "MAX FOUND NO OPEN KNOWN GAP FROM THE FIXED LIST.",
        },
        "blocked": {
            "Simple": f"Skipped {gap}: the earlier failed strategy {strategy} is not reused.",
            "Smart": f"Skipped {gap}: the earlier failed strategy {strategy} is not reused.",
            "Super": f"{gap} stays skipped; the failed strategy {strategy} will not be reused.",
            "Ultra": f"{gap} skipped: the failed strategy {strategy} is not reused.",
            "MAX": f"MAX SKIPPED {gap.upper()}: THE EARLIER FAILED STRATEGY {strategy.upper()} IS NOT REUSED.",
        },
        "gap_remains": {
            "Simple": f"The tests passed for {gap}, but the known gap is still there. No skill was recorded.",
            "Smart": f"The tests passed for {gap}, but the known gap is still detected. No skill was recorded.",
            "Super": f"Tests passed for {gap}, yet the gap remains; no skill counted.",
            "Ultra": f"Tests passed for {gap} but the gap still verifies open; no skill recorded.",
            "MAX": f"MAX RAN REAL TESTS FOR {gap.upper()} AND THEY PASSED, BUT THE KNOWN GAP IS STILL DETECTED. NO SKILL RECORDED.",
        },
    }
    if status in templates:
        return templates[status].get(level, templates[status]["Smart"])
    return {
        "Simple": f"The fix for {gap} with {strategy} did not pass ({error}). No skill was recorded, and that strategy will not be reused.",
        "Smart": f"The fix for {gap} with {strategy} did not pass ({error}). No skill was recorded, and that failed strategy will not be reused.",
        "Super": f"{gap} did not pass with {strategy} ({error}); nothing counted, and that strategy stays skipped.",
        "Ultra": f"{gap} fix with {strategy} failed ({error}); no skill recorded and the failed strategy is not reused.",
        "MAX": f"MAX TRIED {gap.upper()} WITH {strategy.upper()} AND IT DID NOT PASS ({error.upper()}). NO SKILL WAS RECORDED, AND THAT FAILED STRATEGY WILL NOT BE REUSED.",
    }.get(level, "")


def format_self_develop(result: dict, level: str = "Smart") -> str:
    """Return clean aligned text for one self-development loop attempt."""
    chosen = levels.get_level(level).name if level in levels.LEVEL_NAMES else "Smart"
    data = result if isinstance(result, dict) else {}
    status = str(data.get("status") or "error")
    gap = _clean_text(data.get("gap") or "none", 80)
    strategy = _clean_text(data.get("strategy") or "none", 80)
    error = _clean_text(data.get("error") or "", 200)
    known = data.get("known_gaps") if isinstance(data.get("known_gaps"), list) else []

    def skill_ids(items) -> str:
        out: list[str] = []
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict):
                text = item.get("id") or item.get("name") or item.get("file")
            else:
                text = item
            if isinstance(text, str) and text and text not in out:
                out.append(text)
        return ", ".join(out) or "none"

    lines = [
        f"SELF-DEVELOP // {chosen}",
        f"  {'known gaps:':<14} {len(known)} open from the fixed list",
        f"  {'gap:':<14} {gap}",
        f"  {'strategy:':<14} {strategy}",
        f"  {'real tests:':<14} {data.get('tests_status') or 'not_run'} (real pass: {'yes' if data.get('real_pass') else 'no'})",
        f"  {'evidence:':<14} {data.get('evidence') or data.get('tests_status') or 'not_run'}",
        f"  {'applied:':<14} {'yes' if data.get('applied') else 'no'}",
        f"  {'skills:':<14} {skill_ids(data.get('skills'))}",
        f"  {'recorded:':<14} {skill_ids(data.get('recorded_skills'))}",
        f"  {'result:':<14} {_develop_voice(chosen, status, gap, strategy, error or 'no detail')}",
    ]
    if data.get("call_count_detail"):
        lines.append(f"  {'call count:':<14} {_clean_text(data.get('call_count_detail'), 600)}")
    if data.get("probe_detail"):
        lines.append(f"  {'probe:':<14} {_clean_text(data.get('probe_detail'), 240)}")
    if error:
        lines.append(f"  {'detail:':<14} {error}")
    return "\n".join(theme.sanitize_text(line) for line in lines) + "\n"


def run_self_check_cli(*, run_tests: bool = False, level: str = "Smart", home=None,
                       fix: bool = False) -> int:
    """Run self-check (or one self-development loop attempt) and print plain text."""
    if fix:
        result = self_develop(home=home, level=level)
        sys.stdout.write(format_self_develop(result, level=level))
        sys.stdout.flush()
        return 0 if result.get("status") in (runner.PASS_VERIFIED, runner.PASS_UNVERIFIED, "no_gap") else 1
    result = self_check(home=home, run_tests=run_tests, level=level)
    sys.stdout.write(format_self_check(result, level=level))
    sys.stdout.flush()
    tests = result.get("tests")
    if tests is not None and not tests.get("ok"):
        return 1
    return 0
