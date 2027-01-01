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


class TestUnreadParamGuard(unittest.TestCase):
    def test_false_case(self):
        code = (
            "def f(stream, *, color: bool, plain: bool = False, env=None):\n"
            "    if color is None:\n"
            "        pass\n"
            "    try:\n"
            "        return bool(stream.isatty())\n"
            "    except Exception:\n"
            "        return False\n"
        )
        # make color unread: remove any read of color. The above doesn't read color. Good.
        code = (
            "def f(stream, *, color: bool, plain: bool = False, env=None):\n"
            "    environment = {} if env is None else env\n"
            "    if \"NO_COLOR\" in environment:\n"
            "        return False\n"
            "    try:\n"
            "        return bool(stream.isatty())\n"
            "    except Exception:\n"
            "        return False\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class Tty:\n"
            "    def isatty(self):\n"
            "        return True\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertIs(f(Tty(), color=False, env={}), False)\n"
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
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "unread-param-guard")
        edit = res["plan"]["edits"][0]
        text = (repo / edit["path"]).read_text(encoding="utf-8")
        text = text.replace(edit["old"], edit["new"], 1)
        (repo / edit["path"]).write_text(text, encoding="utf-8")
        proc2 = subprocess.run(
            ["python3", "-B", "-m", "unittest", "-q"],
            cwd=str(repo), capture_output=True, text=True,
        )
        self.assertEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)

    def test_true_case(self):
        code = (
            "def f(stream, *, color: bool, env=None):\n"
            "    environment = {} if env is None else env\n"
            "    try:\n"
            "        return bool(stream.isatty())\n"
            "    except Exception:\n"
            "        return False\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class Tty:\n"
            "    def isatty(self):\n"
            "        return True\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertIs(f(Tty(), color=True, env={\"NO_COLOR\": \"1\"}), False)\n"
        )
        # This True case: color=True expected False -> guard `if color: return False`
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
        self.assertEqual(res.get("strategy"), "unread-param-guard")

    def test_refusal_param_read(self):
        code = (
            "def f(stream, *, color: bool, env=None):\n"
            "    if color:\n"
            "        pass\n"
            "    try:\n"
            "        return bool(stream.isatty())\n"
            "    except Exception:\n"
            "        return False\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class Tty:\n"
            "    def isatty(self):\n"
            "        return True\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertIs(f(Tty(), color=False, env={}), False)\n"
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
            self.assertNotEqual(res.get("strategy"), "unread-param-guard")

    def test_refusal_two_unreferenced(self):
        code = (
            "def f(stream, *, color: bool, plain: bool = False, env=None):\n"
            "    try:\n"
            "        return bool(stream.isatty())\n"
            "    except Exception:\n"
            "        return False\n"
        )
        test = (
            "import unittest\n"
            "from calc import f\n\n"
            "class Tty:\n"
            "    def isatty(self):\n"
            "        return True\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        self.assertIs(f(Tty(), color=False, plain=False, env={}), False)\n"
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
            self.assertNotEqual(res.get("strategy"), "unread-param-guard")


if __name__ == "__main__":
    unittest.main()
