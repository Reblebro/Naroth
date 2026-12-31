"""Round 174 tests: regression gate on good examples."""
from __future__ import annotations

import os
import tempfile
import unittest

from naroth_cli import native_planner


class TestRound174RegressionGate(unittest.TestCase):
    def _make_mod(self, body):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "m.py")
        with open(path, "w") as fh:
            fh.write(body)
        return d, path

    def test_changed_outcome_rejected(self):
        body = "def f(x):\n    return x + 1\n"
        d, path = self._make_mod(body)
        target = {"path": "m.py", "_qname": "f"}
        # good example: f(1) -> 2
        good = [{"args_repr": "(1,)", "kwargs_repr": "{}"}]
        # edit changes f to return x+2 (changes good example outcome)
        edit = {"path": "m.py", "old": "return x + 1", "new": "return x + 2"}
        ok, reason = native_planner._regression_ok(d, edit, target, good, None)
        self.assertFalse(ok)
        self.assertIn("changes a good example", reason)
        self.assertIn("before=return:2", reason)
        self.assertIn("after=return:3", reason)

    def test_unchanged_accepted(self):
        body = "def f(x):\n    return x + 1\n"
        d, path = self._make_mod(body)
        target = {"path": "m.py", "_qname": "f"}
        good = [{"args_repr": "(1,)", "kwargs_repr": "{}"}]
        # edit that doesn't affect f (rename unrelated) - use no-op-ish change to a comment
        edit = {"path": "m.py", "old": "def f(x):", "new": "def f(x):  # ok"}
        ok, reason = native_planner._regression_ok(d, edit, target, good, None)
        self.assertTrue(ok)

    def test_same_exception_accepted(self):
        body = "def f(x):\n    if x < 0:\n        raise ValueError('bad')\n    return x\n"
        d, path = self._make_mod(body)
        target = {"path": "m.py", "_qname": "f"}
        # good example that raises ValueError both before and after
        good = [{"args_repr": "(-1,)", "kwargs_repr": "{}"}]
        edit = {"path": "m.py", "old": "raise ValueError('bad')", "new": "raise ValueError('bad')  # x"}
        ok, reason = native_planner._regression_ok(d, edit, target, good, None)
        self.assertTrue(ok)

    def test_no_good_examples_accepted(self):
        body = "def f(x):\n    return x\n"
        d, path = self._make_mod(body)
        target = {"path": "m.py", "_qname": "f"}
        ok, reason = native_planner._regression_ok(d, {}, target, [], None)
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
