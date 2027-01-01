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


class TestStrayReturn(unittest.TestCase):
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
        repo_mod = __import__("naroth_cli.repo", fromlist=["git"]).git
        repo_mod(repo, "init")
        repo_mod(repo, "add", ".")
        repo_mod(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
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

    def _run(self, code, test):
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "mod.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        return repo, res

    def test_stray_return_removed(self):
        code = (
            "def f(path, raw, mode):\n"
            "    parent = path.parent\n"
            "    if parent is None:\n"
            "        raise ValueError('bad')\n"
            "    fd, tmp = make(path)\n"
            "    return\n"
            "    try:\n"
            "        write(tmp, raw)\n"
            "        replace(tmp, path)\n"
            "    finally:\n"
            "        cleanup(tmp)\n"
        )
        test = (
            "import unittest\n"
            "from pathlib import Path\n"
            "from mod import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        f(Path('/tmp'), b'new', 0o644)\n"
        )
        repo, res = self._run(code, test)
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "stray-return")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        # the stray return line is gone
        self.assertNotIn("    return\n", text)

    def test_return_none_refuses(self):
        code = (
            "def f(x):\n"
            "    if x < 0:\n"
            "        return None\n"
            "    return x + 1\n"
        )
        test = (
            "import unittest\n"
            "from mod import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(-1), 0)\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        if ctx is not None:
            res = native_planner.plan(
                repo, "mod.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "stray-return")

    def test_bare_return_in_except_refuses(self):
        code = (
            "def f(x):\n"
            "    try:\n"
            "        return x + 1\n"
            "    except Exception:\n"
            "        return\n"
            "    return x\n"
        )
        test = (
            "import unittest\n"
            "from mod import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(1), 2)\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        if ctx is not None:
            res = native_planner.plan(
                repo, "mod.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "stray-return")

    def test_two_bare_returns_refuse(self):
        code = (
            "def f(x):\n"
            "    if x < 0:\n"
            "        return\n"
            "    if x == 0:\n"
            "        return\n"
            "    return x + 1\n"
        )
        test = (
            "import unittest\n"
            "from mod import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(-1), 0)\n"
        )
        repo = self._make_repo(code, test)
        ctx = self._failure_context(repo)
        if ctx is not None:
            res = native_planner.plan(
                repo, "mod.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "stray-return")


if __name__ == "__main__":
    unittest.main()