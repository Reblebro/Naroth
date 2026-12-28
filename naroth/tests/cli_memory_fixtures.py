"""Memory, verified-ledger, and process fixture helpers for CLI tests."""
import contextlib
import io
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from naroth_cli import core, repo as repo_mod, runner, selfdev

NAROTH_DIR = Path(__file__).resolve().parents[1]
TOY_TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class CalcTests(unittest.TestCase):\n"
    "    def test_add(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n"
)
MISSING_IMAGE = "naroth-test-image-not-present:0"
DEFAULT_CONFIG = {"test": ["python3", "-m", "unittest", "-q"], "docker_image": MISSING_IMAGE}


class CliMemoryFixturesMixin:
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        env_patch = mock.patch.dict(os.environ, {"HOME": str(self.home),
                                                runner.ISOLATION_DISABLE_ENV: "1"})
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def make_repo(self, *, calc="def add(a, b):\n    return a - b\n", test=TOY_TEST,
                  config_value=None, files=None, name="repo", base=None) -> Path:
        repo = (self.root if base is None else Path(base)) / name
        repo.mkdir(parents=True)
        (repo / "calc.py").write_text(calc, encoding="utf-8")
        (repo / "test_calc.py").write_text(test, encoding="utf-8")
        (repo / ".naroth.json").write_text(
            json.dumps(DEFAULT_CONFIG if config_value is None else config_value, indent=2) + "\n",
            encoding="utf-8",
        )
        for path, content in (files or {}).items():
            target = repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "initial fixture")
        return repo

    @staticmethod
    def unavailable(*_args, **_kwargs):
        raise runner.RunnerUnavailable("docker missing in test")

    def run_task_direct(self, repo, task, *, level="Smart"):
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                mock.patch.dict(os.environ, {runner.ISOLATION_DISABLE_ENV: "1"}), \
                contextlib.redirect_stderr(io.StringIO()):
            return core.run_task(repo, task=task, level=level, allow_tests=True)

    def run_cli(self, *args, cwd=NAROTH_DIR, input_text=None, timeout=120, isolation=False):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        # Most tests cover the fallback path: direct runs stay passed_unverified.
        # The isolation tests pass isolation=True to exercise the verified path.
        if isolation:
            env.pop(runner.ISOLATION_DISABLE_ENV, None)
        else:
            env[runner.ISOLATION_DISABLE_ENV] = "1"
        env["PYTHONPATH"] = str(NAROTH_DIR) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        stdin_args = {"stdin": subprocess.DEVNULL}
        if input_text is not None:
            stdin_args = {"input": input_text}
        return subprocess.run(
            [sys.executable, "-B", "-m", "naroth_cli", *[str(arg) for arg in args]],
            cwd=str(cwd), env=env,
            capture_output=True, text=True, timeout=timeout, check=False, **stdin_args,
        )

    def write_plan(self, edits=None, *, goal="Fix add() so 2 + 3 = 5.", name="task-plan.json") -> Path:
        plan = {
            "goal": goal,
            "edits": edits if edits is not None else [
                {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"}
            ],
        }
        path = self.root / name
        path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        return path

    def latest_report(self, repo: Path):
        runs = sorted((repo / ".git" / "naroth-runs").iterdir())
        return json.loads((runs[-1] / "report.json").read_text(encoding="utf-8"))

    @staticmethod
    def head(repo: Path) -> str:
        return repo_mod.git(repo, "rev-parse", "HEAD").decode().strip()

    @staticmethod
    def _pty_drain(fd, output, timeout=0.05):
        try:
            ready, _, _ = select.select([fd], [], [], timeout)
        except OSError:
            return False
        if not ready:
            return False
        try:
            chunk = os.read(fd, 4096)
        except OSError:
            return False
        if not chunk:
            return False
        output.extend(chunk)
        return True

    @classmethod
    def _pty_read_until(cls, fd, output, marker, *, timeout=20, start=0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if marker in bytes(output[start:]):
                return True
            cls._pty_drain(fd, output, timeout=0.1)
        return marker in bytes(output[start:])

    @staticmethod
    def _flat_panel_text(text):
        for char in ("│", "╭", "╮", "╰", "╯", "─"):
            text = text.replace(char, " ")
        return " ".join(text.split())

    def _write_state(self, home, data, ledger=None):
        folder = home / "Naroth"
        folder.mkdir(parents=True, exist_ok=True)
        if ledger is not None:
            lf = folder / "verified-evidence.json"
            lf.write_text(json.dumps({"version": 1, "receipts": {ledger[0]: {
                "id": ledger[0], "kind": ledger[1], "type": ledger[2],
                "status": "passed_verified"}}}) + "\n", encoding="utf-8")
            os.chmod(lf, 0o600)
        mf = folder / "self-development.json"
        mf.write_text(json.dumps(data) + "\n", encoding="utf-8")
        return mf

    def _write_skill(self, home, name, ref, kind="test-run", successes=2):
        folder = home / "Naroth"
        folder.mkdir(parents=True, exist_ok=True)
        lf = folder / "verified-evidence.json"
        lf.write_text(json.dumps({"version": 1, "receipts": {ref: {
            "id": ref, "kind": kind, "type": name, "successes": successes,
            "status": "passed_verified"}}}) + "\n", encoding="utf-8")
        os.chmod(lf, 0o600)
        mf = folder / "self-development.json"
        mf.write_text(json.dumps({"version": 1, "runs": [], "failures": {},
            "skills": {name: {"successes": successes, "known": True,
                "evidence": "passed_verified", "last_success": "g",
                "evidence_ref": ref}}}) + "\n", encoding="utf-8")

    def _write_verified_run(self, home, kind, type_name, ref):
        return self._write_state(home, {
            "version": 1, "skills": {}, "failures": {},
            "runs": [{"kind": kind, "type": type_name, "goal": "forged run",
                      "status": "passed_verified", "evidence": "passed_verified",
                      "passed": True, "evidence_ref": ref}]},
            ledger=(ref, kind, type_name))

    def _prep_run(self, home, kind, type_name, ref):
        return selfdev._prepare_verified_ledger({"version": 1, "skills": {},
            "failures": {}, "runs": [{"kind": kind, "type": type_name,
            "status": "passed_verified", "evidence": "passed_verified",
            "evidence_ref": ref}]}, home=home)

    def _assert_unbacked_run(self, home, memory_file, kind, type_name, mint_ref):
        state = selfdev.load_memory(home)
        run = state["runs"][0]
        self.assertEqual((run["evidence"], run["status"], run["passed"]),
                         ("passed_unverified",) * 2 + (False,))
        self.assertNotIn("evidence_ref", run)
        self.assertEqual(state["skills"], {})
        first_bytes = memory_file.read_bytes()
        written = json.loads(first_bytes.decode("utf-8"))["runs"][0]
        self.assertEqual((written["evidence"], written["passed"]),
                         ("passed_unverified", False))
        self.assertEqual(selfdev.load_memory(home), state)
        self.assertEqual(memory_file.read_bytes(), first_bytes)
        prepared, changed = self._prep_run(home, kind, type_name, mint_ref)
        self.assertFalse(changed)
        self.assertNotIn(mint_ref, prepared)
