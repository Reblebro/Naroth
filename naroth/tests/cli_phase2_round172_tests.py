"""Round 172 tests: expression-valued defaults and memorization guard."""
from __future__ import annotations

import ast
import unittest

from naroth_cli import native_planner


class TestRound172ExprScope(unittest.TestCase):
    def test_expr_in_scope_accepts_module_name(self):
        self.assertTrue(native_planner._expr_in_scope("len(items)", {"items"}))

    def test_expr_in_scope_rejects_unknown_name(self):
        self.assertFalse(native_planner._expr_in_scope("len(missing)", {"items"}))

    def test_expr_in_scope_accepts_arithmetic(self):
        self.assertTrue(native_planner._expr_in_scope("x + 1", {"x"}))

    def test_slice_default_expr_range_upper(self):
        src = "def f(self, alo, ahi):\n    a = self.a\n    for i in range(alo, ahi):\n        pass\n"
        node = ast.parse(src).body[0]
        self.assertEqual(native_planner._slice_default_expr(node, "alo"), "0")
        self.assertEqual(native_planner._slice_default_expr(node, "ahi"), "len(a)")

    def test_collect_forbidden_literals_extracts_expected(self):
        import tempfile, os
        d = tempfile.mkdtemp()
        p = os.path.join(d, "t.py")
        with open(p, "w") as fh:
            fh.write("def test_x(self):\n    self.assertEqual(str(e), \"bad '123.dd'\")\n")
        fb = native_planner._collect_forbidden_literals(d)
        self.assertIn("123.dd", fb)

    def test_edit_copies_test_expectation_rejects(self):
        forbidden = {"123.dd"}
        edit = {"path": "m.py", "old": "def f(x):\n    pass\n", "new": "def f(x):\n    if x == '123.dd':\n        raise ValueError\n"}
        self.assertTrue(native_planner._edit_copies_test_expectation(edit, forbidden))

    def test_edit_copies_test_expectation_allows_input_side(self):
        forbidden = set()
        edit = {"path": "m.py", "old": "def f(x):\n    pass\n", "new": "def f(x):\n    if x == '.':\n        raise ValueError\n"}
        self.assertFalse(native_planner._edit_copies_test_expectation(edit, forbidden))

    def test_edit_copies_test_expectation_retained_literal_does_not_fire(self):
        forbidden = {"."}
        edit = {"path": "m.py", "old": "def f(x):\n    if x == \".\":\n        return False\n", "new": "def f(x):\n    if x == '.':\n        return False\n"}
        self.assertFalse(native_planner._edit_copies_test_expectation(edit, forbidden))

    def test_edit_copies_test_expectation_new_test_only_literal_fires(self):
        forbidden = {"secret"}
        edit = {"path": "m.py", "old": "def f(x):\n    pass\n", "new": "def f(x):\n    if x == 'secret':\n        raise ValueError\n"}
        self.assertTrue(native_planner._edit_copies_test_expectation(edit, forbidden))


if __name__ == "__main__":
    unittest.main()
