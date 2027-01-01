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


class TestPassToContinue(unittest.TestCase):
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

    def _plan(self, repo, func="f"):
        ctx = self._failure_context(repo)
        self.assertIsNotNone(ctx)
        return native_planner.plan(
            repo, "Fix " + func, step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )

    def test_pass_to_continue(self):
        code = ("def f(items):\n"
                "    out = []\n"
                "    for x in items:\n"
                "        if x < 0:\n"
                "            pass\n"
                "        out.append(x)\n"
                "    return out\n")
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertEqual(f([1, -2, 3]), [1, 3])\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "pass-to-continue")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_pass_in_except_refused(self):
        code = ("def f(x):\n"
                "    try:\n"
                "        return 1 / x\n"
                "    except ZeroDivisionError:\n"
                "        pass\n"
                "    return 0\n")
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertEqual(f(0), None)\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertNotEqual(res.get("strategy"), "pass-to-continue")

    def test_pass_outside_loop_refused(self):
        code = ("def f(x):\n"
                "    if x < 0:\n"
                "        pass\n"
                "    return x\n")
        test = ("import unittest\nfrom mod import f\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_f(self):\n"
                "        self.assertEqual(f(-1), None)\n")
        repo = self._make_repo(code, test)
        res = self._plan(repo)
        self.assertNotEqual(res.get("strategy"), "pass-to-continue")


if __name__ == "__main__":
    unittest.main()
