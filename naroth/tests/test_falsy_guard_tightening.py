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
    "def f(module, function):\n"
    "    module_text = module.strip()\n"
    "    function_text = function.strip()\n"
    "    if module_text is None or function_text is None:\n"
    "        return None\n"
    "    return module_text, function_text\n"
)
TEST_FAILING = (
    "import unittest\n"
    "from calc import f\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_f(self):\n"
    "        self.assertIsNone(f('   ', 'fn'))\n"
)


class TestFalsyGuardTightening(unittest.TestCase):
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
        self.assertEqual(res.get("strategy"), "falsy-guard-tightening")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_does_not_fire_on_different_name_guard(self):
        code = (
            "def f(module, function):\n"
            "    module_text = module.strip()\n"
            "    function_text = function.strip()\n"
            "    if other is None:\n"
            "        return None\n"
            "    return module_text, function_text\n"
        )
        test = TEST_FAILING
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        if ctx is not None:
            res = native_planner.plan(
                repo, "calc.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "falsy-guard-tightening")

    def test_does_not_fire_on_truthy_guard(self):
        code = (
            "def f(module, function):\n"
            "    module_text = module.strip()\n"
            "    function_text = function.strip()\n"
            "    if module_text is not None:\n"
            "        return None\n"
            "    return module_text, function_text\n"
        )
        test = TEST_FAILING
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        if ctx is not None:
            res = native_planner.plan(
                repo, "calc.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "falsy-guard-tightening")


if __name__ == "__main__":
    unittest.main()
