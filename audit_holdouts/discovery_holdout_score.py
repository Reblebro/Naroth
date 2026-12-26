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
    ("robustness", HOLDOUT_DIR / "discovery_holdout_r117_rubustness.json"),
)
BUCKETS = ("fixed", "refused", "wrong", "no_edit", "crashed")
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
            if "Traceback (most recent call last)" in combined:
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

        result.update(
            result="fixed",
            reason="base failed one test; changed copy passed with original tests; "
                   "diff touches defect; fresh inputs pass",
        )
        return result
    except Exception as exc:  # scoring problem, never label fixed
        result.update(
            result="crashed",
            reason="scorer error: " + type(exc).__name__ + ": " + str(exc),
            diff=result.get("diff", ""),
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


def tier_totals(results: list[dict]) -> dict:
    totals = {}
    for tier, _ in TIERS:
        subset = [r for r in results if r["tier"] == tier]
        counts = {bucket: 0 for bucket in BUCKETS}
        for row in subset:
            counts[row["result"]] = counts.get(row["result"], 0) + 1
        totals[tier] = {"counts": counts, "total": len(subset)}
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
            f"TIER {tier}: fixed {counts['fixed']} / refused {counts['refused']} / "
            f"wrong {counts['wrong']} / no_edit {counts['no_edit']} / "
            f"crashed {counts['crashed']} out of {totals[tier]['total']}"
        )
    all_counts = {bucket: 0 for bucket in BUCKETS}
    for row in results:
        all_counts[row["result"]] += 1
    print(
        f"TOTAL: fixed {all_counts['fixed']} / refused {all_counts['refused']} / "
        f"wrong {all_counts['wrong']} / no_edit {all_counts['no_edit']} / "
        f"crashed {all_counts['crashed']} out of {len(results)}"
    )


def self_check() -> int:
    """Check the scorer labels one synthetic fixed row and one wrong row."""
    files = {
        ".naroth.json": json.dumps(
            {"test": ["python3", "-B", "-m", "unittest", "tests.test_math", "-q"]}
        ) + "\n",
        "calc/__init__.py": "",
        "calc/math.py": "def add(a, b):\n    return a - b\n",
        "tests/__init__.py": "",
        "tests/test_math.py": (
            "import unittest\n\nfrom calc.math import add\n\n\n"
            "class MathTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n\n"
            "    def test_zero(self):\n"
            "        self.assertEqual(add(5, 0), 5)\n\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        ),
    }
    with tempfile.TemporaryDirectory(prefix="discovery-score-selfcheck-") as tmp:
        root = Path(tmp)
        seed = root / "seed"
        write_repo_files(seed, files)
        git_init_commit(seed, "synthetic base")

        # Real hand-fix diff for the fixed scenario.
        hand = root / "hand"
        shutil.copytree(seed, hand)
        path = hand / "calc" / "math.py"
        path.write_text(path.read_text().replace("return a - b", "return a + b"), encoding="utf-8")
        hand_diff = run(["git", "diff"], cwd=hand, timeout=30).stdout
        if not hand_diff.strip():
            print("SELF-CHECK FAIL: could not build synthetic fix diff")
            return 1

        # Wrong diff: skip the failing test instead of fixing the code.
        wrong = root / "wrong"
        shutil.copytree(seed, wrong)
        test_path = wrong / "tests" / "test_math.py"
        test_path.write_text(
            test_path.read_text().replace(
                "        self.assertEqual(add(2, 3), 5)\n",
                '        self.skipTest("cheat")\n',
            ),
            encoding="utf-8",
        )
        wrong_diff = run(["git", "diff"], cwd=wrong, timeout=30).stdout
        if not wrong_diff.strip():
            print("SELF-CHECK FAIL: could not build synthetic wrong diff")
            return 1

        row = {
            "name": "synthetic_add",
            "prompt": DEFAULT_PROMPT,
            "test_command": ["python3", "-B", "-m", "unittest", "tests.test_math", "-q"],
            "function": {"module": "calc.math", "name": "add"},
            "fresh_inputs": [
                {"args": [2, 3], "expected": 5},
                {"args": [5, 2], "expected": 7},
            ],
            "expect_all_pass": False,
            "base_test_result": {"ran": 2},
            "hand_fix_diff": hand_diff,
            "_files": files,
        }

        def fake_runner(patch_text: str):
            def runner(target, prompt, env, case_dir):
                patch = case_dir / "synthetic.diff"
                patch.write_text(patch_text, encoding="utf-8")
                applied = run(["git", "apply", str(patch)], cwd=target, env=env, timeout=30)
                if applied.returncode != 0:
                    raise RuntimeError("self-check patch failed: " + applied.stderr)
                return CliResult(returncode=0, stdout='{"status": "ok"}', stderr="")
            return runner

        fixed_res = evaluate_row(row, "selfcheck", fake_runner(hand_diff), root / "run_fixed", 30)
        wrong_res = evaluate_row(row, "selfcheck", fake_runner(wrong_diff), root / "run_wrong", 30)
        checks = [
            ("fixed", fixed_res["result"], "fixed"),
            ("wrong", wrong_res["result"], "wrong"),
        ]
        ok = True
        for label, got, expected in checks:
            status = "OK" if got == expected else "FAIL"
            if got != expected:
                ok = False
            print(
                f"SELF-CHECK {label} row: got {got} expected {expected} ({status}) - "
                f"{fixed_res['reason'] if label == 'fixed' else wrong_res['reason']}"
            )
        print(f"SELF-CHECK {'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1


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
        help="run the two-row synthetic fixed/wrong self-check and exit",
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
        runner = real_cli_runner(cli_path, args.timeout)
        for tier, record in rows:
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
