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


class TestAttemptCap(unittest.TestCase):
    def test_cap_stops_at_limit(self):
        code = "def f(x):\n    return x + 1\n"
        test = "import unittest\nfrom calc import f\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f(2), 100)\n"
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        res = native_planner.plan(
            repo, "calc.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
            attempt_budget=10,
        )
        self.assertEqual(res.get("status"), "no_candidate")
        self.assertEqual(res.get("attempts"), 10)

    def test_refusal_carries_group_counts(self):
        code = "def f(x):\n    return x + 1\n"
        test = "import unittest\nfrom calc import f\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f(2), 100)\n"
        repo, temp = _make_repo(code, test)
        self.addCleanup(temp.cleanup)
        proc = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        res = native_planner.plan(
            repo, "calc.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
            attempt_budget=10,
        )
        summary = res.get("summary", "")
        self.assertIn("attempt cap reached (10 of 10)", summary)
        self.assertIn("order kinds", summary)
        self.assertIn("guard kinds", summary)
        self.assertIn("compose grammar shapes", summary)

    def test_candidate_found_unaffected(self):
        # boundary-flip style repo that plans successfully
        code = (
            "def f(text):\n"
            "    if len(text) > 2 and text[0] == text[-1] and text[0] in (\"'\", '\"'):\n"
            "        return text[1:-1]\n"
            "    return text\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertEqual(f(chr(34)+chr(34)), '')\n"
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
            repo, "calc.f", step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            test_failure_context=ctx,
            attempt_budget=40,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "boundary-flip")


if __name__ == "__main__":
    unittest.main()
