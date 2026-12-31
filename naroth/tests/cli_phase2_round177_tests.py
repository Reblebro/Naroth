"""Round 177 tests: walk whole candidate list."""
from __future__ import annotations

import unittest

from naroth_cli import native_planner


class TestRound177Walk(unittest.TestCase):
    def test_plan_signature_accepts_excluded(self):
        import inspect
        sig = inspect.signature(native_planner._plan_impl)
        self.assertIn("excluded_targets", sig.parameters)

    def test_find_target_accepts_excluded(self):
        import inspect
        sig = inspect.signature(native_planner._find_target_from_failure)
        self.assertIn("excluded", sig.parameters)

    def test_find_target_skips_excluded(self):
        src = "def a(x):\n    return x\n\ndef b(x):\n    return x\n"
        import ast
        tree = ast.parse(src)
        functions = {}
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                functions[node.name] = [{"path": "m.py", "node": node, "data": {}}]
        # candidate list contains both; exclude 'a'
        fc = {"target_candidates": [
            {"function": "a", "path": "m.py", "line": 1},
            {"function": "b", "path": "m.py", "line": 3},
        ]}
        name, reason, target = native_planner._find_target_from_failure(functions, fc, excluded={"a"})
        self.assertEqual(name, "b")


if __name__ == "__main__":
    unittest.main()
