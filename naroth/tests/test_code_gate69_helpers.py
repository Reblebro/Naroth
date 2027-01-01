import ast
import unittest
import code_gate69


HELPER_SOURCE = (
    "def helper(x):\n"
    "    return x + 1\n"
    "def f(x):\n"
    "    y = helper(x)\n"
    "    return y\n"
)


class TestCodeGate69Helpers(unittest.TestCase):
    def _parse(self, source):
        tree = ast.parse(source)
        return tree.body[0]

    def test_bounded_helper_validates_and_cases_pass(self):
        tree = ast.parse(HELPER_SOURCE)
        f = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "f"][0]
        helper = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "helper"][0]
        helpers = {"helper": helper}
        self.assertTrue(code_gate69.validate_function(
            f, "f", ["x"], set(), helpers=helpers,
        ))
        self.assertTrue(code_gate69.verify_function(
            "def f(x):\n    y = helper(x)\n    return y\n",
            "f", ["x"], [((2,), 3), ((5,), 6)],
            helpers=helpers,
        ))

    def test_helper_with_forbidden_body_refused(self):
        bad = (
            "def helper(x):\n"
            "    import os\n"
            "    return os.system(x)\n"
            "def f(x):\n"
            "    return helper(x)\n"
        )
        tree = ast.parse(bad)
        f = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "f"][0]
        helper = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "helper"][0]
        helpers = {"helper": helper}
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                f, "f", ["x"], set(), helpers=helpers,
            )

    def test_helper_cycle_refused(self):
        cyc = (
            "def a(x):\n"
            "    return b(x)\n"
            "def b(x):\n"
            "    return a(x)\n"
            "def f(x):\n"
            "    return a(x)\n"
        )
        tree = ast.parse(cyc)
        f = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "f"][0]
        a = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "a"][0]
        b = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "b"][0]
        helpers = {"a": a, "b": b}
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                f, "f", ["x"], set(), helpers=helpers,
            )


if __name__ == "__main__":
    unittest.main()
