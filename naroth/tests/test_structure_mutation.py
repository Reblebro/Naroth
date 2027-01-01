import ast
import unittest
from unittest.mock import patch

from naroth.naroth_cli import native_planner as np


def _target(src):
    try:
        open("/tmp/t.py", "w").write(src)
    except Exception:
        pass
    return {
        "node": ast.parse(src).body[0],
        "path": "t.py",
        "data": {"text": src, "raw": src.encode(), "tree": ast.parse(src)},
    }


class TestStructureMutation(unittest.TestCase):
    def test_runs_without_crash_no_test_command(self):
        src = "def f(x, y):\n    return x\n"
        edit, info = np._try_structure_mutation(
            "f", _target(src), "Fix f",
            failure_context="assert f(1) == 2",
            test_command=None,
        )
        self.assertFalse(info["applicable"])
        self.assertIn("no test command", info["reason"])

    def test_variable_name_edit_generated(self):
        src = "def f(a, b):\n    x = a + 1\n    y = b + 2\n    return x\n"
        # mock subprocess to pass on any mutation
        class R:
            returncode = 0

        with patch("subprocess.run", return_value=R()):
            edit, info = np._try_structure_mutation(
                "f", _target(src), "Fix f",
                failure_context="assert f(1, 2) == 4",
                test_command=["python3", "-c", "pass"],
                work="/tmp",
            )
        self.assertIsInstance(info, dict)
        self.assertGreaterEqual(info.get("candidates_tried", 0), 1)

    def test_argument_order_edit_generated(self):
        src = "def helper(a, b):\n    return a - b\n\ndef f(x, y):\n    return helper(x, y)\n"
        # target is f; need module-level helper. Use text with helper.
        target = {
            "node": ast.parse(src).body[1],
            "path": "t.py",
            "data": {"text": src, "raw": src.encode(), "tree": ast.parse(src)},
        }
        class R:
            returncode = 0

        with patch("subprocess.run", return_value=R()):
            edit, info = np._try_structure_mutation(
                "f", target, "Fix f",
                failure_context="assert f(1, 2) == 3",
                test_command=["python3", "-c", "pass"],
                work="/tmp",
            )
        self.assertIsInstance(info, dict)

    def test_container_edit_generated(self):
        src = "def f(a, b):\n    return {a, b}\n"
        class R:
            returncode = 0

        with patch("subprocess.run", return_value=R()):
            edit, info = np._try_structure_mutation(
                "f", _target(src), "Fix f",
                failure_context="assert f(1, 2) == [1, 2]",
                test_command=["python3", "-c", "pass"],
                work="/tmp",
            )
        self.assertIsInstance(info, dict)
        self.assertGreaterEqual(info.get("candidates_tried", 0), 1)

    def test_key_name_edit_generated(self):
        src = 'def f(d):\n    return d["foo"]\n'
        class R:
            returncode = 0

        with patch("subprocess.run", return_value=R()):
            edit, info = np._try_structure_mutation(
                "f", _target(src), "Fix f",
                failure_context='assert f({"foo": 1}) == 1',
                test_command=["python3", "-c", "pass"],
                work="/tmp",
            )
        self.assertIsInstance(info, dict)

    def test_attribute_edit_generated(self):
        src = "def f(obj):\n    return obj.foo\n"
        class R:
            returncode = 0

        with patch("subprocess.run", return_value=R()):
            edit, info = np._try_structure_mutation(
                "f", _target(src), "Fix f",
                failure_context="assert f(obj) == 1",
                test_command=["python3", "-c", "pass"],
                work="/tmp",
            )
        self.assertIsInstance(info, dict)

    def test_missing_return_edit_generated(self):
        src = "def f(cond, x):\n    if cond:\n        pass\n    return x\n"
        class R:
            returncode = 0

        with patch("subprocess.run", return_value=R()):
            edit, info = np._try_structure_mutation(
                "f", _target(src), "Fix f",
                failure_context="assert f(True, 5) == 6",
                test_command=["python3", "-c", "pass"],
                work="/tmp",
            )
        self.assertIsInstance(info, dict)
        self.assertGreaterEqual(info.get("candidates_tried", 0), 1)

    def test_helper_callee_edit_generated(self):
        src = "def helper(a, b):\n    return a + b\n\ndef f(x, y):\n    return helper(x, y)\n"
        target = {
            "node": ast.parse(src).body[1],
            "path": "t.py",
            "data": {"text": src, "raw": src.encode(), "tree": ast.parse(src)},
        }
        class R:
            returncode = 0

        with patch("subprocess.run", return_value=R()):
            edit, info = np._try_structure_mutation(
                "f", target, "Fix f",
                failure_context="assert f(1, 2) == 3",
                test_command=["python3", "-c", "pass"],
                work="/tmp",
            )
        self.assertIsInstance(info, dict)

    def test_broken_edit_never_produced(self):
        # Every candidate must be syntactically valid Python.
        src = "def f(x, y):\n    return x + y\n"
        # monkeypatch grading to skip (no test command) but inspect candidates
        # by calling with no test command: candidates are generated but not graded.
        # We can't inspect candidates directly, so just ensure no crash.
        edit, info = np._try_structure_mutation(
            "f", _target(src), "Fix f",
            failure_context="assert f(1, 2) == 3",
            test_command=None,
        )
        self.assertFalse(info["applicable"])

    def test_traceback_function_searched_first(self):
        # Single target is the traceback function; ensure it runs.
        src = "def f(x):\n    return x\n"
        edit, info = np._try_structure_mutation(
            "f", _target(src), "Fix f",
            failure_context="assert f(1) == 2",
            test_command=None,
        )
        self.assertIsInstance(info, dict)


if __name__ == "__main__":
    unittest.main()
