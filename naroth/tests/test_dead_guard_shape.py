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


def _make_repo(code, test):
    temp = tempfile.TemporaryDirectory()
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
    return repo, temp


class TestDeadGuardShape(unittest.TestCase):
    def test_blank_name_fixes_to_falsy_check(self):
        code = (
            "def _clean_pair(module, function):\n"
            "    if not isinstance(module, str) or not isinstance(function, str):\n"
            "        return None\n"
            "    module_text = module.strip()\n"
            "    function_text = function.strip()\n"
            "    if module_text is None or function_text is None:\n"
            "        return None\n"
            "    if \"\\x00\" in module_text or \"\\x00\" in function_text:\n"
            "        return None\n"
            "    return module_text, function_text\n"
        )
        test = (
            "import unittest\n"
            "from calc import _clean_pair\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_blank(self):\n"
            "        self.assertIsNone(_clean_pair('   ', 'fn'))\n"
        )
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc._clean_pair", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "falsy-guard-tightening")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc2 = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)

    def test_boundary_flip_refused_on_dead_guard_shape(self):
        code = (
            "def f(text):\n"
            "    stripped = text.strip()\n"
            "    if stripped is None:\n"
            "        return ''\n"
            "    if len(stripped) > 2 and stripped[0] == stripped[-1]:\n"
            "        return stripped[1:-1]\n"
            "    return stripped\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f('\\\"\\\"'), '')\n"
        )
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        if ctx is not None:
            res = native_planner.plan(
                repo, "calc.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "boundary-flip")

    def test_boundary_flip_fires_normally_without_stripped_string(self):
        code = 'def f(text):\n    if len(text) > 2 and text[0] == text[-1] and text[0] in ("\'", \'"\'):\n        return text[1:-1]\n    return text\n'
        test = 'import unittest\nfrom calc import f\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f(\'""\'), \'\')\n'
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "boundary-flip")


if __name__ == "__main__":
    unittest.main()
