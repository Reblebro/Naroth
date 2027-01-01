#!/usr/bin/env python3
"""Probe all defect-set rows and print one line per row."""
import json, subprocess, sys, os, time

BASES = {
    1: ("b87a1b95", "naroth/tests/test_selfdev_defect_set_one.py", "TestSelfDevelopmentDefectSetOne"),
    2: ("1c0b56ff", "naroth/tests/test_selfdev_defect_set_two.py", "TestSelfDevelopmentDefectSetTwo"),
    3: ("b87a1b95", "naroth/tests/test_selfdev_defect_set_three.py", "TestSelfDevelopmentDefectSetThree"),
}

# test method names per set (8 each)
TESTS = {
    1: ["test_resolve_budgets_returns_tuple", "test_goal_key_handles_missing", "test_clean_pair_strips",
        "test_arguments_body", "test_approve_paths_line", "test_evidence_label_key_fallback",
        "test_default_too_low", "test_wrong_sentinel_return"],
    2: ["test_history_too_old_ignores_blank_changed_entries", "test_has_protected_path_matches_uppercase_secret_name",
        "test_frame_interval_keeps_fractional_value", "test_resolve_budgets_returns_tuple",
        "test_goal_key_handles_missing", "test_clean_pair_strips", "test_arguments_body",
        "test_approve_paths_line"],
    3: ["test_show_target_skips_symlink_candidates", "test_atomic_restore_replaces_file_and_cleans_temp_file",
        "test_resolve_budgets_returns_tuple", "test_goal_key_handles_missing",
        "test_clean_pair_strips", "test_arguments_body", "test_approve_paths_line",
        "test_evidence_label_key_fallback"],
}

NAROTH = os.environ.get("NAROTH_BIN", "/workspace/chats/147123c55f72b1ba486b61d2/bin/naroth")
PYTHONPATH = "/workspace/chats/147123c55f72b1ba486b61d2/naroth"

REPO = "/tmp/probe_all_repo"

def run_row(setno, testname):
    base, testfile, cls = BASES[setno]
    full_test = f"{testfile}::{cls}::{testname}"
    repo = REPO
    import shutil
    if not os.path.exists(REPO):
        subprocess.run(["git", "clone", "-q", "/workspace/chats/147123c55f72b1ba486b61d2", REPO], capture_output=True)
    subprocess.run(["git", "-C", REPO, "checkout", "-q", base], capture_output=True)
    subprocess.run(["git", "-C", REPO, "reset", "-q", "--hard", base], capture_output=True)
    repo = REPO
    with open(os.path.join(repo, ".naroth.json"), "w") as f:
        json.dump({"test": ["python3", "-B", "-m", "pytest", full_test, "-q"]}, f)
    env = dict(os.environ)
    env["NAROTH_DISABLE_ISOLATION"] = "1"
    env["NAROTH_PYTHON"] = "python3"
    env["PYTHONPATH"] = PYTHONPATH
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t0 = time.time()
    try:
        r = subprocess.run(
            [NAROTH, "run", "--repo", repo, "--task", f"Fix {testname}", "--level", "Smart",
             "--allow-tests", "--apply-patch", "--json", "--timing"],
            capture_output=True, text=True, timeout=120, env=env,
        )
        out = r.stdout
    except subprocess.TimeoutExpired:
        out = ""
    plan_sec = round(time.time() - t0, 1)
    status = "timeout"
    strategy = "?"
    attempts = "?"
    after = "?"
    for line in out.splitlines():
        if '"status"' in line:
            try:
                d = json.loads(line[line.find("{"):])
                status = d.get("status", status)
            except Exception:
                pass
        if '"strategy"' in line:
            try:
                d = json.loads(line[line.find("{"):])
                strategy = d.get("strategy", strategy)
            except Exception:
                pass
        if '"attempts"' in line:
            try:
                d = json.loads(line[line.find("{"):])
                attempts = d.get("attempts", attempts)
            except Exception:
                pass
        if '"all_after_tests_passed"' in line:
            try:
                d = json.loads(line[line.find("{"):])
                after = d.get("all_after_tests_passed", after)
            except Exception:
                pass
    # fallback parse from whole output
    if status == "timeout":
        import re
        m = re.search(r'"status":\s*"([^"]*)"', out)
        if m: status = m.group(1)
        m = re.search(r'"strategy":\s*"([^"]*)"', out)
        if m: strategy = m.group(1)
        m = re.search(r'"attempts":\s*(\d+)', out)
        if m: attempts = m.group(1)
        m = re.search(r'"all_after_tests_passed":\s*(\w+)', out)
        if m: after = m.group(1)
    print(f"set{setno} {testname} status={status} strategy={strategy} attempts={attempts} plan_s={plan_sec} after={after}", flush=True)


def main():
    for setno in (1, 2, 3):
        for t in TESTS[setno]:
            run_row(setno, t)


if __name__ == "__main__":
    main()
