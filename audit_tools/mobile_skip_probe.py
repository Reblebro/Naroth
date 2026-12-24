#!/usr/bin/env python3
"""Standalone probe for the named mobile skip case with allowed_skips=None.

This is the S02 case from audit_holdouts/suite_doctor_round43_skip_rules_holdout.py.
It runs the real suite gate against a clean fixture whose mobile report has
one named skip line and "OK (skipped=1)".

Run from the audit workspace:

    python3 -B audit_tools/mobile_skip_probe.py --checkout <path>

It prints the gate exit code, the failing step, and the skip name the gate
names. On the defect, it prints gate_exit_code=0 and failing_step=none.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

SUITE = """----------------------------------------------------------------------
Ran {ran} tests in 10.000s

OK

Summary: total={total} passed={passed} failed=0 errors=0 skipped=0 time=10.00s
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
IOS = ("".join(
    f"test_ios_pass_{index} (test_sample.SampleTests.test_ios_pass_{index}) ... ok\n"
    for index in range(1, 108)) + IOS_SKIP +
       "\n----------------------------------------------------------------------\n"
       "Ran 111 tests in 10.000s\n\nOK (skipped=4)\n")
MOBILE_SKIP = (
"test_acceptance_skip (test_acceptance.AcceptanceTests.test_acceptance_skip) ... skipped 'conditional mobile skip'\n"
"----------------------------------------------------------------------\n"
"Ran 8 tests in 0.800s\n\n"
"OK (skipped=1)\n"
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
    n_mobile = max(int(minimums.get("mobile_acceptance", 8)), 8)
    coverage_floor = max(int(getattr(v, "MINIMUM_COVERAGE_STATEMENTS", 13697)), 13697)
    real_record = checkout / "naroth" / "docs" / "suite-doctor-mutation-record.md"
    real_record_text = real_record.read_text(encoding="utf-8") if real_record.is_file() else None
    recount_api = hasattr(v, "_mutation_record_recount") and hasattr(v, "step_log_path")
    record_recount = None
    if recount_api and real_record_text is not None:
        record_recount = v._mutation_record_recount(real_record)

    def page_mock(*args, **kwargs):
        result = {"status": "pass", "http_status": 200}
        if kwargs.get("return_log"):
            return result, "HTTP 200 bytes=123 marker=True\n"
        return result

    def mutation_mock(*args, **kwargs):
        result = {"status": "pass"}
        if recount_api:
            result["recount"] = record_recount
        return result

    with tempfile.TemporaryDirectory(prefix="mobile-skip-probe-") as temp:
        base = Path(temp)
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
        suite_text = SUITE.format(ran=n_suite, total=n_suite, passed=n_suite)
        cov_text = COV.format(total=coverage_floor)
        texts = {"suite-result.txt": suite_text, "coverage-summary.txt": cov_text,
                 "ios-suite-result.txt": IOS, "mobile-suite-result.txt": MOBILE_SKIP}
        for name, text in texts.items():
            path = root / "docs" / name
            path.write_text(text, encoding="utf-8")
            (root / "docs" / (name + ".meta.json")).write_text(
                json.dumps({"commit": head}, sort_keys=True) + "\n", encoding="utf-8")
        if recount_api:
            log_dir = root / "docs" / "step-logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            raw_mobile = (
                "----------------------------------------------------------------------\n"
                f"Ran {n_mobile} tests in 0.800s\n\nOK (skipped=1)\n")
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
             patch.object(v, "brain", return_value={"status": "pass", "tests_run": 30,
                                                    "raw_log": "Ran 30 tests in 0.1s\n\nOK\n30\n"}), \
             patch.object(v, "page", side_effect=page_mock), \
             patch.object(v, "mutation_record", side_effect=mutation_mock), \
             redirect_stdout(out):
            rc = v.main()
        data = json.loads(out.getvalue())

    outside = data.get("outside_suites", {})
    mobile = outside.get("mobile", {})
    failed_steps = data.get("overall", {}).get("steps_failed", [])
    skip_names = list(mobile.get("skipped_names") or [])
    if not skip_names:
        skip_names = re.findall(
            r"^test_[^(]*\(([^)]+)\) \.\.\. skipped", MOBILE_SKIP, re.M)
    print(f"gate_exit_code={rc}")
    print("failing_step=" + (",".join(failed_steps) if failed_steps else "none"))
    print("skip_name=" + (skip_names[0] if skip_names else "none"))
    print(f"reported_skip_count={mobile.get('skips')}")
    print(f"outside_suites_status={outside.get('status')}")
    print(f"mobile_status={mobile.get('status')}")
    print(f"overall_status={data.get('overall', {}).get('status')}")
    print(f"overall_summary={data.get('overall', {}).get('summary', '')}")
    print(f"mobile_summary={mobile.get('summary', '')}")
    if mobile.get("problems"):
        print("mobile_problems=" + " | ".join(str(item) for item in mobile["problems"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
