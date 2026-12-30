"""Round 145 tests: target resolution for methods and nested functions."""
from __future__ import annotations

import ast
import unittest

from naroth_cli import native_planner


def _node(src):
    return ast.parse(src).body[0]


class Round145ResolverTests(unittest.TestCase):
    def test_method_target_resolves(self):
        method_node = ast.parse(
            "class PurePath:\n    def with_name(self, name):\n        return name\n"
        ).body[0].body[0]
        functions = {
            "PurePath.with_name": [
                {"path": "cp_pathlib.py", "node": method_node, "data": {}},
            ],
        }
        context = {
            "target_candidates": [
                {"function": "with_name", "path": "cp_pathlib.py", "line": method_node.lineno},
            ],
            "assertion_calls": [],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertEqual(name, "PurePath.with_name")
        self.assertEqual(reason, "")
        self.assertIsNotNone(target)

    def test_nested_function_target_resolves(self):
        nested_node = ast.parse(
            "def outer():\n    def inner(x):\n        return x\n"
        ).body[0].body[0]
        functions = {
            "outer.inner": [
                {"path": "mod.py", "node": nested_node, "data": {}},
            ],
        }
        context = {
            "target_candidates": [
                {"function": "inner", "path": "mod.py", "line": nested_node.lineno},
            ],
            "assertion_calls": [],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertEqual(name, "outer.inner")
        self.assertEqual(reason, "")
        self.assertIsNotNone(target)

    def test_ambiguous_method_refuses(self):
        node_a = ast.parse("class A:\n    def work(self, x):\n        return x\n").body[0].body[0]
        node_b = ast.parse("class B:\n    def work(self, x):\n        return x\n").body[0].body[0]
        functions = {
            "A.work": [{"path": "a.py", "node": node_a, "data": {}}],
            "B.work": [{"path": "b.py", "node": node_b, "data": {}}],
        }
        context = {
            "target_candidates": [],
            "assertion_calls": [{"function": "work", "module_path": None}],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertIsNone(name)
        self.assertIsNone(target)
        self.assertIn("more than", reason)

    def test_top_level_frame_still_resolves(self):
        top_node = ast.parse("def top(x):\n    return x\n").body[0]
        functions = {
            "top": [{"path": "top.py", "node": top_node, "data": {}}],
        }
        context = {
            "target_candidates": [
                {"function": "top", "path": "top.py", "line": top_node.lineno},
            ],
            "assertion_calls": [],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertEqual(name, "top")
        self.assertEqual(reason, "")
        self.assertIsNotNone(target)


if __name__ == "__main__":
    unittest.main()
