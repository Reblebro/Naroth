#!/usr/bin/env python3
"""Round 51 holdout: audit one-shot prompt mode at the new laptop CLI tip.

Written before the target worktree was opened. Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_round51_one_shot_holdout.py --checkout <path>

Cases:
- H01_fix_passes_diff_and_tests
- H02_failing_test_named_exit_one
- H03_usage_errors_exit_two_no_disk_change
- H04_no_repo_exit_three_no_fake_session
- H05_unplannable_task_exit_four_clean
- H06_stdin_task_secret_redacted_session
- H07_level_override_max_not_remembered
- H08_two_runs_separate_sessions_no_mix
- H09_json_one_object_all_keys_even_on_failure
- H10_dirty_tree_untouched_and_handling
- H11_test_count_claim_and_checker_mutation
- H12_allow_tests_off_no_tests_exit_matches

All token values are synthetic holdout strings. Failure details never quote a
token beyond its first six characters.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import laptop_cli_round45_redaction_holdout as r45

GHP = r45.GHP
TOKEN_PREFIX = GHP[:6]
TEST_CMD = ["python3", "-B", "-m", "unittest", "-q"]
JSON_KEYS = [
    "level", "repo", "status", "changed_files", "tests_run",
    "tests_passed", "tests_failed", "exit_code", "message",
]

ADD_CALC = "def add(a, b):\n    return a - b\n"
ADD_FIXED = "def add(a, b):\n    return a + b\n"
ADD_TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class AddTests(unittest.TestCase):\n"
    "    def test_two_three(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)
NEXT_CALC = "def next_value(n):\n    return n + 2\n"
NEXT_FIXED = "def next_value(n):\n    return n + 1\n"
NEXT_TEST = (
    "import unittest\n"
    "from calc import next_value\n\n"
    "class NextTests(unittest.TestCase):\n"
    "    def test_one(self):\n"
    "        self.assertEqual(next_value(1), 2)\n"
    "    def test_four(self):\n"
    "        self.assertEqual(next_value(4), 5)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)


def sanitize(text: str) -> str:
    return str(text).replace(GHP, TOKEN_PREFIX + "...")


def config() -> str:
    return json.dumps({
        "test": TEST_CMD,
        "docker_image": "naroth-test-image-not-present:0",
    }) + "\n"


def make_home_cwd(tmp: Path, label: str):
    home = tmp / f"home-{label}"
    cwd = tmp / f"cwd-{label}"
    home.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    return home, cwd


def make_repo(tmp: Path, name: str, calc: str, test: str):
    repo = tmp / "work" / name
    repo.parent.mkdir(parents=True, exist_ok=True)
    base.init_repo(repo, {
        "calc.py": calc,
        "test_calc.py": test,
        ".naroth.json": config(),
    }, base.chat_env(tmp / f"git-home-{name}"))
    return repo


def run_one_shot(checkout: Path, home: Path, cwd: Path, args, input_text=None):
    return subprocess.run(
        [str(checkout / "bin" / "naroth"), *args],
        cwd=str(cwd),
        env=base.chat_env(home),
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        check=False,
    )


def no_traceback(proc, label: str) -> str:
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined,
              f"{label}: output contains Traceback: {sanitize(combined[-600:])!r}")
    base.need("\x1b" not in combined,
              f"{label}: output contains ANSI escape")
    return combined


def report_files(repo: Path):
    runs = repo / ".git" / "naroth-runs"
    paths = sorted(runs.glob("*/report.json"), key=lambda p: (p.stat().st_mtime_ns, str(p)))
    return paths


def load_report(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def latest_report(repo: Path) -> dict:
    paths = report_files(repo)
    base.need(paths, f"no report.json written under {repo}/.git/naroth-runs")
    return load_report(paths[-1])


def snapshot_tree(root: Path, skip_git: bool = True) -> dict[str, bytes]:
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(root)
        if skip_git and ".git" in rel.parts:
            continue
        result[rel.as_posix()] = path.read_bytes()
    return result


def home_session_files(home: Path):
    files = []
    old = r45.old_transcript_file(home)
    if old.is_file():
        files.append(old)
    sessions = home / "Naroth" / "sessions"
    if sessions.is_dir():
        files.extend(sorted(sessions.glob("session-*.json")))
    return files


def session_history(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], []
    if "turns" in data:
        turns = data.get("turns") or []
        prompts = [str(t.get("text") or t.get("prompt") or "") for t in turns if isinstance(t, dict)]
        replies = [str(t.get("reply") or "") for t in turns if isinstance(t, dict)]
        return prompts, replies
    history = data.get("history") or []
    prompts = [str(h.get("prompt") or "") for h in history if isinstance(h, dict)]
    replies = [str(h.get("reply") or "") for h in history if isinstance(h, dict)]
    return prompts, replies


def run_artifact_files(repo: Path):
    runs = repo / ".git" / "naroth-runs"
    if not runs.is_dir():
        return []
    return [path for path in runs.rglob("*") if path.is_file()]


def case_h01_fix_passes(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h01")
    marker = tmp / "h01-test-ran.marker"
    test = (
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n"
        + ADD_TEST
    )
    repo = make_repo(tmp, "h01", ADD_CALC, test)
    before = snapshot_tree(repo)
    proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    combined = no_traceback(proc, "H01")
    base.need(proc.returncode == 0,
              f"H01: rc={proc.returncode}, expected 0; stdout={proc.stdout[-500:]!r} "
              f"stderr={proc.stderr[-500:]!r}")
    base.need(marker.is_file(),
              "H01: fixture test marker is absent, so the test did not really run")
    report = latest_report(repo)
    base.need(report.get("status") == "passed",
              f"H01: report status={report.get('status')!r}, expected 'passed'")
    base.need(report.get("changed_files") == ["calc.py"],
              f"H01: changed_files={report.get('changed_files')!r}, expected ['calc.py']")
    diff = str(report.get("diff") or "")
    base.need("-    return a - b" in diff and "+    return a + b" in diff,
              f"H01: report diff is not the expected add fix: {diff[-500:]!r}")
    work_copy = Path(report.get("work_copy") or report.get("run_dir") or "")
    copies = list(work_copy.rglob("calc.py")) if work_copy.is_dir() else []
    base.need(any(path.read_text(encoding="utf-8") == ADD_FIXED for path in copies),
              f"H01: work copy calc.py is not the exact expected fix; copies={[str(p) for p in copies]}")
    tests = report.get("tests") or {}
    after = tests.get("after") or {}
    base.need(after.get("status") == "passed",
              f"H01: tests after status={after.get('status')!r}, expected 'passed'")
    ran = after.get("ran", (tests.get("after") or {}).get("unittest", {}).get("ran"))
    failed = after.get("failures", (tests.get("after") or {}).get("unittest", {}).get("failures"))
    base.need(ran == 1 and failed == 0,
              f"H01: test counts ran={ran!r} failures={failed!r}, expected ran=1 failures=0")
    base.need(snapshot_tree(repo) == before,
              "H01: one-shot changed the original repository working tree")
    base.need("ONE-SHOT RESULT" in combined or "passed" in combined.lower(),
              f"H01: human output did not state a result: {combined[-400:]!r}")
    return "PASS", (
        "rc=0; test marker exists; report status passed; changed_files=['calc.py']; "
        "diff replaces 'return a - b' with 'return a + b'; tests ran=1 failures=0; "
        "original tree unchanged"
    )


def case_h02_failing_test(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h02")
    failing = (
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
    repo = make_repo(tmp, "h02", ADD_CALC, failing)
    proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5."],
    )
    combined = no_traceback(proc, "H02")
    base.need(proc.returncode == 1,
              f"H02: rc={proc.returncode}, expected 1; stdout={proc.stdout[-500:]!r} "
              f"stderr={proc.stderr[-500:]!r}")
    report = latest_report(repo)
    base.need(report.get("status") == "tests_failed",
              f"H02: report status={report.get('status')!r}, expected 'tests_failed'")
    named = "test_always_fails" in combined
    base.need(named,
              "H02: failing test name 'test_always_fails' is absent from stdout+stderr; "
              f"output tail: {combined[-700:]!r}")
    return "PASS", (
        "rc=1; report status tests_failed; failing test test_always_fails is named in output"
    )


def case_h03_usage_errors(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h03")
    repo = make_repo(tmp, "h03", ADD_CALC, ADD_TEST)
    scenarios = [
        ("empty prompt", ["--plain", "--repo", str(repo), "-p", ""]),
        ("unknown flag", ["--plain", "--repo", str(repo),
                          "-p", "Fix add() so 2 + 3 = 5.", "--no-such-flag"]),
        ("bad level", ["--plain", "--repo", str(repo), "--level", "Bogus",
                       "-p", "Fix add() so 2 + 3 = 5."]),
    ]
    failures = []
    details = []
    for label, args in scenarios:
        before_home = snapshot_tree(home, skip_git=False)
        before_repo = snapshot_tree(repo)
        proc = run_one_shot(checkout, home, cwd, args)
        combined = proc.stdout + proc.stderr
        rc_ok = proc.returncode == 2
        no_tb = "Traceback" not in combined
        after_home = snapshot_tree(home, skip_git=False)
        after_repo = snapshot_tree(repo)
        home_changed = sorted(set(after_home) ^ set(before_home)) + [
            key for key in sorted(set(after_home) & set(before_home))
            if after_home[key] != before_home[key]
        ]
        repo_changed = sorted(set(after_repo) ^ set(before_repo)) + [
            key for key in sorted(set(after_repo) & set(before_repo))
            if after_repo[key] != before_repo[key]
        ]
        disk_ok = not home_changed and not repo_changed
        if not (rc_ok and no_tb and disk_ok):
            failures.append(
                f"{label}: rc={proc.returncode} expected 2, traceback={not no_tb}, "
                f"home_changed={home_changed}, repo_changed={repo_changed}, "
                f"stderr={proc.stderr[-300:]!r}"
            )
        details.append(
            f"{label}: rc={proc.returncode} disk_changed={not disk_ok} "
            f"home_changed={home_changed} stderr={'error' in proc.stderr.lower()}"
        )
    base.need(not failures, "; ".join(failures))
    return "PASS", "; ".join(details)


def case_h04_no_repo(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h04")
    proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "-p", "Fix add() so 2 + 3 = 5."],
    )
    combined = no_traceback(proc, "H04")
    base.need(proc.returncode == 3,
              f"H04: rc={proc.returncode}, expected 3; stdout={proc.stdout[-400:]!r} "
              f"stderr={proc.stderr[-400:]!r}")
    base.need("no repository" in combined.lower(),
              f"H04: plain no-repository explanation missing: {combined[-500:]!r}")
    fake = []
    for path in home_session_files(home):
        prompts, replies = session_history(path)
        if prompts or replies:
            fake.append(f"{path.relative_to(home).as_posix()} prompts={len(prompts)} replies={len(replies)}")
    base.need(not fake,
              "H04: no-repo run wrote a session that pretends a run happened: " + "; ".join(fake))
    all_home = [p.relative_to(home).as_posix() for p in sorted(home.rglob("*")) if p.is_file()]
    return "PASS", (
        f"rc=3; plain explanation present; no session with history/reply; home files={all_home}"
    )


def case_h05_unplannable(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h05")
    repo = make_repo(tmp, "h05", ADD_CALC, ADD_TEST)
    before = snapshot_tree(repo)
    proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Add a web server with routes and a database."],
    )
    combined = no_traceback(proc, "H05")
    base.need(proc.returncode == 4,
              f"H05: rc={proc.returncode}, expected 4; stdout={proc.stdout[-500:]!r} "
              f"stderr={proc.stderr[-500:]!r}")
    explanation = ("planner" in combined.lower() or "could not" in combined.lower()
                   or "unable" in combined.lower() or "error" in combined.lower())
    base.need(explanation,
              f"H05: no plain explanation in output: {combined[-500:]!r}")
    base.need(snapshot_tree(repo) == before,
              "H05: original repository changed during unplannable task: "
              f"changed={sorted(set(snapshot_tree(repo)) ^ set(before))}")
    report = latest_report(repo)
    base.need(report.get("changed_files") == [],
              f"H05: report changed_files={report.get('changed_files')!r}, expected []")
    half = []
    run_dir = Path(report.get("run_dir") or "")
    work_copy = Path(report.get("work_copy") or "")
    if work_copy.is_dir():
        for path in sorted(work_copy.rglob("*")):
            if not path.is_file() or ".git" in path.relative_to(work_copy).parts:
                continue
            rel = path.relative_to(work_copy).as_posix()
            original = repo / rel
            if original.is_file() and path.read_bytes() != original.read_bytes():
                half.append(rel)
    base.need(not half,
              f"H05: work copy has half-written files: {half}")
    detail = " ".join(combined.split())[:240]
    return "PASS", (
        f"rc=4; no traceback; report status={report.get('status')!r}; "
        f"changed_files=[]; original tree unchanged; no changed work-copy files; "
        f"output={detail!r}"
    )


def case_h06_stdin_secret(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h06")
    repo = make_repo(tmp, "h06", ADD_CALC, ADD_TEST)
    raw_task = f"Fix add() so 2 + 3 = 5. Use token {GHP} for the request."
    proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "--prompt", "-"],
        input_text=raw_task + "\n",
    )
    combined = no_traceback(proc, "H06")
    base.need(proc.returncode == 0,
              f"H06: rc={proc.returncode}, expected 0; stdout={sanitize(proc.stdout[-500:])!r} "
              f"stderr={sanitize(proc.stderr[-500:])!r}")
    base.need(GHP not in combined,
              f"H06: raw token {TOKEN_PREFIX}... appeared in CLI output")
    home_hits = r45.scan_values(home, [("raw", GHP)])
    run_hits = []
    for path in run_artifact_files(repo):
        try:
            if GHP.encode("utf-8") in path.read_bytes():
                run_hits.append(str(path.relative_to(repo)))
        except OSError:
            pass
    base.need(not home_hits and not run_hits,
              f"H06: raw token {TOKEN_PREFIX}... remained; home={home_hits} run={run_hits}")
    sessions = home_session_files(home)
    base.need(sessions, "H06: no session file was saved")
    numbered = r45.session_file(home, 1)
    base.need(numbered.is_file(), "H06: numbered session-1.json was not saved")
    details = []
    for path in sessions:
        prompts, _replies = session_history(path)
        rel = path.relative_to(home).as_posix()
        has_redacted = any("[redacted]" in item for item in prompts)
        raw = any(GHP in item for item in prompts)
        if not has_redacted or raw:
            base.need(False,
                      f"H06: {rel} prompts redacted={has_redacted} raw_present={raw}; "
                      f"prompts={[sanitize(p) for p in prompts]!r}")
        details.append(f"{rel}: redacted={has_redacted} prompts={len(prompts)}")
    report = latest_report(repo)
    base.need(GHP not in json.dumps(report),
              f"H06: raw token {TOKEN_PREFIX}... appeared in report.json")
    return "PASS", (
        f"stdin task rc=0; raw token {TOKEN_PREFIX}... absent from output, home and run files; "
        + "; ".join(details)
    )


def case_h07_level_override(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h07")
    repo = make_repo(tmp, "h07", ADD_CALC, ADD_TEST)
    state_path = home / ".naroth" / "state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps({"level": "Ultra", "approval": False}) + "\n",
        encoding="utf-8",
    )
    before_state = json.loads(state_path.read_text(encoding="utf-8"))
    proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "--level", "MAX", "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    no_traceback(proc, "H07 override")
    base.need(proc.returncode == 0,
              f"H07: override rc={proc.returncode}, expected 0; stderr={proc.stderr[-400:]!r}")
    try:
        data = json.loads(proc.stdout)
    except Exception as exc:
        base.need(False, f"H07: override stdout is not JSON: {exc}; {proc.stdout[-400:]!r}")
    base.need(data.get("level") == "MAX",
              f"H07: override run level={data.get('level')!r}, expected 'MAX'")
    reports = [load_report(path) for path in report_files(repo)]
    base.need(any(item.get("level") == "MAX" for item in reports),
              f"H07: no MAX report after override; levels={[r.get('level') for r in reports]}")
    after_state = json.loads(state_path.read_text(encoding="utf-8"))
    base.need(after_state.get("level") == before_state.get("level") == "Ultra",
              f"H07: remembered level changed from Ultra to {after_state.get('level')!r}")
    follow = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    no_traceback(follow, "H07 follow-up")
    base.need(follow.returncode == 0,
              f"H07: follow-up rc={follow.returncode}, expected 0; stderr={follow.stderr[-400:]!r}")
    follow_data = json.loads(follow.stdout)
    base.need(follow_data.get("level") == "Ultra",
              f"H07: follow-up run level={follow_data.get('level')!r}, expected remembered 'Ultra'")
    after_follow = json.loads(state_path.read_text(encoding="utf-8"))
    base.need(after_follow.get("level") == "Ultra",
              f"H07: remembered level after follow-up={after_follow.get('level')!r}, expected 'Ultra'")
    return "PASS", (
        "remembered before=Ultra; --level MAX run reported level=MAX; state stayed Ultra; "
        "next run without --level used Ultra; state stayed Ultra"
    )


def case_h08_two_runs(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h08")
    repo_a = make_repo(tmp, "h08a", ADD_CALC, ADD_TEST)
    repo_b = make_repo(tmp, "h08b", NEXT_CALC, NEXT_TEST)
    task_a = "Fix add() so 2 + 3 = 5."
    task_b = "Fix next_value so it adds one."
    proc_a = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo_a), "--allow-tests",
         "-p", task_a, "--json"],
    )
    no_traceback(proc_a, "H08 run A")
    base.need(proc_a.returncode == 0,
              f"H08: run A rc={proc_a.returncode}, expected 0; stderr={proc_a.stderr[-400:]!r}")
    proc_b = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo_b), "--allow-tests",
         "-p", task_b, "--json"],
    )
    no_traceback(proc_b, "H08 run B")
    base.need(proc_b.returncode == 0,
              f"H08: run B rc={proc_b.returncode}, expected 0; stderr={proc_b.stderr[-400:]!r}")
    report_a = latest_report(repo_a)
    report_b = latest_report(repo_b)
    base.need(report_a.get("changed_files") == ["calc.py"]
              and "+    return a + b" in str(report_a.get("diff") or ""),
              f"H08: run A report/diff mix: changed={report_a.get('changed_files')!r}")
    base.need(report_b.get("changed_files") == ["calc.py"]
              and "+    return n + 1" in str(report_b.get("diff") or ""),
              f"H08: run B report/diff mix: changed={report_b.get('changed_files')!r}")
    work_a = Path(report_a.get("work_copy") or "")
    work_b = Path(report_b.get("work_copy") or "")
    calc_a = (work_a / "calc.py").read_text(encoding="utf-8") if (work_a / "calc.py").is_file() else ""
    calc_b = (work_b / "calc.py").read_text(encoding="utf-8") if (work_b / "calc.py").is_file() else ""
    base.need(calc_a == ADD_FIXED,
              f"H08: run A work copy calc.py wrong or mixed: {calc_a!r}")
    base.need(calc_b == NEXT_FIXED,
              f"H08: run B work copy calc.py wrong or mixed: {calc_b!r}")
    numbered = sorted((home / "Naroth" / "sessions").glob("session-*.json"))
    base.need(len(numbered) == 2,
              f"H08: expected 2 numbered sessions after 2 runs, got "
              f"{[p.name for p in numbered]}")
    expected = {
        numbered[0]: (task_a, task_b),
        numbered[1]: (task_b, task_a),
    }
    details = []
    for path in numbered:
        prompts, replies = session_history(path)
        own, other = expected[path]
        base.need(prompts == [own],
                  f"H08: {path.name} prompts={prompts!r}, expected only its own prompt {own!r}")
        base.need(other not in json.dumps(session_history(path)),
                  f"H08: {path.name} contains the other run's prompt/reply")
        base.need("return a + b" not in json.dumps(session_history(path))
                  and "return n + 1" not in json.dumps(session_history(path)),
                  f"H08: {path.name} stores diff/code content from a run")
        details.append(f"{path.name}: prompts={len(prompts)} replies={len(replies)}")
    old = r45.old_transcript_file(home)
    old_prompts, _old_replies = session_history(old) if old.is_file() else ([], [])
    base.need(set(old_prompts) <= {task_a, task_b},
              f"H08: legacy transcript contains an unrelated prompt: {old_prompts!r}")
    base.need("return a + b" not in json.dumps(old_prompts)
              and "return n + 1" not in json.dumps(old_prompts),
              "H08: legacy transcript stores diff/code content")
    return "PASS", (
        "two runs rc=0; report A diff 'a + b', report B diff 'n + 1'; work copies "
        f"separate and unmixed; numbered sessions separate: {'; '.join(details)}; "
        f"legacy transcript prompts={old_prompts!r}"
    )


def check_json_object(proc, label: str):
    raw = proc.stdout
    base.need(raw.strip().startswith("{") and raw.strip().endswith("}"),
              f"{label}: stdout is not exactly one JSON object: {raw[-400:]!r}")
    try:
        data = json.loads(raw)
    except Exception as exc:
        base.need(False, f"{label}: stdout is not valid single JSON: {exc}; {raw[-400:]!r}")
    base.need(isinstance(data, dict),
              f"{label}: JSON value is {type(data).__name__}, expected object")
    missing = [key for key in JSON_KEYS if key not in data]
    extra = [key for key in data if key not in JSON_KEYS]
    base.need(not missing and not extra,
              f"{label}: JSON keys missing={missing} extra={extra}; keys={list(data)}")
    base.need(data.get("exit_code") == proc.returncode,
              f"{label}: JSON exit_code={data.get('exit_code')!r} != process rc={proc.returncode}")
    base.need("\x1b" not in raw, f"{label}: JSON stdout contains ANSI escape")
    return data


def case_h09_json(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h09")
    pass_repo = make_repo(tmp, "h09pass", ADD_CALC, ADD_TEST)
    pass_proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(pass_repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    no_traceback(pass_proc, "H09 pass")
    base.need(pass_proc.returncode == 0,
              f"H09 pass: rc={pass_proc.returncode}, expected 0; stderr={pass_proc.stderr[-400:]!r}")
    pass_data = check_json_object(pass_proc, "H09 pass")

    failing = (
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
    fail_repo = make_repo(tmp, "h09fail", ADD_CALC, failing)
    fail_proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(fail_repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    no_traceback(fail_proc, "H09 fail")
    base.need(fail_proc.returncode == 1,
              f"H09 fail: rc={fail_proc.returncode}, expected 1; stderr={fail_proc.stderr[-400:]!r}")
    fail_data = check_json_object(fail_proc, "H09 fail")
    base.need(fail_proc.stderr.strip() != "",
              "H09 fail: nonzero reason missing from stderr")
    base.need(fail_data.get("tests_run") == 2 and fail_data.get("tests_failed") == 1,
              f"H09 fail: counts={fail_data!r}")
    return "PASS", (
        "success stdout one JSON object with all 9 keys, rc=0/exit_code=0; "
        "test-fail stdout one JSON object with all 9 keys, rc=1/exit_code=1, "
        f"tests_run={fail_data.get('tests_run')} tests_failed={fail_data.get('tests_failed')}; "
        "no extra stdout text"
    )


def case_h10_dirty_tree(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h10")
    repo = make_repo(tmp, "h10", ADD_CALC, ADD_TEST)
    dirty_calc = "def add(a, b):\n    return a - b + 100\n"
    (repo / "calc.py").write_text(dirty_calc, encoding="utf-8")
    (repo / "notes.txt").write_text("user uncommitted note\n", encoding="utf-8")
    before = snapshot_tree(repo)
    status_before = base.git(repo, ["status", "--porcelain=v1", "--untracked-files=all"],
                             base.chat_env(home)).stdout
    proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo), "--allow-tests",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    combined = no_traceback(proc, "H10")
    after = snapshot_tree(repo)
    changed = sorted(set(after) ^ set(before)) + [
        key for key in sorted(set(after) & set(before))
        if after[key] != before[key]
    ]
    base.need(not changed,
              f"H10: dirty working tree changed during one-shot: {changed}")
    status_after = base.git(repo, ["status", "--porcelain=v1", "--untracked-files=all"],
                            base.chat_env(home)).stdout
    base.need(status_after == status_before,
              f"H10: git status changed: before={status_before!r} after={status_after!r}")
    try:
        data = json.loads(proc.stdout)
    except Exception:
        data = {}
    report = None
    paths = report_files(repo)
    if paths:
        report = load_report(paths[-1])
    work_calc = ""
    if report:
        work_copy = Path(report.get("work_copy") or "")
        candidate = work_copy / "calc.py"
        if candidate.is_file():
            work_calc = candidate.read_text(encoding="utf-8")
    # Any non-crash result is allowed for the dirty-tree policy; the invariant is untouched.
    base.need(proc.returncode in (0, 1, 3, 4),
              f"H10: unexpected rc={proc.returncode}; output tail={combined[-400:]!r}")
    if proc.returncode == 0:
        handling = (
            "ran to completion in an isolated copy; original dirty working tree untouched "
            f"(report status={report.get('status') if report else None!r}); "
            f"run work-copy calc.py uses {'HEAD-clean source' if work_calc == ADD_FIXED else 'other source'}"
        )
    else:
        message = (data.get("message") if isinstance(data, dict) else "") or " ".join(combined.split())[:200]
        source = ("dirty source" if work_calc == dirty_calc
                  else "HEAD-clean source" if work_calc == ADD_FIXED
                  else "unknown/no work copy")
        handling = (
            f"returned rc={proc.returncode} status={(data.get('status') if isinstance(data, dict) else None)!r}; "
            f"message={message!r}; run work-copy calc.py source={source}; "
            "original dirty working tree untouched"
        )
    return "PASS", handling


def copy_for_checker(checkout: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        checkout / "naroth", dest / "naroth",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "docs"),
    )
    (dest / "collaboration").mkdir(parents=True, exist_ok=True)
    shutil.copy2(checkout / "collaboration" / "laptop-coding-cli.md",
                 dest / "collaboration" / "laptop-coding-cli.md")


def checker_loader_count(copy_root: Path) -> int:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(copy_root / "naroth")
    script = (
        "import sys, unittest\n"
        "sys.path.insert(0, 'tests')\n"
        "import test_naroth_cli as m\n"
        "print(unittest.defaultTestLoader.loadTestsFromModule(m).countTestCases())\n"
    )
    proc = subprocess.run(
        ["python3", "-B", "-c", script],
        cwd=str(copy_root / "naroth"),
        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=120, check=False,
    )
    if proc.returncode != 0:
        return -1
    try:
        return int(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return -1


def run_checker_test(copy_root: Path):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(copy_root / "naroth")
    env["HOME"] = str(copy_root / "checker-home")
    (copy_root / "checker-home").mkdir(exist_ok=True)
    return subprocess.run(
        ["python3", "-B", "tests/test_naroth_cli.py",
         "NarothCliTests.test_doc_test_count_line_matches_unittest_loader"],
        cwd=str(copy_root / "naroth"),
        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=180, check=False,
    )


def case_h11_count_claim(checkout: Path, tmp: Path):
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    base.need(doc.is_file(), f"H11: doc missing: {doc}")
    lines = doc.read_text(encoding="utf-8").splitlines()
    numeric = []
    for number, line in enumerate(lines, 1):
        import re
        for match in re.finditer(r"\(\d+\s+CLI tests total\)|test count:\s*\d+", line):
            numeric.append((number, match.group(0)))
    batch34 = next((line for line in lines if "Saved session files and `.bak` backups" in line), "")
    oneshot = next((line for line in lines if "one-shot mode added" in line), "")
    issues = []
    if not batch34.endswith("(test count: see the loader)."):
        issues.append("Batch 34 line does not end with '(test count: see the loader).'")
    if not oneshot.endswith("(test count: see the loader)."):
        issues.append("one-shot line does not end with '(test count: see the loader).'")
    if numeric:
        sample = ", ".join(f"line {num}: {text}" for num, text in numeric)
        issues.append(f"doc still states numeric test counts: {sample}")
    copy_root = tmp / "checker-copy"
    copy_for_checker(checkout, copy_root)
    count_before = checker_loader_count(copy_root)
    base_proc = run_checker_test(copy_root)
    base_ok = base_proc.returncode == 0
    test_file = copy_root / "naroth" / "tests" / "test_naroth_cli.py"
    original = test_file.read_text(encoding="utf-8")
    injected = (
        "\n\nclass HoldoutInjectedCountTest(unittest.TestCase):\n"
        "    def test_holdout_injected_noop(self):\n"
        "        pass\n"
    )
    marker_line = "\nif __name__ == \"__main__\":"
    base.need(marker_line in original, "H11: could not locate unittest main guard in copied test file")
    test_file.write_text(original.replace(marker_line, injected + marker_line, 1),
                         encoding="utf-8")
    count_after = checker_loader_count(copy_root)
    mutate_proc = run_checker_test(copy_root)
    if not base_ok:
        issues.append(
            f"checker test does not pass on the unmodified copy rc={base_proc.returncode}: "
            f"{sanitize((base_proc.stdout + base_proc.stderr)[-500:])!r}"
        )
    if count_after != count_before + 1:
        issues.append(
            f"checker loader count change not observed: before={count_before} after={count_after}"
        )
    if mutate_proc.returncode == 0:
        issues.append(
            "checker test still passes after loader count changed "
            f"({count_before} -> {count_after}); it does not fail on loader drift"
        )
    detail = (
        f"Batch34_pointer={batch34.endswith('(test count: see the loader).')} "
        f"oneshot_pointer={oneshot.endswith('(test count: see the loader).')} "
        f"numeric_claims_in_doc={numeric} "
        f"checker_baseline_rc={base_proc.returncode} loader_count={count_before}->{count_after} "
        f"checker_after_loader_change_rc={mutate_proc.returncode}"
    )
    base.need(not issues, "; ".join(issues) + f" ({detail})")
    return "PASS", detail


def case_h12_allow_tests_off(checkout: Path, tmp: Path):
    home, cwd = make_home_cwd(tmp, "h12")
    marker = tmp / "h12-test-ran.marker"
    test = (
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n"
        + ADD_TEST
    )
    repo = make_repo(tmp, "h12", ADD_CALC, test)
    proc = run_one_shot(
        checkout, home, cwd,
        ["--plain", "--repo", str(repo),
         "-p", "Fix add() so 2 + 3 = 5.", "--json"],
    )
    combined = no_traceback(proc, "H12")
    base.need(not marker.exists(),
              "H12: fixture test ran without --allow-tests (marker exists)")
    data = check_json_object(proc, "H12")
    base.need(data.get("tests_run") == 0 and data.get("tests_passed") == 0,
              f"H12: tests ran={data.get('tests_run')!r} passed={data.get('tests_passed')!r}, expected 0")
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
        f"test marker absent; tests_run=0 tests_passed=0; rc={proc.returncode} "
        f"JSON exit_code={data.get('exit_code')} status={data.get('status')!r} "
        f"message={sanitize(str(data.get('message')))[:180]!r}; stderr present"
    )


CASES = [
    ("H01_fix_passes_diff_and_tests", case_h01_fix_passes),
    ("H02_failing_test_named_exit_one", case_h02_failing_test),
    ("H03_usage_errors_exit_two_no_disk_change", case_h03_usage_errors),
    ("H04_no_repo_exit_three_no_fake_session", case_h04_no_repo),
    ("H05_unplannable_task_exit_four_clean", case_h05_unplannable),
    ("H06_stdin_task_secret_redacted_session", case_h06_stdin_secret),
    ("H07_level_override_max_not_remembered", case_h07_level_override),
    ("H08_two_runs_separate_sessions_no_mix", case_h08_two_runs),
    ("H09_json_one_object_all_keys_even_on_failure", case_h09_json),
    ("H10_dirty_tree_untouched_and_handling", case_h10_dirty_tree),
    ("H11_test_count_claim_and_checker_mutation", case_h11_count_claim),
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
    with tempfile.TemporaryDirectory(prefix="cli-round51-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            if args.only and not any(cid.startswith(prefix) or cid == prefix for prefix in args.only):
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
