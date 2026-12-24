#!/usr/bin/env python3
"""Bounded Round 87 phase 1 safeguard checks.

Runs against the exact target checkout without changing product code.
Checks:
  S1 scan_untested_functions skips _ helpers and pure display wrappers.
  S2 every dynamic gap carries a live callable probe.
  S3 dynamic_gaps keeps static gaps first and dedupes.
  S4 a task-file run writes no abstention log line.
Writes safeguards_r87.json next to this script.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "e7cf3d422a6c0cd50c225d7da0e3cdf25043a81e"


def make_naroth_fixture(root: Path, name: str, module_source: str, test_source: str) -> Path:
    repo = root / name
    base = repo / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
    return base


def make_toy_repo(root: Path, name: str) -> Path:
    repo = root / name
    repo.mkdir(parents=True)
    (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (repo / "test_calc.py").write_text(
        "import unittest\n"
        "from calc import add\n\n"
        "class CalcTests(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n",
        encoding="utf-8",
    )
    (repo / ".naroth.json").write_text(
        json.dumps({
            "test": ["python3", "-m", "unittest", "-q"],
            "docker_image": "naroth-test-image-not-present:0",
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env.update({"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"})
    for argv in (["git", "init"], ["git", "add", "."], ["git", "commit", "-m", "initial fixture"]):
        proc = subprocess.run(
            argv, cwd=str(repo), env=env, capture_output=True, text=True, timeout=30,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError("git setup failed: " + proc.stderr[-200:])
    return repo


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/naroth-cli-head-r87-24405f95")
    target = target.resolve()
    head = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()
    sys.path.insert(0, str(target / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import core, gap_discovery, runner, selfdev  # noqa: E402

    checks: list[dict] = []
    details: dict = {}
    with tempfile.TemporaryDirectory(prefix="naroth-r87-safeguards-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # S1: private helpers and pure print/display wrappers are skipped.
            module_source = (
                "import sys\n\n"
                "def add_numbers(a, b):\n"
                "    return a + b\n\n"
                "def _secret_helper(x):\n"
                "    return x + 1\n\n"
                "def announce(message):\n"
                "    print(message)\n\n"
                "def label(name):\n"
                "    return f'hello {name}'\n\n"
                "def write_line(text):\n"
                "    sys.stdout.write(text)\n\n"
                "def lines_out(items):\n"
                "    lines = []\n"
                "    for item in items:\n"
                "        lines.append(str(item))\n"
                "    return '\\n'.join(lines)\n"
            )
            placeholder = (
                "import unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_small(self):\n"
                "        self.assertTrue(True)\n"
            )
            base = make_naroth_fixture(root, "r87-s1-untested", module_source, placeholder)
            inspect = selfdev._inspect_code(base)
            labels = sorted(
                label.rsplit(".", 1)[1] for label in inspect["untested"]
                if label.startswith("samplemod.py.")
            )
            gaps = gap_discovery.scan_untested_functions(inspect, base.parent)
            gap_names = [gap["function_name"] for gap in gaps]
            gap_probe = gaps[0]["probe"] if gaps else None
            before = gap_probe(base) if callable(gap_probe) else None
            (base / "tests" / "test_naroth_cli.py").write_text(
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_add_numbers(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
                encoding="utf-8",
            )
            after = gap_probe(base) if callable(gap_probe) else None
            skipped_expected = sorted({"announce", "label", "write_line", "lines_out"})
            s1_pass = (
                labels == sorted(["_secret_helper", "add_numbers", "announce", "label",
                                  "lines_out", "write_line"])
                and gap_names == ["add_numbers"]
                and bool(gaps)
                and gaps[0]["id"] == "untested:samplemod:add_numbers"
                and gaps[0]["source"] == "untested"
                and callable(gap_probe)
                and before is not None and before[0] is True
                and after is not None and after[0] is False
            )
            checks.append({
                "id": "S1",
                "name": "scan_untested_functions skips _-prefixed helpers and pure print/display wrappers",
                "passed": s1_pass,
                "evidence": (
                    f"inspect untested={labels}; gaps={gap_names}; "
                    f"skipped private/display={sorted(set(labels) - set(gap_names))}; "
                    f"probe before={before}; probe after real test={after}"
                ),
                "detail": {
                    "inspect_untested": labels,
                    "emitted_gaps": gap_names,
                    "skipped": sorted(set(labels) - set(gap_names)),
                    "expected_skipped": skipped_expected,
                    "probe_before": list(before) if before else None,
                    "probe_after": list(after) if after else None,
                },
            })

            # S2a: failing test gaps each carry a live callable probe that flips.
            fail_root = root / "r87-s2-failing"
            (fail_root / "tests").mkdir(parents=True)
            (fail_root / "tests" / "__init__.py").write_text("", encoding="utf-8")
            (fail_root / "calc.py").write_text(
                "def add(a, b):\n    return a - b\n", encoding="utf-8")
            test_calc = fail_root / "tests" / "test_calc.py"
            test_calc.write_text(
                "import unittest\nfrom calc import add\n\n"
                "class CalcTests(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(add(2, 3), 5)\n"
                "    def test_boom(self):\n"
                "        raise ValueError('boom')\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "-q", "tests.test_calc"],
                cwd=str(fail_root), capture_output=True, text=True, timeout=30, check=False,
            )
            failing_gaps = gap_discovery.mine_failing_tests(
                proc.stdout + proc.stderr, fail_root, fail_root)
            by_name = {gap["function_name"]: gap for gap in failing_gaps}
            fail_before = {name: gap["probe"](fail_root) for name, gap in by_name.items()}
            (fail_root / "calc.py").write_text(
                "def add(a, b):\n    return a + b\n", encoding="utf-8")
            test_calc.write_text(
                "import unittest\nfrom calc import add\n\n"
                "class CalcTests(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(add(2, 3), 5)\n"
                "    def test_boom(self):\n"
                "        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            fail_after = {name: gap["probe"](fail_root) for name, gap in by_name.items()}
            s2a_pass = (
                len(failing_gaps) == 2
                and all(callable(gap["probe"]) for gap in failing_gaps)
                and all(value[0] is True for value in fail_before.values())
                and all(value[0] is False for value in fail_after.values())
            )

            # S2b: untested function gap probe is live (before True, after real test False).
            s2b_pass = (
                gap_probe is not None and callable(gap_probe)
                and before is not None and before[0] is True
                and after is not None and after[0] is False
            )

            # S2c: recurring abstention gaps carry a live probe that flips when recurrence stops.
            abstain_path = root / "r87-s2-abstained.jsonl"
            abstain_path.write_text("\n".join([
                json.dumps({"task": "Add a server with 3 routes named \"alpha\"",
                            "files": ["a.py"], "reason": "planner_failed", "day": "2026-12-22"}),
                json.dumps({"task": "ADD A SERVER WITH 5 ROUTES NAMED 'beta'",
                            "files": ["b.py", "a.py"], "reason": "planner_failed", "day": "2026-12-23"}),
            ]) + "\n", encoding="utf-8")
            abstain_gaps = gap_discovery.harvest_abstentions(abstain_path)
            abstain_before = (
                abstain_gaps[0]["probe"](root) if abstain_gaps else None
            )
            abstain_path.write_text(json.dumps({
                "task": "ADD A SERVER WITH 7 ROUTES NAMED 'gamma'",
                "files": ["a.py"], "reason": "planner_failed", "day": "2026-12-23"}) + "\n",
                encoding="utf-8")
            abstain_after = (
                abstain_gaps[0]["probe"](root) if abstain_gaps else None
            )
            s2c_pass = (
                len(abstain_gaps) == 1
                and callable(abstain_gaps[0]["probe"])
                and abstain_before is not None and abstain_before[0] is True
                and abstain_after is not None and abstain_after[0] is False
            )

            s2_pass = s2a_pass and s2b_pass and s2c_pass
            checks.append({
                "id": "S2",
                "name": "every dynamic gap carries a live callable probe",
                "passed": s2_pass,
                "evidence": (
                    f"test_failure probes={len(failing_gaps)} callable="
                    f"{all(callable(g['probe']) for g in failing_gaps)} before={fail_before} "
                    f"after={fail_after}; untested probe before={before} after={after}; "
                    f"abstention probes={len(abstain_gaps)} callable="
                    f"{all(callable(g['probe']) for g in abstain_gaps)} "
                    f"before={abstain_before} after={abstain_after}"
                ),
                "detail": {
                    "test_failure_count": len(failing_gaps),
                    "test_failure_callable": [callable(g["probe"]) for g in failing_gaps],
                    "test_failure_before": {k: list(v) for k, v in fail_before.items()},
                    "test_failure_after": {k: list(v) for k, v in fail_after.items()},
                    "untested_callable": callable(gap_probe),
                    "untested_before": list(before) if before else None,
                    "untested_after": list(after) if after else None,
                    "abstention_count": len(abstain_gaps),
                    "abstention_callable": [callable(g["probe"]) for g in abstain_gaps],
                    "abstention_before": list(abstain_before) if abstain_before else None,
                    "abstention_after": list(abstain_after) if abstain_after else None,
                },
            })

            # S3: static gaps first and dedupe of the queue.
            order_base = root / "r87-s3-order" / "naroth"
            order_base.mkdir(parents=True)
            order_home = root / "r87-s3-home"
            order_home.mkdir()
            probe = lambda _base: (True, "open")  # noqa: E731
            static_gap = {"id": "static-gap", "goal": "g", "strategy": "static-strategy",
                          "probe": probe}
            blocked_static = {"id": "blocked-static", "goal": "g",
                              "strategy": "blocked-strategy", "probe": probe}
            failing = {"id": "test-failure-abc123", "source": "test_failure", "goal": "g",
                       "strategy": "fix-failing-test", "probe": probe}
            untested = {"id": "untested:mod:fn", "source": "untested", "goal": "g",
                        "strategy": "add-unit-test", "probe": probe}
            blocked_untested = {"id": "untested:mod:blocked", "source": "untested", "goal": "g",
                                "strategy": "add-unit-test", "probe": probe}
            abstention = {"id": "abstention-abc123", "source": "abstention", "goal": "g",
                          "strategy": "recurring-abstention", "probe": probe}
            for blocked in (blocked_static, blocked_untested):
                key = (selfdev._verified_type_key(blocked["id"])
                       or gap_discovery.dynamic_gap_key(blocked["id"]))
                selfdev.record_self_develop(
                    order_home, {"id": key, "goal": "g"}, blocked["strategy"],
                    "tests_failed", False, "failed")
            with mock.patch.object(selfdev, "_open_known_gaps",
                                   return_value=[blocked_static, static_gap]), \
                    mock.patch.object(gap_discovery, "live_test_source",
                                      return_value=("", order_base.parent)), \
                    mock.patch.object(gap_discovery, "mine_failing_tests",
                                      return_value=[failing, dict(failing)]), \
                    mock.patch.object(selfdev, "_inspect_code", return_value={"untested": []}), \
                    mock.patch.object(gap_discovery, "scan_untested_functions",
                                      return_value=[untested, blocked_untested, dict(untested)]), \
                    mock.patch.object(gap_discovery, "harvest_abstentions",
                                      return_value=[abstention, dict(abstention)]):
                queue = selfdev.dynamic_gaps(order_base, order_home)
            ids = [gap["id"] for gap in queue]
            expected_ids = ["static-gap", "test-failure-abc123", "untested:mod:fn",
                            "abstention-abc123"]
            blocked_ids = [gap["id"] for gap, _avoid in queue.blocked]
            s3_pass = (
                ids == expected_ids
                and len(ids) == len(set(ids))
                and blocked_ids == ["blocked-static", "untested:mod:blocked"]
                and all(callable(gap.get("probe")) for gap in queue)
                and all(isinstance(gap, dict) for gap in queue)
            )
            checks.append({
                "id": "S3",
                "name": "dynamic_gaps() keeps static gaps first and dedupes",
                "passed": s3_pass,
                "evidence": (
                    f"queue ids={ids}; expected={expected_ids}; unique={len(ids) == len(set(ids))}; "
                    f"blocked ids={blocked_ids}; all callable probes="
                    f"{all(callable(gap.get('probe')) for gap in queue)}"
                ),
                "detail": {
                    "queue_ids": ids,
                    "expected_queue_ids": expected_ids,
                    "blocked_ids": blocked_ids,
                    "all_probes_callable": all(callable(gap.get("probe")) for gap in queue),
                },
            })

            # S4: task-file runs write no abstention log line.
            repo = make_toy_repo(root, "r87-s4-task-file")
            log_path = home / ".naroth" / "abstained-tasks.jsonl"
            if log_path.exists():
                log_path.unlink()
            plan = root / "r87-s4-plan.json"
            plan.write_text(json.dumps({
                "goal": "Fix add() so 2 + 3 = 5.",
                "edits": [{"path": "calc.py", "old": "    return a - b\n",
                           "new": "    return a + b\n"}],
            }, indent=2) + "\n", encoding="utf-8")
            bad_plan = root / "r87-s4-bad-plan.json"
            bad_plan.write_text(json.dumps({
                "goal": "Fix add() so 2 + 3 = 5.",
                "edits": [{"path": "calc.py", "old": "missing line\n",
                           "new": "other line\n"}],
            }, indent=2) + "\n", encoding="utf-8")
            unavailable = lambda *_args, **_kwargs: (_ for _ in ()).throw(  # noqa: E731
                runner.RunnerUnavailable("docker missing in check"))
            with mock.patch.object(runner, "docker_image_id", side_effect=unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                good_report = core.run_task(
                    repo, task_file=plan, level="Smart", allow_tests=True)
            after_good = log_path.exists()
            with mock.patch.object(runner, "docker_image_id", side_effect=unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                bad_report = core.run_task(
                    repo, task_file=bad_plan, level="Smart", allow_tests=True)
            after_bad = log_path.exists()
            good_status = str(good_report.get("status"))
            bad_status = str(bad_report.get("status"))
            s4_pass = (
                good_status == "passed_unverified"
                and bad_status != "passed_verified"
                and not after_good and not after_bad and not log_path.exists()
            )
            checks.append({
                "id": "S4",
                "name": "a task-file run writes no abstention log line",
                "passed": s4_pass,
                "evidence": (
                    f"task-file pass status={good_status}; bad task-file status={bad_status}; "
                    f"log exists after good={after_good}, after bad={after_bad}; "
                    f"log path={log_path.name}"
                ),
                "detail": {
                    "good_status": good_status,
                    "bad_status": bad_status,
                    "log_exists_after_good": after_good,
                    "log_exists_after_bad": after_bad,
                    "log_path": str(log_path),
                    "good_report_status": good_status,
                    "bad_report_status": bad_status,
                },
            })
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    all_pass = all(check["passed"] for check in checks)
    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "head_matches": head == EXPECTED_HEAD,
        "target": str(target),
        "module_path": str(Path(naroth_cli.__file__).resolve()),
        "passed": all_pass and head == EXPECTED_HEAD,
        "checks": checks,
    }
    (HERE / "safeguards_r87.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("head", head, "matches", head == EXPECTED_HEAD)
    for check in checks:
        print(f"{check['id']} {'PASS' if check['passed'] else 'FAIL'}: {check['evidence']}")
    print("safeguards", "PASS" if payload["passed"] else "FAIL")
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
