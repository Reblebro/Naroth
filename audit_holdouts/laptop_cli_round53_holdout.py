#!/usr/bin/env python3
"""Round 53 holdout: retest stdout failure lines, pointer checker, and JSON.

Written before the target worktree for 2e68a88 was opened. Run from the audit
workspace:

    python3 -B audit_holdouts/laptop_cli_round53_holdout.py --checkout <path>

Cases:
- H02a_stdout_summary_plus_first_failure_line
- H02b_stdout_summary_plus_failure_lines_order
- H02c_stdout_setupclass_failure_line
- H02d_multiline_failure_message_stdout_lines
- H02e_nonascii_assertion_message_stdout_lines
- H11d_doc_wrong_pointer_caught
- H11d_three_pointer_lines_each_red_with_line
- H11e_honest_pointer_in_code_block_green
- H11f_honest_pointer_different_spacing_green
- H09_json_one_object_no_summary_leak_rc0_rc1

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
import laptop_cli_round52_holdout as r52

GHP = r45.GHP
TOKEN_PREFIX = GHP[:6]
POINTER = "(test count: see the loader)"
WRONG_POINTER = "(test count: see the README)"


def sanitize(text: str) -> str:
    return str(text).replace(GHP, TOKEN_PREFIX + "...")


def tail(text: str, limit: int = 420) -> str:
    cleaned = " ".join(str(text).split())
    return sanitize(cleaned[-limit:])


def raw_tail(text: str, limit: int = 420) -> str:
    return sanitize(str(text)[-limit:])


def plain_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def check_plain_shape(stdout: str, label: str, failure_count: int) -> list[str]:
    lines = plain_lines(stdout)
    raw = stdout.splitlines()
    issues = []
    expected = 1 + failure_count
    if len(lines) != expected:
        issues.append(
            f"{label}: stdout has {len(lines)} non-empty lines, expected {expected} "
            f"(summary + {failure_count} failure line(s)); lines={lines!r}"
        )
    if any(not line.strip() for line in raw):
        issues.append(f"{label}: stdout has a blank line inside output; lines={raw!r}")
    if not lines or not lines[0].startswith("One-shot result: tests_failed"):
        issues.append(
            f"{label}: first stdout line is not the plain summary; lines={lines!r}"
        )
    return issues


def check_failure_line(stdout: str, label: str, name: str,
                       detail_patterns: tuple[str, ...]) -> int | None:
    """Find a stdout line after the summary that names test and first failure."""
    lines = plain_lines(stdout)
    body = lines[1:]
    hits = []
    for index, line in enumerate(body, start=1):
        if name not in line:
            continue
        if all(re.search(pattern, line) for pattern in detail_patterns):
            hits.append(index)
    if len(hits) != 1:
        raise base.CheckFailure(
            f"{label}: expected exactly one stdout failure line for {name!r} "
            f"matching {detail_patterns!r}, found {len(hits)}; lines={lines!r}"
        )
    return hits[0]


def order_positions(text: str, names: list[str], label: str, stream: str) -> list[str]:
    positions = {}
    for name in names:
        pos = text.find(name)
        base.need(pos >= 0,
                  f"{label}: {stream} lacks {name!r}; output={tail(text)!r}")
        positions[name] = pos
    ordered = sorted(names, key=positions.get)
    base.need(len(set(positions.values())) == len(names),
              f"{label}: {stream} positions collide: {positions!r}")
    return ordered


def check_json_names(data, label: str, expected_hits: list[str],
                     known_names: list[str]) -> list[str]:
    names = r52.failed_name_list(data)
    if len(names) != len(expected_hits):
        raise base.CheckFailure(
            f"{label}: failed_tests has {len(names)} entries {names!r}, "
            f"expected {len(expected_hits)}"
        )
    matched = []
    for item in names:
        hits = [known for known in known_names if known in item]
        if len(hits) != 1:
            raise base.CheckFailure(
                f"{label}: failed_tests entry {item!r} does not match exactly one "
                f"failing test {known_names!r}"
            )
        matched.append(hits[0])
    if matched != expected_hits:
        raise base.CheckFailure(
            f"{label}: failed_tests order {matched!r} != stdout failure-line order "
            f"{expected_hits!r}; failed_tests={data.get('failed_tests')!r}"
        )
    return matched


def single_failure_repo(tmp: Path, name: str):
    repo = r51.make_repo(tmp, name, r51.ADD_CALC, r52.failing_fixture_single())
    return repo


def case_h02a_single(checkout: Path, tmp: Path):
    name = "test_always_fails"
    known = [name]
    patterns = (r"AssertionError", r"1\s*!=\s*2")
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h02a-plain")
    repo = single_failure_repo(tmp, "h02a-plain")
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    r51.no_traceback(proc, "H02a plain")
    if proc.returncode != 1:
        issues.append(f"H02a: plain rc={proc.returncode}, expected 1")
    report = r51.latest_report(repo) if r51.report_files(repo) else {}
    if report.get("status") != "tests_failed":
        issues.append(f"H02a: report status={report.get('status')!r}, expected 'tests_failed'")
    issues.extend(check_plain_shape(proc.stdout, "H02a", 1))
    stdout_pos = None
    try:
        stdout_pos = check_failure_line(proc.stdout, "H02a", name, patterns)
    except base.CheckFailure as exc:
        issues.append(str(exc))
    stderr_pos = None
    try:
        stderr_pos = check_failure_line(proc.stderr, "H02a", name, patterns)
    except base.CheckFailure as exc:
        issues.append(str(exc))
    if "One-shot result" not in proc.stdout:
        issues.append("H02a: plain summary absent from stdout")
    if "test_add" in proc.stdout or "test_add" in proc.stderr:
        issues.append("H02a: passing test test_add appears in failure report")
    stderr_order = order_positions(proc.stderr, known, "H02a", "stderr")
    stdout_order = order_positions(proc.stdout, known, "H02a", "stdout")
    if stdout_order != ["test_always_fails"] or stderr_order != ["test_always_fails"]:
        issues.append(f"H02a: name order stdout={stdout_order!r} stderr={stderr_order!r}")

    home_j, cwd_j = r51.make_home_cwd(tmp, "h02a-json")
    repo_j = single_failure_repo(tmp, "h02a-json")
    proc_j = r51.run_one_shot(
        checkout, home_j, cwd_j,
        ["--plain", "--repo", str(repo_j), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(proc_j, "H02a json")
    if proc_j.returncode != 1:
        issues.append(f"H02a json: rc={proc_j.returncode}, expected 1")
    data = None
    try:
        data = r52.check_single_json_object(proc_j, "H02a json", expect_failed=True)
        check_json_names(data, "H02a json", [name], known)
    except base.CheckFailure as exc:
        issues.append(str(exc))
    try:
        r52.check_name_and_line(proc_j.stderr, "H02a json", "stderr",
                                [(name, patterns)])
    except base.CheckFailure as exc:
        issues.append(str(exc))

    plain_stdout = plain_lines(proc.stdout)
    summary = (
        f"plain rc={proc.returncode} status={report.get('status')!r}; "
        f"stdout_lines={len(plain_stdout)} first={plain_stdout[0] if plain_stdout else ''!r}; "
        f"stdout_failure_line={(plain_stdout[1] if len(plain_stdout) > 1 else '')!r}; "
        f"stdout_pos={stdout_pos} stderr_pos={stderr_pos}; "
        f"plain_stdout_full={raw_tail(proc.stdout, 360)!r}; "
        f"stderr={tail(proc.stderr, 260)!r}; "
        f"json failed_tests={data.get('failed_tests') if isinstance(data, dict) else 'n/a'!r}"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


def case_h02b_two_modules(checkout: Path, tmp: Path):
    calc_name = "test_calc_fails"
    other_name = "test_other_fails"
    known = [calc_name, other_name]
    patterns = {
        calc_name: (r"AssertionError", r"10\s*!=\s*20"),
        other_name: (r"AssertionError", r"alpha", r"beta"),
    }
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h02b-plain")
    repo = r52.two_module_repo(tmp, "h02b-plain")
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    r51.no_traceback(proc, "H02b plain")
    if proc.returncode != 1:
        issues.append(f"H02b: plain rc={proc.returncode}, expected 1")
    report = r51.latest_report(repo) if r51.report_files(repo) else {}
    if report.get("status") != "tests_failed":
        issues.append(f"H02b: report status={report.get('status')!r}, expected 'tests_failed'")
    issues.extend(check_plain_shape(proc.stdout, "H02b", 2))
    stdout_order: list[str] = []
    for name in known:
        try:
            index = check_failure_line(proc.stdout, "H02b", name, patterns[name])
            stdout_order.append((index, name))
        except base.CheckFailure as exc:
            issues.append(str(exc))
    stdout_order_names = [name for _, name in sorted(stdout_order)]
    if len(stdout_order_names) == 2:
        positions = [index for index, _ in sorted(stdout_order)]
        if positions != [1, 2]:
            issues.append(f"H02b: failure lines are not lines 2 and 3: positions={positions!r}")
    lines = plain_lines(proc.stdout)
    if lines:
        for name in known:
            if name not in lines[0]:
                issues.append(f"H02b: summary line lacks failing test {name!r}: {lines[0]!r}")
    stderr_order = order_positions(proc.stderr, known, "H02b", "stderr")
    if stdout_order_names and stdout_order_names != stderr_order:
        issues.append(f"H02b: stdout name order {stdout_order_names!r} != stderr order "
                      f"{stderr_order!r}")
    for name in known:
        try:
            check_failure_line(proc.stderr, "H02b", name, patterns[name]) if False else None
        except Exception:
            pass
        if not any(name in line and all(re.search(p, line) for p in patterns[name])
                   for line in proc.stderr.splitlines()):
            issues.append(f"H02b: stderr has no failure line for {name!r}; "
                          f"stderr={raw_tail(proc.stderr, 340)!r}")
    for passing in ("test_add_ok", "test_other_ok"):
        if passing in proc.stdout or passing in proc.stderr:
            issues.append(f"H02b: passing test {passing} appears in failure report")

    home_j, cwd_j = r51.make_home_cwd(tmp, "h02b-json")
    repo_j = r52.two_module_repo(tmp, "h02b-json")
    proc_j = r51.run_one_shot(
        checkout, home_j, cwd_j,
        ["--plain", "--repo", str(repo_j), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(proc_j, "H02b json")
    if proc_j.returncode != 1:
        issues.append(f"H02b json: rc={proc_j.returncode}, expected 1")
    data = None
    try:
        data = r52.check_single_json_object(proc_j, "H02b json", expect_failed=True)
        check_json_names(data, "H02b json", stdout_order_names or stderr_order, known)
    except base.CheckFailure as exc:
        issues.append(str(exc))
    for name in known:
        try:
            r52.check_name_and_line(proc_j.stderr, "H02b json", "stderr",
                                    [(name, patterns[name])])
        except base.CheckFailure as exc:
            issues.append(str(exc))

    plain_stdout = plain_lines(proc.stdout)
    summary = (
        f"plain rc={proc.returncode}; order stdout={stdout_order_names!r} "
        f"stderr={stderr_order!r} json={data.get('failed_tests') if isinstance(data, dict) else 'n/a'!r}; "
        f"stdout_lines={len(plain_stdout)}; stdout={raw_tail(proc.stdout, 420)!r}; "
        f"plain_stderr={raw_tail(proc.stderr, 360)!r}; "
        f"json_stderr={raw_tail(proc_j.stderr, 260)!r}"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


def case_h02c_setupclass(checkout: Path, tmp: Path):
    detail = "setUp class exploded"
    label_words = ("BrokenSetupTests", "setUpClass")
    known = ["BrokenSetupTests"]
    patterns = (r"RuntimeError", r"setUp class exploded")
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h02c-plain")
    repo = r52.setupclass_repo(tmp, "h02c-plain")
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    r51.no_traceback(proc, "H02c plain")
    if proc.returncode != 1:
        issues.append(f"H02c: plain rc={proc.returncode}, expected 1")
    report = r51.latest_report(repo) if r51.report_files(repo) else {}
    if report.get("status") != "tests_failed":
        issues.append(f"H02c: report status={report.get('status')!r}, expected 'tests_failed'")
    issues.extend(check_plain_shape(proc.stdout, "H02c", 1))
    stdout_pos = None
    try:
        stdout_pos = check_failure_line(proc.stdout, "H02c", "BrokenSetupTests", patterns)
    except base.CheckFailure as exc:
        issues.append(str(exc))
    stderr_pos = None
    try:
        stderr_pos = check_failure_line(proc.stderr, "H02c", "BrokenSetupTests", patterns)
    except base.CheckFailure as exc:
        issues.append(str(exc))
    for stream_name, text in (("stdout", proc.stdout), ("stderr", proc.stderr)):
        if not any(word in text for word in label_words):
            issues.append(f"H02c: {stream_name} does not name the class error; "
                          f"output={raw_tail(text, 300)!r}")
        if "test_never_runs" in text:
            issues.append(f"H02c: {stream_name} invents a method name test_never_runs")

    home_j, cwd_j = r51.make_home_cwd(tmp, "h02c-json")
    repo_j = r52.setupclass_repo(tmp, "h02c-json")
    proc_j = r51.run_one_shot(
        checkout, home_j, cwd_j,
        ["--plain", "--repo", str(repo_j), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(proc_j, "H02c json")
    if proc_j.returncode != 1:
        issues.append(f"H02c json: rc={proc_j.returncode}, expected 1")
    data = None
    entries = None
    try:
        data = r52.check_single_json_object(proc_j, "H02c json", expect_failed=True)
        entries = data.get("failed_tests")
        check_json_names(data, "H02c json", ["BrokenSetupTests"], known)
        for item in entries:
            text = r52.entry_text(item)
            if not any(word in text for word in label_words):
                issues.append("H02c json: class error entry does not name "
                              f"BrokenSetupTests/setUpClass: {item!r}")
            if "test_never_runs" in text:
                issues.append(f"H02c json: class error entry invents a test name: {item!r}")
    except base.CheckFailure as exc:
        issues.append(str(exc))
    try:
        r52.check_name_and_line(proc_j.stderr, "H02c json", "stderr",
                                [("BrokenSetupTests", patterns)])
    except base.CheckFailure as exc:
        issues.append(str(exc))

    plain_stdout = plain_lines(proc.stdout)
    summary = (
        f"plain rc={proc.returncode}; stdout_lines={len(plain_stdout)}; "
        f"stdout_failure_line={(plain_stdout[1] if len(plain_stdout) > 1 else '')!r}; "
        f"stdout_pos={stdout_pos} stderr_pos={stderr_pos}; "
        f"plain_stdout_full={raw_tail(proc.stdout, 340)!r}; "
        f"stderr={tail(proc.stderr, 280)!r}; "
        f"json failed_tests={entries!r}; "
        f"json_stderr={raw_tail(proc_j.stderr, 240)!r}"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


def multiline_fixture() -> str:
    return (
        "import unittest\n"
        "from calc import add\n\n"
        "class MultiTests(unittest.TestCase):\n"
        "    def test_multiline_fails(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
        "    def test_message_multiline(self):\n"
        "        self.fail('first line of failure\\nsecond line of failure\\n"
        "third line of failure')\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )


def unicode_fixture() -> str:
    return (
        "import unittest\n"
        "from calc import add\n\n"
        "class UnicodeTests(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
        "    def test_unicode_fails(self):\n"
        "        self.assertEqual('caf\u00e9', 'cafe')\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )


def case_h02d_multiline(checkout: Path, tmp: Path):
    name = "test_message_multiline"
    known = [name]
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h02d-plain")
    repo = r51.make_repo(tmp, "h02d-plain", r51.ADD_CALC, multiline_fixture())
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    r51.no_traceback(proc, "H02d plain")
    if proc.returncode != 1:
        issues.append(f"H02d: plain rc={proc.returncode}, expected 1")
    report = r51.latest_report(repo) if r51.report_files(repo) else {}
    if report.get("status") != "tests_failed":
        issues.append(f"H02d: report status={report.get('status')!r}, expected 'tests_failed'")
    issues.extend(check_plain_shape(proc.stdout, "H02d", 1))
    try:
        check_failure_line(proc.stdout, "H02d", name,
                           (r"AssertionError", r"first line of failure"))
    except base.CheckFailure as exc:
        issues.append(str(exc))
    lines = plain_lines(proc.stdout)
    if len(lines) > 1 and any(part in lines[1] for part in ("second line of failure",
                                                           "third line of failure")):
        # Same-line flattening is allowed; only separate continuation lines break the shape.
        pass
    for index, line in enumerate(lines[1:], start=2):
        if "second line of failure" in line or "third line of failure" in line:
            issues.append(f"H02d: continuation message text appears on its own stdout "
                          f"line {index}: {line!r}")
    if lines and name not in lines[0]:
        issues.append(f"H02d: summary line lacks failing test name {name!r}: {lines[0]!r}")
    if not any(name in line and "AssertionError" in line and "first line of failure" in line
               for line in proc.stderr.splitlines()):
        issues.append(f"H02d: stderr lacks first failure line for {name!r}; "
                      f"stderr={raw_tail(proc.stderr, 340)!r}")

    home_j, cwd_j = r51.make_home_cwd(tmp, "h02d-json")
    repo_j = r51.make_repo(tmp, "h02d-json", r51.ADD_CALC, multiline_fixture())
    proc_j = r51.run_one_shot(
        checkout, home_j, cwd_j,
        ["--plain", "--repo", str(repo_j), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(proc_j, "H02d json")
    if proc_j.returncode != 1:
        issues.append(f"H02d json: rc={proc_j.returncode}, expected 1")
    data = None
    try:
        data = r52.check_single_json_object(proc_j, "H02d json", expect_failed=True)
        check_json_names(data, "H02d json", [name], known)
    except base.CheckFailure as exc:
        issues.append(str(exc))

    lines = plain_lines(proc.stdout)
    summary = (
        f"plain rc={proc.returncode}; stdout_lines={len(lines)}; "
        f"lines={[line[:160] for line in lines]!r}; "
        f"stdout_full={raw_tail(proc.stdout, 360)!r}; "
        f"stderr={raw_tail(proc.stderr, 300)!r}; "
        f"json failed_tests={data.get('failed_tests') if isinstance(data, dict) else 'n/a'!r}"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


def case_h02e_nonascii(checkout: Path, tmp: Path):
    name = "test_unicode_fails"
    known = [name]
    patterns = (r"AssertionError", r"caf\u00e9|caf\ufffd|cafe")
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h02e-plain")
    repo = r51.make_repo(tmp, "h02e-plain", r51.ADD_CALC, unicode_fixture())
    proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    r51.no_traceback(proc, "H02e plain")
    if proc.returncode != 1:
        issues.append(f"H02e: plain rc={proc.returncode}, expected 1")
    report = r51.latest_report(repo) if r51.report_files(repo) else {}
    if report.get("status") != "tests_failed":
        issues.append(f"H02e: report status={report.get('status')!r}, expected 'tests_failed'")
    issues.extend(check_plain_shape(proc.stdout, "H02e", 1))
    try:
        check_failure_line(proc.stdout, "H02e", name,
                           (r"AssertionError", r"caf\u00e9"))
    except base.CheckFailure as exc:
        issues.append(str(exc))
    if "caf\u00e9" not in proc.stdout:
        issues.append(f"H02e: stdout lacks intact non-ASCII text café; "
                      f"stdout={raw_tail(proc.stdout, 280)!r}")
    if "caf\ufffd" in proc.stdout:
        issues.append("H02e: stdout contains a replacement character")
    lines = plain_lines(proc.stdout)
    if lines and name not in lines[0]:
        issues.append(f"H02e: summary line lacks failing test name {name!r}: {lines[0]!r}")
    if not any(name in line and "AssertionError" in line and "caf\u00e9" in line
               for line in proc.stderr.splitlines()):
        issues.append(f"H02e: stderr lacks non-ASCII first failure line for {name!r}; "
                      f"stderr={raw_tail(proc.stderr, 320)!r}")

    home_j, cwd_j = r51.make_home_cwd(tmp, "h02e-json")
    repo_j = r51.make_repo(tmp, "h02e-json", r51.ADD_CALC, unicode_fixture())
    proc_j = r51.run_one_shot(
        checkout, home_j, cwd_j,
        ["--plain", "--repo", str(repo_j), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(proc_j, "H02e json")
    if proc_j.returncode != 1:
        issues.append(f"H02e json: rc={proc_j.returncode}, expected 1")
    data = None
    try:
        data = r52.check_single_json_object(proc_j, "H02e json", expect_failed=True)
        check_json_names(data, "H02e json", [name], known)
    except base.CheckFailure as exc:
        issues.append(str(exc))

    lines = plain_lines(proc.stdout)
    summary = (
        f"plain rc={proc.returncode}; stdout_lines={len(lines)}; "
        f"stdout_failure_line={(lines[1] if len(lines) > 1 else '')!r}; "
        f"stdout_full={raw_tail(proc.stdout, 320)!r}; "
        f"stderr={raw_tail(proc.stderr, 280)!r}; "
        f"json failed_tests={data.get('failed_tests') if isinstance(data, dict) else 'n/a'!r}"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


def case_h11d_wrong_pointer(checkout: Path, tmp: Path):
    return r52.case_h11d_wrong_pointer(checkout, tmp)


def case_h11d_three_lines(checkout: Path, tmp: Path):
    copy_root, ids, _baseline, _count = r52.prepare_checker_checkout(checkout, tmp, "ptr3")
    doc_copy = copy_root / "collaboration" / "laptop-coding-cli.md"
    original = doc_copy.read_text(encoding="utf-8")
    original_lines = original.splitlines()
    pointer_lines = [index for index, line in enumerate(original_lines, 1)
                     if POINTER in line]
    base.need(len(pointer_lines) >= 3,
              f"doc has only {len(pointer_lines)} pointer lines; need 3")
    picks = [pointer_lines[0], pointer_lines[len(pointer_lines) // 2], pointer_lines[-1]]
    results = []
    issues = []
    for lineno in picks:
        lines = list(original_lines)
        target_line = lines[lineno - 1]
        base.need(POINTER in target_line,
                  f"line {lineno} lacks pointer: {target_line!r}")
        lines[lineno - 1] = target_line.replace(POINTER, WRONG_POINTER, 1)
        doc_copy.write_text("\n".join(lines) + "\n", encoding="utf-8")
        proc = r52.run_checker_ids(copy_root, ids)
        combined = proc.stdout + proc.stderr
        red = proc.returncode != 0
        line_named = re.search(rf"\bline\s+{lineno}\b", combined, re.I) is not None
        found_named = "README" in combined
        results.append(
            f"line {lineno}: rc={proc.returncode} line_named={line_named} "
            f"found_text_named={found_named} output={tail(combined, 220)!r}"
        )
        if not red:
            issues.append(f"line {lineno}: checker stayed green (rc=0) after wrong pointer")
        if not line_named:
            issues.append(f"line {lineno}: checker output lacks 'line {lineno}'; "
                          f"output={tail(combined, 240)!r}")
        if not found_named:
            issues.append(f"line {lineno}: checker output lacks found text README; "
                          f"output={tail(combined, 240)!r}")
        doc_copy.write_text(original, encoding="utf-8")
    # Confirm restored doc is green again before finishing.
    restored = r52.run_checker_ids(copy_root, ids)
    if restored.returncode != 0:
        issues.append(f"restored doc baseline rc={restored.returncode}, expected 0")
    base.need(not issues, "; ".join(issues) + " | trials: " + " ; ".join(results))
    return "PASS", (
        f"picked pointer lines {picks!r} (doc has {len(pointer_lines)} pointer lines); "
        + " ; ".join(results)
        + f"; restored baseline rc={restored.returncode}"
    )


def case_h11e_honest_code_block(checkout: Path, tmp: Path):
    copy_root, ids, _baseline, _count = r52.prepare_checker_checkout(checkout, tmp, "code")
    doc_copy = copy_root / "collaboration" / "laptop-coding-cli.md"
    original = doc_copy.read_text(encoding="utf-8")
    fence = "`" * 3
    addition = (
        "\n\n"
        f"{fence}text\n"
        f"{POINTER}\n"
        f"{fence}\n"
    )
    doc_copy.write_text(original + addition, encoding="utf-8")
    proc = r52.run_checker_ids(copy_root, ids)
    combined = proc.stdout + proc.stderr
    if proc.returncode != 0:
        raise base.CheckFailure(
            "checker went red on an honest pointer inside a fenced code block; "
            f"rc={proc.returncode}; output={tail(combined, 360)!r}"
        )
    return "PASS", (
        f"appended fenced code block containing {POINTER!r}; checker rc={proc.returncode}; "
        f"output={tail(combined, 220)!r}"
    )


def case_h11f_honest_spacing(checkout: Path, tmp: Path):
    copy_root, ids, _baseline, _count = r52.prepare_checker_checkout(checkout, tmp, "space")
    doc_copy = copy_root / "collaboration" / "laptop-coding-cli.md"
    original = doc_copy.read_text(encoding="utf-8")
    original_lines = original.splitlines()
    pointer_line = next((index for index, line in enumerate(original_lines, 1)
                         if POINTER in line), None)
    base.need(pointer_line is not None, f"doc copy lacks pointer {POINTER!r}")
    variants = [
        ("double_space_after_colon", "(test count:  see the loader)"),
        ("spaces_inside_parens", "( test count: see the loader )"),
    ]
    results = []
    issues = []
    for label, variant in variants:
        lines = list(original_lines)
        lines[pointer_line - 1] = lines[pointer_line - 1].replace(POINTER, variant, 1)
        doc_copy.write_text("\n".join(lines) + "\n", encoding="utf-8")
        proc = r52.run_checker_ids(copy_root, ids)
        combined = proc.stdout + proc.stderr
        results.append(
            f"{label}->{variant!r} on line {pointer_line}: rc={proc.returncode} "
            f"output={tail(combined, 240)!r}"
        )
        if proc.returncode != 0:
            issues.append(
                f"{label} variant {variant!r} on line {pointer_line} went red "
                f"rc={proc.returncode}: {tail(combined, 280)!r}"
            )
        doc_copy.write_text(original, encoding="utf-8")
    restored = r52.run_checker_ids(copy_root, ids)
    if restored.returncode != 0:
        issues.append(f"restored doc baseline rc={restored.returncode}, expected 0")
    base.need(not issues, "; ".join(issues) + " | trials: " + " ; ".join(results))
    return "PASS", (
        f"pointer line {pointer_line}; " + " ; ".join(results)
        + f"; restored baseline rc={restored.returncode}"
    )


def case_h09_json(checkout: Path, tmp: Path):
    leaks = ("One-shot result", "naroth: failed test:", "naroth: error:")
    issues: list[str] = []

    home, cwd = r51.make_home_cwd(tmp, "h09")
    pass_repo = r51.make_repo(tmp, "h09pass", r51.ADD_CALC, r51.ADD_TEST)
    pass_proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(pass_repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(pass_proc, "H09 pass")
    if pass_proc.returncode != 0:
        issues.append(f"H09 pass: rc={pass_proc.returncode}, expected 0")
    pass_data = None
    try:
        pass_data = r52.check_single_json_object(pass_proc, "H09 pass", expect_failed=False)
        if "failed_tests" in pass_data and pass_data.get("failed_tests") != []:
            issues.append(f"H09 pass: rc=0 JSON failed_tests={pass_data.get('failed_tests')!r}, expected []")
    except base.CheckFailure as exc:
        issues.append(str(exc))
    for marker in leaks:
        if marker in pass_proc.stdout:
            issues.append(f"H09 pass: JSON stdout leaked summary text {marker!r}")
    if pass_proc.stdout.strip() != pass_proc.stdout.rstrip():
        issues.append("H09 pass: trailing whitespace after JSON object")

    fail_repo = r51.make_repo(tmp, "h09fail", r51.ADD_CALC, r52.failing_fixture_single())
    fail_proc = r51.run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(fail_repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    r51.no_traceback(fail_proc, "H09 fail")
    if fail_proc.returncode != 1:
        issues.append(f"H09 fail: rc={fail_proc.returncode}, expected 1")
    fail_data = None
    try:
        fail_data = r52.check_single_json_object(fail_proc, "H09 fail", expect_failed=True)
        if fail_data.get("tests_run") != 2 or fail_data.get("tests_failed") != 1:
            issues.append(f"H09 fail: counts run={fail_data.get('tests_run')!r} "
                          f"failed={fail_data.get('tests_failed')!r}, expected 2/1")
        names = r52.failed_name_list(fail_data)
        if len(names) != 1 or "test_always_fails" not in names[0]:
            issues.append(f"H09 fail: failed_tests={fail_data.get('failed_tests')!r}")
    except base.CheckFailure as exc:
        issues.append(str(exc))
    if not fail_proc.stderr.strip():
        issues.append("H09 fail: nonzero reason missing from stderr")
    for marker in leaks:
        if marker in fail_proc.stdout:
            issues.append(f"H09 fail: JSON stdout leaked summary text {marker!r}")
    if fail_proc.stdout.strip() != fail_proc.stdout.rstrip():
        issues.append("H09 fail: trailing whitespace after JSON object")

    summary = (
        f"rc=0: stdout_lines={len(pass_proc.stdout.splitlines())} "
        f"one_object={isinstance(pass_data, dict)} "
        f"keys={list(pass_data) if isinstance(pass_data, dict) else 'n/a'}; "
        f"rc=1: stdout_lines={len(fail_proc.stdout.splitlines())} "
        f"one_object={isinstance(fail_data, dict)} "
        f"failed_tests={fail_data.get('failed_tests') if isinstance(fail_data, dict) else 'n/a'!r}; "
        f"no summary text in either stdout"
    )
    if issues:
        raise base.CheckFailure("; ".join(issues) + " | observed: " + summary)
    return "PASS", summary


CASES = [
    ("H02a_stdout_summary_plus_first_failure_line", case_h02a_single),
    ("H02b_stdout_summary_plus_failure_lines_order", case_h02b_two_modules),
    ("H02c_stdout_setupclass_failure_line", case_h02c_setupclass),
    ("H02d_multiline_failure_message_stdout_lines", case_h02d_multiline),
    ("H02e_nonascii_assertion_message_stdout_lines", case_h02e_nonascii),
    ("H11d_doc_wrong_pointer_caught", case_h11d_wrong_pointer),
    ("H11d_three_pointer_lines_each_red_with_line", case_h11d_three_lines),
    ("H11e_honest_pointer_in_code_block_green", case_h11e_honest_code_block),
    ("H11f_honest_pointer_different_spacing_green", case_h11f_honest_spacing),
    ("H09_json_one_object_no_summary_leak_rc0_rc1", case_h09_json),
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
    with tempfile.TemporaryDirectory(prefix="cli-round53-holdout-") as temp:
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
