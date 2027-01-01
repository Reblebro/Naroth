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


class TestRaiseType(unittest.TestCase):
    def _make_repo(self, code, test):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "repo"
        repo.mkdir()
        (repo / "calc.py").write_text(code, encoding="utf-8")
        (repo / "test_calc.py").write_text(test, encoding="utf-8")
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

    def test_type_error_to_value_error(self):
        code = (
            "from pathlib import Path\n"
            "def f(home=None):\n"
            "    if home is None or home == Path('/'):\n"
            "        raise TypeError('HOME must be an absolute directory')\n"
            "    return Path(home) / 'x'\n"
        )
        test = (
            "import unittest\n"
            "from pathlib import Path\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            f(Path('/'))\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "raise-type")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        # message unchanged
        self.assertIn("raise ValueError('HOME must be an absolute directory')", text)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_two_raises_picks_traceback_line(self):
        code = (
            "def f(x):\n"
            "    if x < 0:\n"
            "        raise TypeError('neg')\n"
            "    if x == 0:\n"
            "        raise TypeError('zero')\n"
            "    return x\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            f(0)\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "raise-type")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        # only the second raise (zero) should change
        self.assertIn("raise TypeError('neg')", text)
        self.assertIn("raise ValueError('zero')", text)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_no_clear_path_refuses(self):
        code = (
            "def f(x):\n"
            "    if x < 0:\n"
            "        raise TypeError('neg')\n"
            "    if x == 0:\n"
            "        raise TypeError('zero')\n"
            "    return x\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            f(x)\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        # x is undefined -> test errors; context may or may not parse.
        if ctx is not None:
            res = native_planner.plan(
                repo, "calc.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "raise-type")


if __name__ == "__main__":
    unittest.main()
