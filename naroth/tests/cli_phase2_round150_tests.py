"""Round 150 tests: hard wall-clock caps kill slow work."""
from __future__ import annotations

import contextlib
import io
import time
import unittest
from unittest import mock

from naroth_cli import core, native_planner as native_mod, runner
from tests.cli_memory_fixtures import CliMemoryFixturesMixin


class TestRound150HardTimeouts(CliMemoryFixturesMixin, unittest.TestCase):
    def test_slow_candidate_killed_at_round_cap(self):
        repo = self.make_repo()
        # Cap the round at 1 second; make the planner sleep 5 seconds.
        with mock.patch.object(core, "ROUND_WALL_CLOCK_CAP_SECONDS", 1), \
                mock.patch.object(native_mod, "plan", side_effect=lambda *a, **k: __import__("time").sleep(5) or {"status": "unsupported", "plan": None}), \
                mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                mock.patch.dict(__import__("os").environ, {runner.ISOLATION_DISABLE_ENV: "1"}):
            buf = io.StringIO()
            start = time.monotonic()
            with contextlib.redirect_stderr(buf):
                report = core.run_task(repo, task="Fix add so 2 + 3 = 5.", level="Smart", allow_tests=True)
            elapsed = time.monotonic() - start
        # The round must be killed well before the 5s sleep finishes.
        self.assertLess(elapsed, 3.0, f"round did not time out: {elapsed:.2f}s")
        # A failure mode must be logged.
        self.assertIn("round wall-clock cap exceeded", buf.getvalue())

    def test_single_test_run_over_15s_is_killed(self):
        # A test command that sleeps 5s must be killed at the cap.
        import json, os
        repo = self.make_repo(config_value={"test": ["python3", "-c", "import time; time.sleep(5)"]})
        with mock.patch.object(core, "TEST_RUN_CAP_SECONDS", 1):
            buf = io.StringIO()
            start = time.monotonic()
            with contextlib.redirect_stderr(buf):
                report = core.run_task(repo, task="Fix add so 2 + 3 = 5.", level="Smart", allow_tests=True)
            elapsed = time.monotonic() - start
        # Must finish well before the 5s sleep.
        self.assertLess(elapsed, 3.0, f"test run did not time out: {elapsed:.2f}s")


if __name__ == "__main__":
    unittest.main()
