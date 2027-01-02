import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))

from naroth_cli import discovery_context, native_planner


def _extract_function(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            seg = ast.get_source_segment(text, node)
            if seg:
                return seg
    raise AssertionError("function not found: " + name)


def _extract_assignment(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == name:
                    return ast.get_source_segment(text, node)
    raise AssertionError("assignment not found: " + name)


class TestCallArgStringSwapRealFunction(unittest.TestCase):
    def _make_repo(self, code: str, test: str):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "repo"
        repo.mkdir()
        (repo / "calc.py").write_text(code, encoding="utf-8")
        (repo / "test_calc.py").write_text(test, encoding="utf-8")
        (repo / ".naroth.json").write_text(
            json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"]}) + "\n",
            encoding="utf-8",
        )
        import subprocess as _sp
        _sp.run(["git", "init"], cwd=str(repo), check=True, capture_output=True)
        _sp.run(["git", "add", "."], cwd=str(repo), check=True, capture_output=True)
        _sp.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-m", "initial"], cwd=str(repo), check=True, capture_output=True)
        return repo

    def test_discovery_shape(self):
        base = NAROTH_DIR / "naroth_cli" / "discovery_context.py"
        src = _extract_function(base, "_is_test_path")
        # lone defect: _test.py -> _tests.py
        defect = src.replace('base.endswith("_test.py")', 'base.endswith("_tests.py")')
        self.assertNotEqual(defect, src)
        code = defect + "\n"
        test = (
            "import unittest\n"
            "from calc import _is_test_path\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_is_test_path_recognizes_test_suffix(self):\n"
            "        self.assertTrue(_is_test_path('foo_test.py'))\n"
        )
        repo = self._make_repo(code, test)
        tc = ["python3", "-B", "-m", "unittest", "-q"]
        proc = subprocess.run(tc, cwd=str(repo), capture_output=True, text=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc._is_test_path", step_budget=8, retry_budget=1,
            test_command=tc, test_failure_context=ctx, plan_deadline=300,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "call-arg-string-swap")
        edits = (res.get("plan") or {}).get("edits") or []
        self.assertEqual(len(edits), 1)
        old = edits[0]["old"]
        new = edits[0]["new"]
        self.assertEqual(new, old.replace('endswith("_tests.py")', 'endswith("_test.py")'))

    def test_selfdev_shape(self):
        base = NAROTH_DIR / "naroth_cli" / "selfdev_receipt.py"
        const = _extract_assignment(base, "PROTECTED_BASENAMES")
        func = _extract_function(base, "_protected_change_path")
        defect_func = func.replace('name.endswith("_tests.py")', 'name.endswith("_test.py")')
        self.assertNotEqual(defect_func, func)
        code = const + "\n\n" + defect_func + "\n"
        test = (
            "import unittest\n"
            "from calc import _protected_change_path\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_protected_change_path_flags_tests_suffix(self):\n"
            "        self.assertTrue(_protected_change_path('foo_tests.py'))\n"
        )
        repo = self._make_repo(code, test)
        tc = ["python3", "-B", "-m", "unittest", "-q"]
        proc = subprocess.run(tc, cwd=str(repo), capture_output=True, text=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc._protected_change_path", step_budget=8, retry_budget=1,
            test_command=tc, test_failure_context=ctx, plan_deadline=300,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "call-arg-string-swap")
        edits = (res.get("plan") or {}).get("edits") or []
        self.assertEqual(len(edits), 1)
        old = edits[0]["old"]
        new = edits[0]["new"]
        self.assertEqual(new, old.replace('endswith("_test.py")', 'endswith("_tests.py")'))


if __name__ == "__main__":
    unittest.main()
