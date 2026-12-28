"""Round 129: local isolation status and verified-run tests for the CLI."""
import json
import os
import unittest
from unittest import mock

from naroth_cli import runner


class CliIsolationRound129TestsMixin:
    def test_local_isolation_status_requires_applied_marker(self):
        selection = {"name": "isolated-local", "sandbox": runner.ISOLATION_KIND,
                     "isolation": {"kind": runner.ISOLATION_KIND, "available": True, "landlock_abi": 8}}
        applied = {"isolation": {"kind": runner.ISOLATION_KIND, "applied": True}}
        self.assertEqual(runner._pass_status_for_selection(selection, applied), runner.PASS_VERIFIED)
        for other in (
            {"isolation": {"kind": runner.ISOLATION_KIND, "applied": False}},
            {"isolation": {"kind": "other", "applied": True}},
            {"isolation": {"kind": runner.ISOLATION_KIND}},
            {"isolation": None},
            {},
            None,
        ):
            self.assertEqual(runner._pass_status_for_selection(selection, other), runner.PASS_UNVERIFIED)
        self.assertEqual(runner._pass_status_for_selection(
            {"name": "direct-unsandboxed", "sandbox": "none"}, applied), runner.PASS_UNVERIFIED)

    def test_local_isolation_real_run_is_verified_only_when_it_ran(self):
        with mock.patch.dict(os.environ, {runner.ISOLATION_DISABLE_ENV: ""}):
            status = runner.local_isolation_status()
        if not status.get("available"):
            self.skipTest("local isolation unavailable on this host: " + str(status.get("reason")))
        repo = self.make_repo()
        plan = self.write_plan()
        with mock.patch.dict(os.environ, {runner.ISOLATION_DISABLE_ENV: ""}):
            proc = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests",
                                "--json", isolation=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_verified")
        self.assertEqual(report["tests"]["runner"], "isolated-local")
        self.assertEqual(report["tests"]["sandbox"], runner.ISOLATION_KIND)
        self.assertEqual(report["tests"]["after"]["status"], "passed_verified")
        self.assertIs(report["tests"]["after"]["isolation"]["applied"], True)
        self.assertIn("local isolation", report["tests"]["warning"])
        self.assertIn("not a Docker container", report["tests"]["warning"])

        disabled_repo = self.make_repo(name="disabled-isolation-repo")
        disabled_plan = self.write_plan(name="disabled-task-plan.json")
        off = self.run_cli("run", "--repo", disabled_repo, "--task-file", disabled_plan,
                           "--allow-tests", "--json")
        self.assertEqual(off.returncode, 0, off.stderr)
        off_report = json.loads(off.stdout)
        self.assertEqual(off_report["status"], "passed_unverified")
        self.assertEqual(off_report["tests"]["runner"], "direct-unsandboxed")
        self.assertEqual(off_report["tests"]["sandbox"], "none")
        self.assertIs(off_report["tests"]["after"]["isolation"]["applied"], False)
        self.assertIn(runner.ISOLATION_DISABLE_ENV, off_report["tests"]["after"]["reason"])
        self.assertEqual(off_report["tests"]["after"]["status"], "passed_unverified")
