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


CODE = (
    "def f(items):\n"
    "    cleaned = []\n"
    "    for item in items or []:\n"
    "        cleaned.append(item)\n"
    "    return cleaned\n"
)
TEST_FAILING = (
    "import unittest\n"
    "from calc import f\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_f(self):\n"
    "        self.assertEqual(f(['', 'a']), ['a'])\n"
)


class TestSkipBlank(unittest.TestCase):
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

    def test_fires_and_passes(self):
        repo = self._make_repo(CODE, TEST_FAILING)
        ctx = self._failure_context(repo)
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "skip-blank")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_does_not_fire_without_accumulator(self):
        code = (
            "def f(items):\n"
            "    for item in items or []:\n"
            "        print(item)\n"
            "    return []\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(['', 'a']), ['a'])\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        if ctx is not None:
            res = native_planner.plan(
                repo, "calc.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "skip-blank")




    def test_list_comprehension_shape(self):
        code = (
            "def f(items):\n"
            "    cleaned = [str(item) for item in items if str(item)]\n"
            "    return cleaned\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(['   ', 'a']), ['a'])\n"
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
        self.assertEqual(res.get("strategy"), "skip-blank")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_join_shape(self):
        code = (
            'def f(items):\n'
            '    return " ".join(items)\n'
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(['', 'a']), 'a')\n"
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
        self.assertEqual(res.get("strategy"), "skip-blank")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_no_blank_does_not_change_output(self):
        # When there are no blank entries, the guard must not change output.
        code = (
            "def f(items):\n"
            "    cleaned = [str(item) for item in items if str(item)]\n"
            "    return cleaned\n"
        )
        # No blanks in input -> test passes at baseline; planner should not fire.
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(['a', 'b']), ['a', 'b'])\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        # Baseline passes, so no failing context.
        self.assertIsNone(ctx)




    def test_any_blank_predicate(self):
        code = (
            "def f(items):\n"
            "    if any(str(item) for item in items):\n"
            "        return True\n"
            "    return False\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertFalse(f(['   ']))\n"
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
        self.assertEqual(res.get("strategy"), "skip-blank")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_all_blank_predicate(self):
        code = (
            "def f(items):\n"
            "    if all(str(item) for item in items):\n"
            "        return True\n"
            "    return False\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertFalse(f(['   ']))\n"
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
        self.assertEqual(res.get("strategy"), "skip-blank")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_predicate_real_text_does_not_change(self):
        # All entries are real text: guard must not change the result.
        code = (
            "def f(items):\n"
            "    if any(str(item) for item in items):\n"
            "        return True\n"
            "    return False\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertTrue(f(['a', 'b']))\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        # Baseline passes, so no failing context.
        self.assertIsNone(ctx)


if __name__ == "__main__":
    unittest.main()
