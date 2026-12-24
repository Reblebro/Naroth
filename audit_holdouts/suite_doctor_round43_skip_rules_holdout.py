#!/usr/bin/env python3
"""Prewritten holdout for suite-doctor skip rules (spec commit 77289fe).

Source of truth: naroth/docs/suite-gate-mobile-skip-spec.md on
work/accuracy-auditor. The 12 cases below match the specification table.

Run from the audit workspace:

    python3 -B audit_holdouts/suite_doctor_round43_skip_rules_holdout.py --checkout <path>

Default mobile-allowed-skip cases and Naroth-suite cases exercise the real
gate entry point. Cases with configured mobile allowed_skips exercise the
gate report parser directly, using the skipped names that parser reports.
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

Summary: total={total} passed={passed} failed=0 errors=0 skipped={skipped} time=10.00s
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
MOBILE_SEP = "----------------------------------------------------------------------\nRan 8 tests in 0.800s\n\n"
SKIP_LINE_1 = "test_acceptance_skip (test_acceptance.AcceptanceTests.test_acceptance_skip) ... skipped 'conditional mobile skip'\n"
SKIP_LINE_2 = "test_second_skip (test_acceptance.AcceptanceTests.test_second_skip) ... skipped 'second mobile skip'\n"


def mobile_report(skip_lines: list[str], status: str) -> str:
    return "".join(skip_lines) + MOBILE_SEP + status + "\n"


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
    results: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, bool(ok), detail))

    def clean_suite(status: str = "OK", skipped: int = 0) -> str:
        return SUITE.format(
            ran=n_suite, status=status, total=n_suite,
            passed=n_suite - skipped, skipped=skipped)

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

    def write_step_logs(root: Path, head: str, suite_text: str, cov_text: str,
                        ios_text: str, mobile_text: str) -> None:
        status_line = ""
        for line in reversed(mobile_text.splitlines()):
            if line.startswith("OK") or line.startswith("FAILED"):
                status_line = line.strip()
                break
        raw_mobile = (f"----------------------------------------------------------------------\n"
                      f"Ran {n_mobile} tests in 0.800s\n\n{status_line}\n")
        raw_logs = {
            "suite_result": suite_text,
            "coverage": cov_text,
            "outside_suites.ios": ios_text,
            "outside_suites.mobile": raw_mobile,
        }
        log_dir = root / "docs" / "step-logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        for step, text in raw_logs.items():
            path = log_dir / f"{step}.log"
            path.write_text(text, encoding="utf-8")
            (path.with_name(path.name + ".meta.json")).write_text(
                json.dumps({"commit": head}, sort_keys=True) + "\n", encoding="utf-8")

    def run_gate(base: Path, label: str, suite_text: str, mobile_text: str):
        root = base / label / "workspace" / "naroth"
        (root / "docs").mkdir(parents=True)
        (root / "app.py").write_text("value = 1\n", encoding="utf-8")
        for cmd in (["git", "init", "-q"], ["git", "add", "app.py"],
                    ["git", "-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                     "commit", "-q", "-m", "fixture"]):
            subprocess.run(cmd, cwd=root, check=True, capture_output=True, text=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, text=True,
                              capture_output=True, check=True).stdout.strip()
        cov_text = COV.format(total=coverage_floor)
        if recount_api and real_record_text is not None:
            (root / "docs" / "suite-doctor-mutation-record.md").write_text(
                real_record_text, encoding="utf-8")
        texts = {
            "suite-result.txt": suite_text,
            "coverage-summary.txt": cov_text,
            "ios-suite-result.txt": IOS,
            "mobile-suite-result.txt": mobile_text,
        }
        for name, text in texts.items():
            path = root / "docs" / name
            path.write_text(text, encoding="utf-8")
            (root / "docs" / (name + ".meta.json")).write_text(
                json.dumps({"commit": head}, sort_keys=True) + "\n", encoding="utf-8")
        if recount_api:
            write_step_logs(root, head, suite_text, cov_text, IOS, mobile_text)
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

    def has_skip_error(*texts) -> bool:
        return any("skip" in str(text or "").lower() for text in texts)

    def mobile_gate_reject_case(base: Path, label: str, mobile_text: str) -> tuple[bool, str]:
        rc, data = run_gate(base, label, clean_suite(), mobile_text)
        outside = data.get("outside_suites", {})
        mobile = outside.get("mobile", {})
        failed = data.get("overall", {}).get("steps_failed", [])
        ok = (
            rc != 0
            and outside.get("status") == "fail"
            and mobile.get("status") == "fail"
            and "outside_suites" in failed
            and has_skip_error(mobile.get("summary"), mobile.get("problems"),
                               outside.get("summary"), outside.get("problems"))
        )
        detail = (f"rc={rc} outside={outside.get('status')} mobile={mobile.get('status')} "
                  f"skips={mobile.get('skips')} failed={failed} "
                  f"mobile_summary={mobile.get('summary')!r}")
        return ok, detail

    def parse_with_allowed(label: str, text: str, use_names: list[str] | None = None):
        # First read the parser's canonical skipped names. The raw call may fail
        # because default allowed_skips is None; it still returns skipped_names.
        probe = v._parse_unittest_report(text, "mobile", "mobile_acceptance", n_mobile)
        names = list(probe.get("skipped_names") or [])
        if use_names is not None:
            wanted = use_names
            chosen = []
            for index in wanted:
                chosen.append(names[index] if index < len(names) else f"test_acceptance_skip")
            allowed = set(chosen)
        else:
            allowed = set()
        parsed = v._parse_unittest_report(
            text, "mobile", "mobile_acceptance", n_mobile, allowed_skips=allowed)
        return parsed, names, allowed

    with tempfile.TemporaryDirectory(prefix="suite-doctor-skip-rules-holdout-") as temp:
        base = Path(temp)

        # 1. Mobile clean control: count 0, names 0, allowed None -> ACCEPT.
        rc, data = run_gate(base, "s01-mobile-clean", clean_suite(),
                            mobile_report([], "OK"))
        mobile = data.get("outside_suites", {}).get("mobile", {})
        check("S01_mobile_clean_zero_accepts",
              rc == 0 and data.get("overall", {}).get("status") == "pass"
              and data.get("outside_suites", {}).get("status") == "pass"
              and mobile.get("status") == "pass" and mobile.get("skips") == 0,
              f"rc={rc} overall={data.get('overall', {}).get('status')} "
              f"outside={data.get('outside_suites', {}).get('status')} mobile={mobile} "
              f"fresh={data.get('freshness', {}).get('summary')!r} "
              f"recount={data.get('recount', {}).get('summary')!r}")

        # 2. Named mobile skip + OK (skipped=1) + allowed None -> REJECT.
        ok, detail = mobile_gate_reject_case(
            base, "s02-mobile-named-skip", mobile_report([SKIP_LINE_1], "OK (skipped=1)"))
        check("S02_mobile_named_skip_allowed_none_rejects", ok, detail)

        # 3. Mobile count 1, names 0, allowed None -> REJECT.
        ok, detail = mobile_gate_reject_case(
            base, "s03-mobile-count-no-name", mobile_report([], "OK (skipped=1)"))
        check("S03_mobile_count_without_name_rejects", ok, detail)

        # 4. Mobile count 0, names 1, allowed None -> REJECT.
        ok, detail = mobile_gate_reject_case(
            base, "s04-mobile-name-no-count", mobile_report([SKIP_LINE_1], "OK"))
        check("S04_mobile_name_without_count_rejects", ok, detail)

        # 5. Mobile count 2, names 1, allowed None -> REJECT.
        ok, detail = mobile_gate_reject_case(
            base, "s05-mobile-count2-name1", mobile_report([SKIP_LINE_1], "OK (skipped=2)"))
        check("S05_mobile_count2_name1_rejects", ok, detail)

        # 6. Mobile count 2, names 2, allowed None -> REJECT.
        ok, detail = mobile_gate_reject_case(
            base, "s06-mobile-two-named-allowed-none",
            mobile_report([SKIP_LINE_1, SKIP_LINE_2], "OK (skipped=2)"))
        check("S06_mobile_two_named_allowed_none_rejects", ok, detail)

        # 7. Mobile count 1, named 1, allowed that name -> ACCEPT.
        parsed, names, allowed = parse_with_allowed(
            "S07_mobile_one_named_allowed_accepts",
            mobile_report([SKIP_LINE_1], "OK (skipped=1)"), use_names=[0])
        check("S07_mobile_one_named_allowed_accepts",
              parsed.get("status") == "pass",
              f"status={parsed.get('status')} names={names} allowed={sorted(allowed)} "
              f"summary={parsed.get('summary')!r} problems={parsed.get('problems')}")

        # 8. Mobile count 2, named 2, both allowed -> ACCEPT.
        parsed, names, allowed = parse_with_allowed(
            "S08_mobile_two_named_allowed_accepts",
            mobile_report([SKIP_LINE_1, SKIP_LINE_2], "OK (skipped=2)"), use_names=[0, 1])
        check("S08_mobile_two_named_allowed_accepts",
              parsed.get("status") == "pass",
              f"status={parsed.get('status')} names={names} allowed={sorted(allowed)} "
              f"summary={parsed.get('summary')!r} problems={parsed.get('problems')}")

        # 9. Mobile count 1, named 2, first allowed only -> REJECT.
        parsed, names, allowed = parse_with_allowed(
            "S09_mobile_two_named_one_allowed_rejects",
            mobile_report([SKIP_LINE_1, SKIP_LINE_2], "OK (skipped=1)"), use_names=[0])
        check("S09_mobile_two_named_one_allowed_rejects",
              parsed.get("status") == "fail"
              and has_skip_error(parsed.get("summary"), parsed.get("problems")),
              f"status={parsed.get('status')} names={names} allowed={sorted(allowed)} "
              f"summary={parsed.get('summary')!r} problems={parsed.get('problems')}")

        # 10. Mobile count 1, no named lines, allowed set has one name -> REJECT.
        parsed, names, allowed = parse_with_allowed(
            "S10_mobile_count1_no_name_allowed_rejects",
            mobile_report([], "OK (skipped=1)"), use_names=[0])
        check("S10_mobile_count1_no_name_allowed_rejects",
              parsed.get("status") == "fail"
              and has_skip_error(parsed.get("summary"), parsed.get("problems")),
              f"status={parsed.get('status')} names={names} allowed={sorted(allowed)} "
              f"summary={parsed.get('summary')!r} problems={parsed.get('problems')}")

        # 11. Naroth suite count 1, names 0, configured allowed set -> REJECT.
        rc, data = run_gate(base, "s11-naroth-count-no-name",
                            clean_suite(status="OK (skipped=1)", skipped=1),
                            mobile_report([], "OK"))
        suite = data.get("suite_result", {})
        check("S11_naroth_count_without_name_rejects",
              rc != 0 and suite.get("status") == "fail"
              and has_skip_error(suite.get("summary"), suite.get("problems")),
              f"rc={rc} suite_status={suite.get('status')} summary={suite.get('summary')!r} "
              f"problems={suite.get('problems')}")

        # 12. Naroth suite count 0, names 0, configured allowed set -> ACCEPT.
        rc, data = run_gate(base, "s12-naroth-zero-ok",
                            clean_suite(status="OK (skipped=0)", skipped=0),
                            mobile_report([], "OK"))
        suite = data.get("suite_result", {})
        check("S12_naroth_zero_skips_zero_names_accepts",
              rc == 0 and data.get("overall", {}).get("status") == "pass"
              and suite.get("status") == "pass",
              f"rc={rc} overall={data.get('overall', {}).get('status')} "
              f"suite={suite.get('status')} summary={suite.get('summary')!r}")

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail and not ok else ""))
    print(f"SUMMARY: cases={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
