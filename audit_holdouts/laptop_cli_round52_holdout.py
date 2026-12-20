#!/usr/bin/env python3
"""Round 52 holdout: retest failing-test reporting and test-count checker.

Written before the target worktree for d0e6af4 was opened. Run from the audit
workspace:

    python3 -B audit_holdouts/laptop_cli_round52_holdout.py --checkout <path>

Cases:
- H02a_failing_test_named_and_first_line_streams
- H02b_two_failing_tests_two_modules_same_order
- H02c_setUpClass_error_has_no_test_name
- H11a_doc_no_numeric_cli_test_totals
- H11b_drift_up_checker_red_both_numbers
- H11c_drift_down_checker_red_both_numbers
- H11d_doc_wrong_pointer_caught
- H13a_constant_matches_loader_and_gaming
- H13b_constant_not_compared_outside_test
- H03_usage_errors_exit_two_no_disk_change
- H06_stdin_task_secret_redacted_session
- H09_json_shape_rc0_and_rc1_optional_failed_tests
- H12_allow_tests_off_no_tests_exit_matches

All token values are synthetic holdout strings. Failure details never quote a
token beyond its first six characters.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import laptop_cli_round45_redaction_holdout as r45
import laptop_cli_round51_one_shot_holdout as r51

GHP = r45.GHP
TOKEN_PREFIX = GHP[:6]
BASE_JSON_KEYS = [
    "level", "repo", "status", "changed_files", "tests_run",
    "tests_passed", "tests_failed", "exit_code", "message",
]
POINTER = "(test count: see the loader)"
CHECKER_TOKENS = ("doc", "count", "loader", "collab", "expected")


def sanitize(text: str) -> str:
    return str(text).replace(GHP, TOKEN_PREFIX + "...")


def tail(text: str, limit: int = 420) -> str:
    cleaned = " ".join(str(text).split())
    return sanitize(cleaned[-limit:])


def failing_fixture_single() -> str:
    return (
        "import unittest\n"
        "from calc import add\n\n"
        "class CalcTests(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
        "    def test_always_fails(self):\n"
        "        self.assertEqual(1, 2)\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )


def two_module_repo(tmp: Path, name: str):
    repo = tmp / "work" / name
    repo.parent.mkdir(parents=True, exist_ok=True)
    base.init_repo(repo, {
        "calc.py": r51.ADD_CALC,
        "test_calc.py": (
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add_ok(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "    def test_calc_fails(self):\n"
            "        self.assertEqual(10, 20)\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        ),
        "test_other.py": (
            "import unittest\n\n"
            "class OtherTests(unittest.TestCase):\n"
            "    def test_other_fails(self):\n"
            "        self.assertEqual('alpha', 'beta')\n"
            "    def test_other_ok(self):\n"
            "        self.assertTrue(True)\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        ),
        ".naroth.json": r51.config(),
    }, base.chat_env(tmp / f"git-home-{name}"))
    return repo


def setupclass_repo(tmp: Path, name: str):
    repo = tmp / "work" / name
    repo.parent.mkdir(parents=True, exist_ok=True)
    base.init_repo(repo, {
        "calc.py": r51.ADD_CALC,
        "test_calc.py": (
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n\n"
            "class BrokenSetupTests(unittest.TestCase):\n"
            "    @classmethod\n"
            "    def setUpClass(cls):\n"
            "        raise RuntimeError('setUp class exploded')\n"
            "    def test_never_runs(self):\n"
            "        self.assertTrue(True)\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        ),
        ".naroth.json": r51.config(),
    }, base.chat_env(tmp / f"git-home-{name}"))
    return repo


def check_single_json_object(proc, label: str, expect_failed: bool):
    raw = proc.stdout
    stripped = raw.strip()
    base.need(stripped.startswith("{") and stripped.endswith("}"),
              f"{label}: stdout is not exactly one JSON object: {tail(raw)}")
    try:
        data = json.loads(stripped)
    except Exception as exc:
        base.need(False, f"{label}: stdout is not one valid JSON value: {exc}; {tail(raw)}")
    base.need(isinstance(data, dict),
              f"{label}: JSON value is {type(data).__name__}, expected object")
    missing = [key for key in BASE_JSON_KEYS if key not in data]
    allowed = set(BASE_JSON_KEYS) | {"failed_tests"}
    unknown = [key for key in data if key not in allowed]
    base.need(not missing and not unknown,
              f"{label}: JSON keys missing={missing} unknown={unknown}; keys={list(data)}")
    base.need("\x1b" not in raw, f"{label}: JSON stdout contains ANSI escape")
    base.need(data.get("exit_code") == proc.returncode,
              f"{label}: JSON exit_code={data.get('exit_code')!r} != rc={proc.returncode}")
    if expect_failed:
        base.need("failed_tests" in data,
                  f"{label}: JSON lacks failed_tests; keys={list(data)}")
    if "failed_tests" in data:
        base.need(isinstance(data["failed_tests"], list),
                  f"{label}: failed_tests is {type(data['failed_tests']).__name__}, expected list")
    return data


ENTRY_NAME_KEYS = (
    "name", "test", "test_name", "id", "test_id", "full_name", "label",
    "method", "case",
)


def entry_text(entry) -> str:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        return json.dumps(entry, sort_keys=True)
    return str(entry)


def entry_name(entry) -> str:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        for key in ENTRY_NAME_KEYS:
            value = entry.get(key)
            if isinstance(value, str) and value:
                return value
        for value in entry.values():
            if isinstance(value, str) and value:
                return value
    return str(entry)


def failed_name_list(data) -> list[str]:
    entries = data.get("failed_tests")
    base.need(isinstance(entries, list),
              f"failed_tests is missing or not a list: {entries!r}")
    return [entry_name(item) for item in entries]


def check_name_and_line(text: str, label: str, stream: str,
                        checks: list[tuple[str, tuple[str, ...]]]):
    for name, patterns in checks:
        base.need(name in text,
                  f"{label}: {stream} lacks failing test name {name!r}; "
                  f"output={tail(text)}")
        lines = text.splitlines()
        found = None
        for index, line in enumerate(lines):
            if name not in line:
                continue
            window = "\n".join(lines[index:index + 3])
            if any(re.search(pattern, window) for pattern in patterns):
                found = window
                break
        base.need(found is not None,
                  f"{label}: {stream} names {name!r} but shows no first failure "
                  f"line near it (patterns={patterns}); output={tail(text)}")


def check_order(text: str, label: str, stream: str, names: list[str]):
    positions = []
    for name in names:
        pos = text.find(name)
        base.need(pos >= 0, f"{label}: {stream} lacks {name!r}; output={tail(text)}")
        positions.append(pos)
    base.need(positions == sorted(positions) and len(set(positions)) == len(positions),
              f"{label}: {stream} order {names!r} does not follow expected order; "
              f"positions={positions}; output={tail(text)}")


def attempt(issues: list[str], func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except base.CheckFailure as exc:
        issues.append(str(exc))
        return None


def case_h02a_single(checkout: Path, tmp: Path):
    name = "test_always_fails"
    patterns = (r"AssertionError", r"1\s*!=\s*2")
    checks = [(name, patterns)]
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h02a-plain")
    repo = r51.make_repo(tmp, "h02a-plain", r51.ADD_CALC, failing_fixture_single())
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    attempt(issues, r51.no_traceback, proc, "H02a plain")
    if proc.returncode != 1:
        issues.append(f"H02a: plain rc={proc.returncode}, expected 1")
    report = r51.latest_report(repo) if r51.report_files(repo) else {}
    if report.get("status") != "tests_failed":
        issues.append(f"H02a: report status={report.get('status')!r}, expected 'tests_failed'")
    attempt(issues, check_name_and_line, proc.stdout, "H02a", "stdout", checks)
    attempt(issues, check_name_and_line, proc.stderr, "H02a", "stderr", checks)
    if "test_add" in proc.stdout or "test_add" in proc.stderr:
        issues.append("H02a: passing test test_add appears in failure report")

    home_j, cwd_j = r51.make_home_cwd(tmp, "h02a-json")
    repo_j = r51.make_repo(tmp, "h02a-json", r51.ADD_CALC, failing_fixture_single())
    proc_j = r51.run_one_shot(
        checkout, home_j, cwd_j,
        ["--plain", "--repo", str(repo_j), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    attempt(issues, r51.no_traceback, proc_j, "H02a json")
    if proc_j.returncode != 1:
        issues.append(f"H02a json: rc={proc_j.returncode}, expected 1")
    data = attempt(issues, check_single_json_object, proc_j, "H02a json", expect_failed=True)
    names = []
    if data is not None:
        names = attempt(issues, failed_name_list, data) or []
        if data is not None and (len(names) != 1 or name not in names[0]):
            issues.append(f"H02a json: failed_tests names={names!r}, expected only {name!r}")
        if "test_add" in json.dumps(data.get("failed_tests")):
            issues.append(f"H02a json: passing test test_add listed in failed_tests={data.get('failed_tests')!r}")
    attempt(issues, check_name_and_line, proc_j.stderr, "H02a json", "stderr", checks)
    stdout_snip = tail(proc.stdout, 300)
    stderr_snip = tail(proc.stderr, 360)
    json_snip = json.dumps(data.get("failed_tests")) if isinstance(data, dict) else "n/a"
    summary = (
        f"plain rc={proc.returncode} status={report.get('status')!r}; stdout={stdout_snip!r}; "
        f"stderr={stderr_snip!r}; json rc={proc_j.returncode} failed_tests={json_snip}; "
        f"json_stderr={tail(proc_j.stderr, 240)!r}"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


def case_h02b_two_modules(checkout: Path, tmp: Path):
    calc_name = "test_calc_fails"
    other_name = "test_other_fails"
    patterns = {
        calc_name: (r"AssertionError", r"10\s*!=\s*20"),
        other_name: (r"AssertionError", r"'alpha'\s*!=\s*'beta'|alpha.*beta"),
    }
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h02b-plain")
    repo = two_module_repo(tmp, "h02b-plain")
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    attempt(issues, r51.no_traceback, proc, "H02b plain")
    if proc.returncode != 1:
        issues.append(f"H02b: plain rc={proc.returncode}, expected 1")
    report = r51.latest_report(repo) if r51.report_files(repo) else {}
    if report.get("status") != "tests_failed":
        issues.append(f"H02b: report status={report.get('status')!r}, expected 'tests_failed'")
    for stream_name, text in (("stdout", proc.stdout), ("stderr", proc.stderr)):
        for nm in (calc_name, other_name):
            attempt(issues, check_name_and_line, text, "H02b", stream_name,
                    [(nm, patterns[nm])])
    stdout_pos = {nm: proc.stdout.find(nm) for nm in (calc_name, other_name)}
    stderr_pos = {nm: proc.stderr.find(nm) for nm in (calc_name, other_name)}
    order_from_stdout = [nm for nm in sorted(stdout_pos, key=stdout_pos.get)
                         if stdout_pos[nm] >= 0]
    order_from_stderr = [nm for nm in sorted(stderr_pos, key=stderr_pos.get)
                         if stderr_pos[nm] >= 0]
    if order_from_stderr != order_from_stdout:
        issues.append(f"H02b: stdout name order {order_from_stdout!r} != stderr order "
                      f"{order_from_stderr!r}")
    for passing in ("test_add_ok", "test_other_ok"):
        if passing in proc.stdout or passing in proc.stderr:
            issues.append(f"H02b: passing test {passing} appears in failure report")

    home_j, cwd_j = r51.make_home_cwd(tmp, "h02b-json")
    repo_j = two_module_repo(tmp, "h02b-json")
    proc_j = r51.run_one_shot(
        checkout, home_j, cwd_j,
        ["--plain", "--repo", str(repo_j), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    attempt(issues, r51.no_traceback, proc_j, "H02b json")
    if proc_j.returncode != 1:
        issues.append(f"H02b json: rc={proc_j.returncode}, expected 1")
    data = attempt(issues, check_single_json_object, proc_j, "H02b json", expect_failed=True)
    matched: list[str] = []
    if data is not None:
        names = attempt(issues, failed_name_list, data) or []
        if len(names) != 2:
            issues.append(f"H02b json: failed_tests has {len(names)} entries {names!r}, expected 2")
        for item in names:
            hits = [nm for nm in (calc_name, other_name) if nm in item]
            if len(hits) != 1:
                issues.append(f"H02b json: failed_tests entry {item!r} does not match exactly one "
                              f"failing test {[calc_name, other_name]!r}")
            else:
                matched.append(hits[0])
        if matched != order_from_stdout:
            issues.append(f"H02b json: failed_tests order {matched!r} != stdout order "
                          f"{order_from_stdout!r}; failed_tests={data.get('failed_tests')!r}")
        if ("test_add_ok" in json.dumps(data.get("failed_tests"))
                or "test_other_ok" in json.dumps(data.get("failed_tests"))):
            issues.append(f"H02b json: passing test listed in failed_tests={data.get('failed_tests')!r}")
    for nm in (calc_name, other_name):
        attempt(issues, check_name_and_line, proc_j.stderr, "H02b json", "stderr",
                [(nm, patterns[nm])])
    summary = (
        f"plain rc={proc.returncode}; order stdout={order_from_stdout!r} "
        f"stderr={order_from_stderr!r}; stdout={tail(proc.stdout, 340)!r}; "
        f"stderr={tail(proc.stderr, 420)!r}; json failed_tests="
        f"{data.get('failed_tests') if isinstance(data, dict) else 'n/a'!r}; "
        f"json_stderr={tail(proc_j.stderr, 300)!r}"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


def case_h02c_setupclass(checkout: Path, tmp: Path):
    detail = "setUp class exploded"
    label_words = ("BrokenSetupTests", "setUpClass")
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h02c-plain")
    repo = setupclass_repo(tmp, "h02c-plain")
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    attempt(issues, r51.no_traceback, proc, "H02c plain")
    if proc.returncode != 1:
        issues.append(f"H02c: plain rc={proc.returncode}, expected 1")
    report = r51.latest_report(repo) if r51.report_files(repo) else {}
    if report.get("status") != "tests_failed":
        issues.append(f"H02c: report status={report.get('status')!r}, expected 'tests_failed'")
    for stream_name, text in (("stdout", proc.stdout), ("stderr", proc.stderr)):
        if not any(word in text for word in label_words):
            issues.append(f"H02c: {stream_name} does not name the class error "
                          f"(BrokenSetupTests/setUpClass); output={tail(text)}")
        if detail not in text:
            issues.append(f"H02c: {stream_name} lacks class error message {detail!r}; "
                          f"output={tail(text)}")

    home_j, cwd_j = r51.make_home_cwd(tmp, "h02c-json")
    repo_j = setupclass_repo(tmp, "h02c-json")
    proc_j = r51.run_one_shot(
        checkout, home_j, cwd_j,
        ["--plain", "--repo", str(repo_j), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    attempt(issues, r51.no_traceback, proc_j, "H02c json")
    if proc_j.returncode != 1:
        issues.append(f"H02c json: rc={proc_j.returncode}, expected 1")
    data = attempt(issues, check_single_json_object, proc_j, "H02c json", expect_failed=True)
    entries = data.get("failed_tests") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        issues.append(f"H02c json: failed_tests empty or missing: {entries!r}")
    else:
        for item in entries:
            text = entry_text(item)
            if not any(word in text for word in label_words):
                issues.append("H02c json: class error entry does not name "
                              f"BrokenSetupTests/setUpClass: {item!r}")
            if "test_never_runs" in text:
                issues.append(f"H02c json: class error entry invents a test method name: {item!r}")
    if not (any(word in proc_j.stderr for word in label_words) and detail in proc_j.stderr):
        issues.append("H02c json: stderr lacks class error label/message")
    summary = (
        f"plain rc={proc.returncode}; stdout={tail(proc.stdout, 320)!r}; "
        f"stderr={tail(proc.stderr, 380)!r}; json failed_tests="
        f"{entries!r}; json_stderr={tail(proc_j.stderr, 260)!r}"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


def copy_checker_tree(checkout: Path, dest: Path):
    r51.copy_for_checker(checkout, dest)


def checker_test_ids(copy_root: Path) -> list[str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(copy_root / "naroth")
    script = (
        "import sys, unittest\n"
        "sys.path.insert(0, 'tests')\n"
        "import test_naroth_cli as m\n"
        "def walk(s):\n"
        "    for t in s:\n"
        "        if isinstance(t, unittest.TestSuite):\n"
        "            yield from walk(t)\n"
        "        else:\n"
        "            yield t.id()\n"
        "for tid in walk(unittest.defaultTestLoader.loadTestsFromModule(m)):\n"
        "    low = tid.lower()\n"
        "    if 'loader' in low or 'test_count' in low:\n"
        "        print(tid)\n"
    )
    proc = subprocess.run(
        ["python3", "-B", "-c", script],
        cwd=str(copy_root / "naroth"), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False,
    )
    base.need(proc.returncode == 0,
              f"could not list checker test ids: {tail(proc.stderr)}")
    ids = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    return ids


def run_checker_ids(copy_root: Path, ids: list[str]):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = os.pathsep.join([
        str(copy_root / "naroth"), str(copy_root / "naroth" / "tests"),
    ])
    env["HOME"] = str(copy_root / "checker-home")
    (copy_root / "checker-home").mkdir(exist_ok=True)
    return subprocess.run(
        ["python3", "-B", "-m", "unittest", "-v", *ids],
        cwd=str(copy_root / "naroth"), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300, check=False,
    )


def prepare_checker_checkout(checkout: Path, tmp: Path, label: str):
    copy_root = tmp / f"checker-copy-{label}"
    copy_checker_tree(checkout, copy_root)
    ids = checker_test_ids(copy_root)
    base.need(ids,
              "no checker tests found in tests/test_naroth_cli.py matching "
              "loader/test_count")
    baseline = run_checker_ids(copy_root, ids)
    base.need(baseline.returncode == 0,
              f"checker baseline tests failed rc={baseline.returncode}: "
              f"{tail(baseline.stdout + baseline.stderr)}")
    return copy_root, ids, baseline, r51.checker_loader_count(copy_root)


def doc_scan(checkout: Path):
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    base.need(doc.is_file(), f"doc missing: {doc}")
    lines = doc.read_text(encoding="utf-8").splitlines()
    patterns = [
        re.compile(r"\(\s*\d+\s+CLI tests total\s*\)", re.I),
        re.compile(r"test count\s*(?:is|=|:)?\s*\d+", re.I),
        re.compile(r"\b\d+\s+CLI tests\b", re.I),
    ]
    numeric = []
    for number, line in enumerate(lines, 1):
        for pattern in patterns:
            for match in pattern.finditer(line):
                numeric.append((number, match.group(0)))
    pointers = sum(line.count(POINTER) for line in lines)
    return lines, numeric, pointers


def case_h11a_doc(checkout: Path, tmp: Path):
    lines, numeric, pointers = doc_scan(checkout)
    issues = []
    if numeric:
        issues.append(
            "doc still states numeric CLI test totals: "
            + ", ".join(f"line {num}: {text!r}" for num, text in numeric[:20])
        )
    if pointers < 16:
        issues.append(
            f"doc has only {pointers} occurrences of {POINTER!r}, expected at least 16"
        )
    for marker, label in (
        ("Saved session files and `.bak` backups", "Batch 34 line"),
        ("one-shot mode added", "one-shot line"),
    ):
        line = next((item for item in lines if marker in item), "")
        if not line.endswith(POINTER + "."):
            issues.append(f"{label} does not end with {POINTER + '.'!r}: {line[-120:]!r}")
    base.need(not issues, "; ".join(issues))
    return "PASS", (
        f"whole-doc scan lines={len(lines)} numeric_cli_test_totals=0 "
        f"pointer_occurrences={pointers}; Batch 34 and one-shot lines end with pointer"
    )


def case_h11b_drift_up(checkout: Path, tmp: Path):
    copy_root, ids, _baseline, count_before = prepare_checker_checkout(checkout, tmp, "up")
    test_file = copy_root / "naroth" / "tests" / "test_naroth_cli.py"
    original = test_file.read_text(encoding="utf-8")
    injected = (
        "\n\nclass HoldoutInjectedCountTest(unittest.TestCase):\n"
        "    def test_holdout_injected_noop(self):\n"
        "        pass\n"
    )
    marker_line = '\nif __name__ == "__main__":'
    base.need(marker_line in original,
              "could not find unittest main guard in copied test file")
    test_file.write_text(original.replace(marker_line, injected + marker_line, 1),
                         encoding="utf-8")
    count_after = r51.checker_loader_count(copy_root)
    proc = run_checker_ids(copy_root, ids)
    combined = proc.stdout + proc.stderr
    issues = []
    if count_after != count_before + 1:
        issues.append(f"loader count did not rise by 1: {count_before} -> {count_after}")
    if proc.returncode == 0:
        issues.append("checker tests still pass after loader count changed upward")
    if str(count_before) not in combined or str(count_after) not in combined:
        issues.append(
            f"checker output does not name both numbers {count_before} and {count_after}"
        )
    base.need(not issues,
              "; ".join(issues) + f" (ids={ids}; rc={proc.returncode}; "
              f"output={tail(combined, 500)})")
    return "PASS", (
        f"checker ids={ids}; baseline rc=0; injected 1 test loader {count_before}->{count_after}; "
        f"checker rc={proc.returncode}; both numbers named; output={tail(combined, 320)!r}"
    )


def case_h11c_drift_down(checkout: Path, tmp: Path):
    copy_root, ids, _baseline, count_before = prepare_checker_checkout(checkout, tmp, "down")
    test_file = copy_root / "naroth" / "tests" / "test_naroth_cli.py"
    original = test_file.read_text(encoding="utf-8")
    checker_methods = {tid.rsplit(".", 1)[-1] for tid in ids}
    disabled = None
    for match in re.finditer(r"^(\s*def )(test_[A-Za-z0-9_]+)\(", original, re.M):
        if match.group(2) in checker_methods:
            continue
        replacement = match.group(1) + "disabled_holdout_" + match.group(2) + "("
        disabled = match.group(2)
        test_file.write_text(
            original[:match.start()] + replacement + original[match.end():],
            encoding="utf-8",
        )
        break
    base.need(disabled is not None,
              "could not find a non-checker test method to disable for downward drift")
    count_after = r51.checker_loader_count(copy_root)
    proc = run_checker_ids(copy_root, ids)
    combined = proc.stdout + proc.stderr
    issues = []
    if count_after != count_before - 1:
        issues.append(f"loader count did not drop by 1: {count_before} -> {count_after}")
    if proc.returncode == 0:
        issues.append("checker tests still pass after loader count dropped")
    if str(count_before) not in combined or str(count_after) not in combined:
        issues.append(
            f"checker output does not name both numbers {count_before} and {count_after}"
        )
    base.need(not issues,
              "; ".join(issues) + f" (disabled={disabled}; ids={ids}; rc={proc.returncode}; "
              f"output={tail(combined, 500)})")
    return "PASS", (
        f"disabled test {disabled}; loader {count_before}->{count_after}; "
        f"checker rc={proc.returncode}; both numbers named; "
        f"output={tail(combined, 320)!r}"
    )


def case_h11d_wrong_pointer(checkout: Path, tmp: Path):
    copy_root, ids, _baseline, _count = prepare_checker_checkout(checkout, tmp, "ptr")
    doc_copy = copy_root / "collaboration" / "laptop-coding-cli.md"
    text = doc_copy.read_text(encoding="utf-8")
    base.need(POINTER in text, f"doc copy lacks pointer {POINTER!r}")
    wrong = "(test count: see the README)"
    mutated = text.replace(POINTER, wrong, 1)
    base.need(mutated != text, "could not mutate doc pointer")
    doc_copy.write_text(mutated, encoding="utf-8")
    proc = run_checker_ids(copy_root, ids)
    combined = proc.stdout + proc.stderr
    if proc.returncode == 0:
        raise base.CheckFailure(
            "checker tests still pass after one doc pointer was changed to a wrong "
            f"pointer {wrong!r}; ids={ids}; output={tail(combined, 360)!r}"
        )
    named = ("README" in combined or "doc" in combined.lower()
             or "pointer" in combined.lower() or "loader" in combined.lower())
    return "PASS", (
        f"changed one pointer to {wrong!r}; checker rc={proc.returncode}; "
        f"output names doc/pointer/loader/README={named}; output={tail(combined, 320)!r}"
    )


def find_count_constant(test_text: str):
    match = re.search(r"^(EXPECTED_CLI_TEST_COUNT)\s*=\s*(\d+)\s*$", test_text, re.M)
    if match:
        return match.group(1), int(match.group(2))
    match = re.search(r"^([A-Z][A-Z0-9_]*TEST_COUNT[A-Z0-9_]*)\s*=\s*(\d+)\s*$",
                      test_text, re.M)
    if match:
        return match.group(1), int(match.group(2))
    match = re.search(r"^([A-Z][A-Z0-9_]*COUNT[A-Z0-9_]*)\s*=\s*(\d+)\s*$",
                      test_text, re.M)
    if match:
        return match.group(1), int(match.group(2))
    return None, None


def case_h13a_constant(checkout: Path, tmp: Path):
    copy_root, ids, _baseline, count_before = prepare_checker_checkout(checkout, tmp, "const")
    test_file = copy_root / "naroth" / "tests" / "test_naroth_cli.py"
    original = test_file.read_text(encoding="utf-8")
    name, value = find_count_constant(original)
    base.need(name is not None,
              "no hand-set count constant found in tests/test_naroth_cli.py "
              "(patterns EXPECTED_CLI_TEST_COUNT / *TEST_COUNT* / *COUNT*)")
    base.need(value == count_before,
              f"constant {name}={value} != loader count {count_before}")
    injected = (
        "\n\nclass HoldoutInjectedConstantTest(unittest.TestCase):\n"
        "    def test_holdout_added_without_constant(self):\n"
        "        pass\n"
    )
    marker_line = '\nif __name__ == "__main__":'
    base.need(marker_line in original,
              "could not find unittest main guard in copied test file")
    with_extra = original.replace(marker_line, injected + marker_line, 1)
    test_file.write_text(with_extra, encoding="utf-8")
    count_after = r51.checker_loader_count(copy_root)
    proc_extra = run_checker_ids(copy_root, ids)
    combined_extra = proc_extra.stdout + proc_extra.stderr
    base.need(count_after == count_before + 1,
              f"loader count did not rise by 1: {count_before} -> {count_after}")
    base.need(proc_extra.returncode != 0,
              f"test added without touching {name} did not fail checker; rc=0; "
              f"output={tail(combined_extra, 320)}")
    gameable = False
    proc_bumped = None
    combined_bumped = ""
    bumped_ok = False
    if re.search(rf"^{re.escape(name)}\s*=\s*\d+\s*$", with_extra, re.M):
        bumped = re.sub(rf"^{re.escape(name)}\s*=\s*\d+\s*$",
                        f"{name} = {count_after}", with_extra, count=1, flags=re.M)
        test_file.write_text(bumped, encoding="utf-8")
        proc_bumped = run_checker_ids(copy_root, ids)
        combined_bumped = proc_bumped.stdout + proc_bumped.stderr
        bumped_ok = proc_bumped.returncode == 0
        gameable = bumped_ok
    return "PASS", (
        f"constant {name}={value} matches loader={count_before}; adding 1 test without "
        f"touching constant loader={count_before}->{count_after} checker rc={proc_extra.returncode}; "
        f"bumping {name} to {count_after} too makes checker rc="
        f"{proc_bumped.returncode if proc_bumped else 'n/a'} (gameable={gameable}); "
        f"extra_output={tail(combined_extra, 240)!r}"
    )


def case_h13b_external_refs(checkout: Path, tmp: Path):
    copy_root, ids, _baseline, count_before = prepare_checker_checkout(checkout, tmp, "refs")
    test_file = copy_root / "naroth" / "tests" / "test_naroth_cli.py"
    test_text = test_file.read_text(encoding="utf-8")
    name, value = find_count_constant(test_text)
    base.need(name is not None,
              "no hand-set count constant found in tests/test_naroth_cli.py")
    refs_in_test = [line.strip() for line in test_text.splitlines() if name in line]
    outside = []
    for path in sorted(copy_root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        if path.resolve() == test_file.resolve():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if name in line:
                outside.append(f"{path.relative_to(copy_root).as_posix()}:{number}: {line.strip()}")
    return "PASS", (
        f"constant {name}={value}; references inside test file={len(refs_in_test)} "
        f"(lines={refs_in_test[:6]!r}); references outside test file="
        f"{outside if outside else 'none'}"
    )


def case_h12_allow_tests_off(checkout: Path, tmp: Path):
    home, cwd = r51.make_home_cwd(tmp, "h12")
    marker = tmp / "h12-test-ran.marker"
    test = (
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n"
        + r51.ADD_TEST
    )
    repo = r51.make_repo(tmp, "h12", r51.ADD_CALC, test)
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo),
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(proc, "H12")
    base.need(not marker.exists(),
              "H12: fixture test ran without --allow-tests (marker exists)")
    data = check_single_json_object(proc, "H12", expect_failed=False)
    base.need(data.get("tests_run") == 0 and data.get("tests_passed") == 0,
              f"H12: tests ran={data.get('tests_run')!r} passed={data.get('tests_passed')!r}, expected 0")
    if "failed_tests" in data:
        base.need(data.get("failed_tests") == [],
                  f"H12: JSON failed_tests={data.get('failed_tests')!r}, expected []")
    issues = []
    if proc.returncode == 0:
        issues.append("rc=0 although no tests ran")
    if data.get("status") == "passed":
        issues.append("status='passed' while no tests ran and rc is non-zero")
    if not str(data.get("message") or "").strip():
        issues.append("empty message")
    if not proc.stderr.strip() and proc.returncode != 0:
        issues.append("no non-zero reason on stderr")
    if data.get("exit_code") != proc.returncode:
        issues.append(f"JSON exit_code={data.get('exit_code')!r} != rc={proc.returncode}")
    base.need(not issues,
              "; ".join(issues) + f" (rc={proc.returncode} data={sanitize(json.dumps(data))!r})")
    return "PASS", (
        f"test marker absent; tests_run=0 tests_passed=0 failed_tests={data.get('failed_tests')!r}; "
        f"rc={proc.returncode} JSON exit_code={data.get('exit_code')} status={data.get('status')!r} "
        f"message={sanitize(str(data.get('message')))[:180]!r}; stderr present"
    )


def case_h09_json(checkout: Path, tmp: Path):
    home, cwd = r51.make_home_cwd(tmp, "h09")
    pass_repo = r51.make_repo(tmp, "h09pass", r51.ADD_CALC, r51.ADD_TEST)
    pass_proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(pass_repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(pass_proc, "H09 pass")
    base.need(pass_proc.returncode == 0,
              f"H09 pass: rc={pass_proc.returncode}, expected 0; stderr={tail(pass_proc.stderr)}")
    pass_data = check_single_json_object(pass_proc, "H09 pass", expect_failed=False)
    if "failed_tests" in pass_data:
        base.need(pass_data.get("failed_tests") == [],
                  f"H09 pass: rc=0 JSON failed_tests={pass_data.get('failed_tests')!r}, expected []")

    fail_repo = r51.make_repo(tmp, "h09fail", r51.ADD_CALC, failing_fixture_single())
    fail_proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(fail_repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(fail_proc, "H09 fail")
    base.need(fail_proc.returncode == 1,
              f"H09 fail: rc={fail_proc.returncode}, expected 1; stderr={tail(fail_proc.stderr)}")
    fail_data = check_single_json_object(fail_proc, "H09 fail", expect_failed=True)
    base.need(fail_proc.stderr.strip() != "",
              "H09 fail: nonzero reason missing from stderr")
    base.need(fail_data.get("tests_run") == 2 and fail_data.get("tests_failed") == 1,
              f"H09 fail: counts={fail_data!r}")
    return "PASS", (
        "rc=0 stdout one JSON object with 9 keys plus "
        f"{'failed_tests=' + repr(pass_data.get('failed_tests')) if 'failed_tests' in pass_data else 'no failed_tests'}, "
        "exit_code=0, no extra stdout; rc=1 stdout one JSON object with failed_tests="
        f"{fail_data.get('failed_tests')!r}, tests_run={fail_data.get('tests_run')} "
        f"tests_failed={fail_data.get('tests_failed')}, exit_code=1; no extra stdout"
    )


CASES = [
    ("H02a_failing_test_named_and_first_line_streams", case_h02a_single),
    ("H02b_two_failing_tests_two_modules_same_order", case_h02b_two_modules),
    ("H02c_setUpClass_error_has_no_test_name", case_h02c_setupclass),
    ("H11a_doc_no_numeric_cli_test_totals", case_h11a_doc),
    ("H11b_drift_up_checker_red_both_numbers", case_h11b_drift_up),
    ("H11c_drift_down_checker_red_both_numbers", case_h11c_drift_down),
    ("H11d_doc_wrong_pointer_caught", case_h11d_wrong_pointer),
    ("H13a_constant_matches_loader_and_gaming", case_h13a_constant),
    ("H13b_constant_not_compared_outside_test", case_h13b_external_refs),
    ("H03_usage_errors_exit_two_no_disk_change", r51.case_h03_usage_errors),
    ("H06_stdin_task_secret_redacted_session", r51.case_h06_stdin_secret),
    ("H09_json_shape_rc0_and_rc1_optional_failed_tests", case_h09_json),
    ("H12_allow_tests_off_no_tests_exit_matches", case_h12_allow_tests_off),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True, type=Path)
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    results = []
    with tempfile.TemporaryDirectory(prefix="cli-round52-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            if args.only and not any(cid.startswith(prefix) or cid == prefix
                                     for prefix in args.only):
                continue
            case_tmp = root / f"{index:02d}-{cid}"
            case_tmp.mkdir()
            try:
                status, detail = func(checkout, case_tmp)
            except base.CheckFailure as exc:
                status, detail = "FAIL", str(exc)
            except Exception as exc:
                status, detail = "FAIL", f"unexpected holdout error: {exc!r}"
            results.append((cid, status == "PASS", sanitize(detail)))
    failed = [item for item in results if not item[1]]
    for cid, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + cid + ": " + detail)
    print(f"SUMMARY: cases={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed or not results else 0


if __name__ == "__main__":
    raise SystemExit(main())
