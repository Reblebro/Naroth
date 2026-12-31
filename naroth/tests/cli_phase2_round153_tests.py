"""Round 153 tests: target finding from traceback frames."""
from __future__ import annotations

import ast
import unittest

from naroth_cli import native_planner


def _node(src):
    return ast.parse(src).body[0]


class TestRound153TargetFinding(unittest.TestCase):
    def test_deep_frame_chosen_by_line_containment(self):
        deep_node = ast.parse("def deep(x):\n    return x + 1\n").body[0]
        functions = {
            "deep": [{"path": "mod.py", "node": deep_node, "data": {}}],
        }
        context = {
            "target_candidates": [
                {"function": "nonexistent_name", "path": "mod.py", "line": deep_node.lineno},
            ],
            "assertion_calls": [],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertEqual(name, "deep")
        self.assertEqual(reason, "")
        self.assertIsNotNone(target)

    def test_method_target_chosen(self):
        method_node = ast.parse("class C:\n    def m(self, x):\n        return x\n").body[0].body[0]
        functions = {
            "C.m": [{"path": "mod.py", "node": method_node, "data": {}}],
        }
        context = {
            "target_candidates": [
                {"function": "m", "path": "mod.py", "line": method_node.lineno},
            ],
            "assertion_calls": [],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertEqual(name, "C.m")
        self.assertEqual(target["node"], method_node)

    def test_nested_function_target_chosen(self):
        nested_node = ast.parse("def outer():\n    def inner(x):\n        return x\n").body[0].body[0]
        functions = {
            "outer.inner": [{"path": "mod.py", "node": nested_node, "data": {}}],
        }
        context = {
            "target_candidates": [
                {"function": "inner", "path": "mod.py", "line": nested_node.lineno},
            ],
            "assertion_calls": [],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertEqual(name, "outer.inner")
        self.assertIsNotNone(target)

    def test_no_repo_frame_fails_clearly(self):
        node = ast.parse("def f(x):\n    return x\n").body[0]
        functions = {
            "f": [{"path": "mod.py", "node": node, "data": {}}],
        }
        context = {
            "target_candidates": [],
            "assertion_calls": [],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertIsNone(name)
        self.assertIsNone(target)
        self.assertTrue(isinstance(reason, str) and reason)


if __name__ == "__main__":
    unittest.main()
