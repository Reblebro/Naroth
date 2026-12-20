#!/usr/bin/env python3
"""Holdout for the suite-doctor mobile OK (skipped=1) residual.

Run from the audit workspace:

    python3 -B audit_holdouts/suite_doctor_mobile_skip_holdout.py --checkout <path>

Required gate behavior:
- A clean synthetic gate with matching HEAD, fresh reports, clean suite,
  clean coverage, allowed iOS skips, and a clean mobile report must pass.
- The same gate with a mobile report containing a skip line and
  "OK (skipped=1)" must be REJECTED. The gate must return non-zero, set
  outside_suites.status and mobile.status to fail, include outside_suites in
  overall.steps_failed, and state a skip error for the mobile suite. A mobile
  skip count above zero is not allowed. The mobile suite is not exempt from
  the zero-skip rule.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

SUITE = """----------------------------------------------------------------------
Ran {count} tests in 10.000s

OK

Summary: total={count} passed={count} failed=0 errors=0 skipped=0 time=10.00s
"""
COV = """Name                                       Stmts   Miss  Cover
-------------------------------------------------------
clean_module.py                            {total}      0   100%
TOTAL {total} 0 100%
"""
IOS_SKIP = (
"test_previous_v05_updater_can_validate_patch (test_offline_update.OfflineShellTests.test_previous_v05_updater_can_validate_patch) ... skipped 'v0.5 source not mounted'\n"
"test_v04_updater_accepts_v052_manifest (test_offline_update.OfflineShellTests.test_v04_updater_accepts_v052_manifest) ... skipped 'v0.4 source not mounted'\n"
"test_comparison_reuses_verified_baseline (test_self_development.SourceInspectionTests.test_comparison_reuses_verified_baseline) ... skipped 'old source not attached'\n"
"test_previous_published_updater_can_validate_new_release (test_updater.PreviousUpdaterCompatibilityTests.test_previous_published_updater_can_validate_new_release) ... skipped 'prior release source not available in isolated package'\n")
IOS_OK = "".join(
    f"test_ios_pass_{index} (test_sample.SampleTests.test_ios_pass_{index}) ... ok\n"
    for index in range(1, 108))
IOS = (IOS_OK + IOS_SKIP +
       "\n----------------------------------------------------------------------\nRan 111 tests in 10.000s\n\nOK (skipped=4)\n")
MOBILE_CLEAN = """----------------------------------------------------------------------
Ran 8 tests in 0.800s

