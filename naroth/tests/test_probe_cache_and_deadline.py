"""Tests for probe caching and plan deadline."""
import tempfile
from pathlib import Path
import unittest
from unittest import mock

from naroth_cli import discovery_context


class ProbeCacheTests(unittest.TestCase):
    def test_probe_count_drops_when_same_name_asked_twice(self):
        discovery_context.reset_probe_cache()
        work = Path(tempfile.mkdtemp())
        test_path = work / "test_x.py"
        test_path.write_text("from foo import bar\n", encoding="utf-8")
        # first call probes
        discovery_context._resolve_import_module("foo", 0, test_path, work)
        first = discovery_context.probe_count()
        # second call is cached: no new probes
        discovery_context._resolve_import_module("foo", 0, test_path, work)
        second = discovery_context.probe_count()
        self.assertEqual(first, second)
        self.assertGreater(first, 0)


class PlanDeadlineTests(unittest.TestCase):
    def test_deadline_stops_planning_and_keeps_earlier_attempts(self):
        # Use native_planner.plan with a very short deadline.
        import os
        from naroth_cli import native_planner
        # need a repo; build minimal
        d = Path(tempfile.mkdtemp())
        (d / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (d / "test_calc.py").write_text(
            "import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n"
            "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
        import subprocess, sys
        subprocess.run(["git", "init", "-q"], cwd=d, check=True)
        subprocess.run(["git", "add", "."], cwd=d, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@x", "commit", "-q", "-m", "i"], cwd=d, check=True)
        # run a baseline to get failure context? plan needs test_failure_context maybe None.
        import time as _time
        orig = _time.monotonic
        counter = {"n": 0}
        def fake():
            counter["n"] += 1
            if counter["n"] <= 1:
                return 0.0
            return 100.0
        with unittest.mock.patch("time.monotonic", fake):
            res = native_planner.plan(str(d), "Fix add() so 2 + 3 = 5.", step_budget=4, retry_budget=0,
                                     test_command=["python3", "-m", "unittest", "-q"],
                                     plan_deadline=1)
        self.assertEqual(res.get("status"), "no_candidate")
        self.assertIn("plan deadline reached", res.get("summary", ""))

    def test_fast_row_unaffected(self):
        # a generous deadline should allow normal completion
        import subprocess
        from pathlib import Path
        import tempfile
        from naroth_cli import native_planner
        d = Path(tempfile.mkdtemp())
        (d / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (d / "test_calc.py").write_text(
            "import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n"
            "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=d, check=True)
        subprocess.run(["git", "add", "."], cwd=d, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@x", "commit", "-q", "-m", "i"], cwd=d, check=True)
        res = native_planner.plan(str(d), "Fix add() so 2 + 3 = 5.", step_budget=4, retry_budget=0,
                                 test_command=["python3", "-m", "unittest", "-q"],
                                 plan_deadline=120)
        # should find a candidate (planned) not deadline
        self.assertNotIn("plan deadline reached", res.get("summary", "") or "")
