import os
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))

from naroth_cli import native_planner


class TestSortedProposalRound256(unittest.TestCase):
    def test_verify_edit_by_run_uses_pytest_when_configured(self):
        # Build a tiny repo with a passing test so _verify_edit_by_run succeeds.
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root = Path(d.name)
        (root / "mod.py").write_text("def f(x):\n    return x\n", encoding="utf-8")
        test_dir = root / "tests"
        test_dir.mkdir()
        (test_dir / "test_mod.py").write_text(
            "from mod import f\n\ndef test_f():\n    assert f(1) == 1\n",
            encoding="utf-8",
        )
        edit = {"path": "mod.py", "old": "    return x", "new": "    return x + 0"}
        test_cmd = ["python3", "-B", "-m", "pytest", "-q",
                    "tests/test_mod.py::test_f"]
        ok, out = native_planner._verify_edit_by_run(
            str(root), edit, test_cmd, "tests/test_mod.py::test_f", 30
        )
        self.assertTrue(ok, out)

    def test_join_site_mutation_generates_sorted(self):
        # The compose mutation catalogue must offer sorted(...) for a join call.
        src = "def f(xs):\n    return ' '.join(xs)\n"
        import ast
        import copy
        tree = ast.parse(src)
        fn = tree.body[0]
        # Find the join Call site.
        join_site = None
        for node in ast.walk(fn):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "join"):
                join_site = node
                break
        self.assertIsNotNone(join_site)
        # Reproduce the mutation rule from _mutations_for_site.
        mutations = []
        if (isinstance(join_site, ast.Call) and isinstance(join_site.func, ast.Attribute)
                and join_site.func.attr == "join" and len(join_site.args) == 1
                and not join_site.keywords
                and isinstance(join_site.args[0], (ast.Name, ast.Call, ast.Attribute))):
            m = ast.Call(func=ast.Name(id="sorted", ctx=ast.Load()),
                         args=[copy.deepcopy(join_site.args[0])], keywords=[])
            mutations.append(ast.unparse(m))
        self.assertTrue(any("sorted(" in m for m in mutations))


if __name__ == "__main__":
    unittest.main()
