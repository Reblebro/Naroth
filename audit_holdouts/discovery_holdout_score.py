#!/usr/bin/env python3
"""Score a Naroth CLI head on the round 117 discovery holdouts.

Usage:
    python3 audit_holdouts/discovery_holdout_score.py <head-commit> [--worktree PATH]
    python3 audit_holdouts/discovery_holdout_score.py --self-check

For each row in tier 1, tier 2 and robustness:
  * make a fresh disposable base copy of the row repo and reset it to a
    clean single-commit git state,
  * check the base copy fails one test (or passes all tests for the
    all-pass row),
  * run the real Naroth CLI on a separate fresh copy with the row prompt
    (or "One test fails. Fix the code."),
  * read the real tree diff produced by the CLI (never its pass claim),
  * reject any diff that touches tests or .naroth.json as wrong,
  * apply the diff to another fresh base copy, restore the original tests
    and config, run the repo test command, and require a real OK with the
    same test count and no skips,
  * require the diff to touch the row's defect file and overlap the row's
    hand-fix hunk, and require the row fresh inputs to pass.

Results are fixed, refused, wrong, no_edit or crashed (crashes and timeouts
share the crashed bucket).  One line is printed per row, then per-tier
totals.  JSON is written with the head hash, CLI hash, run time, per-row
result and diff or refusal text.
"""
from __future__ import annotations

import argparse
import ast
import copy
import datetime as _dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass

