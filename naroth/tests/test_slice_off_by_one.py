import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))

from naroth_cli import discovery_context, native_planner, repo as repo_mod


class TestSliceOffByOne(unittest.TestCase):
    def _make_repo(self, code, test):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "repo"
        repo.mkdir()
        (repo / "mod.py").write_text(code, encoding="utf-8")
        (repo / "test_mod.py").write_text(test, encoding="utf-8")
        (repo / ".naroth.json").write_text(
            json.dumps({"test": ["python3", "-m", "unittest", "-q"]}) + "\n",
            encoding="utf-8",
        )
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "initial")
        return repo

    def _failure_context(self, repo):
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        return discovery_context.parse_failing_test_context(
            proc.stdout + proc.stderr, str(repo)
        )

    def _plan(self, repo):
        ctx = self._failure_context(repo)
        self.assertIsNotNone(ctx)
        return native_planner.plan(
            repo, "mod.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )

    def test_slice_removed(self):
        code = ("def f(text):\n"
                "    entries = []\n"
                "    for path, section in _split(text)[:-1]:\n"
                "        entries.append(path)\n"
                "    return entries\n"
                "def _split(t):\n"
                "    return [('a', 'x'), ('b', 'y')]\n")
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertEqual(f('x'), ['a', 'b'])\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "slice-off-by-one")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_one_slice_refused(self):
        code = ("def f(items):\n"
                "    out = []\n"
                "    for x in items[1:]:\n"
                "        out.append(x)\n"
                "    return out\n")
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertEqual(f([1, 2, 3]), [1, 2, 3])\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertNotEqual(res.get("strategy"), "slice-off-by-one")

    def test_two_slices_refused(self):
        code = ("def f(text):\n"
                "    entries = []\n"
                "    for a in _split(text)[:-1]:\n"
                "        entries.append(a)\n"
                "    for b in _split(text)[:-1]:\n"
                "        entries.append(b)\n"
                "    return entries\n"
                "def _split(t):\n"
                "    return [1, 2]\n")
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertEqual(f('x'), [1, 2, 1, 2])\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertNotEqual(res.get("strategy"), "slice-off-by-one")

    def test_unit_neg_one(self):
        import ast
        # unary minus form
        src = "def f(x):\n    for i in x[:-1]:\n        pass\n"
        tree = ast.parse(src)
        fn = tree.body[0]
        loops = [n for n in ast.walk(fn) if isinstance(n, ast.For)]
        self.assertEqual(len(loops), 1)


if __name__ == "__main__":
    unittest.main()