OK
"""
MOBILE_SKIP = (
"test_acceptance_skip (test_acceptance.AcceptanceTests.test_acceptance_skip) ... skipped 'conditional mobile skip'\n"
"----------------------------------------------------------------------\nRan 8 tests in 0.800s\n\nOK (skipped=1)\n"
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    sys.path.insert(0, str((checkout / "naroth").resolve()))
    import local_verification66 as v
    minimums = getattr(v, "MINIMUM_TEST_COUNTS", {})
    n_suite = max(int(minimums.get("naroth_suite", 1494)), 1494)
    n_ios = max(int(minimums.get("ios_companion", 111)), 111)
    n_mobile = max(int(minimums.get("mobile_acceptance", 8)), 8)
    coverage_floor = max(int(getattr(v, "MINIMUM_COVERAGE_STATEMENTS", 13697)), 13697)
    real_record = checkout / "naroth" / "docs" / "suite-doctor-mutation-record.md"
    real_record_text = real_record.read_text(encoding="utf-8") if real_record.is_file() else None
    real_record_recount = None
    recount_api = hasattr(v, "_mutation_record_recount") and hasattr(v, "step_log_path")
    if recount_api and real_record_text is not None:
        real_record_recount = v._mutation_record_recount(real_record)
    brain_mock = {"status": "pass", "tests_run": 30,
                  "raw_log": "Ran 30 tests in 0.1s\n\nOK\n30\n"}

    def page_mock(*args, **kwargs):
        result = {"status": "pass", "http_status": 200}
        if kwargs.get("return_log"):
            return result, "HTTP 200 bytes=123 marker=True\n"
        return result

    def mutation_mock(*args, **kwargs):
        result = {"status": "pass"}
        if recount_api:
            result["recount"] = real_record_recount
        return result

    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    def run_gate(base: Path, mobile_text: str):
        root = base / "workspace" / "naroth"
        (root / "docs").mkdir(parents=True)
        (root / "app.py").write_text("value = 1\n", encoding="utf-8")
        for cmd in (["git", "init", "-q"], ["git", "add", "app.py"],
                    ["git", "-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                     "commit", "-q", "-m", "fixture"]):
            subprocess.run(cmd, cwd=root, check=True, capture_output=True, text=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, text=True,
                              capture_output=True, check=True).stdout.strip()
        if recount_api and real_record_text is not None:
            (root / "docs" / "suite-doctor-mutation-record.md").write_text(
                real_record_text, encoding="utf-8")
        suite_text = SUITE.format(count=n_suite)
        cov_text = COV.format(total=coverage_floor)
        texts = {"suite-result.txt": suite_text,
                 "coverage-summary.txt": cov_text,
                 "ios-suite-result.txt": IOS,
                 "mobile-suite-result.txt": mobile_text}
        for name, text in texts.items():
            path = root / "docs" / name
            path.write_text(text, encoding="utf-8")
            (root / "docs" / (name + ".meta.json")).write_text(
                json.dumps({"commit": head}, sort_keys=True) + "\n", encoding="utf-8")
        if recount_api:
            log_dir = root / "docs" / "step-logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            status_line = ""
            for line in reversed(mobile_text.splitlines()):
                if line.startswith("OK") or line.startswith("FAILED"):
                    status_line = line.strip()
                    break
            raw_mobile = (f"----------------------------------------------------------------------\n"
                          f"Ran {n_mobile} tests in 0.800s\n\n{status_line}\n")
            for step, text in (("suite_result", suite_text), ("coverage", cov_text),
                               ("outside_suites.ios", IOS), ("outside_suites.mobile", raw_mobile)):
                path = log_dir / f"{step}.log"
                path.write_text(text, encoding="utf-8")
                (path.with_name(path.name + ".meta.json")).write_text(
                    json.dumps({"commit": head}, sort_keys=True) + "\n", encoding="utf-8")
        out = io.StringIO()
        env = {k: value for k, value in os.environ.items()
               if k not in ("NAROTH_SUITE_REPORT", "NAROTH_COVERAGE_REPORT",
                            "NAROTH_IOS_REPORT", "NAROTH_MOBILE_REPORT")}
        env["NAROTH_IOS_REPORT"] = str(root / "docs" / "ios-suite-result.txt")
        env["NAROTH_MOBILE_REPORT"] = str(root / "docs" / "mobile-suite-result.txt")
        with patch.dict(os.environ, env, clear=True), patch.object(v, "ROOT", root), \
             patch.object(v, "DEST", base / "verification.json"), \
             patch.object(v, "brain", return_value=brain_mock), \
             patch.object(v, "page", side_effect=page_mock), \
             patch.object(v, "mutation_record", side_effect=mutation_mock), \
             redirect_stdout(out):
            rc = v.main()
        return rc, json.loads(out.getvalue())

    with tempfile.TemporaryDirectory(prefix="suite-doctor-mobile-holdout-") as temp:
        base = Path(temp)
        clean_dir = base / "clean"
        clean_dir.mkdir()
        rc_clean, d_clean = run_gate(clean_dir, MOBILE_CLEAN)
        check("clean_control_passes",
              rc_clean == 0 and d_clean["overall"]["status"] == "pass"
              and d_clean["outside_suites"]["mobile"]["status"] == "pass",
              f"rc={rc_clean} overall={d_clean['overall']['status']} "
              f"mobile={d_clean['outside_suites']['mobile']['status']} "
              f"summary={d_clean.get('freshness', {}).get('summary')!r}")
        skip_dir = base / "skip"
        skip_dir.mkdir()
        rc_skip, d_skip = run_gate(skip_dir, MOBILE_SKIP)
        mobile = d_skip["outside_suites"]["mobile"]
        combined = json.dumps(d_skip, sort_keys=True).lower()
        rejected = (
            rc_skip != 0
            and d_skip["outside_suites"]["status"] == "fail"
            and mobile["status"] == "fail"
            and mobile.get("skips") == 1
            and "outside_suites" in d_skip["overall"].get("steps_failed", [])
            and ("skip" in str(mobile.get("summary", "")).lower()
                 or "skip" in " ".join(mobile.get("problems", [])).lower())
            and "skipped=1" in combined
        )
        check("mobile_ok_skipped_1_must_fail", rejected,
              f"gate MUST reject mobile OK (skipped=1): rc={rc_skip} "
              f"outside={d_skip['outside_suites']['status']} mobile={mobile['status']} "
              f"skips={mobile.get('skips')} overall={d_skip['overall']}")

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