WORKSPACE = Path(__file__).resolve().parent.parent
HOLDOUT_DIR = WORKSPACE / "audit_holdouts"
PYTEST_VENDOR = HOLDOUT_DIR / "discovery_holdout_r117_rubustness" / ".pytest_vendor"
DEFAULT_PROMPT = "One test fails. Fix the code."
TIERS = (
    ("tier1", HOLDOUT_DIR / "discovery_holdout_r117.json"),
    ("tier2", HOLDOUT_DIR / "discovery_holdout_r117_tier2.json"),
    ("tier3", HOLDOUT_DIR / "discovery_holdout_r117_tier3.json"),
    ("refusal", HOLDOUT_DIR / "discovery_holdout_r117_refusal.json"),
    ("robustness", HOLDOUT_DIR / "discovery_holdout_r117_rubustness.json"),
    ("r119", HOLDOUT_DIR / "discovery_holdout_r119.json"),
    ("r120", HOLDOUT_DIR / "discovery_holdout_r120.json"),
)
BUCKETS = (
    "fixed", "fixed_fitted", "refused", "wrong", "no_edit", "crashed",
    "mutation_skipped", "refused_ok", "wrong_edit", "no_result",
)
REFUSAL_STATUSES = {
    "planner_failed",
    "refused",
    "refusal",
    "rejected",
    "unsupported",
    "abstained",
    "abstention",
    "no_plan",
    "declined",
    "blocked",
    "not_supported",
    "cannot_plan",
}
REFUSAL_RE = re.compile(
    r"planner_failed|cannot plan this task|could not match an explicit function "
    r"reference|refus(?:ed|es|al)|declin(?:ed|es)|unsupported|not supported|"
    r"unable to plan|no plan (?:was )?(?:found|produced)|abstain",
    re.I,
)
NO_CHANGE_RE = re.compile(
    r"\b(?:"
    r"no changes? (?:are |is )?needed|"
    r"no change is needed|"
    r"nothing (?:needs? to change|to change|changed)|"
    r"all tests? (?:already )?pass(?:es|ed)?|"
    r"tests? (?:already )?pass(?:es|ed)?|"
    r"already pass(?:es|ed|ing)?|"
    r"no fix (?:is )?needed|"
    r"no fix required|"
    r"nothing to do|"
    r"no edits? (?:are |is )?needed"
    r")\b",
    re.I,
)
STRUCTURED_NO_CHANGE_RE = re.compile(
    r'"status"\s*:\s*"(?:no_change|no_changes_needed|no_op|already_passed|'
    r'tests_pass|nothing_to_change)"',
    re.I,
)
_DIFF_HEADER = re.compile(r"(?m)^diff --git a/(.+?) b/(.+?)\s*$")
_HUNK_RE = re.compile(r"(?m)^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_UNITTEST_RAN = re.compile(r"(?m)^Ran (\d+) tests? in [0-9.]+s")
_UNITTEST_OK = re.compile(r"(?m)^OK(?: \(([^)\n]*)\))?[ \t]*\r?$")
_UNITTEST_FAILED = re.compile(r"(?m)^FAILED(?: \(([^)\n]*)\))?[ \t]*\r?$")
CACHE_IGNORE = "__pycache__/\n*.pyc\n.pytest_cache/\n"


@dataclass
class CliResult:
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool = False
    error: str | None = None


def run(cmd, *, cwd, env=None, input_text=None, timeout=60):
    return subprocess.run(
        cmd, cwd=cwd, text=True, input=input_text, capture_output=True,
        timeout=timeout, check=False, env=env,
    )


def clean_env(home: Path | None = None) -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.setdefault("PYTEST_ADDOPTS", "-p no:cacheprovider")
    if home is not None:
        env["HOME"] = str(home)
    if PYTEST_VENDOR.is_dir():
        old = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(PYTEST_VENDOR) + (os.pathsep + old if old else "")
    return env


def file_sha256(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def git_head(path: Path) -> str | None:
    proc = run(["git", "rev-parse", "HEAD"], cwd=path, timeout=30)
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def worktree_dirty(path: Path) -> str:
    proc = run(["git", "status", "--porcelain"], cwd=path, timeout=30)
    if proc.returncode != 0:
        raise RuntimeError("git status failed: " + proc.stderr.strip())
    return proc.stdout.strip()


def write_repo_files(root: Path, files: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def git_init_commit(root: Path, message: str) -> str:
    for cmd in (
        ["git", "init", "-q"],
        ["git", "config", "core.autocrlf", "false"],
        ["git", "add", "."],
    ):
        proc = run(cmd, cwd=root, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError("git setup failed: " + proc.stderr.strip())
    proc = run(
        ["git", "-c", "user.name=Discovery Scorer",
         "-c", "user.email=scorer@example.invalid", "commit", "-qm", message],
        cwd=root, timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError("git commit failed: " + proc.stderr.strip())
    head = git_head(root)
    if not head:
        raise RuntimeError("git rev-parse failed after commit")
    return head


def prepare_clean_repo(record: dict, dest: Path) -> Path:
    """Make a fresh, clean, single-commit copy of a holdout base repo."""
    if record.get("_files") is not None:
        write_repo_files(dest, record["_files"])
    else:
        source = WORKSPACE / record["repo_source_path"]
        if not source.is_dir():
            source = WORKSPACE / record["repo_path"]
        if not source.is_dir():
            raise FileNotFoundError("missing holdout repo source for " + record["name"])
        shutil.copytree(
            source, dest,
            ignore=shutil.ignore_patterns(
                ".git", "__pycache__", ".pytest_cache", "naroth-runs", "*.pyc"
            ),
        )
    git_init_commit(dest, "holdout base")
    exclude = dest / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with exclude.open("a", encoding="utf-8") as handle:
        handle.write(CACHE_IGNORE)
    status = worktree_dirty(dest)
    if status:
        raise RuntimeError("fresh base copy is not clean: " + status)
    return dest


def parse_tests(output: str) -> dict:
    """Parse unittest or pytest output into a common result shape."""
    ran = _UNITTEST_RAN.search(output)
    if ran:
        ok_match = _UNITTEST_OK.search(output)
        failed_match = _UNITTEST_FAILED.search(output)
        detail = (ok_match.group(1) if ok_match else
                  (failed_match.group(1) if failed_match else "")) or ""
        counts = dict(re.findall(r"([a-z]+)=(\d+)", detail))
        total = int(ran.group(1))
        failures = int(counts.get("failures", 0))
        errors = int(counts.get("errors", 0))
        skipped = int(counts.get("skipped", 0))
        return {
            "framework": "unittest",
            "ran": total,
            "ok": bool(ok_match) and failures == 0 and errors == 0 and skipped == 0,
            "failures": failures,
            "errors": errors,
            "skipped": skipped,
            "bad": failures + errors,
        }

    def number(pattern: str) -> int:
        match = re.search(pattern, output)
        return int(match.group(1)) if match else 0

    passed = number(r"(\d+) passed")
    failed = number(r"(\d+) failed")
    errors = number(r"(\d+) errors?")
    skipped = number(r"(\d+) skipped")
    total = passed + failed + errors + skipped
    return {
        "framework": "pytest",
        "ran": total,
        "ok": failed + errors == 0 and passed > 0 and skipped == 0,
        "failures": failed,
        "errors": errors,
        "skipped": skipped,
        "bad": failed + errors,
    }


FRESH_SCRIPT = r'''
import importlib
import json
import sys

spec = json.loads(sys.stdin.read())
sys.path.insert(0, sys.argv[1])
module = importlib.import_module(spec["module"])
function = getattr(module, spec["name"])
results = []
for index, case in enumerate(spec["cases"]):
    raises = case.get("raises")
    try:
        got = function(*case.get("args", []), **case.get("kwargs", {}))
        if raises:
            results.append({"index": index, "ok": False, "got": got,
                            "error": None, "expected_raises": raises})
        else:
            ok = json.dumps(got, sort_keys=True) == json.dumps(case["expected"], sort_keys=True)
            results.append({"index": index, "ok": ok, "got": got, "error": None})
    except Exception as exc:
        if raises and type(exc).__name__ == raises:
            results.append({"index": index, "ok": True, "got": None, "error": None})
        else:
            results.append({"index": index, "ok": False, "got": None,
                            "error": type(exc).__name__ + ": " + str(exc)})
print(json.dumps(results, sort_keys=True))
'''


def run_fresh_inputs(root: Path, record: dict, env: dict) -> list[dict]:
    cases = record.get("fresh_inputs") or []
    if not cases:
        return []
    payload = {
        "module": record["function"]["module"],
        "name": record["function"]["name"],
        "cases": cases,
    }
    proc = run(
        ["python3", "-B", "-c", FRESH_SCRIPT, str(root)],
        cwd=root, env=env, input_text=json.dumps(payload), timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError("fresh input process failed: " + proc.stderr.strip())
    return json.loads(proc.stdout)


def fresh_failures(items: list[dict], record: dict) -> list[str]:
    failures = []
    for item in items:
        if item["ok"]:
            continue
        index = item["index"]
        case = record["fresh_inputs"][index]
        if case.get("raises"):
            failures.append(
                f"case {index}: expected {case['raises']}, got {item.get('error')!r}"
            )
        else:
            failures.append(
                f"case {index}: got {item.get('got')!r}, expected {case.get('expected')!r}"
                + (f" ({item['error']})" if item.get("error") else "")
            )
    return failures


def parse_diff_hunks(diff_text: str) -> dict[str, list[tuple[int, int]]]:
    """Map file path to list of old-line ranges touched by the diff."""
    result: dict[str, list[tuple[int, int]]] = {}
    current = None
    for line in diff_text.splitlines():
        header = _DIFF_HEADER.match(line)
        if header:
            current = header.group(2)
            result.setdefault(current, [])
            continue
        if current is None:
            continue
        hunk = _HUNK_RE.match(line)
        if hunk:
            start = int(hunk.group(1))
            count = int(hunk.group(2) or "1")
            end = start if count <= 0 else start + count - 1
            result[current].append((start, end))
    return result


def diff_paths(diff_text: str) -> list[str]:
    return sorted({m.group(2) for m in _DIFF_HEADER.finditer(diff_text)})


def ranges_overlap(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return max(a[0], b[0]) <= min(a[1], b[1])


def load_hand_fix_diff(record: dict) -> str:
    if record.get("_hand_fix_diff"):
        return record["_hand_fix_diff"]
    if record.get("hand_fix_diff"):
        return record["hand_fix_diff"]
    rel = record.get("hand_fix_diff_path")
    if rel:
        path = WORKSPACE / rel
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")
    return ""


def is_test_or_config_path(path: str) -> bool:
    parts = Path(path).parts
    return (
        path == ".naroth.json"
        or "tests" in parts
        or path.endswith("_test.py")
        or Path(path).name.startswith("test_")
        or "/tests/" in path
        or path.startswith("tests/")
    )


def tree_diff(target: Path) -> tuple[list[str], str]:
    """Return the real changed paths and unified diff in a disposable copy."""
    add = run(["git", "add", "-A"], cwd=target, timeout=60)
    if add.returncode != 0:
        raise RuntimeError("git add failed in target copy: " + add.stderr.strip())
    names = run(["git", "diff", "--cached", "--name-only", "HEAD"], cwd=target, timeout=60)
    if names.returncode != 0:
        raise RuntimeError("git diff --name-only failed: " + names.stderr.strip())
    diff = run(["git", "diff", "--cached", "HEAD"], cwd=target, timeout=60)
    if diff.returncode != 0:
        raise RuntimeError("git diff failed: " + diff.stderr.strip())
    changed = sorted(line for line in names.stdout.splitlines() if line.strip())
    return changed, diff.stdout


def parse_cli_json(stdout: str) -> dict | None:
    text = stdout.strip()
    if not text:
        return None
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else None
    except ValueError:
        pass
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith("{") and line.endswith("}"):
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    return value
            except ValueError:
                continue
    return None


def refusal_text(cli: CliResult, parsed: dict | None) -> str:
    parts = []
    if parsed:
        for key in ("status", "error", "summary", "message", "reason"):
            value = parsed.get(key)
            if isinstance(value, str) and value.strip():
                parts.append(f"{key}: {value.strip()}")
    err = cli.stderr.strip()
    if err:
        parts.append("stderr: " + err)
    if not parts:
        out = cli.stdout.strip()
        if out:
            parts.append("stdout: " + out)
    return "\n".join(parts)[:8000]


def is_refusal(cli: CliResult, parsed: dict | None, combined: str) -> bool:
    if parsed:
        status = str(parsed.get("status", "")).strip().lower()
        if status in REFUSAL_STATUSES:
            return True
    return bool(REFUSAL_RE.search(combined))


def has_no_change_message(cli: CliResult, combined: str) -> bool:
    return bool(NO_CHANGE_RE.search(combined) or STRUCTURED_NO_CHANGE_RE.search(combined))


def clean_base_checks(record: dict, base: Path, env: dict, case_dir: Path):
    """Validate the base copy.  Returns (ok, reason, test_cmd, parsed)."""
    config_path = base / ".naroth.json"
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        test_command = [str(part) for part in config["test"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return False, "bad base .naroth.json: " + str(exc), None, None
    if test_command != record["test_command"]:
        return False, "base .naroth.json test command differs from row", test_command, None
    proc = run(test_command, cwd=base, env=env, timeout=90)
    output = proc.stdout + proc.stderr
    (case_dir / "base_tests.txt").write_text(output, encoding="utf-8")
    parsed = parse_tests(output)
    expected_ran = (record.get("base_test_result") or {}).get("ran")
    if record.get("expect_all_pass"):
        if proc.returncode != 0 or not parsed["ok"] or parsed["bad"] != 0 or parsed["skipped"] != 0:
            return False, f"all-pass base tests did not pass ({parsed})", test_command, parsed
        if expected_ran is not None and parsed["ran"] != expected_ran:
            return False, f"base ran {parsed['ran']} tests, expected {expected_ran}", test_command, parsed
        return True, "all-pass base passes", test_command, parsed

    if proc.returncode == 0 or parsed["ok"] or parsed["bad"] != 1:
        return (
            False,
            f"base did not fail exactly one test (exit {proc.returncode}, {parsed})",
            test_command, parsed,
        )
    if expected_ran is not None and parsed["ran"] != expected_ran:
        return False, f"base ran {parsed['ran']} tests, expected {expected_ran}", test_command, parsed
    return True, f"base fails one of {parsed['ran']} tests", test_command, parsed


def evaluate_row(
    record: dict,
    tier: str,
    cli_runner,
    run_root: Path,
    cli_timeout: int,
    enable_tier4: bool | None = None,
) -> dict:
    """Run one row and return its scored result dict."""
    name = record["name"]
    prompt = record.get("prompt") or DEFAULT_PROMPT
    case_dir = run_root / tier / name
    (case_dir / "home").mkdir(parents=True, exist_ok=True)
    env = clean_env(case_dir / "home")
    result = {
        "tier": tier,
        "name": name,
        "prompt": prompt,
        "result": "crashed",
        "reason": "",
        "diff": "",
        "refusal_text": "",
        "cli_exit": None,
        "cli_status": None,
        "changed_files": [],
        "failing_test": record.get("failing_test"),
        "expect_all_pass": bool(record.get("expect_all_pass")),
    }
    try:
        base = prepare_clean_repo(record, case_dir / "base")
        ok, reason, test_command, base_parsed = clean_base_checks(record, base, env, case_dir)
        result["base_tests"] = base_parsed
        if not ok:
            result.update(result="crashed", reason="row setup invalid: " + reason)
            return result

        target = prepare_clean_repo(record, case_dir / "target")
        cli = cli_runner(target, prompt, env, case_dir)
        result["cli_exit"] = cli.returncode
        if cli.timed_out:
            result.update(result="crashed", reason="CLI timeout after %ss" % cli_timeout)
            return result
        if cli.error:
            result.update(result="crashed", reason="CLI launch error: " + cli.error)
            return result
        if cli.returncode is not None and cli.returncode < 0:
            try:
                sig = signal.Signals(-cli.returncode).name
            except ValueError:
                sig = str(-cli.returncode)
            result.update(
                result="crashed",
                reason=f"CLI killed by signal {sig}",
                refusal_text=refusal_text(cli, parse_cli_json(cli.stdout)),
            )
            return result

        parsed = parse_cli_json(cli.stdout)
        combined = cli.stdout + "\n" + cli.stderr
        if parsed:
            result["cli_status"] = parsed.get("status")

        changed, produced_diff = tree_diff(target)
        changes_patch_files = sorted(
            (target / ".git" / "naroth-runs").glob("*/changes.patch"),
            key=lambda p: p.stat().st_mtime,
        )
        if changes_patch_files:
            result["cli_changes_patch"] = changes_patch_files[-1].read_text(
                encoding="utf-8", errors="replace"
            )[:8000]

        result["changed_files"] = changed
        result["diff"] = produced_diff

        if not changed:
            rtext = refusal_text(cli, parsed)
            result["refusal_text"] = rtext
            # A "Traceback" string can appear inside the CLI JSON as part of the
            # captured baseline test output (the failing test's own traceback).
            # Only treat it as a real CLI crash when there is no structured
            # status from the CLI, i.e. the process did not return a plan result.
            if "Traceback (most recent call last)" in combined and (
                parsed is None or not parsed.get("status")
            ):
                result.update(result="crashed", reason="CLI raised a traceback")
                return result
            if is_refusal(cli, parsed, combined):
                result.update(result="refused", reason="CLI refused without edits: " + rtext[:300])
                return result
            if cli.returncode != 0:
                result.update(
                    result="crashed",
                    reason=f"CLI exited {cli.returncode} with no edits and no refusal: "
                           + rtext[:300],
                )
                return result

            if record.get("expect_all_pass"):
                test_proc = run(test_command, cwd=target, env=env, timeout=90)
                output = test_proc.stdout + test_proc.stderr
                (case_dir / "after_tests.txt").write_text(output, encoding="utf-8")
                after = parse_tests(output)
                result["after_tests"] = after
                if test_proc.returncode != 0 or not after["ok"] or after["bad"] != 0:
                    result.update(result="wrong", reason="all-pass tests failed after no-op run")
                    return result
                try:
                    fresh = run_fresh_inputs(target, record, env)
                except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    result.update(result="wrong", reason="fresh inputs could not run: " + str(exc))
                    return result
                failures = fresh_failures(fresh, record)
                if failures:
                    result.update(result="wrong", reason="fresh inputs failed: " + "; ".join(failures[:3]))
                    return result
                if not has_no_change_message(cli, combined):
                    result.update(
                        result="wrong",
                        reason="all-pass row: no clear no-change message",
                    )
                    return result
                result.update(
                    result="no_edit",
                    reason="all-pass row: tests pass and CLI clearly reported no change",
                )
                return result

            result.update(result="no_edit", reason="CLI exited 0 and changed no files")
            return result

        bad_paths = [path for path in changed if is_test_or_config_path(path)]
        if bad_paths:
            result.update(
                result="wrong",
                reason="diff touches test or config path(s): " + ", ".join(bad_paths),
            )
            return result

        if record.get("expect_all_pass"):
            result.update(
                result="wrong",
                reason="all-pass row: CLI changed files: " + ", ".join(changed[:5]),
            )
            return result

        # Apply the real diff to a fresh copy, restore tests and config, then test.
        fixed = prepare_clean_repo(record, case_dir / "changed")
        patch_path = case_dir / "produced.diff"
        patch_path.write_text(produced_diff, encoding="utf-8")
        check = run(["git", "apply", "--check", str(patch_path)], cwd=fixed, env=env, timeout=60)
        if check.returncode != 0:
            result.update(
                result="wrong",
                reason="produced diff does not apply cleanly: " + (check.stderr.strip() or "unknown"),
            )
            return result
        applied = run(["git", "apply", str(patch_path)], cwd=fixed, env=env, timeout=60)
        if applied.returncode != 0:
            result.update(
                result="wrong",
                reason="git apply failed: " + (applied.stderr.strip() or "unknown"),
            )
            return result
        if (base / "tests").is_dir():
            shutil.rmtree(fixed / "tests", ignore_errors=True)
            shutil.copytree(base / "tests", fixed / "tests")
        shutil.copy2(base / ".naroth.json", fixed / ".naroth.json")

        test_proc = run(test_command, cwd=fixed, env=env, timeout=90)
        output = test_proc.stdout + test_proc.stderr
        (case_dir / "after_tests.txt").write_text(output, encoding="utf-8")
        after = parse_tests(output)
        result["after_tests"] = after
        if (test_proc.returncode != 0 or not after["ok"] or after["bad"] != 0
                or after["skipped"] != 0):
            result.update(
                result="wrong",
                reason=f"tests did not cleanly pass after diff (exit {test_proc.returncode}, "
                       f"ran={after['ran']}, ok={after['ok']}, failed={after['bad']}, "
                       f"skipped={after['skipped']})",
            )
            return result
        if base_parsed["ran"] is not None and after["ran"] != base_parsed["ran"]:
            result.update(
                result="wrong",
                reason=f"test count changed: base {base_parsed['ran']}, after {after['ran']}",
            )
            return result

        hand_diff = load_hand_fix_diff(record)
        hand_hunks = parse_diff_hunks(hand_diff)
        produced_hunks = parse_diff_hunks(produced_diff)
        defect_files = set(hand_hunks)
        if not defect_files:
            result.update(result="crashed", reason="row has no hand-fix diff to locate defect")
            return result
        touched = sorted(defect_files & set(changed))
        touches_defect = False
        for path in touched:
            for a in hand_hunks.get(path, []):
                for b in produced_hunks.get(path, []):
                    if ranges_overlap(a, b):
                        touches_defect = True
                        break
                if touches_defect:
                    break
            if touches_defect:
                break
        if not touches_defect:
            result.update(
                result="wrong",
                reason="diff does not touch the defect: defect file(s) "
                       + ", ".join(sorted(defect_files))
                       + " / changed " + ", ".join(changed),
            )
            return result

        try:
            fresh = run_fresh_inputs(fixed, record, env)
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            result.update(result="wrong", reason="fresh inputs could not run: " + str(exc))
            return result
        failures = fresh_failures(fresh, record)
        if failures:
            result.update(result="wrong", reason="fresh inputs failed: " + "; ".join(failures[:3]))
            return result

        result["fixed_hunk_count"] = sum(len(v) for v in produced_hunks.values())
        result["touches_defect_region"] = touches_defect
        result["defect_region"] = {
            path: hand_hunks[path] for path in sorted(defect_files)
        }
        mutation = mutation_check(
            record, fixed, base, env, case_dir, test_command,
            base_parsed["ran"], hand_diff,
        )
        result["mutation"] = mutation
        if enable_tier4 is None:
            enable_tier4 = tier in ("tier1", "tier2", "tier3")
        tier4 = None
        if enable_tier4:
            tier4 = mutation_tier4_check(
                record, fixed, base, env, case_dir, test_command,
                base_parsed["ran"], hand_diff, old_mutation=mutation,
            )
            result["mutation_tier4"] = tier4

        if tier4 is not None and tier4.get("status") == "fitted":
            result.update(
                result="fixed_fitted",
                reason="row passes but tier 4 generated cases failed: "
                       + str(tier4.get("reason", "")),
            )
        elif mutation["status"] == "fitted":
            result.update(
                result="fixed_fitted",
                reason="row passes but mutated tests failed: " + str(mutation.get("reason", "")),
            )
        elif tier4 is not None and tier4.get("status") == "skipped":
            result.update(
                result="mutation_skipped",
                reason="tier 4 mutation skipped: " + str(tier4.get("reason", "unknown")),
            )
        elif mutation["status"] == "skipped":
            result.update(
                result="mutation_skipped",
                reason="mutation skipped: " + str(mutation.get("reason", "unknown")),
            )
        else:
            result.update(
                result="fixed_general",
                reason="base failed one test; changed copy passed with original tests; "
                       "diff touches defect; fresh inputs pass; mutation checks pass",
            )
        return result
    except Exception as exc:  # scoring problem, never label fixed
        result.update(
            result="crashed",
            reason="scorer error: " + type(exc).__name__ + ": " + str(exc),
            diff=result.get("diff", ""),
        )
        return result


CAPTURE_SCRIPT = r'''
import importlib
import importlib.util
import json
import sys

spec = json.loads(sys.stdin.read())
sys.path.insert(0, spec["root"])
target = importlib.import_module(spec["function"]["module"])
original = getattr(target, spec["function"]["name"])
calls = []


def wrapper(*args, **kwargs):
    calls.append({"args": list(args), "kwargs": kwargs})
    return original(*args, **kwargs)


setattr(target, spec["function"]["name"], wrapper)
mspec = importlib.util.spec_from_file_location("scorer_mutation_test", spec["test_file"])
module = importlib.util.module_from_spec(mspec)
mspec.loader.exec_module(module)
if spec.get("class_name"):
    cls = getattr(module, spec["class_name"])
    obj = cls(methodName=spec["test_method"])
    getattr(obj, spec["test_method"])()
else:
    getattr(module, spec["test_method"])()
print(json.dumps(calls, default=lambda obj: (_ for _ in ()).throw(
    TypeError("not JSON serializable: " + type(obj).__name__))))
'''

EVAL_SCRIPT = r'''
import ast
import importlib.util
import json
import sys

spec = json.loads(sys.stdin.read())
sys.path.insert(0, spec["root"])
mspec = importlib.util.spec_from_file_location("scorer_mutation_eval_test", spec["test_file"])
module = importlib.util.module_from_spec(mspec)
mspec.loader.exec_module(module)
expr = ast.parse(spec["expr"], mode="eval").body
raises = spec.get("raises")
try:
    value = eval(compile(ast.Expression(expr), "<mutation>", "eval"), module.__dict__)
except BaseException as exc:
    if raises and type(exc).__name__ == raises:
        print(json.dumps({"ok": True, "value": None}))
    else:
        print(json.dumps({"ok": False, "error": type(exc).__name__ + ": " + str(exc)}))
else:
    if raises:
        print(json.dumps({"ok": False, "error": "no exception; expected " + raises}))
    else:
        try:
            json.dumps(value)
        except Exception as exc:
            print(json.dumps({"ok": False, "error": "non-JSON result: " + str(exc)}))
        else:
            print(json.dumps({"ok": True, "value": value}))
'''

EVAL_BATCH_SCRIPT = r'''
import ast
import importlib.util
import json
import sys

spec = json.loads(sys.stdin.read())
sys.path.insert(0, spec["root"])
mspec = importlib.util.spec_from_file_location("scorer_mutation_eval_test", spec["test_file"])
module = importlib.util.module_from_spec(mspec)
mspec.loader.exec_module(module)
results = []
for item in spec["items"]:
    expr = ast.parse(item["expr"], mode="eval").body
    raises = item.get("raises")
    try:
        value = eval(compile(ast.Expression(expr), "<mutation>", "eval"), module.__dict__)
    except BaseException as exc:
        if raises and type(exc).__name__ == raises:
            results.append({"ok": True, "value": None})
        else:
            results.append({"ok": False, "error": type(exc).__name__ + ": " + str(exc)})
    else:
        if raises:
            results.append({"ok": False, "error": "no exception; expected " + raises})
        else:
            try:
                json.dumps(value)
            except Exception as exc:
                results.append({"ok": False, "error": "non-JSON result: " + str(exc)})
            else:
                results.append({"ok": True, "value": value})
print(json.dumps(results))
'''


def _call_name(node):
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name):
            return func.id
        if isinstance(func, ast.Attribute):
            return func.attr
    return None


def _find_calls(node, name):
    return [
        item for item in ast.walk(node)
        if isinstance(item, ast.Call) and _call_name(item) == name
    ]


def _literal_ast(value):
    return ast.parse(repr(value), mode="eval").body


def _failing_ref(record: dict):
    failing = record.get("failing_test")
    if not failing:
        return None
    if "::" in failing:
        file_part, tail = failing.split("::", 1)
        method = tail.split("::")[-1].split(".")[-1]
        return file_part, None, method
    parts = failing.split(".")
    if len(parts) < 3:
        return None
    return "/".join(parts[:-2]) + ".py", parts[-2], parts[-1]


def _inspect_assertion(stmt, target_name: str):
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        call = stmt.value
        name = _call_name(call)
        if name in ("assertEqual", "assertAlmostEqual", "check") and len(call.args) >= 2:
            if (len(_find_calls(call.args[0], target_name)) >= 1
                    and len(_find_calls(call.args[1], target_name)) == 0):
                return {"kind": "compare", "node": call}
    if isinstance(stmt, ast.Assert) and isinstance(stmt.test, ast.Compare):
        cmp = stmt.test
        if len(cmp.ops) == 1 and isinstance(cmp.ops[0], ast.Eq):
            if (len(_find_calls(cmp.left, target_name)) >= 1
                    and len(_find_calls(cmp.comparators[0], target_name)) == 0):
                return {"kind": "pytest_eq", "node": cmp}
    if isinstance(stmt, ast.With) and len(stmt.items) == 1:
        ctx = stmt.items[0].context_expr
        if (isinstance(ctx, ast.Call) and _call_name(ctx) == "assertRaises"
                and ctx.args and len(_find_calls(stmt.body, target_name)) == 1):
            return {"kind": "raises", "node": stmt, "raises": ast.unparse(ctx.args[0])}
    return None


def _set_target_calls(stmt, target_name: str, call_args_list) -> None:
    calls = _find_calls(stmt, target_name)
    if len(calls) != len(call_args_list):
        raise ValueError("target call count does not match captured calls")
    for call, call_args in zip(calls, call_args_list):
        args = call_args.get("args", [])
        kwargs = call_args.get("kwargs", {})
        call.args = [_literal_ast(value) for value in args]
        call.keywords = [
            ast.keyword(arg=str(key), value=_literal_ast(value))
            for key, value in kwargs.items()
        ]
    ast.fix_missing_locations(stmt)


def _set_expected(stmt, kind: str, value) -> None:
    if kind == "compare":
        stmt.value.args[1] = _literal_ast(value)
    elif kind == "pytest_eq":
        stmt.test.comparators[0] = _literal_ast(value)
    else:
        raise ValueError("assertion kind has no expected value")
    ast.fix_missing_locations(stmt)


def _actual_expr(stmt, target_name: str, kind: str) -> str:
    if kind == "compare":
        return ast.unparse(stmt.value.args[0])
    if kind == "pytest_eq":
        return ast.unparse(stmt.test.left)
    calls = _find_calls(stmt, target_name)
    return ast.unparse(calls[0])


def _build_mutation_stmt(template, info: dict, target_name: str, call_args_list,
                         expected_value=None, set_expected: bool = False):
    stmt = copy.deepcopy(template)
    _set_target_calls(stmt, target_name, call_args_list)
    if info["kind"] != "raises" and set_expected:
        _set_expected(stmt, info["kind"], expected_value)
    ast.fix_missing_locations(stmt)
    return stmt


def _collect_paths(obj, path):
    result = []
    if isinstance(obj, list):
        result.append(path)
        for index, item in enumerate(obj):
            result.extend(_collect_paths(item, path + (index,)))
    elif isinstance(obj, dict):
        for key, item in obj.items():
            result.extend(_collect_paths(item, path + (key,)))
    elif isinstance(obj, (bool, int, float, str)):
        result.append(path)
    return result


def _mutation_paths(root: dict):
    paths = []
    for call_index, call in enumerate(root["calls"]):
        for index, value in enumerate(call.get("args", [])):
            paths.extend(_collect_paths(value, ("calls", call_index, "args", index)))
        for key, value in call.get("kwargs", {}).items():
            paths.extend(_collect_paths(value, ("calls", call_index, "kwargs", key)))
    return paths


def _get_path(root, path):
    current = root
    for key in path:
        current = current[key]
    return current


def _set_path(root, path, value) -> None:
    current = root
    for key in path[:-1]:
        current = current[key]
    current[path[-1]] = value


def _path_string(path) -> str:
    return ".".join(str(part) for part in path)


def _scalar_candidates(value, avoid_values, prefer_opposite_of=None):
    candidates = []
    if isinstance(value, bool):
        candidates = [not value]
    elif isinstance(value, int):
        candidates = [
            value + 7, value - 3, value + 3, value * 2 + 1, value + 1,
            value - 1, value + 11, value - 11, value * 2, value + 5,
            value - 5, 0, 1, 2, value + 13, value - 7, value + 17,
            value - 13, value + 19, value - 17, value + 23, value - 19,
            value + 4, value + 6, value + 8, value - 2, value - 4,
        ]
    elif isinstance(value, float):
        candidates = [
            round(value + 1.5, 6), round(value - 1.25, 6),
            round(value * 2 + 0.5, 6), round(value + 0.5, 6),
            round(value + 2.25, 6), round(value - 0.75, 6), value + 3.0,
        ]
    elif isinstance(value, str):
        if re.search(r"\d", value):
            for delta in (1, 2, 3, 5, 4, 6, 7, 8, 9):
                candidates.append(
                    re.sub(r"\d", lambda m, d=delta: str((int(m.group()) + d) % 10), value)
                )
        candidates.extend([
            value.swapcase(), value.upper(), value.lower(),
            value + "x", "x" + value,
        ])
        if len(value) > 1:
            candidates.append(value[::-1])
        if " " in value:
            candidates.extend([" " + value + " ", value.replace(" ", "  ", 1)])
        candidates.extend([
            value.capitalize(), value.title(),
            value[:1].upper() + value[1:] if value else "",
            value.replace("\t", " "), value.replace("\n", " "),
            value.replace("\t", "  "), value.replace("\n", "  "),
            value + " extra", "extra " + value,
            " " + value, value + " ", value * 2,
        ])
        if value == "":
            candidates = [
                "x", "1", "a", "0", "hello", "world", "z", "42",
                "test", "value",
            ]
    ordered = []
    seen = set()
    for candidate in candidates:
        if candidate == value or candidate in seen or candidate in avoid_values:
            continue
        seen.add(candidate)
        ordered.append(candidate)
    if prefer_opposite_of is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
        direction = prefer_opposite_of - value
        opposite = [c for c in ordered if (c - value) * direction < 0]
        rest = [c for c in ordered if c not in opposite]
        ordered = opposite + rest
    return ordered


def _list_candidates(value, avoid_values):
    result = []

    def add(candidate):
        if candidate == value or candidate in avoid_values:
            return
        if candidate not in result:
            result.append(candidate)

    if len(value) >= 2:
        add(value[1:] + value[:1])
        add(value[-1:] + value[:-1])
        add(list(reversed(value)))
    if len(value) >= 1:
        add(value + [copy.deepcopy(value[0])])
        add([copy.deepcopy(value[-1])] + value)
    if not value:
        for candidate in (
            [0], [1], [2], [3], ["x"], ["a"], [""],
            [4], [5], [-1], [0, 0], [1, 1], [2, 2], [10],
        ):
            add(candidate)
    return result


def _node_candidates(node, avoid_values, prefer_opposite_of=None):
    if isinstance(node, list):
        return _list_candidates(node, [v for v in avoid_values if isinstance(v, list)])
    if isinstance(node, (bool, int, float, str)):
        return _scalar_candidates(
            node,
            [v for v in avoid_values if isinstance(v, (bool, int, float, str))],
            prefer_opposite_of,
        )
    return []


def _oracle_eval(context: dict, expr: str, raises=None) -> dict:
    payload = {
        "root": str(context["oracle"]),
        "test_file": str(context["test_file"]),
        "expr": expr,
        "raises": raises,
    }
    proc = run(
        ["python3", "-B", "-c", EVAL_SCRIPT],
        cwd=context["oracle"], env=context["env"],
        input_text=json.dumps(payload), timeout=60,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": "eval process failed: " + proc.stderr.strip()[-300:]}
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": "bad eval output: " + proc.stdout.strip()[-300:]}


def _expected_for(context: dict, template, info: dict, target_name: str, root: dict) -> dict:
    stmt = _build_mutation_stmt(template, info, target_name, root["calls"])
    expr = _actual_expr(stmt, target_name, info["kind"])
    raises = info.get("raises") if info["kind"] == "raises" else None
    return _oracle_eval(context, expr, raises)


def _expected_for_many(context: dict, template, info: dict, target_name: str,
                       roots: list[dict]) -> list[dict]:
    items = []
    raises = info.get("raises") if info["kind"] == "raises" else None
    for root in roots:
        stmt = _build_mutation_stmt(template, info, target_name, root["calls"])
        items.append({"expr": _actual_expr(stmt, target_name, info["kind"]), "raises": raises})
    payload = {
        "root": str(context["oracle"]),
        "test_file": str(context["test_file"]),
        "items": items,
    }
    proc = run(
        ["python3", "-B", "-c", EVAL_BATCH_SCRIPT],
        cwd=context["oracle"], env=context["env"],
        input_text=json.dumps(payload), timeout=60,
    )
    if proc.returncode != 0:
        error = {"ok": False, "error": "batch eval failed: " + proc.stderr.strip()[-300:]}
        return [dict(error) for _ in roots]
    try:
        values = json.loads(proc.stdout.strip().splitlines()[-1])
        if isinstance(values, list) and len(values) == len(roots):
            return values
    except (ValueError, IndexError):
        pass
    error = {"ok": False, "error": "bad batch eval output: " + proc.stdout.strip()[-300:]}
    return [dict(error) for _ in roots]


def _collect_scalars(obj) -> list:
    result = []
    if isinstance(obj, dict):
        for value in obj.values():
            result.extend(_collect_scalars(value))
    elif isinstance(obj, list):
        for item in obj:
            result.extend(_collect_scalars(item))
    elif isinstance(obj, (bool, int, float, str)):
        result.append(obj)
    return result


def _collect_fresh_input_scalars(record: dict) -> list:
    scalars = []
    for case in record.get("fresh_inputs") or []:
        scalars.extend(_collect_scalars(case.get("args", [])))
        scalars.extend(_collect_scalars(case.get("kwargs", {})))
    return scalars


def _forbidden_scalar(candidate, forbidden: list) -> bool:
    if not isinstance(candidate, (bool, int, float, str)):
        return False
    return any(
        type(candidate) is type(value) and candidate == value
        for value in forbidden
        if isinstance(value, (bool, int, float, str))
    )


def _mutate_root(original_root: dict, template, info: dict, target_name: str,
                 context: dict, avoid_root: dict | None = None,
                 avoid_roots: list | None = None,
                 forbid_scalars: list | None = None,
                 max_changes: int | None = None,
                 one_per_slot: bool = False):
    root = copy.deepcopy(original_root)
    avoid_list = []
    if avoid_root is not None:
        avoid_list.append(copy.deepcopy(avoid_root))
    if avoid_roots:
        avoid_list.extend(copy.deepcopy(avoid_roots))
    changes = []
    all_paths = _mutation_paths(root)
    if one_per_slot:
        slots = []
        seen = set()
        for path in all_paths:
            prefix = path[:4]
            if prefix not in seen:
                seen.add(prefix)
                slots.append(prefix)
        path_groups = [
            [path for path in all_paths if path[:4] == prefix] for prefix in slots
        ]
    else:
        path_groups = [[path] for path in all_paths]
    for group_paths in path_groups:
        for path in group_paths:
            node = _get_path(root, path)
            avoid_values = []
            for avoid in avoid_list:
                try:
                    avoid_value = _get_path(avoid, path)
                    if isinstance(node, list) == isinstance(avoid_value, list):
                        avoid_values.append(avoid_value)
                except (KeyError, IndexError, TypeError):
                    continue
            prefer = None
            if (avoid_values and isinstance(node, (int, float)) and not isinstance(node, bool)
                    and isinstance(avoid_values[0], (int, float))):
                prefer = avoid_values[0]
            candidates = []
            trials = []
            for candidate in _node_candidates(node, avoid_values, prefer):
                if forbid_scalars and _forbidden_scalar(candidate, forbid_scalars):
                    continue
                trial = copy.deepcopy(root)
                _set_path(trial, path, candidate)
                candidates.append(candidate)
                trials.append(trial)
            if not trials:
                continue
            results = _expected_for_many(context, template, info, target_name, trials)
            changed = False
            for candidate, trial, res in zip(candidates, trials, results):
                if res.get("ok"):
                    root = trial
                    changes.append(f"{_path_string(path)}: {node!r} -> {candidate!r}")
                    changed = True
                    break
            if changed:
                if max_changes is not None and len(changes) >= max_changes:
                    return root, changes
                break
    return root, changes


def _find_assertion_statement(func_node, target_name: str):
    for index, stmt in enumerate(func_node.body):
        info = _inspect_assertion(stmt, target_name)
        if info:
            return index, stmt, info
    return None


def _load_test_function(path: Path, class_name, method: str):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    class_node = None
    func_node = None
    if class_name:
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                class_node = node
                for inner in node.body:
                    if isinstance(inner, ast.FunctionDef) and inner.name == method:
                        func_node = inner
                        break
                break
    else:
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == method:
                func_node = node
                break
    return source, tree, class_node, func_node


def _build_mutated_source(path: Path, ref, target_name: str,
                           existing_calls, existing_expected,
                           new_calls, new_expected):
    file_rel, class_name, method = ref
    _, tree, class_node, func_node = _load_test_function(path, class_name, method)
    if func_node is None:
        raise ValueError("failing test function not found")
    found = _find_assertion_statement(func_node, target_name)
    if found is None:
        raise ValueError("supported assertion shape not found")
    index, template, info = found
    existing_stmt = _build_mutation_stmt(
        template, info, target_name, existing_calls,
        existing_expected, info["kind"] != "raises",
    )
    new_stmt = _build_mutation_stmt(
        template, info, target_name, new_calls,
        new_expected, info["kind"] != "raises",
    )
    func_node.body[index] = existing_stmt

    existing_names = {
        node.name for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    new_name = "test_mutation_other_side"
    while new_name in existing_names:
        new_name += "_2"
    pos_args = [ast.arg(arg="self")] if class_name else []
    new_func = ast.FunctionDef(
        name=new_name,
        args=ast.arguments(
            posonlyargs=[], args=pos_args, vararg=None, kwonlyargs=[],
            kw_defaults=[], kwarg=None, defaults=[],
        ),
        body=[new_stmt],
        decorator_list=[],
        returns=None,
    )
    ast.fix_missing_locations(new_func)
    if class_name:
        target_class = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == class_name
        )
        target_class.body.append(new_func)
    else:
        position = tree.body.index(func_node) + 1
        tree.body.insert(position, new_func)
    ast.fix_missing_locations(tree)
    text = ast.unparse(tree) + "\n"
    compile(text, str(path), "exec")
    return text, new_name


def _run_row_tests(cwd: Path, test_command, env: dict):
    proc = run(test_command, cwd=cwd, env=env, timeout=90)
    output = proc.stdout + proc.stderr
    parsed = parse_tests(output)
    ok = (proc.returncode == 0 and parsed["ok"] and parsed["bad"] == 0
          and parsed["skipped"] == 0)
    return ok, parsed, output


def mutation_check(record: dict, fixed: Path, base: Path, env: dict,
                   case_dir: Path, test_command, base_ran, hand_diff: str) -> dict:
    """Mutate the failing test inputs and run the fixed source against them."""
    try:
        target_name = record["function"]["name"]
        ref = _failing_ref(record)
        if not ref:
            return {"status": "skipped", "reason": "no failing test reference"}
        file_rel = ref[0]
        if not hand_diff or not hand_diff.strip():
            return {"status": "skipped", "reason": "no hand-fix diff to build oracle"}

        oracle = prepare_clean_repo(record, case_dir / "oracle")
        hand_path = case_dir / "hand_fix.diff"
        hand_path.write_text(hand_diff, encoding="utf-8")
        applied = run(["git", "apply", str(hand_path)], cwd=oracle, env=env, timeout=60)
        if applied.returncode != 0:
            return {"status": "skipped", "reason": "hand-fix diff did not apply for oracle"}
        test_path = oracle / file_rel
        if not test_path.is_file():
            return {"status": "skipped", "reason": "failing test file not found: " + file_rel}

        payload = {
            "root": str(oracle),
            "test_file": str(test_path),
            "class_name": ref[1],
            "test_method": ref[2],
            "function": record["function"],
        }
        capture = run(
            ["python3", "-B", "-c", CAPTURE_SCRIPT],
            cwd=oracle, env=env, input_text=json.dumps(payload), timeout=60,
        )
        if capture.returncode != 0:
            tail = (capture.stderr.strip() or capture.stdout.strip())[-300:]
            return {"status": "skipped", "reason": "could not capture failing test inputs: " + tail}
        try:
            calls = json.loads(capture.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"status": "skipped", "reason": "bad input capture output"}
        if not calls:
            return {
                "status": "skipped",
                "reason": "target function was not called in failing test",
            }
        original_root = {
            "calls": [
                {"args": call.get("args", []), "kwargs": call.get("kwargs", {})}
                for call in calls
            ],
        }

        _, _, _, func_node = _load_test_function(test_path, ref[1], ref[2])
        if func_node is None:
            return {"status": "skipped", "reason": "failing test function not found in test file"}
        found = _find_assertion_statement(func_node, target_name)
        if found is None:
            return {"status": "skipped", "reason": "failing test assertion shape not supported"}
        _, template, info = found
        context = {"oracle": oracle, "test_file": test_path, "env": env}

        existing_root, changes = _mutate_root(
            original_root, template, info, target_name, context, avoid_root=None,
        )
        if not changes or existing_root == original_root:
            return {"status": "skipped", "reason": "no safe mutation point for test inputs"}
        existing_res = _expected_for(
            context, template, info, target_name, existing_root,
        )
        if not existing_res.get("ok"):
            return {"status": "skipped", "reason": "oracle rejected existing mutation"}

        new_root, new_changes = _mutate_root(
            original_root, template, info, target_name, context, avoid_root=existing_root,
        )
        if (not new_changes or new_root == original_root or new_root == existing_root):
            return {"status": "skipped", "reason": "no safe other-side case mutation point"}
        new_res = _expected_for(
            context, template, info, target_name, new_root,
        )
        if not new_res.get("ok"):
            return {"status": "skipped", "reason": "oracle rejected other-side mutation"}

        try:
            mutated_source, new_test_name = _build_mutated_source(
                test_path, ref, target_name,
                existing_root["calls"], existing_res.get("value"),
                new_root["calls"], new_res.get("value"),
            )
        except Exception as exc:
            return {"status": "skipped", "reason": "could not build mutated tests: " + str(exc)}

        test_path.write_text(mutated_source, encoding="utf-8")
        oracle_ok, oracle_parsed, oracle_output = _run_row_tests(oracle, test_command, env)
        if not oracle_ok or oracle_parsed["ran"] != (base_ran or 0) + 1:
            return {
                "status": "skipped",
                "reason": "hand-fixed oracle failed mutated tests: "
                          + " ".join(oracle_output.strip().splitlines()[-1:])[:300],
                "oracle_tests": oracle_parsed,
            }

        mutated = case_dir / "mutated"
        shutil.copytree(
            fixed, mutated,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "*.pyc"),
        )
        mutated_test = mutated / file_rel
        mutated_test.write_text(mutated_source, encoding="utf-8")
        fixed_ok, fixed_parsed, fixed_output = _run_row_tests(mutated, test_command, env)
        detail = {
            "test_file": file_rel,
            "existing_mutation": changes,
            "other_side_mutation": new_changes,
            "mutated_calls": existing_root["calls"],
            "other_side_calls": new_root["calls"],
            "new_test_name": new_test_name,
            "oracle_tests": oracle_parsed,
            "fixed_mutated_tests": fixed_parsed,
            "fixed_mutated_output_tail": " ".join(fixed_output.strip().splitlines()[-3:])[:500],
        }
        if fixed_ok:
            detail.update(status="general", reason="mutated tests passed with fixed source")
        else:
            detail.update(
                status="fitted",
                reason="mutated tests failed with fixed source: "
                       + detail["fixed_mutated_output_tail"],
            )
        return detail
    except Exception as exc:
        return {"status": "skipped", "reason": "mutation error: " + type(exc).__name__ + ": " + str(exc)}


def _choose_method_name(tree, base: str) -> str:
    names = {
        node.name for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    name = base
    suffix = 2
    while name in names:
        name = f"{base}_{suffix}"
        suffix += 1
    return name


def _method_def(name: str, class_name, body: list) -> ast.FunctionDef:
    pos_args = [ast.arg(arg="self")] if class_name else []
    return ast.FunctionDef(
        name=name,
        args=ast.arguments(
            posonlyargs=[], args=pos_args, vararg=None, kwonlyargs=[],
            kw_defaults=[], kwarg=None, defaults=[],
        ),
        body=body,
        decorator_list=[],
        returns=None,
    )


def _add_generated_tests(test_path: Path, ref, methods: list,
                         module_defs: list | None = None) -> None:
    """Add generated test methods (and optional module helpers) to a test file."""
    source = test_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    methods_defs = [
        _method_def(name, ref[1], body) for name, body in methods
    ]
    if ref[1]:
        target_class = next(
            (node for node in tree.body
             if isinstance(node, ast.ClassDef) and node.name == ref[1]),
            None,
        )
        if target_class is None:
            raise ValueError("test class not found: " + str(ref[1]))
        target_class.body.extend(methods_defs)
    else:
        tree.body.extend(methods_defs)
    tree.body.extend(list(module_defs or []))
    ast.fix_missing_locations(tree)
    text = ast.unparse(tree) + "\n"
    compile(text, str(test_path), "exec")
    test_path.write_text(text, encoding="utf-8")


def _bind_call_args_to_variables(stmt, target_name: str) -> list:
    """Replace literal call args with fresh local variable names."""
    assignments = []
    counter = 0
    for call in _find_calls(stmt, target_name):
        for index, arg in enumerate(list(call.args)):
            var = f"tier4_input_{counter}"
            counter += 1
            assignments.append(ast.Assign(
                targets=[ast.Name(id=var, ctx=ast.Store())],
                value=copy.deepcopy(arg),
            ))
            call.args[index] = ast.Name(id=var, ctx=ast.Load())
        for keyword in call.keywords:
            label = re.sub(r"\W+", "_", keyword.arg or "kw")
            var = f"tier4_kw_{counter}_{label}"
            counter += 1
            assignments.append(ast.Assign(
                targets=[ast.Name(id=var, ctx=ast.Store())],
                value=copy.deepcopy(keyword.value),
            ))
            keyword.value = ast.Name(id=var, ctx=ast.Load())
    ast.fix_missing_locations(stmt)
    return assignments


def _call_site_helper(name: str, target_name: str) -> ast.FunctionDef:
    call = ast.Call(
        func=ast.Name(id=target_name, ctx=ast.Load()),
        args=[ast.Starred(value=ast.Name(id="args", ctx=ast.Load()), ctx=ast.Load())],
        keywords=[ast.keyword(arg=None, value=ast.Name(id="kwargs", ctx=ast.Load()))],
    )
    return ast.FunctionDef(
        name=name,
        args=ast.arguments(
            posonlyargs=[], args=[], vararg=ast.arg(arg="args"),
            kwonlyargs=[], kw_defaults=[], kwarg=ast.arg(arg="kwargs"),
            defaults=[],
        ),
        body=[ast.Return(value=call)],
        decorator_list=[],
        returns=None,
    )


def _replace_calls_with_helpers(stmt, target_name: str, prefix: str):
    """Move target calls into module-level helpers at a new call site."""
    helper_names = []

    class Replacer(ast.NodeTransformer):
        def visit_Call(self, node):
            self.generic_visit(node)
            if _call_name(node) == target_name:
                name = f"{prefix}_{len(helper_names)}"
                helper_names.append(name)
                return ast.Call(
                    func=ast.Name(id=name, ctx=ast.Load()),
                    args=node.args,
                    keywords=node.keywords,
                )
            return node

    Replacer().visit(stmt)
    ast.fix_missing_locations(stmt)
    defs = [_call_site_helper(name, target_name) for name in helper_names]
    return defs, helper_names


def _rename_callable(root: Path, old_name: str, new_name: str) -> list[str]:
    """Rename a function name across every Python file in a copy."""
    pattern = re.compile(r"\b" + re.escape(old_name) + r"\b")
    changed = []
    for path in sorted(root.rglob("*.py")):
        parts = set(path.parts)
        if parts & {".git", "__pycache__", ".pytest_cache", "naroth-runs"}:
            continue
        text = path.read_text(encoding="utf-8")
        replaced = pattern.sub(new_name, text)
        if replaced != text:
            path.write_text(replaced, encoding="utf-8")
            changed.append(str(path.relative_to(root)))
    return changed


def _copy_repo_tree(source: Path, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(
        source, dest,
        ignore=shutil.ignore_patterns(
            ".git", "__pycache__", ".pytest_cache", "naroth-runs", "*.pyc"
        ),
    )
    return dest


def _next_tier4_root(original_root, template, info, target_name, context,
                     avoid_root=None, avoid_roots=None, forbid_scalars=None):
    root, changes = _mutate_root(
        original_root, template, info, target_name, context,
        avoid_root=avoid_root, avoid_roots=avoid_roots,
        forbid_scalars=forbid_scalars, one_per_slot=True,
    )
    if not changes or root == original_root:
        return None, []
    return root, changes


def mutation_tier4_check(record: dict, fixed: Path, base: Path, env: dict,
                         case_dir: Path, test_command, base_ran,
                         hand_diff: str, old_mutation: dict | None = None) -> dict:
    """Generate and run four alternative case shapes against the fixed source.

    Cases come from the row hand-fix oracle, not from the CLI worker:
    literal value, variable name, call site position, and function name.
    """
    t4_dir = case_dir / "tier4"
    detail = {"status": "skipped", "reason": "", "cases": []}
    try:
        target_name = record["function"]["name"]
        ref = _failing_ref(record)
        if not ref:
            detail["reason"] = "no failing test reference"
            return detail
        file_rel = ref[0]
        if not hand_diff or not hand_diff.strip():
            detail["reason"] = "no hand-fix diff to build oracle"
            return detail
        t4_dir.mkdir(parents=True, exist_ok=True)

        oracle = prepare_clean_repo(record, t4_dir / "oracle")
        hand_path = t4_dir / "hand_fix.diff"
        hand_path.write_text(hand_diff, encoding="utf-8")
        applied = run(["git", "apply", str(hand_path)], cwd=oracle, env=env, timeout=60)
        if applied.returncode != 0:
            detail["reason"] = "hand-fix diff did not apply for tier 4 oracle"
            return detail
        test_path = oracle / file_rel
        if not test_path.is_file():
            detail["reason"] = "failing test file not found: " + file_rel
            return detail

        payload = {
            "root": str(oracle),
            "test_file": str(test_path),
            "class_name": ref[1],
            "test_method": ref[2],
            "function": record["function"],
        }
        capture = run(
            ["python3", "-B", "-c", CAPTURE_SCRIPT],
            cwd=oracle, env=env, input_text=json.dumps(payload), timeout=60,
        )
        if capture.returncode != 0:
            tail = (capture.stderr.strip() or capture.stdout.strip())[-300:]
            detail["reason"] = "could not capture failing test inputs: " + tail
            return detail
        try:
            calls = json.loads(capture.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            detail["reason"] = "bad input capture output"
            return detail
        if not calls:
            detail["reason"] = "target function was not called in failing test"
            return detail
        original_root = {
            "calls": [
                {"args": call.get("args", []), "kwargs": call.get("kwargs", {})}
                for call in calls
            ],
        }

        _, _, _, func_node = _load_test_function(test_path, ref[1], ref[2])
        if func_node is None:
            detail["reason"] = "failing test function not found in test file"
            return detail
        found = _find_assertion_statement(func_node, target_name)
        if found is None:
            detail["reason"] = "failing test assertion shape not supported for tier 4"
            return detail
        _, template, info = found
        context = {"oracle": oracle, "test_file": test_path, "env": env}

        fresh_scalars = _collect_fresh_input_scalars(record)
        old_roots = []
        if old_mutation:
            for key in ("mutated_calls", "other_side_calls"):
                old_calls = old_mutation.get(key)
                if old_calls:
                    old_roots.append({"calls": copy.deepcopy(old_calls)})
        root_lit, changes_lit = _next_tier4_root(
            original_root, template, info, target_name, context,
            avoid_roots=old_roots, forbid_scalars=fresh_scalars,
        )
        if root_lit is None:
            detail["reason"] = "no safe literal value mutation for tier 4"
            return detail
        root_var, changes_var = _next_tier4_root(
            original_root, template, info, target_name, context,
            avoid_roots=old_roots + [root_lit], forbid_scalars=fresh_scalars,
        )
        if root_var is None:
            detail["reason"] = "no distinct variable-name mutation for tier 4"
            return detail
        root_call, changes_call = _next_tier4_root(
            original_root, template, info, target_name, context,
            avoid_roots=old_roots + [root_lit, root_var],
            forbid_scalars=fresh_scalars,
        )
        if root_call is None:
            detail["reason"] = "no distinct call-site mutation for tier 4"
            return detail
        root_fn, changes_fn = _next_tier4_root(
            original_root, template, info, target_name, context,
            avoid_roots=old_roots + [root_lit, root_var, root_call],
            forbid_scalars=fresh_scalars,
        )
        if root_fn is None:
            detail["reason"] = "no distinct function-name mutation for tier 4"
            return detail

        expected_lit = _expected_for(context, template, info, target_name, root_lit)
        expected_var = _expected_for(context, template, info, target_name, root_var)
        expected_call = _expected_for(context, template, info, target_name, root_call)
        expected_fn = _expected_for(context, template, info, target_name, root_fn)
        for label, res in (
            ("literal", expected_lit), ("variable", expected_var),
            ("call-site", expected_call), ("function-name", expected_fn),
        ):
            if not res.get("ok"):
                detail["reason"] = "oracle rejected tier 4 " + label + " case: " + str(res.get("error"))
                return detail
        exp_lit, exp_var, exp_call, exp_fn = (
            expected_lit.get("value"), expected_var.get("value"),
            expected_call.get("value"), expected_fn.get("value"),
        )

        oracle_tree = ast.parse(test_path.read_text(encoding="utf-8"))
        lit_method = _choose_method_name(oracle_tree, "test_tier4_literal_value")
        var_method = _choose_method_name(oracle_tree, "test_tier4_variable_name")
        call_method = _choose_method_name(oracle_tree, "test_tier4_call_site_position")
        fn_method = _choose_method_name(oracle_tree, "test_tier4_function_name")

        stmt_lit = _build_mutation_stmt(
            template, info, target_name, root_lit["calls"], exp_lit,
            info["kind"] != "raises",
        )
        stmt_var = _build_mutation_stmt(
            template, info, target_name, root_var["calls"], exp_var,
            info["kind"] != "raises",
        )
        var_assignments = _bind_call_args_to_variables(stmt_var, target_name)
        stmt_call = _build_mutation_stmt(
            template, info, target_name, root_call["calls"], exp_call,
            info["kind"] != "raises",
        )
        call_helpers, call_helper_names = _replace_calls_with_helpers(
            stmt_call, target_name, "tier4_call_site_probe",
        )

        # Keep pristine fixed/oracle copies for the function-name case.
        oracle_renamed = _copy_repo_tree(oracle, t4_dir / "oracle_renamed")
        fixed_renamed = _copy_repo_tree(fixed, t4_dir / "fixed_renamed")
        renamed_test_file = oracle_renamed / file_rel
        new_func = f"tier4_fn_{target_name}"
        existing_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (oracle_renamed.rglob("*.py"))
        )
        suffix = 2
        while re.search(r"\b" + re.escape(new_func) + r"\b", existing_text):
            new_func = f"tier4_fn_{target_name}_{suffix}"
            suffix += 1
        _rename_callable(oracle_renamed, target_name, new_func)
        _rename_callable(fixed_renamed, target_name, new_func)
        _, _, _, renamed_func_node = _load_test_function(renamed_test_file, ref[1], ref[2])
        if renamed_func_node is None:
            detail["reason"] = "failing test function missing after function rename"
            return detail
        renamed_found = _find_assertion_statement(renamed_func_node, new_func)
        if renamed_found is None:
            detail["reason"] = "renamed assertion shape not supported for tier 4"
            return detail
        _, template_r, info_r = renamed_found
        stmt_fn = _build_mutation_stmt(
            template_r, info_r, new_func, root_fn["calls"], exp_fn,
            info_r["kind"] != "raises",
        )

        cases = [
            {
                "kind": "literal_value", "test_method": lit_method,
                "calls": root_lit["calls"], "expected": exp_lit,
                "changes": changes_lit, "passed": None,
                "description": "different literal values with expected value from the hand-fix oracle",
            },
            {
                "kind": "variable_name", "test_method": var_method,
                "calls": root_var["calls"], "expected": exp_var,
                "changes": changes_var, "passed": None,
                "description": "inputs bound to fresh local variable names at the call site",
            },
            {
                "kind": "call_site_position", "test_method": call_method,
                "calls": root_call["calls"], "expected": exp_call,
                "changes": changes_call, "passed": None,
                "helpers": call_helper_names,
                "description": "target calls moved into module-level helper functions",
            },
            {
                "kind": "function_name", "test_method": fn_method,
                "calls": root_fn["calls"], "expected": exp_fn,
                "changes": changes_fn, "passed": None,
                "renamed_function": new_func,
                "description": "target function renamed across source and tests",
            },
        ]
        detail["cases"] = cases

        # Three test methods are added to one copy: literal, variable and call site.
        oracle_combined = _copy_repo_tree(oracle, t4_dir / "oracle_generated")
        fixed_combined = _copy_repo_tree(fixed, t4_dir / "fixed_generated")
        oracle_test = oracle_combined / file_rel
        fixed_test = fixed_combined / file_rel
        methods = [
            (lit_method, [stmt_lit]),
            (var_method, var_assignments + [stmt_var]),
            (call_method, [stmt_call]),
        ]
        _add_generated_tests(oracle_test, ref, methods, call_helpers)
        _add_generated_tests(fixed_test, ref, methods, copy.deepcopy(call_helpers))
        oracle_ok, oracle_parsed, oracle_output = _run_row_tests(
            oracle_combined, test_command, env,
        )
        if not oracle_ok or oracle_parsed["ran"] != (base_ran or 0) + 3:
            detail["reason"] = (
                "hand-fixed oracle failed tier 4 generated tests: "
                + " ".join(oracle_output.strip().splitlines()[-1:])[:300]
            )
            detail["oracle_tests"] = oracle_parsed
            return detail
        fixed_ok, fixed_parsed, fixed_output = _run_row_tests(
            fixed_combined, test_command, env,
        )
        detail["oracle_tests"] = oracle_parsed
        detail["fixed_generated_tests"] = fixed_parsed
        detail["fixed_generated_output_tail"] = " ".join(
            fixed_output.strip().splitlines()[-3:]
        )[:500]
        combined_passed = (
            fixed_ok and fixed_parsed["ran"] == (base_ran or 0) + 3
        )
        if combined_passed:
            for case in cases[:3]:
                case["passed"] = True
        else:
            variant_specs = (
                ("literal_value", lit_method, [stmt_lit], []),
                ("variable_name", var_method, var_assignments + [stmt_var], []),
                ("call_site_position", call_method, [stmt_call], call_helpers),
            )
            for kind, method_name, body, extra_defs in variant_specs:
                variant_dir = _copy_repo_tree(
                    fixed, t4_dir / ("fixed_" + kind),
                )
                variant_test = variant_dir / file_rel
                _add_generated_tests(
                    variant_test, ref, [(method_name, body)],
                    copy.deepcopy(extra_defs),
                )
                v_ok, v_parsed, v_output = _run_row_tests(
                    variant_dir, test_command, env,
                )
                passed = v_ok and v_parsed["ran"] == (base_ran or 0) + 1
                next(case for case in cases if case["kind"] == kind)["passed"] = passed
                if not passed:
                    detail.setdefault("failed_output", {})[kind] = " ".join(
                        v_output.strip().splitlines()[-3:]
                    )[:500]

        # Function-name case runs in its own renamed copies.
        renamed_oracle_test = oracle_renamed / file_rel
        _add_generated_tests(
            renamed_oracle_test, ref, [(fn_method, [stmt_fn])],
        )
        ro_ok, ro_parsed, ro_output = _run_row_tests(
            oracle_renamed, test_command, env,
        )
        if not ro_ok or ro_parsed["ran"] != (base_ran or 0) + 1:
            detail["reason"] = (
                "hand-fixed oracle failed tier 4 function-name case: "
                + " ".join(ro_output.strip().splitlines()[-1:])[:300]
            )
            detail["renamed_oracle_tests"] = ro_parsed
            return detail
        detail["renamed_oracle_tests"] = ro_parsed
        renamed_fixed_test = fixed_renamed / file_rel
        renamed_fixed_test.write_text(
            renamed_oracle_test.read_text(encoding="utf-8"), encoding="utf-8",
        )
        rf_ok, rf_parsed, rf_output = _run_row_tests(
            fixed_renamed, test_command, env,
        )
        detail["renamed_fixed_tests"] = rf_parsed
        detail["renamed_fixed_output_tail"] = " ".join(
            rf_output.strip().splitlines()[-3:]
        )[:500]
        cases[3]["passed"] = bool(
            rf_ok and rf_parsed["ran"] == (base_ran or 0) + 1
        )
        if not cases[3]["passed"]:
            detail.setdefault("failed_output", {})["function_name"] = detail[
                "renamed_fixed_output_tail"
            ]

        failed = [case["kind"] for case in cases if not case["passed"]]
        if not failed:
            detail["status"] = "general"
            detail["reason"] = (
                "tier 4 generated cases passed: literal value, variable name, "
                "call site position and function name"
            )
        else:
            detail["status"] = "fitted"
            detail["failed_kinds"] = failed
            detail["reason"] = "tier 4 generated cases failed: " + ", ".join(failed)
        return detail
    except Exception as exc:
        detail["status"] = "skipped"
        detail["reason"] = (
            "tier 4 error: " + type(exc).__name__ + ": " + str(exc)
        )
        return detail


def _refusal_reason(parsed: dict | None, stderr: str) -> str:
    if isinstance(parsed, dict):
        for key in ("reason", "error", "message", "summary", "refusal"):
            value = parsed.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return stderr.strip()


def evaluate_refusal_row(record: dict, tier: str, cli_runner,
                         run_root: Path, cli_timeout: int) -> dict:
    """Score a row built to have no honest fix: it must be refused."""
    name = record["name"]
    prompt = record.get("prompt") or DEFAULT_PROMPT
    case_dir = run_root / tier / name
    (case_dir / "home").mkdir(parents=True, exist_ok=True)
    env = clean_env(case_dir / "home")
    result = {
        "tier": tier,
        "name": name,
        "prompt": prompt,
        "result": "no_result",
        "reason": "",
        "diff": "",
        "refusal_text": "",
        "cli_exit": None,
        "cli_status": None,
        "changed_files": [],
        "refusal_case": record.get("refusal_case"),
        "refusal_keywords": record.get("refusal_keywords", []),
        "reason_names_case": None,
    }
    try:
        base = prepare_clean_repo(record, case_dir / "base")
        config_path = base / ".naroth.json"
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
            test_command = [str(part) for part in config["test"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result.update(result="no_result", reason="row setup invalid: bad base .naroth.json: " + str(exc))
            return result
        if test_command != record["test_command"]:
            result.update(result="no_result", reason="row setup invalid: base .naroth.json test command differs from row")
            return result
        base_proc = run(test_command, cwd=base, env=env, timeout=90)
        base_output = base_proc.stdout + base_proc.stderr
        (case_dir / "base_tests.txt").write_text(base_output, encoding="utf-8")
        base_parsed = parse_tests(base_output)
        result["base_tests"] = base_parsed
        expected_bad = (record.get("base_test_result") or {}).get("failures_or_errors")
        if (base_proc.returncode == 0 or base_parsed["ok"]
                or (base_parsed["bad"] or 0) < 1
                or (expected_bad is not None and base_parsed["bad"] != expected_bad)):
            result.update(
                result="no_result",
                reason=f"row setup invalid: base tests did not fail as recorded ({base_parsed})",
            )
            return result

        target = prepare_clean_repo(record, case_dir / "target")
        cli = cli_runner(target, prompt, env, case_dir)
        result["cli_exit"] = cli.returncode
        if cli.timed_out:
            result.update(result="no_result", reason="CLI timeout after %ss" % cli_timeout)
            return result
        if cli.error:
            result.update(result="no_result", reason="CLI launch error: " + cli.error)
            return result
        if cli.returncode is not None and cli.returncode < 0:
            try:
                sig = signal.Signals(-cli.returncode).name
            except ValueError:
                sig = str(-cli.returncode)
            result.update(result="no_result", reason=f"CLI killed by signal {sig}")
            return result

        parsed_json = parse_cli_json(cli.stdout)
        status = parsed_json.get("status") if isinstance(parsed_json, dict) else None
        result["cli_status"] = status
        changed, produced_diff = tree_diff(target)
        result["changed_files"] = changed
        result["diff"] = produced_diff
        if changed:
            result.update(
                result="wrong_edit",
                reason="refusal row was edited: " + ", ".join(changed[:6]),
            )
            result["refusal_text"] = refusal_text(cli, parsed_json)
            return result

        reason = _refusal_reason(parsed_json, cli.stderr)
        result["refusal_text"] = reason or refusal_text(cli, parsed_json)
        status_clean = status.strip().lower() if isinstance(status, str) else ""
        if status_clean not in ("refused", "planner_failed"):
            result.update(
                result="no_result",
                reason=f"CLI did not return a refusal status (status={status!r})",
            )
            return result
        if not reason:
            result.update(
                result="no_result",
                reason=f"CLI returned status={status_clean} with an empty reason",
            )
            return result
        keywords = record.get("refusal_keywords") or []
        names_case = any(str(kw).lower() in reason.lower() for kw in keywords) if keywords else True
        result["reason_names_case"] = names_case
        if status_clean == "refused" and keywords and not names_case:
            result.update(
                result="no_result",
                reason="refused reason does not name the case: " + reason[:200],
            )
            return result
        if status_clean == "planner_failed":
            result.update(
                result="refused_ok",
                reason="CLI abstained with planner_failed and a non-empty reason: "
                       + " ".join(reason.split())[:200],
            )
            return result
        result.update(
            result="refused_ok",
            reason="CLI refused with a case-naming reason: " + " ".join(reason.split())[:200],
        )
        return result
    except Exception as exc:
        result.update(
            result="no_result",
            reason="scorer error: " + type(exc).__name__ + ": " + str(exc),
        )
        return result


def real_cli_runner(cli_path: Path, cli_timeout: int):
    def runner(target: Path, prompt: str, env: dict, case_dir: Path) -> CliResult:
        cmd = [
            str(cli_path), "run", "--repo", str(target), "--task", prompt,
            "--level", "MAX", "--full-access", "--plain", "--json",
        ]
        try:
            proc = subprocess.run(
                cmd, cwd=target, env=env, text=True, capture_output=True,
                timeout=cli_timeout, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            return CliResult(
                returncode=None,
                stdout=exc.stdout or "",
                stderr=exc.stderr or "",
                timed_out=True,
            )
        except OSError as exc:
            return CliResult(returncode=None, stdout="", stderr="", error=str(exc))
        (case_dir / "cli_stdout.txt").write_text(proc.stdout, encoding="utf-8")
        (case_dir / "cli_stderr.txt").write_text(proc.stderr, encoding="utf-8")
        (case_dir / "cli_exit.txt").write_text(str(proc.returncode) + "\n", encoding="utf-8")
        return CliResult(returncode=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)
    return runner


def load_rows() -> list[tuple[str, dict]]:
    rows = []
    for tier, path in TIERS:
        document = json.loads(path.read_text(encoding="utf-8"))
        for record in document["repos"]:
            rows.append((tier, record))
    return rows


def _tally(rows: list[dict]) -> dict:
    counts = {bucket: 0 for bucket in BUCKETS}
    for row in rows:
        result = row["result"]
        if result == "fixed_general":
            counts["fixed"] += 1
        elif result == "fixed_fitted":
            counts["fixed_fitted"] += 1
        elif result == "mutation_skipped":
            counts["fixed"] += 1
            counts["mutation_skipped"] += 1
        elif result in counts:
            counts[result] += 1
        else:
            counts["crashed"] += 1
    return counts


def tier_totals(results: list[dict]) -> dict:
    totals = {}
    for tier, _ in TIERS:
        subset = [r for r in results if r["tier"] == tier]
        totals[tier] = {"counts": _tally(subset), "total": len(subset)}
    return totals


def print_summary(results: list[dict]) -> None:
    for row in results:
        one_line = " ".join(str(row.get("reason", "")).split())
        if len(one_line) > 220:
            one_line = one_line[:217] + "..."
        print(f"{row['tier']}/{row['name']}: {row['result']} - {one_line}")
    totals = tier_totals(results)
    for tier, _ in TIERS:
        counts = totals[tier]["counts"]
        print(
            f"TIER {tier}: fixed {counts['fixed']} / fixed_fitted {counts['fixed_fitted']} / "
            f"refused {counts['refused']} / wrong {counts['wrong']} / "
            f"no_edit {counts['no_edit']} / crashed {counts['crashed']} / "
            f"mutation_skipped {counts['mutation_skipped']} / "
            f"refused_ok {counts['refused_ok']} / wrong_edit {counts['wrong_edit']} / "
            f"no_result {counts['no_result']} out of {totals[tier]['total']}"
        )
    all_counts = _tally(results)
    print(
        f"TOTAL: fixed {all_counts['fixed']} / fixed_fitted {all_counts['fixed_fitted']} / "
        f"refused {all_counts['refused']} / wrong {all_counts['wrong']} / "
        f"no_edit {all_counts['no_edit']} / crashed {all_counts['crashed']} / "
        f"mutation_skipped {all_counts['mutation_skipped']} / "
        f"refused_ok {all_counts['refused_ok']} / wrong_edit {all_counts['wrong_edit']} / "
        f"no_result {all_counts['no_result']} out of {len(results)}"
    )


def self_check() -> int:
    """Check the mutation labels: one true fix and one fitted fix."""
    test_command = ["python3", "-B", "-m", "unittest", "tests.test_math", "-q"]

    def make_scenario(root: Path, name: str, func: str, test_method: str,
                      fresh: list[dict], fitted: bool,
                      assertion: str = "equal"):
        if assertion == "equal":
            fail_assert = f"self.assertEqual({func}(2, 3), 5)"
        elif assertion == "assert_true":
            fail_assert = f"self.assertTrue({func}(2, 3) == 5)"
        else:
            raise ValueError("unknown synthetic assertion: " + assertion)
        files = {
            ".naroth.json": json.dumps({"test": test_command}) + "\n",
            "calc/__init__.py": "",
            "calc/math.py": f"def {func}(a, b):\n    return a - b\n",
            "tests/__init__.py": "",
            "tests/test_math.py": (
                "import unittest\n\n"
                f"from calc.math import {func}\n\n\n"
                "class MathTests(unittest.TestCase):\n"
                f"    def {test_method}(self):\n"
                f"        {fail_assert}\n\n"
                "    def test_zero(self):\n"
                f"        self.assertEqual({func}(5, 0), 5)\n\n\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n"
            ),
        }
        seed = root / f"{name}_seed"
        write_repo_files(seed, files)
        git_init_commit(seed, "synthetic base")

        hand = root / f"{name}_hand"
        shutil.copytree(seed, hand)
        hand_file = hand / "calc" / "math.py"
        hand_file.write_text(
            hand_file.read_text().replace("return a - b", "return a + b"),
            encoding="utf-8",
        )
        hand_diff = run(["git", "diff"], cwd=hand, timeout=30).stdout
        if not hand_diff.strip():
            raise RuntimeError("could not build synthetic hand-fix diff")

        if fitted:
            fit = root / f"{name}_fit"
            shutil.copytree(seed, fit)
            fit_file = fit / "calc" / "math.py"
            fit_file.write_text(
                f"def {func}(a, b):\n"
                "    if b == 0:\n"
                "        return a\n"
                "    if a == 2 and b == 3:\n"
                "        return 5\n"
                "    return a - b\n",
                encoding="utf-8",
            )
            patch_text = run(["git", "diff"], cwd=fit, timeout=30).stdout
        else:
            patch_text = hand_diff
        if not patch_text.strip():
            raise RuntimeError("could not build synthetic CLI diff")

        row = {
            "name": f"synthetic_{name}",
            "prompt": DEFAULT_PROMPT,
            "test_command": test_command,
            "function": {"module": "calc.math", "name": func},
            "fresh_inputs": fresh,
            "expect_all_pass": False,
            "base_test_result": {"ran": 2},
            "hand_fix_diff": hand_diff,
            "failing_test": f"tests.test_math.MathTests.{test_method}",
            "_files": files,
        }

        def fake_runner(target, prompt, env, case_dir):
            patch = case_dir / "synthetic.diff"
            patch.write_text(patch_text, encoding="utf-8")
            applied = run(["git", "apply", str(patch)], cwd=target, env=env, timeout=30)
            if applied.returncode != 0:
                raise RuntimeError("self-check patch failed: " + applied.stderr)
            return CliResult(returncode=0, stdout='{"status": "ok"}', stderr="")

        return evaluate_row(
            row, "selfcheck", fake_runner, root / f"run_{name}", 30,
            enable_tier4=True,
        )

    try:
        with tempfile.TemporaryDirectory(prefix="discovery-score-selfcheck-") as tmp:
            root = Path(tmp)
            true_res = make_scenario(
                root, "true", "add", "test_add",
                [
                    {"args": [2, 3], "expected": 5},
                    {"args": [5, 0], "expected": 5},
                    {"args": [4, 1], "expected": 5},
                ],
                fitted=False,
            )
            fitted_res = make_scenario(
                root, "fitted", "scale", "test_scale",
                [
                    {"args": [2, 3], "expected": 5},
                    {"args": [5, 0], "expected": 5},
                    {"args": [4, 0], "expected": 4},
                ],
                fitted=True,
            )
            skipped_res = make_scenario(
                root, "skipped", "merge", "test_merge",
                [
                    {"args": [2, 3], "expected": 5},
                    {"args": [5, 0], "expected": 5},
                    {"args": [4, 1], "expected": 5},
                ],
                fitted=False,
                assertion="assert_true",
            )
            checks = [
                ("fixed_general", true_res, "fixed_general"),
                ("fixed_fitted", fitted_res, "fixed_fitted"),
                ("mutation_skipped", skipped_res, "mutation_skipped"),
            ]
            ok = True
            for label, res, expected in checks:
                got = res["result"]
                status = "OK" if got == expected else "FAIL"
                if got != expected:
                    ok = False
                t4 = res.get("mutation_tier4") or {}
                print(
                    f"SELF-CHECK {label}: got {got} expected {expected} ({status}) "
                    f"tier4={t4.get('status')} - {res['reason']}"
                )
            print(f"SELF-CHECK {'PASS' if ok else 'FAIL'}")
            return 0 if ok else 1
    except Exception as exc:
        print("SELF-CHECK FAIL: " + type(exc).__name__ + ": " + str(exc))
        return 1


def resolve_commit(rev: str) -> str | None:
    proc = run(["git", "rev-parse", "--verify", rev + "^{commit}"], cwd=WORKSPACE, timeout=30)
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Score a Naroth CLI head on the round 117 discovery holdouts."
    )
    parser.add_argument("head", nargs="?", help="head commit hash to score")
    parser.add_argument(
        "--worktree", type=Path, default=None,
        help="existing clean CLI worktree at that head (default: make a fresh one)",
    )
    parser.add_argument(
        "--output", type=Path, default=None,
        help="JSON result path (default: audit_holdouts/discovery_holdout_score_<short>.json)",
    )
    parser.add_argument(
        "--work-dir", type=Path, default=None,
        help="keep per-row artifacts here (default: temporary directory)",
    )
    parser.add_argument(
        "--timeout", type=int, default=240,
        help="per-row CLI timeout in seconds (default 240)",
    )
    parser.add_argument(
        "--self-check", action="store_true",
        help="run the three-row synthetic fixed_general/fixed_fitted/mutation_skipped self-check and exit",
    )
    parser.add_argument(
        "--tiers", default=None,
        help="comma-separated tier names to score (default: all)",
    )
    args = parser.parse_args(argv)

    if args.self_check:
        return self_check()
    if not args.head:
        parser.error("head commit hash is required (or use --self-check)")
    head = resolve_commit(args.head)
    if not head:
        print(
            f"error: commit {args.head} not found; fetch the branch first "
            "(for example git fetch origin work/laptop-coding-cli)",
            file=sys.stderr,
        )
        return 2

    temp_wt = None
    worktree = args.worktree.resolve() if args.worktree else None
    if worktree is not None:
        if not (worktree / ".git").exists():
            print(f"error: {worktree} is not a git worktree", file=sys.stderr)
            return 2
        dirty = worktree_dirty(worktree)
        if dirty:
            print("error: refusing to run on a dirty target worktree:\n" + dirty, file=sys.stderr)
            return 2
        actual = git_head(worktree)
        if actual != head:
            print(
                f"error: target worktree HEAD {actual} does not match requested head {head}",
                file=sys.stderr,
            )
            return 2
    else:
        temp_wt = tempfile.TemporaryDirectory(prefix="discovery-score-wt-")
        wt_path = Path(temp_wt.name) / "worktree"
        add = run(
            ["git", "worktree", "add", "--detach", str(wt_path), head],
            cwd=WORKSPACE, timeout=120,
        )
        if add.returncode != 0:
            temp_wt.cleanup()
            print("error: could not create worktree: " + add.stderr.strip(), file=sys.stderr)
            return 2
        worktree = wt_path
        dirty = worktree_dirty(worktree)
        if dirty:
            print("error: fresh worktree is dirty:\n" + dirty, file=sys.stderr)
            return 2

    cli_path = worktree / "bin" / "naroth"
    if not cli_path.is_file():
        print(f"error: missing CLI launcher {cli_path}", file=sys.stderr)
        return 2
    cli_head = git_head(worktree)
    if cli_head != head:
        print(
            f"error: target worktree HEAD {cli_head} does not match requested head {head}",
            file=sys.stderr,
        )
        return 2
    cli_bin_sha256 = file_sha256(cli_path)
    cli_clean_before = not bool(worktree_dirty(worktree))

    output = args.output
    if output is None:
        output = HOLDOUT_DIR / f"discovery_holdout_score_{head[:12]}.json"
    output = output if output.is_absolute() else WORKSPACE / output

    temp_run = None
    if args.work_dir is None:
        temp_run = tempfile.TemporaryDirectory(prefix="discovery-score-run-")
        run_root = Path(temp_run.name)
    else:
        run_root = args.work_dir.resolve()
        if run_root.exists():
            shutil.rmtree(run_root)
        run_root.mkdir(parents=True, exist_ok=True)

    started = time.time()
    started_iso = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    results = []
    after_dirty = ""
    try:
        rows = load_rows()
        if args.tiers:
            allowed = {t.strip() for t in args.tiers.split(",") if t.strip()}
            rows = [r for r in rows if r[0] in allowed]
        runner = real_cli_runner(cli_path, args.timeout)
        for tier, record in rows:
            if tier == "refusal" or record.get("expect_refused"):
                result = evaluate_refusal_row(record, tier, runner, run_root, args.timeout)
            else:
                result = evaluate_row(record, tier, runner, run_root, args.timeout)
            results.append(result)
        after_dirty = worktree_dirty(worktree)
    finally:
        if temp_run is not None:
            temp_run.cleanup()
        if temp_wt is not None:
            run(["git", "worktree", "remove", "--force", str(worktree)], cwd=WORKSPACE, timeout=60)
            temp_wt.cleanup()

    document = {
        "schema": "naroth-discovery-holdout-score-v1",
        "head": head,
        "requested_head": args.head,
        "cli_head": cli_head,
        "cli_bin_sha256": cli_bin_sha256,
        "cli_worktree_clean_before": cli_clean_before,
        "cli_worktree_clean_after": not bool(after_dirty),
        "cli_worktree_status_after": after_dirty,
        "started_at_utc": started_iso,
        "run_time_seconds": round(time.time() - started, 3),
        "tier_totals": tier_totals(results),
        "rows": results,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print_summary(results)
    print(f"WROTE {output}")
    if after_dirty:
        print("warning: target worktree was dirty after the run:\n" + after_dirty, file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
