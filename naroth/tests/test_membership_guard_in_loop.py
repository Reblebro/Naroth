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
    "def _path_text(item):\n"
    "    if isinstance(item, str):\n"
    "        return item\n"
    "    return str(item)\n\n"
    "def f(level, paths):\n"
    "    if isinstance(paths, str):\n"
    "        paths = [paths]\n"
    "    cleaned = []\n"
    "    for item in paths or []:\n"
    "        text = _path_text(item)\n"
    "        if text:\n"
    "            cleaned.append(text)\n"
    "    return ', '.join(cleaned)\n"
)
TEST_FAILING = (
    "import unittest\n"
    "from calc import f\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_f(self):\n"
    "        self.assertEqual(f('Smart', ['a.py', 'a.py']), 'a.py')\n"
)


class TestMembershipGuardInLoop(unittest.TestCase):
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
        self.assertEqual(res.get("strategy"), "missing-guard")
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
            "    out = []\n"
            "    for item in items or []:\n"
            "        if item:\n"
            "            out.append(item)\n"
            "    return out\n"
        )
        # remove accumulator by not having a list built in loop? Use a function with no accumulator name matched.
        code2 = (
            "def f(items):\n"
            "    result = 0\n"
            "    for item in items or []:\n"
            "        if item:\n"
            "            result = result + item\n"
            "    return result\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f([1, 1]), 1)\n"
        )
        repo = self._make_repo(code2, test)
        ctx = self._failure_context(repo)
        if ctx is not None:
            res = native_planner.plan(
                repo, "calc.f", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "missing-guard")


if __name__ == "__main__":
    unittest.main()
