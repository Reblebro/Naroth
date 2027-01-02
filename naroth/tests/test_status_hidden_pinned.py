"""Regression test: hide_pinned_test must not flip a passing run to tests_failed."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from naroth_cli import core, repo as repo_mod, runner
from tests.cli_memory_fixtures import CliMemoryFixturesMixin  # noqa: E402


class HiddenPinnedStatusTests(CliMemoryFixturesMixin, unittest.TestCase):
    def test_hidden_pinned_test_does_not_flip_passing_run(self):
        repo = self.make_repo()
        plan = self.write_plan()
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task_file=plan, allow_tests=True, apply_patch=True,
                hide_pinned_test=True,
            )
        self.assertTrue(report.get("all_after_tests_passed"),
                        (report.get("status"), report.get("error")))
        self.assertNotEqual(report.get("status"), "tests_failed",
                            (report.get("status"), report.get("error")))
        applied = report.get("tests", {}).get("applied_test", {})
        self.assertEqual(applied.get("status"), "hidden")


if __name__ == "__main__":
    unittest.main()
