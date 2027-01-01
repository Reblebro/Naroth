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


CALC = "def f(item):\n    params = item.get('args', [])\n    noun = \"arguments\"\n    body = f\"takes {len(params)} {noun}\"\n    return body\n"
TEST_FAILING = (
    "import unittest\n"
    "from calc import f\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_f(self):\n"
    "        body = f({'args': ['x']})\n"
    "        self.assertEqual(body, 'takes 1 argument')\n"
)
TEST_PASSING_EXPECTED = "takes 1 argument"


class TestSingularPluralNoun(unittest.TestCase):
    def _make_repo(self, calc, test):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "repo"
        repo.mkdir()
        (repo / "calc.py").write_text(calc, encoding="utf-8")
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

    def test_fires_on_singular_plural(self):
        repo = self._make_repo(CALC, TEST_FAILING)
        ctx = self._failure_context(repo)
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "singular-plural-noun")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_does_not_fire_on_unrelated_strings(self):
        calc = "def f(item):\n    noun = \"foo\"\n    return noun\n"
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(None), 'bar')\n"
        )
        repo = self._make_repo(calc, test)
        ctx = self._failure_context(repo)
        # ctx may be None or refused; if present, plan must not use singular-plural
        if ctx is not None:
            res = native_planner.plan(
                repo, "calc.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "singular-plural-noun")


if __name__ == "__main__":
    unittest.main()
