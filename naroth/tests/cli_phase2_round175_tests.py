"""Round 175 tests: variadic signatures supported."""
from __future__ import annotations

import ast
import unittest

from naroth_cli import native_planner


def _node(src):
    return ast.parse(src).body[0]


class TestRound175Variadic(unittest.TestCase):
    def test_vararg_and_kwarg_accepted(self):
        node = _node("def f(x, *args, **kwargs):\n    return x\n")
        params = native_planner._simple_params(node)
        self.assertEqual(params, ["x", "args", "kwargs"])

    def test_kwonly_accepted(self):
        node = _node("def f(x, *, y=1):\n    return x + y\n")
        params = native_planner._simple_params(node)
        self.assertEqual(params, ["x", "y"])

    def test_mix_accepted(self):
        node = _node("def f(a, b=2, *args, c, **kwargs):\n    return a\n")
        params = native_planner._simple_params(node)
        self.assertEqual(params, ["a", "b", "args", "c", "kwargs"])

    def test_posonly_still_rejected(self):
        node = _node("def f(x, /, y):\n    return x + y\n")
        params = native_planner._simple_params(node)
        self.assertIsNone(params)

    def test_simple_still_works(self):
        node = _node("def f(x, y=1):\n    return x + y\n")
        params = native_planner._simple_params(node)
        self.assertEqual(params, ["x", "y"])


if __name__ == "__main__":
    unittest.main()
