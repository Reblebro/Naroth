import os
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))

from naroth_cli import native_planner


class TestTrivialDiffGate(unittest.TestCase):
    def _make_repo_file(self, content):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root = Path(d.name)
        (root / "mod.py").write_text(content, encoding="utf-8")
        return root

    def test_quote_only_edit_refused(self):
        root = self._make_repo_file('def f(x):\n    return "a"\n')
        edit = {"path": "mod.py", "old": 'return "a"', "new": "return 'a'"}
        ok, reason = native_planner._gate_trivial_diff(edit, str(root))
        self.assertFalse(ok)
        self.assertIn("trivial", reason)

    def test_comment_only_edit_refused(self):
        root = self._make_repo_file('def f(x):\n    # note\n    return x\n')
        edit = {"path": "mod.py", "old": "    # note", "new": "    # note "}
        ok, reason = native_planner._gate_trivial_diff(edit, str(root))
        self.assertFalse(ok)
        self.assertIn("trivial", reason)

    def test_blank_only_edit_refused(self):
        root = self._make_repo_file('def f(x):\n    return x\n')
        edit = {"path": "mod.py", "old": "def f(x):\n    return x", "new": "def f(x):\n\n    return x"}
        ok, reason = native_planner._gate_trivial_diff(edit, str(root))
        self.assertFalse(ok)
        self.assertIn("trivial", reason)

    def test_real_edit_accepted(self):
        root = self._make_repo_file('def f(x):\n    return x\n')
        edit = {"path": "mod.py", "old": "    return x", "new": "    return x + 1"}
        ok, reason = native_planner._gate_trivial_diff(edit, str(root))
        self.assertTrue(ok)

    def test_trivial_diff_text_helper(self):
        self.assertTrue(native_planner._trivial_diff_text('a = "x"\n', "a = 'x'\n"))
        self.assertFalse(native_planner._trivial_diff_text('a = "x"\n', "a = 'y'\n"))


if __name__ == "__main__":
    unittest.main()
