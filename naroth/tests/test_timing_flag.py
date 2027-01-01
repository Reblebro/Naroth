"""Tests for the --timing flag."""
import json
import os
import unittest

from tests.cli_memory_fixtures import CliMemoryFixturesMixin


class TimingFlagTests(CliMemoryFixturesMixin, unittest.TestCase):
    def test_timing_writes_one_line_per_stage(self):
        repo = self.make_repo()
        proc = self.run_cli("run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
                            "--allow-tests", "--apply-patch", "--json", "--timing")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for stage in ("resolve", "plan", "edit", "verify"):
            self.assertIn("timing attempt 1 " + stage, proc.stderr,
                          "missing timing line for " + stage)

    def test_without_timing_stderr_has_no_timing_lines(self):
        repo = self.make_repo(name="repo2")
        proc = self.run_cli("run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
                            "--allow-tests", "--apply-patch", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("timing attempt", proc.stderr)

    def test_json_same_with_and_without_timing(self):
        repo1 = self.make_repo(name="r1")
        repo2 = self.make_repo(name="r2")
        a = self.run_cli("run", "--repo", repo1, "--task", "Fix add() so 2 + 3 = 5.",
                         "--allow-tests", "--apply-patch", "--json", "--timing")
        b = self.run_cli("run", "--repo", repo2, "--task", "Fix add() so 2 + 3 = 5.",
                         "--allow-tests", "--apply-patch", "--json")
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(b.returncode, 0, b.stderr)
        ra = self.latest_report(repo1)
        rb = self.latest_report(repo2)
        self.assertEqual(ra.get("status"), rb.get("status"))
        self.assertEqual(ra.get("exit_code"), rb.get("exit_code"))
        self.assertEqual(ra.get("planner", {}).get("strategy"), rb.get("planner", {}).get("strategy"))
