"""Path joins in the bounded function grammar.

The gate now reads a path join, `base / ".naroth"`, but only when the left
side is a path and the right side is one segment. Every other division stays
out, so `1 / 2` and `"a" / "b"` are still refused.
"""

import unittest
from pathlib import PurePosixPath

from code_gate69 import verify, verify_function


def _accepted(source, name, params, cases):
    return verify_function(source, name, params, cases)


class TestPathJoinAccepted(unittest.TestCase):
    def test_two_segment_join(self):
        source = 'def f(base):\n    return base / ".naroth" / "undo.json"'
        cases = [((PurePosixPath("/tmp/x"),), PurePosixPath("/tmp/x/.naroth/undo.json"))]
        self.assertTrue(_accepted(source, "f", ("base",), cases))

    def test_join_with_a_name_segment(self):
        source = 'def f(base, name):\n    return base / name'
        cases = [((PurePosixPath("/tmp"), "a.txt"), PurePosixPath("/tmp/a.txt"))]
        self.assertTrue(_accepted(source, "f", ("base", "name"), cases))

    def test_joined_path_read_as_text(self):
        source = 'def f(base):\n    return (base / "undo.json").as_posix()'
        cases = [((PurePosixPath("/tmp/x"),), "/tmp/x/undo.json")]
        self.assertTrue(_accepted(source, "f", ("base",), cases))

    def test_join_through_a_path_constant(self):
        source = 'def f(base):\n    return base / LOCK'
        cases = [((PurePosixPath("/tmp"),), PurePosixPath("/tmp/lock"))]
        self.assertTrue(verify_function(source, "f", ("base",), cases, constants={"LOCK": "lock"}))


class TestPathJoinRefused(unittest.TestCase):
    def test_integer_division_stays_out(self):
        source = "def f(x):\n    return x / 2"
        self.assertFalse(verify_function(source, "f", ("x",), [((4,), 2)]))

    def test_text_division_stays_out(self):
        source = 'def f(a, b):\n    return a / b'
        self.assertFalse(verify_function(source, "f", ("a", "b"), [(("/tmp", "x"), "/tmp/x")]))

    def test_path_on_the_right_stays_out(self):
        source = 'def f(base):\n    return ".naroth" / base'
        self.assertFalse(verify_function(source, "f", ("base",), [(("/tmp",), None)]))

    def test_expression_gate_is_unchanged(self):
        self.assertFalse(verify("def f(x):\n    return x / 2", "f", ("x",), [((4,), 2)]))
        self.assertTrue(verify('def f(base):\n    return base / "a"', "f", ("base",),
                               [((PurePosixPath("/tmp"),), PurePosixPath("/tmp/a"))]))


if __name__ == "__main__":
    unittest.main()