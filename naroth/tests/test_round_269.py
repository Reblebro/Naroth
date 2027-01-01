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


class TestRound269(unittest.TestCase):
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

    def test_and_to_or_refused_weak_patch(self):
        code = "def f(a, b):\n    return a and b\n"
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertTrue(f(True, False))\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertEqual(res.get("status"), "refused", res.get("summary"))
        self.assertEqual(res.get("strategy"), "weak_patch")

    def test_dropped_condition_refused_weak_patch(self):
        code = "def f(a, b):\n    return a and b\n"
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertTrue(f(False, True))\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertEqual(res.get("status"), "refused", res.get("summary"))
        self.assertEqual(res.get("strategy"), "weak_patch")

    def test_argument_order_passes(self):
        code = ("import re\n\n"
                "def f(value):\n"
                "    for unit, pattern in ((\"functions\", r\"\\bfunctions?\\b\"),):\n"
                "        if (re.search(value, r\"\\b(?:how many|count|number of)\\b\")\n"
                "                and re.search(pattern, value)):\n"
                "            return unit\n"
                "    return None\n")
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertEqual(f(\"how many functions\"), \"functions\")\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "argument-order")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_three_sibling_calls_refused(self):
        code = ("def g(a, b):\n"
                "    return a and b\n\n"
                "def f(value):\n"
                "    if (g(value, \"a\") and g(\"b\", value)\n"
                "            and g(value, \"c\")):\n"
                "        return True\n"
                "    return False\n")
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertFalse(f(\"abc\"))\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertNotEqual(res.get("strategy"), "argument-order")

    def test_weak_patch_reason_unit(self):
        self.assertIsNotNone(native_planner._weak_patch_reason("a and b", "a or b"))
        self.assertIsNotNone(native_planner._weak_patch_reason("a and b", "b"))


if __name__ == "__main__":
    unittest.main()