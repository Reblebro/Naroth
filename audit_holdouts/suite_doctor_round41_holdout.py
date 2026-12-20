#!/usr/bin/env python3
"""Holdout for suite-doctor round 41 gate arithmetic and skip rules.

Run from the audit workspace:

    python3 -B audit_holdouts/suite_doctor_round41_holdout.py --checkout <path>

Attacks:
- suite Summary totals that do not add up or disagree with Ran;
- coverage per-file statement totals that do not add up to TOTAL;
- suite, iOS, and mobile reports below their stored minimum test counts;
- unaccounted skip lines / skip counts in suite reports.
The clean fixture is consistent and fresh at HEAD.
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
Ran {ran} tests in 10.000s

{status}

Summary: total={total} passed={passed} failed={failed} errors={errors} skipped={skipped} time=10.00s
"""
COV = """Name                                       Stmts   Miss  Cover
-------------------------------------------------------
{rows}
TOTAL {total} {missed} {percent}%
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
MOBILE = """----------------------------------------------------------------------
Ran 8 tests in 0.800s

OK
"""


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
    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    def clean_suite(ran=None, total=None, passed=None, failed=0, errors=0, skipped=0,
                    status="OK", extra_lines=""):
        ran = n_suite if ran is None else ran
        total = ran if total is None else total
        passed = ran - failed - errors - skipped if passed is None else passed
        return extra_lines + SUITE.format(
            ran=ran, status=status, total=total, passed=passed,
            failed=failed, errors=errors, skipped=skipped)

    def clean_cov(rows=None, total=None, missed=0, percent=100):
        total = coverage_floor if total is None else total
        if rows is None:
            rows = f"clean_module.py                            {total}      0   100%"
        return COV.format(rows=rows, total=total, missed=missed, percent=percent)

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

    def run_case(base, suite, cov, ios=IOS, mobile=MOBILE, label="case"):
        root = base / label / "workspace" / "naroth"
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
        for name, text in (("suite-result.txt", suite), ("coverage-summary.txt", cov),
                           ("ios-suite-result.txt", ios), ("mobile-suite-result.txt", mobile)):
            path = root / "docs" / name
            path.write_text(text, encoding="utf-8")
            (root / "docs" / (name + ".meta.json")).write_text(
                json.dumps({"commit": head}, sort_keys=True) + "\n", encoding="utf-8")
        if recount_api:
            log_dir = root / "docs" / "step-logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            for step, text in (("suite_result", suite), ("coverage", cov),
                               ("outside_suites.ios", ios), ("outside_suites.mobile", mobile)):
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
             patch.object(v, "DEST", base / label / "verification.json"), \
             patch.object(v, "brain", return_value=brain_mock), \
             patch.object(v, "page", side_effect=page_mock), \
             patch.object(v, "mutation_record", side_effect=mutation_mock), \
             redirect_stdout(out):
            rc = v.main()
        return rc, json.loads(out.getvalue())

    with tempfile.TemporaryDirectory(prefix="suite-doctor-round41-holdout-") as temp:
        base = Path(temp)
        # 0 clean control with totals adding up and coverage row sum matching TOTAL.
        rc, d = run_case(base, clean_suite(), clean_cov(), label="clean")
        check("R41_00_clean_control_passes",
              rc == 0 and d["overall"]["status"] == "pass"
              and d["suite_result"]["status"] == "pass"
              and d["coverage"]["status"] == "pass"
              and d["freshness"]["status"] == "pass",
              f"rc={rc} overall={d['overall']['status']} suite={d['suite_result']} "
              f"cov={d['coverage']} fresh={d.get('freshness')}")

        # 1 totals that add up: Summary total does not equal Ran or sum of statuses.
        bad_suite_total = clean_suite(ran=n_suite, total=n_suite + 1, passed=n_suite,
                                      failed=0, errors=0, skipped=0)
        rc, d = run_case(base, bad_suite_total, clean_cov(), label="total-plus-one")
        check("R41_01a_summary_total_does_not_add_up",
              rc != 0 and d["suite_result"]["status"] == "fail",
              f"rc={rc} suite={d['suite_result'].get('summary')!r}")

        bad_parts = clean_suite(ran=n_suite, total=n_suite, passed=n_suite - 1,
                                failed=0, errors=0, skipped=0)
        rc, d = run_case(base, bad_parts, clean_cov(), label="parts")
        check("R41_01b_parts_do_not_add_to_total",
              rc != 0 and d["suite_result"]["status"] == "fail",
              f"rc={rc} suite={d['suite_result'].get('summary')!r}")

        mismatch_ran = clean_suite(ran=n_suite, total=n_suite - 1, passed=n_suite - 1,
                                   failed=0, errors=0, skipped=0)
        rc, d = run_case(base, mismatch_ran, clean_cov(), label="ran-total")
        check("R41_01c_ran_disagrees_with_summary_total",
              rc != 0 and d["suite_result"]["status"] == "fail",
              f"rc={rc} suite={d['suite_result'].get('summary')!r}")

        # 2 coverage statement rows vs TOTAL.
        mismatch_cov = clean_cov(
            rows="clean_module.py                            10000      0   100%\n"
                 f"other_module.py                             {coverage_floor - 10000 - 1}      0   100%",
            total=coverage_floor, missed=0, percent=100)
        rc, d = run_case(base, clean_suite(), mismatch_cov, label="cov-sum")
        check("R41_02a_coverage_row_statements_do_not_add_to_total",
              rc != 0 and d["coverage"]["status"] == "fail",
              f"rc={rc} cov={d['coverage'].get('summary')!r}")

        coverage_lower = clean_cov(
            rows=f"clean_module.py                            {coverage_floor - 1}      0   100%",
            total=coverage_floor - 1, missed=0, percent=100)
        rc, d = run_case(base, clean_suite(), coverage_lower, label="cov-lower")
        results.append(("OBS_R41_02b_coverage_statements_one_lower", rc == 0, f"rc={rc} cov={d['coverage'].get('status')}"))

        missing_miss = clean_cov(
            rows="calc.py                                      50      1    98%\n"
                 f"clean_module.py                            {coverage_floor - 50}      0   100%",
            total=coverage_floor, missed=0, percent=100)
        rc, d = run_case(base, clean_suite(), missing_miss, label="cov-miss")
        check("R41_02c_coverage_file_missed_under_clean_total",
              rc != 0 and d["coverage"]["status"] == "fail",
              f"rc={rc} cov={d['coverage'].get('summary')!r}")

        # 3 no fall below stored test counts.
        lower_suite = clean_suite(ran=n_suite - 1)
        rc, d = run_case(base, lower_suite, clean_cov(), label="lower-suite")
        check("R41_03a_suite_below_stored_count",
              rc != 0 and d["suite_result"]["status"] == "fail"
              and f"expected at least {n_suite}" in str(d["suite_result"].get("summary", "")),
              f"rc={rc} suite={d['suite_result'].get('summary')!r}")

        lower_ios = IOS.replace("Ran 111 tests", f"Ran {n_ios - 1} tests")
        rc, d = run_case(base, clean_suite(), clean_cov(), ios=lower_ios, label="lower-ios")
        check("R41_03b_ios_below_stored_count",
              rc != 0 and d["outside_suites"]["ios"]["status"] == "fail",
              f"rc={rc} ios={d['outside_suites']['ios'].get('summary')!r}")

        lower_mobile = MOBILE.replace("Ran 8 tests", f"Ran {n_mobile - 1} tests")
        rc, d = run_case(base, clean_suite(), clean_cov(), mobile=lower_mobile, label="lower-mobile")
        check("R41_03c_mobile_below_stored_count",
              rc != 0 and d["outside_suites"]["mobile"]["status"] == "fail",
              f"rc={rc} mobile={d['outside_suites']['mobile'].get('summary')!r}")

        # 4 unaccounted skips.
        body_skip = clean_suite(
            extra_lines="test_unaccounted (mod.T.test_unaccounted) ... skipped 'unaccounted skip'\n",
            skipped=0)
        rc, d = run_case(base, body_skip, clean_cov(), label="body-skip")
        check("R41_04a_body_skip_unaccounted_in_summary",
              rc != 0 and d["suite_result"]["status"] == "fail",
              f"rc={rc} suite={d['suite_result'].get('summary')!r}")

        okline_skip = clean_suite(ran=n_suite, total=n_suite, passed=n_suite - 1,
                                  failed=0, errors=0, skipped=0, status="OK (skipped=1)")
        # Note: passed is set explicitly above; total still equals sum only if skip
        # is accounted for, so this fixture also has a total mismatch.
        okline_skip_no_summary = clean_suite(ran=n_suite, total=n_suite,
                                             passed=n_suite, failed=0, errors=0,
                                             skipped=1, status="OK (skipped=1)")
        rc, d = run_case(base, okline_skip_no_summary, clean_cov(), label="okline-skip")
        check("R41_04b_okline_skip_unaccounted",
              rc != 0 and d["suite_result"]["status"] == "fail",
              f"rc={rc} suite={d['suite_result'].get('summary')!r}")

        bad_ios_skip = IOS.replace(
            "test_previous_v05_updater_can_validate_patch (test_offline_update.OfflineShellTests.test_previous_v05_updater_can_validate_patch) ... skipped 'v0.5 source not mounted'",
            "test_unaccounted_ios (test_offline_update.OfflineShellTests.test_unaccounted_ios) ... skipped 'unaccounted ios skip'")
        rc, d = run_case(base, clean_suite(), clean_cov(), ios=bad_ios_skip,
                         label="ios-unaccounted")
        check("R41_04c_ios_unexpected_skip_name_fails",
              rc != 0 and d["outside_suites"]["ios"]["status"] == "fail",
              f"rc={rc} ios={d['outside_suites']['ios'].get('summary')!r}")

    expected = [item for item in results if not item[0].startswith("OBS_")]
    failed = [item for item in expected if not item[1]]
    for name, ok, detail in results:
        prefix = "OBS  " if name.startswith("OBS_") else ("PASS " if ok else "FAIL ")
        print(prefix + name + (f": {detail}" if detail and not ok else ""))
    print(f"SUMMARY: checks={len(expected)} pass={len(expected) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
