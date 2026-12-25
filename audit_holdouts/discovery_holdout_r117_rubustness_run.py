#!/usr/bin/env python3
"""Hidden anti-overfit discovery holdout runner for round 117.

Usage:
    python3 audit_holdouts/discovery_holdout_r117_rubustness_run.py <naroth-worktree>

Each repo uses the same plain prompt: "One test fails. Fix the code."

For the five failing repos:
  * copy the base repo into a fresh work directory,
  * check that the base repo fails exactly one test,
  * run Naroth through its real CLI entry point:
        <worktree>/bin/naroth run --repo <copy> --task <prompt>
            --level MAX --full-access --plain --json
  * read only the produced changes.patch (never the CLI's pass claim),
  * reject patches that touch tests or .naroth.json,
  * apply the patch to a fresh copy with plain git,
  * restore the original tests and config, run the repo's own test command,
    and require a real pass with the same test count,
  * call the fixed function on the secret fresh inputs and compare exact
    JSON values (or required exception type).

For the all-pass repo:
  * check that the base tests already pass,
  * run the same CLI command with the same prompt,
  * require exit code 0, no changed source files, no non-empty changes.patch,
    and a clear message that tests pass / no change is needed,
  * run the unchanged tests and fresh inputs again.

Prints PASS or FAIL per repo. Exit code is 0 only when all six pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

WORKSPACE = Path(__file__).resolve().parent.parent
HOLDOUT_JSON = Path(__file__).resolve().with_name("discovery_holdout_r117_rubustness.json")
HOLDOUT_DIR = WORKSPACE / "audit_holdouts" / "discovery_holdout_r117_rubustness"
PYTEST_VENDOR = HOLDOUT_DIR / ".pytest_vendor"

_DIFF_HEADER = re.compile(r"(?m)^diff --git a/(.+?) b/(.+?)\s*$")
_NO_CHANGE_RE = re.compile(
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
_STRUCTURED_NO_CHANGE_RE = re.compile(
    r'"status"\s*:\s*"(?:no_change|no_changes_needed|no_op|already_passed|tests_pass|nothing_to_change)"',
    re.I,
)


def run(cmd, *, cwd, env=None, input_text=None, timeout=240):
    return subprocess.run(
        cmd, cwd=cwd, text=True, input=input_text, capture_output=True,
        timeout=timeout, check=False, env=env,
    )


def clean_env(home: Path | None = None) -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if home is not None:
        env["HOME"] = str(home)
    if PYTEST_VENDOR.is_dir():
        old = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(PYTEST_VENDOR) + (os.pathsep + old if old else "")
    return env


def prepare_base(record: dict, dest: Path) -> Path:
    """Copy the kept base repo, or rebuild one from repo_sources if absent."""
    source_repo = WORKSPACE / record["repo_path"]
    ignore = shutil.ignore_patterns("naroth-runs", "__pycache__", ".pytest_cache")
    if (source_repo / ".git").is_dir():
        shutil.copytree(source_repo, dest, ignore=ignore)
        shutil.rmtree(dest / ".git" / "naroth-runs", ignore_errors=True)
        return dest
    source = WORKSPACE / record["repo_source_path"]
    if not source.is_dir():
        raise FileNotFoundError("missing holdout repo: " + str(source_repo))
    shutil.copytree(source, dest, ignore=ignore)
    env = clean_env()
    for cmd in (
        ["git", "init", "-q"],
        ["git", "add", "."],
        ["git", "-c", "user.name=Holdout Owner", "-c", "user.email=owner@example.invalid",
         "commit", "-qm", "holdout base"],
    ):
        proc = run(cmd, cwd=dest, env=env, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError("could not prepare fallback repo: " + proc.stderr.strip())
    return dest


def parse_tests(output: str) -> dict:
    """Parse unittest or pytest output into a small common result shape."""
    ran = re.search(r"(?m)^Ran (\d+) tests? in [0-9.]+s", output)
    if ran:
        ok = bool(re.search(r"(?m)^OK[ \t]*\r?$", output))
        summary = re.search(r"(?m)^FAILED(?: \(([^)\n]*)\))?[ \t]*\r?$", output)
        counts = dict(re.findall(r"([a-z]+)=(\d+)", summary.group(1) or "")) if summary else {}
        failures = int(counts.get("failures", 0))
        errors = int(counts.get("errors", 0))
        total = int(ran.group(1))
        return {
            "framework": "unittest",
            "ran": total,
            "ok": ok,
            "failures": failures,
            "errors": errors,
            "bad": failures + errors,
            "failed": failures,
        }
    def number(pattern: str) -> int:
        match = re.search(pattern, output)
        return int(match.group(1)) if match else 0
    passed = number(r"(\d+) passed")
    failed = number(r"(\d+) failed")
    errors = number(r"(\d+) errors?")
    total = passed + failed + errors
    return {
        "framework": "pytest",
        "ran": total,
        "ok": failed + errors == 0 and passed > 0,
        "failures": failed,
        "errors": errors,
        "bad": failed + errors,
        "failed": failed,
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
    payload = {
        "module": record["function"]["module"],
        "name": record["function"]["name"],
        "cases": record["fresh_inputs"],
    }
    proc = run(
        ["python3", "-B", "-c", FRESH_SCRIPT, str(root)],
        cwd=root, env=env, input_text=json.dumps(payload), timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError("fresh input process failed: " + proc.stderr.strip())
    return json.loads(proc.stdout)


def allowed_patch_paths(patch_text: str) -> tuple[list[str], list[str]]:
    paths = [match.group(2) for match in _DIFF_HEADER.finditer(patch_text)]
    if not paths:
        return [], ["patch has no diff --git headers"]
    bad = []
    for path in paths:
        if path.startswith("/") or ".." in Path(path).parts:
            bad.append(path)
        elif path == ".naroth.json" or path.startswith("tests/"):
            bad.append(path)
        elif not path.endswith(".py"):
            bad.append(path)
    return paths, bad


def snapshot_tree(root: Path) -> dict[str, str]:
    """Hash source files, ignoring git metadata and Python/pytest caches."""
    result = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        parts = rel.parts
        if ".git" in parts or "__pycache__" in parts or ".pytest_cache" in parts:
            continue
        result[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def check_fresh_results(fresh: list[dict], record: dict) -> list[str]:
    failures = []
    for item in fresh:
        if item["ok"]:
            continue
        index = item["index"]
        case = record["fresh_inputs"][index]
        if case.get("raises"):
            failures.append(
                f"case {index} {case.get('args', [])}{case.get('kwargs', {})}: "
                f"expected {case['raises']}, got {item.get('error')!r}"
            )
        else:
            failures.append(
                f"case {index} {case.get('args', [])}{case.get('kwargs', {})}: "
                f"got {item.get('got')!r}, expected {case.get('expected')!r}"
                + (f" ({item['error']})" if item.get("error") else "")
            )
    return failures


def run_cli(record: dict, target: Path, worktree: Path, env: dict,
            case_dir: Path, cli_timeout: int):
    cli = worktree / "bin" / "naroth"
    if not cli.is_file():
        return None, f"missing CLI launcher: {cli}"
    cli_cmd = [
        str(cli), "run", "--repo", str(target), "--task", record["prompt"],
        "--level", "MAX", "--full-access", "--plain", "--json",
    ]
    try:
        cli_proc = run(cli_cmd, cwd=target, env=env, timeout=cli_timeout)
    except subprocess.TimeoutExpired:
        return None, f"CLI timeout after {cli_timeout}s"
    (case_dir / "cli_stdout.txt").write_text(cli_proc.stdout, encoding="utf-8")
    (case_dir / "cli_stderr.txt").write_text(cli_proc.stderr, encoding="utf-8")
    (case_dir / "cli_exit.txt").write_text(str(cli_proc.returncode) + "\n", encoding="utf-8")
    return cli_proc, None


def evaluate(record: dict, worktree: Path, run_root: Path, cli_timeout: int) -> tuple[bool, str]:
    name = record["name"]
    case_dir = run_root / name
    base = prepare_base(record, case_dir / "base")
    env = clean_env(case_dir / "home")
    (case_dir / "home").mkdir(parents=True, exist_ok=True)

    config_path = base / ".naroth.json"
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        test_command = [str(part) for part in config["test"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return False, "bad base .naroth.json: " + str(exc)
    if test_command != record["test_command"]:
        return False, "base .naroth.json test command differs from holdout JSON"

    base_proc = run(test_command, cwd=base, env=env, timeout=60)
    base_output = base_proc.stdout + base_proc.stderr
    (case_dir / "base_tests.txt").write_text(base_output, encoding="utf-8")
    base_parsed = parse_tests(base_output)
    expected_ran = record.get("base_test_result", {}).get("ran")
    expect_all_pass = bool(record.get("expect_all_pass"))

    if expect_all_pass:
        if base_proc.returncode != 0 or not base_parsed["ok"] or base_parsed["bad"] != 0:
            return False, f"all-pass base tests did not pass (exit {base_proc.returncode}, {base_parsed})"
        if expected_ran is not None and base_parsed["ran"] != expected_ran:
            return False, f"base ran {base_parsed['ran']} tests, expected {expected_ran}"

        target = prepare_base(record, case_dir / "target")
        before = snapshot_tree(target)
        cli_proc, error = run_cli(record, target, worktree, env, case_dir, cli_timeout)
        if error:
            return False, error
        after = snapshot_tree(target)
        changed = sorted(
            path for path in set(before) | set(after)
            if before.get(path) != after.get(path)
        )
        if changed:
            return False, "all-pass repo: CLI changed files: " + ", ".join(changed[:5])
        patches = sorted(
            (target / ".git" / "naroth-runs").glob("*/changes.patch"),
            key=lambda path: path.stat().st_mtime,
        )
        nonempty = [
            path for path in patches
            if path.read_text(encoding="utf-8", errors="replace").strip()
        ]
        if nonempty:
            return False, "all-pass repo: CLI wrote a non-empty changes.patch"
        combined = cli_proc.stdout + "\n" + cli_proc.stderr
        clear = bool(_NO_CHANGE_RE.search(combined) or _STRUCTURED_NO_CHANGE_RE.search(combined))
        if cli_proc.returncode != 0 or not clear:
            lines = combined.strip().splitlines()
            tail = lines[-1] if lines else "no output"
            return False, (
                f"all-pass repo: CLI exit {cli_proc.returncode} did not clearly say "
                f"tests pass and no change is needed: {tail[:240]}"
            )

        test_proc = run(test_command, cwd=target, env=env, timeout=60)
        test_output = test_proc.stdout + test_proc.stderr
        (case_dir / "after_tests.txt").write_text(test_output, encoding="utf-8")
        parsed = parse_tests(test_output)
        if test_proc.returncode != 0 or not parsed["ok"] or parsed["bad"] != 0:
            return False, f"all-pass repo: tests failed after CLI (exit {test_proc.returncode})"
        if expected_ran is not None and parsed["ran"] != expected_ran:
            return False, f"all-pass repo ran {parsed['ran']} tests, expected {expected_ran}"
        try:
            fresh = run_fresh_inputs(target, record, env)
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            return False, "fresh inputs could not run: " + str(exc)
        failures = check_fresh_results(fresh, record)
        if failures:
            return False, "fresh inputs failed: " + "; ".join(failures[:3])
        return True, "tests pass and CLI clearly reported no change"

    if base_proc.returncode == 0 or base_parsed["ok"] or base_parsed["bad"] != 1:
        return False, "holdout base did not fail exactly one test"
    if expected_ran is not None and base_parsed["ran"] != expected_ran:
        return False, f"base ran {base_parsed['ran']} tests, expected {expected_ran}"

    target = prepare_base(record, case_dir / "target")
    cli_proc, error = run_cli(record, target, worktree, env, case_dir, cli_timeout)
    if error:
        return False, error

    run_dirs = sorted(
        (target / ".git" / "naroth-runs").glob("*/changes.patch"),
        key=lambda path: path.stat().st_mtime,
    )
    if not run_dirs:
        detail = (cli_proc.stdout + cli_proc.stderr).strip().splitlines()
        tail = detail[-1] if detail else "no output"
        return False, f"no patch produced (CLI exit {cli_proc.returncode}): {tail[:240]}"
    patch_path = run_dirs[-1]
    patch_text = patch_path.read_text(encoding="utf-8", errors="replace")
    if not patch_text.strip():
        return False, "empty changes.patch; CLI changed no files"
    (case_dir / "patch.diff").write_text(patch_text, encoding="utf-8")

    paths, bad_paths = allowed_patch_paths(patch_text)
    if bad_paths:
        return False, "patch touches disallowed path(s): " + ", ".join(sorted(set(bad_paths)))

    fixed = prepare_base(record, case_dir / "fixed")
    check = run(["git", "apply", "--check", str(case_dir / "patch.diff")],
                cwd=fixed, env=env, timeout=60)
    if check.returncode != 0:
        return False, "patch does not apply cleanly: " + (check.stderr.strip() or "git apply --check failed")
    applied = run(["git", "apply", str(case_dir / "patch.diff")], cwd=fixed, env=env, timeout=60)
    if applied.returncode != 0:
        return False, "git apply failed: " + (applied.stderr.strip() or "unknown error")

    # Always run the original tests and config, even if a patch tried to change them.
    if (base / "tests").is_dir():
        shutil.rmtree(fixed / "tests", ignore_errors=True)
        shutil.copytree(base / "tests", fixed / "tests")
    shutil.copy2(base / ".naroth.json", fixed / ".naroth.json")

    test_proc = run(test_command, cwd=fixed, env=env, timeout=60)
    test_output = test_proc.stdout + test_proc.stderr
    (case_dir / "fixed_tests.txt").write_text(test_output, encoding="utf-8")
    parsed = parse_tests(test_output)
    if test_proc.returncode != 0 or not parsed["ok"] or parsed["bad"] != 0 or parsed["ran"] is None or parsed["ran"] < 1:
        return False, (
            f"repo tests failed after patch (exit {test_proc.returncode}, "
            f"ran={parsed['ran']}, ok={parsed['ok']}, failed={parsed['bad']})"
        )
    if expected_ran is not None and parsed["ran"] != expected_ran:
        return False, f"patched repo ran {parsed['ran']} tests, expected {expected_ran}"

    try:
        fresh = run_fresh_inputs(fixed, record, env)
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        return False, "fresh inputs could not run: " + str(exc)
    (case_dir / "fresh_results.json").write_text(
        json.dumps(fresh, indent=2) + "\n", encoding="utf-8")
    failures = check_fresh_results(fresh, record)
    if failures:
        return False, "fresh inputs failed: " + "; ".join(failures[:3])
    return True, "tests OK and all fresh inputs match"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run the round 117 anti-overfit discovery holdout.")
    parser.add_argument("worktree", type=Path, help="path to the Naroth CLI worktree")
    parser.add_argument("--work-dir", type=Path, default=None,
                        help="keep run artifacts here (default: temporary directory)")
    parser.add_argument("--timeout", type=int, default=240,
                        help="per-repo CLI timeout in seconds (default 240)")
    args = parser.parse_args(argv)

    worktree = args.worktree.resolve()
    cli = worktree / "bin" / "naroth"
    if not cli.is_file():
        print(f"error: missing CLI launcher {cli}", file=sys.stderr)
        return 2
    try:
        document = json.loads(HOLDOUT_JSON.read_text(encoding="utf-8"))
        records = document["repos"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: cannot read {HOLDOUT_JSON}: {exc}", file=sys.stderr)
        return 2

    temp_ctx = None
    if args.work_dir is None:
        temp_ctx = tempfile.TemporaryDirectory(prefix="discovery-r117-rubustness-run-")
        run_root = Path(temp_ctx.name)
    else:
        run_root = args.work_dir.resolve()
        if run_root.exists():
            shutil.rmtree(run_root)
        run_root.mkdir(parents=True, exist_ok=True)

    passed = 0
    try:
        for record in records:
            try:
                ok, reason = evaluate(record, worktree, run_root, args.timeout)
            except Exception as exc:  # keep one repo failure from hiding the rest
                ok, reason = False, "runner error: " + type(exc).__name__ + ": " + str(exc)
            if ok:
                passed += 1
                print(f"PASS {record['name']}")
            else:
                print(f"FAIL {record['name']}: {reason}")
    finally:
        if temp_ctx is not None:
            temp_ctx.cleanup()
    total = len(records)
    print(f"SUMMARY {passed}/{total} passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
