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
    return repo, temp


class TestNarrowSliceBound(unittest.TestCase):
    def test_green_case(self):
        code = (
            "_TEST_DIR_NAMES = {\"tests\", \"test\"}\n"
            "def is_test_file(path):\n"
            "    parts = [p.casefold() for p in path.split(\"/\")]\n"
            "    if any(part in _TEST_DIR_NAMES for part in parts[:1]):\n"
            "        return True\n"
            "    return False\n"
        )
        test = (
            "import unittest\n"
            "from mod import is_test_file\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertIs(is_test_file(\"src/tests/foo.py\"), True)\n"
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
            repo, "mod.is_test_file", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "narrow-slice-bound")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc2 = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)

    def test_refusal_non_container(self):
        code = (
            "_TEST_DIR_NAMES = 5\n"
            "def is_test_file(path):\n"
            "    parts = [p.casefold() for p in path.split(\"/\")]\n"
            "    if any(part in _TEST_DIR_NAMES for part in parts[:1]):\n"
            "        return True\n"
            "    return False\n"
        )
        test = (
            "import unittest\n"
            "from mod import is_test_file\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertIs(is_test_file(\"src/tests/foo.py\"), True)\n"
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
                repo, "mod.is_test_file", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "narrow-slice-bound")

    def test_refusal_leftout_not_member(self):
        code = (
            "_TEST_DIR_NAMES = {\"foo\"}\n"
            "def is_test_file(path):\n"
            "    parts = [p.casefold() for p in path.split(\"/\")]\n"
            "    if any(part in _TEST_DIR_NAMES for part in parts[:1]):\n"
            "        return True\n"
            "    return False\n"
        )
        test = (
            "import unittest\n"
            "from mod import is_test_file\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertIs(is_test_file(\"src/tests/foo.py\"), True)\n"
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
                repo, "mod.is_test_file", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "narrow-slice-bound")

    def test_untouched_already_correct(self):
        code = (
            "_TEST_DIR_NAMES = {\"tests\", \"test\"}\n"
            "def is_test_file(path):\n"
            "    parts = [p.casefold() for p in path.split(\"/\")]\n"
            "    if any(part in _TEST_DIR_NAMES for part in parts[:-1]):\n"
            "        return True\n"
            "    return False\n"
        )
        test = (
            "import unittest\n"
            "from mod import is_test_file\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertIs(is_test_file(\"src/tests/foo.py\"), True)\n"
        )
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        # already correct -> test passes; but plan may not be needed. Just ensure no narrow-slice-bound edit.
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        if ctx is not None:
            res = native_planner.plan(
                repo, "mod.is_test_file", step_budget=8, retry_budget=1,
                test_command=["python3", "-m", "unittest", "-q"],
                test_failure_context=ctx,
            )
            self.assertNotEqual(res.get("strategy"), "narrow-slice-bound")


if __name__ == "__main__":
    unittest.main()
