import ast
import unittest

from naroth.naroth_cli import native_planner as np


def _target(src):
    return {
        "node": ast.parse(src).body[0],
        "path": "t.py",
        "data": {"text": src, "raw": src.encode(), "tree": ast.parse(src)},
    }


class TestMissingCaseFold(unittest.TestCase):
    def test_accept_single_assignment(self):
        src = (
            "def f(part):\n"
            "    low = part\n"
            "    return low in ('a', 'b')\n"
        )
        edit, info = np._try_missing_case_fold("f", _target(src), "Fix f", test_command=None)
        self.assertTrue(info["applicable"], info["reason"])
        self.assertIsNotNone(edit)
        self.assertIn(".lower()", edit["new"])

    def test_refuse_already_folded(self):
        src = (
            "def f(part):\n"
            "    low = part.lower()\n"
            "    return low in ('a', 'b')\n"
        )
        edit, info = np._try_missing_case_fold("f", _target(src), "Fix f", test_command=None)
        self.assertFalse(info["applicable"])
        self.assertIsNone(edit)

    def test_refuse_uppercase_target(self):
        src = (
            "def f(part):\n"
            "    low = part\n"
            "    return low in ('A', 'B')\n"
        )
        edit, info = np._try_missing_case_fold("f", _target(src), "Fix f", test_command=None)
        self.assertFalse(info["applicable"])
        self.assertIsNone(edit)

    def test_refuse_two_assignments(self):
        src = (
            "def f(part, other):\n"
            "    low = part\n"
            "    other_low = other\n"
            "    return low in ('a',) and other_low in ('b',)\n"
        )
        edit, info = np._try_missing_case_fold("f", _target(src), "Fix f", test_command=None)
        self.assertFalse(info["applicable"])
        self.assertIsNone(edit)


class TestTruncatingCast(unittest.TestCase):
    def test_accept_fractional(self):
        src = (
            "def f(frame_interval=0.5):\n"
            "    return max(0.001, int(frame_interval))\n"
        )
        edit, info = np._try_truncating_cast(
            "f", _target(src), "Fix f", test_command=["python3", "-m", "pytest", "t.py::test_f -q"]
        )
        # frac hint comes from test file; provide via failure_context instead
        edit, info = np._try_truncating_cast(
            "f", _target(src), "Fix f", failure_context="assert p == 0.5", test_command=None
        )
        self.assertTrue(info["applicable"], info["reason"])
        self.assertIsNotNone(edit)
        self.assertNotIn("int(", edit["new"])

    def test_refuse_already_no_cast(self):
        src = (
            "def f(frame_interval=0.5):\n"
            "    return max(0.001, frame_interval)\n"
        )
        edit, info = np._try_truncating_cast(
            "f", _target(src), "Fix f", failure_context="assert p == 0.5", test_command=None
        )
        self.assertFalse(info["applicable"])
        self.assertIsNone(edit)

    def test_refuse_whole_number(self):
        src = (
            "def f(n=5):\n"
            "    return int(n)\n"
        )
        edit, info = np._try_truncating_cast(
            "f", _target(src), "Fix f", failure_context="assert f() == 5", test_command=None
        )
        self.assertFalse(info["applicable"])
        self.assertIsNone(edit)

    def test_refuse_two_casts(self):
        src = (
            "def f(a=0.5, b=0.5):\n"
            "    return int(a) + int(b)\n"
        )
        edit, info = np._try_truncating_cast(
            "f", _target(src), "Fix f", failure_context="assert f() == 1.0", test_command=None
        )
        self.assertFalse(info["applicable"])
        self.assertIsNone(edit)


if __name__ == "__main__":
    unittest.main()
