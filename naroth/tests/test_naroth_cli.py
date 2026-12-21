"""Tests for the Naroth local coding CLI, including a real toy-repository smoke test."""
from __future__ import annotations

import ast
import base64
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import pty
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from naroth_cli import chat, config, core, full_access, levels, native_planner, presenter, repo as repo_mod, repo_answers, runner, selfdev, session_resume, talk, theme, undo_journal, voice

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
EXPECTED_CLI_TEST_COUNT = 408
_DOC_LOADER_POINTER = "(test count: see the loader)"
_DOC_TEST_COUNT_POINTER = re.compile(
    r"\(\s*test\s+count\s*:[^)\n]*\)|\btest\s+count\s*:[^)\n]*", re.I,
)
_DOC_NUMERIC_TOTAL = re.compile(
    r"\(\d+\s+CLI tests total\)|\btest\s+count\s*:\s*\d+", re.I,
)


def _doc_pointer_names_loader(found: str) -> bool:
    value = found.strip()
    if value.startswith("(") and value.endswith(")"):
        value = value[1:-1]
    value = " ".join(value.replace(":", " : ").split()).casefold()
    return value == "test count : see the loader"


def _doc_cli_test_count_problem(doc_text: str, loader_count: int, expected_count: int):
    if loader_count != expected_count:
        return (
            f"test loader count {loader_count} does not match the checked count "
            f"{expected_count}; update EXPECTED_CLI_TEST_COUNT when adding or removing CLI tests"
        )
    pointer_count = 0
    for line_number, line in enumerate(doc_text.splitlines(), 1):
        numeric = _DOC_NUMERIC_TOTAL.search(line)
        if numeric:
            return (
                f"line {line_number}: doc still contains a numeric CLI test count: "
                f"{numeric.group(0)}"
            )
        for match in _DOC_TEST_COUNT_POINTER.finditer(line):
            pointer_count += 1
            found = match.group(0)
            if not _doc_pointer_names_loader(found):
                return (
                    f"line {line_number}: test count pointer must name the loader; "
                    f"found: {found}"
                )
    if pointer_count == 0:
        return "doc has no test count pointer that names the loader"
    return None


def _reset_sigint_in_child() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)


class NarothCliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        env_patch = mock.patch.dict(os.environ, {"HOME": str(self.home)})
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

    def run_cli(self, *args, cwd=NAROTH_DIR, input_text=None, timeout=120):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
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

    @staticmethod
    def unavailable(*_args, **_kwargs):
        raise runner.RunnerUnavailable("docker missing in test")

    def run_task_direct(self, repo, task, *, level="Smart"):
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            return core.run_task(repo, task=task, level=level, allow_tests=True)

    def test_real_cli_smoke_makes_edit_runs_test_records_diff_and_keeps_original(self):
        repo = self.make_repo()
        plan = self.write_plan()
        before_entries = sorted(path.name for path in self.root.iterdir())
        before_head = self.head(repo)
        before_calc = (repo / "calc.py").read_text(encoding="utf-8")

        proc = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests", "--json")

        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["format"], "naroth-coding-cli-v1")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["planner"]["kind"], "explicit-edit-plan")
        self.assertIsNone(report["planner"]["model"])
        self.assertFalse(report["native_naroth_coding_model"])
        tests = report["tests"]
        self.assertEqual(tests["baseline"]["status"], "failed")
        self.assertEqual(tests["after"]["status"], "passed_unverified")
        self.assertEqual(tests["runner"], "direct-unsandboxed")
        self.assertTrue(report["all_after_tests_passed"])
        self.assertIn("WARNING", proc.stderr)
        self.assertIn("WITHOUT a sandbox", proc.stderr)
        self.assertIn("unittest", proc.stderr)
        self.assertIn("WITHOUT a sandbox", tests["warning"])
        self.assertIn("-    return a - b", report["diff"])
        self.assertIn("+    return a + b", report["diff"])
        self.assertEqual(report["changed_files"], ["calc.py"])
        artifacts = report["artifacts"]
        self.assertEqual(Path(artifacts["before_patch"]).read_text(encoding="utf-8"), "")
        self.assertEqual(Path(artifacts["changes_patch"]).read_text(encoding="utf-8"), report["diff"])
        self.assertEqual(Path(artifacts["after_patch"]).read_text(encoding="utf-8"), report["diff"])
        self.assertEqual(json.loads(Path(artifacts["report"]).read_text(encoding="utf-8")), report)
        # The recorded patch is real: Git accepts it against the target checkout.
        repo_mod.git(repo, "apply", "--check", str(artifacts["changes_patch"]))

        work = Path(report["work_copy"])
        self.assertIn("return a + b", (work / "calc.py").read_text(encoding="utf-8"))
        branch = repo_mod.git(work, "branch", "--show-current").decode().strip()
        self.assertEqual(branch, report["work_branch"])
        self.assertTrue(branch.startswith("naroth/"))
        self.assertEqual(repo_mod.git(work, "remote").decode().strip(), "")
        self.assertEqual(len(repo_mod.git(work, "log", "--oneline").decode().splitlines()), 1)
        self.assertTrue(Path(report["run_dir"]).is_relative_to(repo / ".git"))

        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before_calc)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(len(repo_mod.git(repo, "log", "--oneline").decode().splitlines()), 1)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), before_entries)

    def test_human_output_shows_diff_and_warning(self):
        repo = self.make_repo()
        plan = self.write_plan()
        proc = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("diff:", proc.stdout)
        self.assertIn("-    return a - b", proc.stdout)
        self.assertIn("+    return a + b", proc.stdout)
        self.assertIn("baseline=failed after=passed_unverified",
                      self._flat_panel_text(proc.stdout))
        self.assertIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertIn("OMNIVARETH", proc.stdout)
        self.assertIn("level: Smart", proc.stdout)
        self.assertNotIn("\x1b[", proc.stdout)
        self.assertIn("WARNING", proc.stderr)

    def test_cli_skips_tests_without_flag_and_returns_exit_3(self):
        repo = self.make_repo()
        plan = self.write_plan()

        proc = self.run_cli("run", "--repo", repo, "--task-file", plan, "--json")

        self.assertEqual(proc.returncode, 3, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "tests_not_run")
        self.assertEqual(report["tests"]["runner"], "skipped")
        self.assertEqual(report["tests"]["baseline"]["status"], "not_run")
        self.assertEqual(report["tests"]["after"]["status"], "not_run")
        self.assertIsNone(report["tests"]["warning"])
        self.assertIn("--allow-tests", report["tests"]["reason"])
        self.assertIn("tests not run", proc.stderr)
        self.assertIn("+    return a + b", report["diff"])
        self.assertEqual(Path(report["artifacts"]["changes_patch"]).read_text(encoding="utf-8"), report["diff"])
        self.assertFalse(Path(report["run_dir"], "baseline-tests.txt").exists())
        self.assertFalse(Path(report["run_dir"], "after-tests.txt").exists())

    def test_self_test_subcommand(self):
        proc = self.run_cli("self-test")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("NAROTH SELF-TEST PASSED", proc.stdout)

    def test_doc_setup_commands_work_in_fresh_home(self):
        doc = (NAROTH_DIR.parent / "collaboration" / "laptop-coding-cli.md").read_text(encoding="utf-8")
        mkdir_at = doc.find('mkdir -p "$HOME/.local/bin"')
        link_at = doc.find("ln -sfn /path/to/Naroth/bin/naroth")
        self.assertGreaterEqual(mkdir_at, 0)
        self.assertGreater(link_at, mkdir_at)
        blocks = re.findall(r"```bash\n(.*?)```", doc, re.S)
        install_block = next(block for block in blocks if "ln -sfn" in block)
        sample_block = next(block for block in blocks if "naroth-sample" in block and "git init" in block)
        repo_root = str(NAROTH_DIR.parent)
        install_script = install_block.replace("/path/to/Naroth", repo_root)
        sample_script = sample_block.replace("/path/to/Naroth", repo_root)
        with tempfile.TemporaryDirectory() as home:
            env = os.environ.copy()
            env["HOME"] = home
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            install = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", install_script],
                cwd=repo_root, env=env, capture_output=True, text=True, timeout=60, check=False,
            )
            self.assertEqual(install.returncode, 0, install.stdout + install.stderr)
            self.assertTrue((Path(home) / ".local/bin/naroth").is_symlink())
            self.assertTrue((Path(home) / ".local/bin/Naroth").is_symlink())
            self.assertIn('export PATH="$HOME/.local/bin:$PATH"',
                          (Path(home) / ".bashrc").read_text(encoding="utf-8"))
            env["PATH"] = str(Path(home) / ".local/bin") + os.pathsep + env.get("PATH", "")
            sample = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", sample_script],
                cwd=home, env=env, capture_output=True, text=True, timeout=60, check=False,
            )
            self.assertEqual(sample.returncode, 0, sample.stdout + sample.stderr)
            sample_repo = Path(home) / "naroth-sample"
            self.assertTrue((sample_repo / "calc.py").is_file())
            self.assertTrue((sample_repo / "task.json").is_file())
            run = subprocess.run(
                ["naroth", "run", "--repo", str(sample_repo),
                 "--task-file", str(sample_repo / "task.json"),
                 "--allow-tests", "--level", "Smart"],
                cwd=home, env=env, capture_output=True, text=True, timeout=120, check=False,
            )
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("result: PASSED_UNVERIFIED", run.stdout)
            self.assertIn("return a - b", (sample_repo / "calc.py").read_text(encoding="utf-8"))

    def test_direct_flag_warning_and_pass_with_docker_unavailable(self):
        repo = self.make_repo()
        plan = self.write_plan()
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            report = core.run_task(repo, task_file=plan, allow_tests=True)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["tests"]["runner"], "direct-unsandboxed")
        self.assertEqual(report["tests"]["sandbox"], "none")
        self.assertEqual(report["tests"]["baseline"]["status"], "failed")
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        warning = report["tests"]["warning"]
        self.assertIn("WARNING", warning)
        self.assertIn("WITHOUT a sandbox", warning)
        self.assertIn("python3 -m unittest -q", warning)
        self.assertIn("WARNING", err.getvalue())
        self.assertIn("WITHOUT a sandbox", err.getvalue())

    def test_skip_without_flag_and_docker_unavailable_in_process(self):
        repo = self.make_repo()
        plan = self.write_plan()
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            report = core.run_task(repo, task_file=plan, allow_tests=False)
        self.assertEqual(report["status"], "tests_not_run")
        self.assertEqual(report["exit_code"], core.EXIT_TESTS_NOT_RUN)
        self.assertEqual(report["tests"]["runner"], "skipped")
        self.assertIsNone(report["tests"]["warning"])
        self.assertIn("tests not run", err.getvalue())
        self.assertEqual(report["tests"]["baseline"]["status"], "not_run")
        self.assertEqual(report["tests"]["after"]["status"], "not_run")

    def test_failing_after_test_stops_and_reports_failure(self):
        repo = self.make_repo()
        plan = self.write_plan([{"path": "calc.py", "old": "    return a - b\n", "new": "    return a * b\n"}])
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(repo, task_file=plan, allow_tests=True)
        self.assertEqual(report["status"], "tests_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["tests"]["baseline"]["status"], "failed")
        self.assertEqual(report["tests"]["after"]["status"], "failed")
        self.assertFalse(report["all_after_tests_passed"])
        self.assertIn("a * b", report["diff"])
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertIn("return a * b", (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), "def add(a, b):\n    return a - b\n")
        self.assertEqual(len(repo_mod.git(repo, "log", "--oneline").decode().splitlines()), 1)

    def test_plan_rejections_are_honest_and_do_not_edit(self):
        cases = [
            ("old text missing", [{"path": "calc.py", "old": "not present", "new": "x"}]),
            ("protected config", [{"path": ".naroth.json", "old": "test", "new": "x"}]),
            ("protected secret path", [{"path": ".env", "old": "x", "new": "y"}]),
            ("outside path", [{"path": "../outside.py", "old": "x", "new": "y"}]),
            ("untracked file", [{"path": "notes.txt", "old": "x", "new": "y"}]),
        ]
        for label, edits in cases:
            with self.subTest(label=label):
                name = "repo-" + label.replace(" ", "-")
                repo = self.make_repo(name=name)
                if label == "untracked file":
                    (repo / "notes.txt").write_text("x\n", encoding="utf-8")
                plan = self.write_plan(edits, name="plan-" + name + ".json")
                with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                        contextlib.redirect_stderr(io.StringIO()):
                    report = core.run_task(repo, task_file=plan, allow_tests=True)
                self.assertEqual(report["status"], "task_rejected")
                self.assertEqual(report["exit_code"], 1)
                self.assertEqual(report["changed_files"], [])
                self.assertEqual(report["diff"], "")
                self.assertEqual(report["tests"]["baseline"]["status"], "not_run")
                self.assertEqual(report["tests"]["after"]["status"], "not_run")
                self.assertFalse(Path(report["run_dir"], "baseline-tests.txt").exists())
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"),
                                 "def add(a, b):\n    return a - b\n")

    def test_no_change_plan_reports_no_patch(self):
        repo = self.make_repo()
        plan = self.write_plan([{"path": "calc.py", "old": "    return a - b\n", "new": "    return a - b\n"}])
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(repo, task_file=plan, allow_tests=True)
        self.assertEqual(report["status"], "no_patch")
        self.assertEqual(report["exit_code"], 1)
        self.assertIn("no_patch", report["error"])
        self.assertEqual(report["diff"], "")

    def test_tree_snapshot_includes_ignored_created_files(self):
        repo = self.make_repo(files={".gitignore": "*.log\n"})
        work = self.root / "snapshot-work"
        repo_mod.snapshot(repo, work)
        (work / "new.log").write_text("created by a task\n", encoding="utf-8")
        tree = core._tree_snapshot(work, self.root, "snapshot")
        names = repo_mod.git(work, "diff", "--name-only", "HEAD", tree, "--").decode().splitlines()
        self.assertEqual(names, ["new.log"])

    def test_dirty_worktree_is_preserved_and_patch_is_scoped(self):
        repo = self.make_repo(files={"notes.txt": "old\n"})
        (repo / "notes.txt").write_text("new\n", encoding="utf-8")
        (repo / "scratch.txt").write_text("scratch\n", encoding="utf-8")
        before_head = self.head(repo)
        plan = self.write_plan()
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(repo, task_file=plan, allow_tests=True)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertTrue(report["original_dirty"])
        self.assertEqual(report["dirty_overlay"]["tracked_changed"], 1)
        self.assertEqual(report["dirty_overlay"]["untracked_copied"], 1)
        before_patch = Path(report["artifacts"]["before_patch"]).read_text(encoding="utf-8")
        changes_patch = Path(report["artifacts"]["changes_patch"]).read_text(encoding="utf-8")
        after_patch = Path(report["artifacts"]["after_patch"]).read_text(encoding="utf-8")
        self.assertIn("notes.txt", before_patch)
        self.assertIn("scratch.txt", before_patch)
        self.assertIn("calc.py", changes_patch)
        self.assertNotIn("notes.txt", changes_patch)
        self.assertNotIn("scratch.txt", changes_patch)
        self.assertIn("calc.py", after_patch)
        self.assertIn("notes.txt", after_patch)
        self.assertIn("scratch.txt", after_patch)
        self.assertEqual(report["changed_files"], ["calc.py"])
        repo_mod.git(repo, "apply", "--check", str(report["artifacts"]["changes_patch"]))
        work = Path(report["work_copy"])
        self.assertEqual((work / "notes.txt").read_text(encoding="utf-8"), "new\n")
        self.assertEqual((work / "scratch.txt").read_text(encoding="utf-8"), "scratch\n")
        self.assertIn("return a + b", (work / "calc.py").read_text(encoding="utf-8"))
        # The owner's checkout keeps its dirty files and original calc.py, with no new commit.
        self.assertEqual((repo / "notes.txt").read_text(encoding="utf-8"), "new\n")
        self.assertEqual((repo / "scratch.txt").read_text(encoding="utf-8"), "scratch\n")
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(len(repo_mod.git(repo, "log", "--oneline").decode().splitlines()), 1)

    def test_real_cli_native_free_text_task_example_makes_real_edit(self):
        repo = self.make_repo()
        before_calc = (repo / "calc.py").read_text(encoding="utf-8")
        before_head = self.head(repo)
        proc = self.run_cli("run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
                            "--allow-tests", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["kind"], "native-naroth-planner")
        self.assertTrue(report["planner"]["native_naroth"])
        self.assertTrue(report["native_naroth_coding_model"])
        self.assertEqual(report["planner"]["status"], "applied")
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["modules"], ["project_structure", "code_gate69", "synthesis65"])
        self.assertEqual(report["planner"]["evidence"]["task_examples"], 1)
        self.assertEqual(report["planner"]["evidence"]["repository_examples"], 1)
        self.assertGreaterEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["tests"]["baseline"]["status"], "failed")
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        self.assertIn("-    return a - b", report["diff"])
        self.assertIn("+    return a + b", report["diff"])
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before_calc)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
        self.assertEqual(Path(report["artifacts"]["task"]).name, "task.txt")
        saved = json.loads(Path(report["artifacts"]["report"]).read_text(encoding="utf-8"))
        self.assertEqual(saved["planner"]["kind"], "native-naroth-planner")
        self.assertNotIn("oll" + "ama", json.dumps(saved).lower())
        self.assertNotIn("114" + "34", json.dumps(saved))

    def test_real_cli_native_free_text_uses_repository_assertions(self):
        repo = self.make_repo()
        proc = self.run_cli("run", "--repo", repo, "--task", "Fix add() so it adds its arguments.",
                            "--allow-tests", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertGreaterEqual(report["planner"]["evidence"]["repository_examples"], 1)
        self.assertIn("return a + b", (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"))

    def test_real_cli_native_free_text_symbolic65_list_function(self):
        calc = "def total(values):\n    return 0\n"
        test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class TotalTests(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([1, 2, 3, 4]), 6)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="list-repo")
        proc = self.run_cli(
            "run", "--repo", repo, "--task",
            "Fix total(values) so it returns the sum of even integers in values.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["kind"], "native-naroth-planner")
        self.assertEqual(report["planner"]["strategy"], "symbolic65-list")
        self.assertEqual(report["planner"]["evidence"]["description"], "sum even integers in values.")
        self.assertTrue(report["planner"]["evidence"]["verified"])
        self.assertIn("x % 2 == 0", report["diff"])
        self.assertIn("sum(xdata)", report["diff"])
        self.assertIn("return 0", (repo / "calc.py").read_text(encoding="utf-8"))

    def test_real_cli_native_free_text_refuses_unsupported_with_task_file_hint(self):
        repo = self.make_repo()
        proc = self.run_cli("run", "--repo", repo, "--task", "Add a web server with routes and a database.",
                            "--allow-tests", "--json")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["planner"]["kind"], "native-naroth-planner")
        self.assertEqual(report["planner"]["status"], "unsupported")
        self.assertIn("cannot plan this task", report["error"])
        self.assertIn("--task-file", report["error"])
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertEqual(report["tests"]["baseline"]["status"], "not_run")
        self.assertEqual(report["tests"]["after"]["status"], "not_run")
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), "def add(a, b):\n    return a - b\n")
        self.assertIn("planner", proc.stderr)

    def test_removed_model_option_and_help_has_no_external_references(self):
        repo = self.make_repo()
        proc = self.run_cli("run", "--repo", repo, "--task", "Fix add().", "--mo" + "del", "unused")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("unrecognized arguments", proc.stderr)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())
        help_proc = self.run_cli("run", "--help")
        self.assertEqual(help_proc.returncode, 0, help_proc.stderr)
        self.assertNotIn("--mo" + "del", help_proc.stdout)
        self.assertNotIn("oll" + "ama", help_proc.stdout.lower())
        self.assertNotIn("114" + "34", help_proc.stdout)
        self.assertNotIn("http://", help_proc.stdout.lower())
        self.assertIn("deterministic native", help_proc.stdout)
        self.assertIn("planner", help_proc.stdout)

    def test_self_test_toy_repo_helper_is_real(self):
        repo, plan = __import__("naroth_cli.selftest", fromlist=["_make_toy_repo"])._make_toy_repo(self.root)
        self.assertEqual(plan["edits"][0]["path"], "calc.py")
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual(len(repo_mod.git(repo, "status", "--porcelain").decode()), 0)

    def test_runner_selection_prefers_docker_and_direct_needs_flag(self):
        digest = "sha256:" + "a" * 64
        with mock.patch.object(runner, "docker_image_id", return_value=digest):
            selected = runner.choose_runner(False, "python:3.12-slim")
            self.assertEqual(selected["name"], "docker")
            self.assertEqual(selected["sandbox"], "docker")
            self.assertEqual(selected["docker"]["image_id"], digest)
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable):
            skipped = runner.choose_runner(False, "python:3.12-slim")
            self.assertEqual(skipped["name"], "skipped")
            self.assertIn("--allow-tests", skipped["reason"])
            direct = runner.choose_runner(True, "python:3.12-slim")
            self.assertEqual(direct["name"], "direct-unsandboxed")
            self.assertEqual(direct["sandbox"], "none")

    def test_docker_command_is_hardened_and_uses_local_digest(self):
        docker = "/usr/bin/docker"
        image_id = "sha256:" + "b" * 64
        work = self.root / "work"
        work.mkdir()
        command = runner.build_docker_command(docker, "naroth-test-abc-baseline", image_id, work,
                                              ["python3", "-m", "unittest", "-q"])
        self.assertEqual(command[0], docker)
        self.assertEqual(command[1], "run")
        for flag in ("--rm", "--read-only", "--ipc", "none"):
            self.assertIn(flag, command)
        self.assertEqual(command[command.index("--pull") + 1], "never")
        self.assertEqual(command[command.index("--network") + 1], "none")
        self.assertEqual(command[command.index("--cap-drop") + 1], "ALL")
        self.assertEqual(command[command.index("--security-opt") + 1], "no-new-privileges")
        mount = command[command.index("--mount") + 1]
        self.assertEqual(mount, f"type=bind,source={work.resolve()},target=/work,readonly")
        self.assertEqual(command[command.index("--user") + 1], "65534:65534")
        self.assertEqual(command[-len(["python3", "-m", "unittest", "-q"]):],
                         ["python3", "-m", "unittest", "-q"])
        self.assertEqual(command[-len(["python3", "-m", "unittest", "-q"]) - 1], image_id)
        with self.assertRaises(runner.RunnerUnavailable):
            runner.build_docker_command(docker, "naroth-test-abc-baseline", image_id, self.root / "a,b",
                                        ["python3"])

    def test_docker_image_inspect_never_pulls(self):
        image_id = "sha256:" + "c" * 64
        proc = SimpleNamespace(returncode=0, stdout=image_id + "\n", stderr="")
        with mock.patch.object(runner.shutil, "which", return_value="/usr/bin/docker"), \
                mock.patch.object(runner.subprocess, "run", return_value=proc) as run:
            self.assertEqual(runner.docker_image_id("python:3.12-slim"), image_id)
        args = run.call_args.args[0]
        self.assertEqual(args[:3], ["/usr/bin/docker", "image", "inspect"])
        self.assertIn("--format", args)
        self.assertIn("python:3.12-slim", args)
        self.assertNotIn("pull", args)
        failed = SimpleNamespace(returncode=1, stdout="", stderr="Error: No such image: python:3.12-slim\n")
        with mock.patch.object(runner.shutil, "which", return_value="/usr/bin/docker"), \
                mock.patch.object(runner.subprocess, "run", return_value=failed):
            with self.assertRaises(runner.RunnerUnavailable) as caught:
                runner.docker_image_id("python:3.12-slim")
        self.assertIn("no pull attempted", str(caught.exception))

    def test_level_order_max_capitalization_and_help(self):
        self.assertEqual(levels.LEVEL_NAMES, ("Simple", "Smart", "Super", "Ultra", "MAX"))
        self.assertEqual(tuple(levels.LEVEL_SPECS), levels.LEVEL_NAMES)
        self.assertEqual(levels.DEFAULT_LEVEL, "Smart")
        self.assertEqual(levels.get_level("MAX").name, "MAX")
        with self.assertRaises(config.CliError):
            levels.get_level("max")
        with self.assertRaises(config.CliError):
            levels.get_level("Max")
        proc = self.run_cli("run", "--help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("{Simple,Smart,Super,Ultra,MAX}", proc.stdout)
        self.assertNotIn("Max", proc.stdout)
        for flag in ("--level", "--full-access", "--root", "--apply-patch", "--plain", "--color"):
            self.assertIn(flag, proc.stdout)

    def test_level_budgets_are_real_monotonic_and_max_is_largest(self):
        specs = [levels.get_level(name) for name in levels.LEVEL_NAMES]
        fields = ("edit_budget", "round_budget", "retry_budget", "default_timeout", "timeout_cap")
        for field in fields:
            values = [getattr(spec, field) for spec in specs]
            self.assertEqual(values, sorted(values), field)
            self.assertEqual(len(values), len(set(values)), field)
        self.assertEqual(specs[-1].edit_budget, config.MAX_EDITS)
        self.assertEqual(specs[-1].round_budget, 80)
        self.assertEqual(specs[-1].timeout_cap, 900)
        self.assertTrue(specs[-1].animation)
        self.assertTrue(all(not spec.animation for spec in specs[:-1]))
        self.assertLess(levels.get_level("Ultra").timeout_cap, levels.get_level("MAX").timeout_cap)
        self.assertEqual([spec.effects for spec in specs], ["quiet", "quiet", "accent", "strong", "full"])
        self.assertEqual(levels.resolve_budgets("MAX")["test_timeout"], 480)
        self.assertEqual(levels.resolve_budgets("Smart")["test_timeout"], 120)
        with self.assertRaises(config.CliError):
            levels.resolve_budgets("Simple", test_timeout=61)
        with self.assertRaises(config.CliError):
            levels.resolve_budgets("Ultra", test_timeout=601)
        with self.assertRaises(config.CliError):
            levels.resolve_budgets("Simple", rounds=5)
        with self.assertRaises(config.CliError):
            levels.resolve_budgets("MAX", rounds=81)

    def test_real_cli_level_edit_budget_and_timeout_cap(self):
        repo = self.make_repo(files={"multi.txt": "a\nb\nc\nd\n"})
        edits = [{"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"}]
        edits += [{"path": "multi.txt", "old": letter + "\n", "new": letter.upper() + "\n"} for letter in "abcd"]
        plan = self.write_plan(edits)
        simple = self.run_cli("run", "--repo", repo, "--task-file", plan, "--level", "Simple", "--allow-tests", "--json")
        self.assertEqual(simple.returncode, 1)
        self.assertIn("1 to 4 edits", simple.stderr)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        smart = self.run_cli("run", "--repo", repo, "--task-file", plan, "--level", "Smart", "--allow-tests", "--json")
        self.assertEqual(smart.returncode, 0, smart.stderr)
        report = json.loads(smart.stdout)
        self.assertEqual(report["level"], "Smart")
        self.assertEqual(report["level_budgets"]["edit_budget"], 8)
        self.assertIn("multi.txt", report["changed_files"])
        self.assertEqual((Path(report["work_copy"]) / "multi.txt").read_text(encoding="utf-8"), "A\nB\nC\nD\n")
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), "def add(a, b):\n    return a - b\n")
        ultra = self.run_cli("run", "--repo", repo, "--task-file", plan, "--level", "Ultra",
                             "--test-timeout", "601", "--allow-tests", "--json")
        self.assertEqual(ultra.returncode, 1)
        self.assertIn("1 to 600", ultra.stderr)
        rounds = self.run_cli("run", "--repo", repo, "--task", "Fix add().", "--level", "Simple",
                              "--rounds", "5", "--json")
        self.assertEqual(rounds.returncode, 1)
        self.assertIn("1 to 4", rounds.stderr)
        full = self.run_cli("run", "--repo", repo, "--task-file", plan, "--level", "MAX",
                            "--test-timeout", "900", "--allow-tests", "--json")
        self.assertEqual(full.returncode, 0, full.stderr)
        full_report = json.loads(full.stdout)
        self.assertEqual(full_report["level"], "MAX")
        self.assertEqual(full_report["level_budgets"]["test_timeout"], 900)
        self.assertEqual(full_report["level_budgets"]["round_budget"], 80)
        self.assertEqual(full_report["level_budgets"]["step_budget"], 80)
        self.assertEqual(full_report["level_budgets"]["retry_budget"], 5)
        self.assertEqual(full_report["level_budgets"]["applies"]["free_text_native_planner"],
                         ["step_budget", "retry_budget"])

    def test_native_planner_fallback_retry_budget_changes_real_attempts(self):
        calc = "def add(a, b):\n    return 0\n"
        test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class Smoke(unittest.TestCase):\n"
            "    def test_zero(self):\n"
            "        self.assertEqual(add(0, 0), 0)\n"
        )
        simple_repo = self.make_repo(calc=calc, test=test, name="simple-retry-repo")
        smart_repo = self.make_repo(calc=calc, test=test, name="smart-retry-repo")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            simple = core.run_task(simple_repo, task="Make add return the sum of a and b.",
                                   level="Simple", allow_tests=True)
            smart = core.run_task(smart_repo, task="Make add return the sum of a and b.",
                                  level="Smart", allow_tests=True)
        self.assertEqual(simple["status"], "planner_failed")
        self.assertEqual(simple["planner"]["attempts"], 1)
        self.assertEqual(simple["planner"]["retry_budget"], 0)
        self.assertIn("--task-file", simple["error"])
        self.assertEqual(simple["changed_files"], [])
        self.assertEqual(smart["status"], "passed_unverified")
        self.assertEqual(smart["planner"]["attempts"], 2)
        self.assertEqual(smart["planner"]["retry_budget"], 1)
        self.assertEqual(smart["planner"]["strategy"], "keyword-operator")
        self.assertEqual(smart["planner"]["evidence"]["expression"], "a + b")
        self.assertEqual(smart["changed_files"], ["calc.py"])
        self.assertEqual(smart["tests"]["after"]["status"], "passed_unverified")
        self.assertIn("return a + b", (Path(smart["work_copy"]) / "calc.py").read_text(encoding="utf-8"))

    def test_chat_real_cli_runs_task_default_repo_help_level_and_exit(self):
        repo = self.make_repo()
        resolved = repo.resolve()
        before = (repo / "calc.py").read_text(encoding="utf-8")
        script = "\n".join([
            "/repo",
            "/help",
            "/level",
            "/level MAX",
            "/level max",
            "/level Ultra",
            "Fix add() so 2 + 3 = 5.",
            "/level",
            "/exit",
        ]) + "\n"

        proc = self.run_cli("--allow-tests", "--plain", cwd=repo, input_text=script)

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("\x1b[", proc.stdout)
        self.assertIn("OMNIVARETH", proc.stdout)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {resolved}", proc.stdout)
        self.assertIn("OMNIVARETH [Smart] > ", proc.stdout)
        self.assertIn(f"repo: {resolved}", proc.stdout)
        for command in ("/repo [PATH]", "/level [NAME]", "/help", "/exit",
                        "Simple, Smart, Super, Ultra, MAX"):
            self.assertIn(command, proc.stdout)
        self.assertIn("invalid level: max", proc.stdout)
        self.assertNotIn("OMNIVARETH [max] > ", proc.stdout)
        self.assertIn("OMNIVARETH [MAX] > ", proc.stdout)
        self.assertIn("#" * 64, proc.stdout)
        self.assertIn("OMNIVARETH [Ultra] > ", proc.stdout)
        self.assertIn("=" * 64, proc.stdout)
        self.assertIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertIn("baseline=failed after=passed_unverified",
                      self._flat_panel_text(proc.stdout))
        self.assertIn("+    return a + b", proc.stdout)
        self.assertIn("+++ b/calc.py", proc.stdout)
        self.assertIn("full access: off (default limited)", proc.stdout)
        self.assertIn("naroth: goodbye.", proc.stdout)
        self.assertNotIn("full access: enabled", proc.stdout)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

        report = self.latest_report(repo)
        self.assertEqual(report["level"], "Ultra")
        self.assertEqual(report["goal"], "Fix add() so 2 + 3 = 5.")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertIn("return a + b", report["diff"])
        self.assertFalse(report["full_access"]["enabled"])
        self.assertFalse(report["full_access"]["root_requested"])
        self.assertFalse(report["full_access"]["run_as_root"])
        self.assertFalse(report["apply"]["requested"])

    def test_chat_startup_repo_max_level_and_repo_switch_inside_chat(self):
        repo_a = self.make_repo(name="repo-a")
        repo_b = self.make_repo(name="repo-b")
        resolved_a = repo_a.resolve()
        resolved_b = repo_b.resolve()
        script = "\n".join([
            "/repo",
            f"/repo {repo_b}",
            "Fix add() so 2 + 3 = 5.",
            "/exit",
        ]) + "\n"

        proc = self.run_cli("--repo", repo_a, "--level", "MAX", "--allow-tests", "--plain",
                            cwd=self.root, input_text=script)

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(f"Omnivareth chat | level: MAX | repo: {resolved_a}", proc.stdout)
        self.assertIn("#" * 64, proc.stdout)
        self.assertIn("OMNIVARETH [MAX] > ", proc.stdout)
        self.assertIn(f"repo: {resolved_a}", proc.stdout)
        self.assertIn(f"repo: {resolved_b}", proc.stdout)
        self.assertIn(f"repo: {resolved_b}", proc.stdout.split("running task", 1)[1])
        self.assertIn("level: MAX", proc.stdout)
        self.assertIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertFalse((repo_a / ".git" / "naroth-runs").exists())
        report = self.latest_report(repo_b)
        self.assertEqual(report["repo"], str(resolved_b))
        self.assertEqual(report["level"], "MAX")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertFalse(report["full_access"]["enabled"])
        self.assertFalse(report["full_access"]["root_requested"])
        self.assertFalse(report["apply"]["requested"])

    def test_chat_level_banners_caps_switch_back_and_invalid_refusal(self):
        script = "\n".join([
            "/level",
            "/level MAX",
            "/level",
            "/level max",
            "/level",
            "/level Ultra",
            "/level",
            "/level Simple",
            "/level Super",
            "/level",
            "/exit",
        ]) + "\n"

        proc = self.run_cli("--plain", cwd=self.root, input_text=script)

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.count("#" * 64), 1)
        self.assertEqual(proc.stdout.count("=" * 64), 1)
        self.assertIn("###", proc.stdout)
        self.assertIn("level: Smart", proc.stdout)
        self.assertIn("level: MAX", proc.stdout)
        self.assertIn("level: Ultra", proc.stdout)
        self.assertIn("level: Simple", proc.stdout)
        self.assertIn("level: Super", proc.stdout)
        self.assertIn("invalid level: max", proc.stdout)
        self.assertEqual(proc.stdout.count("OMNIVARETH [MAX] > "), 4)
        self.assertIn("OMNIVARETH [Ultra] > ", proc.stdout)
        self.assertIn("OMNIVARETH [Simple] > ", proc.stdout)
        self.assertIn("OMNIVARETH [Super] > ", proc.stdout)
        self.assertNotIn("OMNIVARETH [max] > ", proc.stdout)
        self.assertNotIn("OMNIVARETH [Max] > ", proc.stdout)

        ultra = self.run_cli("--level", "Ultra", "--plain", cwd=self.root,
                             input_text="/level\n/exit\n")
        self.assertEqual(ultra.returncode, 0, ultra.stderr)
        self.assertIn("level: Ultra", ultra.stdout)
        self.assertIn("=" * 64, ultra.stdout)
        self.assertIn("###", ultra.stdout)
        self.assertNotIn("#" * 64, ultra.stdout)
        self.assertIn("OMNIVARETH [Ultra] > ", ultra.stdout)
        self.assertNotIn(".-~~~-.", ultra.stdout)

        bad = self.run_cli("--level", "max", "--plain", cwd=self.root, input_text="/exit\n")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("invalid choice: 'max'", bad.stderr)

    def test_chat_help_exit_no_repo_invalid_repo_and_repo_set(self):
        repo = self.make_repo()
        resolved = repo.resolve()
        script = "\n".join([
            "/repo",
            "Fix add() so 2 + 3 = 5.",
            "/repo /does/not/exist",
            "/repo",
            f"/repo {repo}",
            "/repo",
            "/exit",
        ]) + "\n"

        no_repo_cwd = self.root / "no-repo-cwd"
        no_repo_cwd.mkdir()
        proc = self.run_cli("--plain", cwd=no_repo_cwd, input_text=script)

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("repo: (none; use /repo <path>)", proc.stdout)
        self.assertIn("repo: (none)", proc.stdout)
        self.assertNotIn("no target repository", proc.stdout)
        flat = self._flat_panel_text(proc.stdout)
        self.assertIn(str(self.home.resolve()), flat)
        self.assertIn("which repo should i use", flat.lower())
        self.assertIn("/repo <path>", flat.lower())
        self.assertNotIn("running task", proc.stdout)
        self.assertNotIn("planner_failed", proc.stdout)
        self.assertIn("naroth: invalid repo:", proc.stdout)
        self.assertIn(f"repo: {resolved}", proc.stdout)
        self.assertEqual(proc.stdout.count(f"repo: {resolved}"), 2)
        self.assertIn("naroth: goodbye.", proc.stdout)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

        missing = self.root / "missing-repo"
        bad = self.run_cli("--repo", missing, "--plain", cwd=self.root, input_text="/exit\n")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("naroth: error:", bad.stderr)
        self.assertIn("repository path is not accessible", bad.stderr)

    def test_chat_invalid_repo_nul_symlink_loop_and_nosuchuser_keep_chat_open(self):
        repo = self.make_repo()
        resolved = repo.resolve()
        loop_a = self.root / "loop-a"
        loop_b = self.root / "loop-b"
        os.symlink(loop_a, loop_b)
        os.symlink(loop_b, loop_a)
        cases = [
            ("nul", "bad\0path"),
            ("symlink-loop", str(loop_a)),
            ("nosuchuser", "~naroth_no_such_user_xyz"),
        ]
        for label, bad_path in cases:
            with self.subTest(label=label):
                with self.assertRaises(config.CliError):
                    core.resolve_repo(bad_path)
                script = f"/repo {bad_path}\n/repo\n/exit\n"
                proc = self.run_cli("--plain", cwd=repo, input_text=script)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertNotIn("Traceback", proc.stdout)
                self.assertIn("naroth: invalid repo:", proc.stdout)
                self.assertIn(f"repo: {resolved}", proc.stdout)
                self.assertIn("naroth: goodbye.", proc.stdout)

    def test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open(self):
        pid_file = self.root / "ctrl-c-child.pid"
        test_script = (
            "import subprocess, sys, time\n"
            "from pathlib import Path\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            f"Path({str(pid_file)!r}).write_text(str(child.pid), encoding='utf-8')\n"
            "time.sleep(60)\n"
        )
        repo = self.make_repo(
            test=test_script,
            config_value={"test": ["python3", "test_calc.py"], "docker_image": MISSING_IMAGE},
            name="ctrl-c-repo",
        )
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(NAROTH_DIR) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        pid, master_fd = pty.fork()
        if pid == 0:
            try:
                _reset_sigint_in_child()
                os.chdir(repo)
                os.execvpe(
                    sys.executable,
                    [sys.executable, "-B", "-m", "naroth_cli", "--plain", "--allow-tests",
                     "--repo", str(repo)],
                    env,
                )
            except BaseException:
                os._exit(127)
        output = bytearray()
        child_pid = None
        try:
            self.assertTrue(
                self._pty_read_until(master_fd, output, b"OMNIVARETH [Smart] > ", timeout=20),
                output.decode("utf-8", "replace"),
            )
            os.write(master_fd, b"Fix add() so 2 + 3 = 5.\n")
            deadline = time.monotonic() + 20
            while not pid_file.exists() and time.monotonic() < deadline:
                self._pty_drain(master_fd, output, timeout=0.05)
                time.sleep(0.02)
            self.assertTrue(pid_file.exists(), output.decode("utf-8", "replace"))
            child_pid = int(pid_file.read_text(encoding="utf-8").strip())
            os.kill(child_pid, 0)
            start = len(output)
            os.write(master_fd, b"\x03")
            self.assertTrue(
                self._pty_read_until(master_fd, output, b"task interrupted; chat is still open.",
                                     timeout=20, start=start),
                output.decode("utf-8", "replace"),
            )
            self.assertTrue(
                self._pty_read_until(master_fd, output, b"OMNIVARETH [Smart] > ",
                                     timeout=20, start=start),
                output.decode("utf-8", "replace"),
            )
            deadline = time.monotonic() + 10
            gone = False
            while time.monotonic() < deadline:
                try:
                    os.kill(child_pid, 0)
                except ProcessLookupError:
                    gone = True
                    break
                self._pty_drain(master_fd, output, timeout=0.05)
                time.sleep(0.05)
            self.assertTrue(gone, f"test child {child_pid} is still alive")
            os.write(master_fd, b"/exit\n")
            status = None
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                self._pty_drain(master_fd, output, timeout=0.05)
                done_pid, status = os.waitpid(pid, os.WNOHANG)
                if done_pid == pid:
                    break
                time.sleep(0.02)
            else:
                os.kill(pid, signal.SIGKILL)
                _, status = os.waitpid(pid, 0)
                self.fail("chat did not exit after /exit: " + output.decode("utf-8", "replace"))
            self.assertTrue(os.WIFEXITED(status), output.decode("utf-8", "replace"))
            self.assertEqual(os.WEXITSTATUS(status), 0, output.decode("utf-8", "replace"))
            text = output.decode("utf-8", "replace")
            self.assertIn("naroth: goodbye.", text)
            self.assertNotIn("Traceback", text)
        finally:
            try:
                os.close(master_fd)
            except OSError:
                pass
            try:
                done_pid, _ = os.waitpid(pid, os.WNOHANG)
                if done_pid == 0:
                    os.kill(pid, signal.SIGKILL)
                    os.waitpid(pid, 0)
            except (ChildProcessError, ProcessLookupError, OSError):
                pass
            if child_pid is not None:
                try:
                    os.kill(child_pid, signal.SIGKILL)
                except OSError:
                    pass

    def test_chat_ctrl_c_ctrl_d_eof_and_clean_close(self):
        eof = self.run_cli("--plain", cwd=self.root, input_text="")
        self.assertEqual(eof.returncode, 0, eof.stderr)
        self.assertIn("chat closed.", eof.stdout)
        self.assertNotIn("Traceback", eof.stderr)

        repo = self.make_repo()
        events = iter([KeyboardInterrupt(), EOFError()])

        stream = io.StringIO()

        def fake_input(prompt):
            stream.write(prompt)
            item = next(events)
            if isinstance(item, BaseException):
                raise item
            return item

        err = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True, stream=stream,
                                   err=err, input_fn=fake_input)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        self.assertIn("naroth: interrupted. Type /exit or press Ctrl+D to leave.", out)
        self.assertIn("chat closed.", out)
        self.assertIn("OMNIVARETH [Smart] > ", out)
        self.assertNotIn("Traceback", out + err.getvalue())

    def test_chat_defaults_keep_optional_flags_off(self):
        repo = self.make_repo()
        inputs = iter(["Fix add() so 2 + 3 = 5.", "/quit"])
        captured = {}

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            captured["repo"] = repo_arg
            captured.update(kwargs)
            return self._sample_report()

        stream = io.StringIO()
        err = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True, stream=stream,
                                   err=err, input_fn=fake_input, run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(captured["repo"], repo)
        self.assertEqual(captured["task"], "Fix add() so 2 + 3 = 5.")
        self.assertEqual(captured["level"], "Smart")
        self.assertFalse(captured["allow_tests"])
        self.assertFalse(captured["full_access"])
        self.assertFalse(captured["root"])
        self.assertFalse(captured["apply_patch"])
        self.assertIn("running task at level Smart", stream.getvalue())
        self.assertIn("naroth: goodbye.", stream.getvalue())

    def test_chat_launchers_both_names_help_and_chat_alias(self):
        bin_dir = NAROTH_DIR.parent / "bin"
        for name in ("naroth", "Naroth"):
            with self.subTest(launcher=name):
                proc = subprocess.run(
                    [str(bin_dir / name), "--plain"], cwd=str(self.root),
                    input="/level\n/exit\n", capture_output=True, text=True, timeout=30,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("OMNIVARETH", proc.stdout)
                self.assertIn("Omnivareth chat | level: Smart", proc.stdout)
                self.assertIn("OMNIVARETH [Smart] > ", proc.stdout)
                self.assertIn("level: Smart", proc.stdout)
                self.assertIn("naroth: goodbye.", proc.stdout)
                self.assertNotIn("Traceback", proc.stderr)

        help_proc = self.run_cli("--help")
        self.assertEqual(help_proc.returncode, 0, help_proc.stderr)
        self.assertIn("chat", help_proc.stdout)
        self.assertIn("--repo", help_proc.stdout)
        self.assertIn("--level", help_proc.stdout)
        self.assertIn("Simple, Smart, Super, Ultra, MAX", " ".join(help_proc.stdout.split()))

        alias = self.run_cli("chat", "--level", "Ultra", "--plain", cwd=self.root,
                             input_text="/level\n/exit\n")
        self.assertEqual(alias.returncode, 0, alias.stderr)
        self.assertIn("level: Ultra", alias.stdout)
        self.assertIn("=" * 64, alias.stdout)
        self.assertIn("OMNIVARETH [Ultra] > ", alias.stdout)

    def test_chat_level_voices_greetings_and_small_talk(self):
        prompts = ["Hello :3", "hi", "thanks", "who are you", "what can you do"]
        greetings = {}
        for level in levels.LEVEL_NAMES:
            expected = [voice.reply(prompt, level) for prompt in prompts]
            self.assertTrue(all(expected))
            script = "\n".join(prompts + ["/exit"]) + "\n"
            proc = self.run_cli("--level", level, "--plain", cwd=self.root, input_text=script)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("planner_failed", proc.stdout)
            self.assertNotIn("running task", proc.stdout)
            self.assertNotIn("no target repository", proc.stdout)
            self.assertNotIn("\x1b[", proc.stdout)
            self.assertIn("NAROTH // " + level, proc.stdout)
            flat = self._flat_panel_text(proc.stdout)
            for reply in expected:
                self.assertIn(reply, flat)
                self.assertNotIn("\n", reply)
                self.assertTrue("/help" in reply.lower() or "task" in reply.lower())
            greetings[level] = expected[0]
            if level == "MAX":
                for reply in expected:
                    self.assertIn("MAX", reply)
                    self.assertNotIn("max", reply)
                    self.assertEqual(reply, reply.upper())
        self.assertEqual(len(set(greetings.values())), 5)
        self.assertNotIn("\n", voice.reply("Hello :3", "Simple"))

    def test_chat_level_switch_changes_voice(self):
        script = "\n".join([
            "/level Simple", "Hello :3",
            "/level Smart", "Hello :3",
            "/level Super", "Hello :3",
            "/level Ultra", "Hello :3",
            "/level MAX", "Hello :3",
            "/exit",
        ]) + "\n"
        proc = self.run_cli("--plain", cwd=self.root, input_text=script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("planner_failed", proc.stdout)
        self.assertNotIn("running task", proc.stdout)
        self.assertNotIn("\x1b[", proc.stdout)
        flat = self._flat_panel_text(proc.stdout)
        positions = []
        for level in levels.LEVEL_NAMES:
            reply = voice.reply("Hello :3", level)
            self.assertIn(reply, flat)
            positions.append(flat.index(reply))
            self.assertIn("level: " + level, proc.stdout)
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(set(positions)), 5)
        max_reply = voice.reply("Hello :3", "MAX")
        self.assertIn("MAX", max_reply)
        self.assertNotIn("max", max_reply)
        self.assertEqual(max_reply, max_reply.upper())
        self.assertIn("NAROTH // MAX", proc.stdout)

    def test_chat_small_talk_never_calls_task_runner(self):
        prompts = iter(["Hello :3", "hi", "thanks", "who are you", "what can you do", "/exit"])

        def fake_input(_prompt):
            return next(prompts)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("small talk must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(level="Smart", plain=True, stream=stream,
                                   input_fn=fake_input, run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in ("Hello :3", "hi", "thanks", "who are you", "what can you do"):
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("planner_failed", out)

    def test_chat_capability_questions_get_voice_and_never_call_task_runner(self):
        prompts = [
            "what can you do",
            "what are your capabilities",
            "what are your current capabilities",
            "help me understand what you do",
        ]
        for level in levels.LEVEL_NAMES:
            for prompt in prompts:
                with self.subTest(level=level, prompt=prompt):
                    self.assertEqual(voice.classify_small_talk(prompt), "capability")
                    reply = voice.reply(prompt, level)
                    self.assertTrue(reply)
                    if level == "MAX":
                        self.assertIn("MAX", reply)
                        self.assertNotIn("max", reply)
                        self.assertEqual(reply, reply.upper())
        inputs = iter(prompts + ["/exit"])

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("capability questions must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(level="Smart", plain=True, stream=stream,
                                   input_fn=fake_input, run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)

        proc = self.run_cli("--level", "MAX", "--plain", cwd=self.root,
                            input_text="What are your current capabilities\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("running task", proc.stdout)
        self.assertNotIn("planner_failed", proc.stdout)
        self.assertIn(voice.reply("what are your current capabilities", "MAX"),
                      self._flat_panel_text(proc.stdout))

    def test_chat_capability_questions_accept_naroth_suffix_at_all_levels(self):
        prompts = [
            "what can you do naroth",
            "what do you do naroth",
            "what can you currently do naroth",
            "what can you do for me naroth",
            "what can naroth do naroth",
            "what can i do naroth",
            "what are your capabilities naroth",
            "what are your current capabilities naroth",
            "what are your skills naroth",
            "what are your features naroth",
            "what is naroth's capabilities naroth",
            "how can you help naroth",
            "how can you help me naroth",
            "how do you work naroth",
            "what is this naroth",
            "help me understand what you do naroth",
            "help me understand what naroth can do naroth",
            "help me understand your capabilities naroth",
            "tell me what you do naroth",
            "tell me what naroth can do naroth",
        ]
        for prompt in prompts:
            self.assertEqual(voice.classify_small_talk(prompt), "capability", prompt)
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                repo = self.make_repo(name="capability-suffix-" + level.lower())
                script = "\n".join(prompts + ["/exit"]) + "\n"
                proc = self.run_cli(
                    "--repo", repo, "--level", level, "--plain", input_text=script,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("running task", proc.stdout)
                self.assertNotIn("planner_failed", proc.stdout)
                self.assertNotIn("no target repository", proc.stdout)
                flat = self._flat_panel_text(proc.stdout)
                for prompt in prompts:
                    reply = voice.reply(prompt, level)
                    self.assertTrue(reply)
                    self.assertIn(reply, flat)
                    if level == "MAX":
                        self.assertIn("MAX", reply)
                        self.assertNotIn("max", reply)
                        self.assertEqual(reply, reply.upper())
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_chat_saved_level_resumes_default_smart_and_max_caps(self):
        state_path = self.home / ".naroth" / "state.json"
        self.assertEqual(chat.user_state_path(), state_path)

        fresh = self.run_cli("--plain", cwd=self.root, input_text="/level\n/exit\n")
        self.assertEqual(fresh.returncode, 0, fresh.stderr)
        self.assertIn("Omnivareth chat | level: Smart |", fresh.stdout)
        self.assertIn("OMNIVARETH [Smart] > ", fresh.stdout)
        self.assertIn("level: Smart", fresh.stdout)
        self.assertFalse(state_path.exists())

        changed = self.run_cli("--plain", cwd=self.root,
                               input_text="/level MAX\n/exit\n")
        self.assertEqual(changed.returncode, 0, changed.stderr)
        self.assertIn("OMNIVARETH [MAX] > ", changed.stdout)
        self.assertTrue(state_path.is_file())
        saved = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(saved.get("level"), "MAX")
        self.assertEqual(saved["level"], saved["level"].upper())
        self.assertNotIn("max", saved["level"])

        resumed = self.run_cli("--plain", cwd=self.root, input_text="/level\n/exit\n")
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertIn("Omnivareth chat | level: MAX |", resumed.stdout)
        self.assertIn("OMNIVARETH [MAX] > ", resumed.stdout)
        self.assertIn("#" * 64, resumed.stdout)
        self.assertIn("level: MAX", resumed.stdout)

        refused = self.run_cli("--plain", cwd=self.root,
                               input_text="/level max\n/level\n/exit\n")
        self.assertEqual(refused.returncode, 0, refused.stderr)
        self.assertIn("invalid level: max", refused.stdout)
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["level"], "MAX")

        explicit = self.run_cli("--level", "Ultra", "--plain", cwd=self.root,
                                input_text="/exit\n")
        self.assertEqual(explicit.returncode, 0, explicit.stderr)
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["level"], "Ultra")
        resumed_ultra = self.run_cli("--plain", cwd=self.root, input_text="/level\n/exit\n")
        self.assertEqual(resumed_ultra.returncode, 0, resumed_ultra.stderr)
        self.assertIn("Omnivareth chat | level: Ultra |", resumed_ultra.stdout)
        self.assertIn("OMNIVARETH [Ultra] > ", resumed_ultra.stdout)

    def test_chat_auto_scan_zero_repos_replies_in_voice_and_never_runs(self):
        empty_cwd = self.root / "empty-cwd"
        empty_cwd.mkdir()
        (self.home / "code").mkdir()
        script = "\n".join([
            "help me",
            "Bruh",
            "what is going on?",
            "random words here",
            "Fix add() so 2 + 3 = 5.",
            "/exit",
        ]) + "\n"
        proc = self.run_cli("--level", "MAX", "--allow-tests", "--plain", cwd=empty_cwd,
                            input_text=script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        out = proc.stdout
        self.assertIn("Omnivareth chat | level: MAX | repo: (none; use /repo <path>)", out)
        self.assertIn("REPO (none)", out)
        self.assertIn("STATE needs-repo", out)
        self.assertNotIn("no target repository", out)
        self.assertNotIn("no target repository", proc.stderr)
        flat = self._flat_panel_text(out)
        for prompt in ("help me", "Bruh", "what is going on?", "random words here"):
            reply = voice.reply(prompt, "MAX")
            self.assertTrue(reply)
            self.assertEqual(reply, reply.upper())
            self.assertIn("MAX", reply)
            self.assertNotIn("max", reply)
            self.assertIn(reply, flat)
        home_real = str(self.home.resolve())
        code_real = str((self.home / "code").resolve())
        missing = voice.no_repo_reply([home_real, code_real], "MAX")
        self.assertIn(missing, flat)
        self.assertIn(home_real, flat)
        self.assertIn(code_real, flat)
        self.assertIn("which repo path should max use", missing.lower())
        self.assertIn("/repo", missing.lower())
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertNotIn("naroth: error:", out)
        self.assertEqual(list(self.root.rglob("naroth-runs")), [])
        self.assertIn("naroth: goodbye.", out)

    def test_chat_auto_scan_single_repo_autopicks_shows_status_and_runs_task(self):
        repo = self.make_repo(name="only-repo", base=self.home / "code")
        resolved = repo.resolve()
        cwd = self.root / "outside-cwd"
        cwd.mkdir()
        before = (repo / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli("--allow-tests", "--plain", cwd=cwd,
                            input_text="Bruh\nFix add() so 2 + 3 = 5.\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {resolved}", out)
        self.assertIn(f"REPO {resolved}", out)
        self.assertIn("STATE ready", out)
        self.assertIn(f"repo: {resolved}", out)
        flat = self._flat_panel_text(out)
        self.assertIn(voice.repo_picked_reply(resolved, "Smart"), flat)
        self.assertIn(voice.reply("Bruh", "Smart"), flat)
        self.assertIn("running task at level Smart in " + str(resolved), out)
        self.assertIn("result: PASSED_UNVERIFIED", out)
        self.assertIn("STATE passed_unverified", self._flat_panel_text(out))
        self.assertNotIn("no target repository", out)
        self.assertIn("naroth: goodbye.", out)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
        report = self.latest_report(repo)
        self.assertEqual(report["repo"], str(resolved))
        self.assertEqual(report["level"], "Smart")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(len(list((repo / ".git" / "naroth-runs").iterdir())), 1)

    def test_chat_auto_scan_multiple_repos_keyword_pick_and_last_repo_memory(self):
        alpha = self.make_repo(name="alpha-service", base=self.home)
        beta = self.make_repo(name="beta-service", base=self.home)
        resolved_alpha = alpha.resolve()
        resolved_beta = beta.resolve()
        cwd = self.root / "somewhere"
        cwd.mkdir()
        state_path = self.home / ".naroth" / "state.json"

        proc = self.run_cli("--allow-tests", "--plain", cwd=cwd,
                            input_text="Fix add() in beta-service so 2 + 3 = 5.\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertIn(f"repo: {resolved_beta}", out)
        self.assertIn(f"REPO {resolved_beta}", out)
        self.assertIn("running task at level Smart in " + str(resolved_beta), out)
        self.assertNotIn("running task at level Smart in " + str(resolved_alpha), out)
        self.assertIn("result: PASSED_UNVERIFIED", out)
        self.assertNotIn("no target repository", out)
        flat = self._flat_panel_text(out)
        self.assertIn(voice.repo_picked_reply(resolved_beta, "Smart"), flat)
        self.assertFalse((alpha / ".git" / "naroth-runs").exists())
        report = self.latest_report(beta)
        self.assertEqual(report["repo"], str(resolved_beta))
        self.assertEqual(report["status"], "passed_unverified")
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state.get("last_repo"), str(resolved_beta))

        restarted = self.run_cli("--plain", cwd=cwd, input_text="/repo\n/exit\n")
        self.assertEqual(restarted.returncode, 0, restarted.stderr)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {resolved_beta}", restarted.stdout)
        self.assertIn(f"REPO {resolved_beta}", restarted.stdout)
        self.assertIn(f"repo: {resolved_beta}", restarted.stdout)
        self.assertIn(voice.repo_picked_reply(resolved_beta, "Smart"),
                      self._flat_panel_text(restarted.stdout))
        self.assertNotIn(f"REPO {resolved_alpha}", restarted.stdout)

        override = self.run_cli("--plain", cwd=cwd, input_text=f"/repo {alpha}\n/exit\n")
        self.assertEqual(override.returncode, 0, override.stderr)
        self.assertIn(f"repo: {resolved_alpha}", override.stdout)
        self.assertIn(f"REPO {resolved_alpha}", override.stdout)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state.get("last_repo"), str(resolved_alpha))
        again = self.run_cli("--plain", cwd=cwd, input_text="/repo\n/exit\n")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {resolved_alpha}", again.stdout)
        self.assertIn(f"REPO {resolved_alpha}", again.stdout)

    def test_chat_arbitrary_input_replies_all_levels_no_dead_end_or_runs(self):
        prompts = ["Bruh", "help me", "why is this broken?", "wibble wobble",
                   "what is going on?"]
        seen = {prompt: set() for prompt in prompts}
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                script = "\n".join(prompts + ["/exit"]) + "\n"
                proc = self.run_cli("--level", level, "--plain", cwd=self.root,
                                    input_text=script)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                out = proc.stdout
                self.assertNotIn("no target repository", out)
                self.assertNotIn("no target repository", proc.stderr)
                self.assertNotIn("running task", out)
                self.assertNotIn("planner_failed", out)
                self.assertIn("NAROTH // " + level, out)
                flat = self._flat_panel_text(out)
                for prompt in prompts:
                    reply = voice.reply(prompt, level)
                    self.assertTrue(reply, (level, prompt))
                    self.assertIn(reply, flat)
                    seen[prompt].add(reply)
                    if level == "MAX":
                        self.assertEqual(reply, reply.upper())
                        self.assertIn("MAX", reply)
                        self.assertNotIn("max", reply)
        for prompt, replies in seen.items():
            self.assertEqual(len(replies), 5, prompt)
        self.assertEqual(list(self.root.rglob("naroth-runs")), [])

    def test_chat_small_talk_and_unclear_in_repo_never_create_run_dir_or_call_runner(self):
        repo = self.make_repo(name="quiet-repo")
        prompts = ["Hello :3", "Bruh", "help me", "thanks", "what can you do",
                   "why?", "blah blah"]
        inputs = iter(prompts + ["/exit"])

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("small talk or unclear input must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True, stream=stream,
                                   input_fn=fake_input, run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("no target repository", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_imperative_small_talk_and_non_coding_are_not_tasks(self):
        prompts = (
            "fix me",
            "make me a sandwich",
            "write a poem",
            "clean the kitchen",
            "Can you make me a sandwich?",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                reply = voice.reply(prompt, "Smart")
                self.assertTrue(reply)
        for prompt in ("what is going on?", "why is this broken?",
                       "Can you explain add()?"):
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))

    def test_voice_leading_context_and_polite_task_requests_are_tasks(self):
        prompts = (
            "In calc.py, fix add() so 2 + 3 = 5.",
            "Can you fix add() so 2 + 3 = 5.",
            "Can you fix add() so 2 + 3 = 5?",
            "Could you fix add() so it adds its arguments?",
            "Please fix add().",
            "Fix add().",
            "Make add return the sum of a and b.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))

    def test_chat_imperative_small_talk_replies_in_voice_and_never_runs(self):
        repo = self.make_repo(name="imperative-smalltalk")
        prompts = ("fix me", "make me a sandwich", "write a poem")
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                inputs = iter(prompts + ("/exit",))

                def fake_input(_prompt):
                    return next(inputs)

                def fail_run(*_args, **_kwargs):
                    raise AssertionError("non-coding imperative must not run a coding task")

                stream = io.StringIO()
                session = chat.ChatSession(repo=repo, level=level, plain=True,
                                           stream=stream, input_fn=fake_input,
                                           run_task_fn=fail_run)
                self.assertEqual(session.run(), 0)
                out = stream.getvalue()
                flat = self._flat_panel_text(out)
                for prompt in prompts:
                    reply = voice.reply(prompt, level)
                    self.assertIn(reply, flat)
                    if level == "MAX":
                        self.assertEqual(reply, reply.upper())
                        self.assertIn("MAX", reply)
                        self.assertNotIn("max", reply)
                self.assertNotIn("running task", out)
                self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_chat_leading_context_and_polite_tasks_run_and_pass_real_cli(self):
        repo = self.make_repo(name="leading-context-polish")
        resolved = repo.resolve()
        before = (repo / "calc.py").read_text(encoding="utf-8")
        script = "\n".join([
            "In calc.py, fix add() so 2 + 3 = 5.",
            "Can you fix add() so 2 + 3 = 5.",
            "/exit",
        ]) + "\n"
        proc = self.run_cli("--repo", repo, "--level", "Smart", "--allow-tests",
                            "--plain", cwd=self.root, input_text=script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.count("result: PASSED_UNVERIFIED"), 2, proc.stdout)
        self.assertIn("running task at level Smart in " + str(resolved), proc.stdout)
        self.assertNotIn("planner_failed", proc.stdout)
        runs = repo / ".git" / "naroth-runs"
        self.assertEqual(len(list(runs.iterdir())), 2)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

    def test_chat_unsafe_home_values_rejected_for_state_and_scan(self):
        repo = self.make_repo(name="unsafe-home-repo")
        with mock.patch.dict(os.environ, {"HOME": "relhome"}):
            with self.assertRaises(config.CliError):
                chat.user_state_path()
            self.assertEqual(chat.scan_repos(), ([], []))
            proc = self.run_cli("--level", "MAX", "--plain", cwd=repo,
                                input_text="/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("Omnivareth chat | level: MAX |", proc.stdout)
        self.assertFalse((repo / "relhome").exists())
        self.assertFalse((repo / ".naroth").exists())
        with mock.patch.dict(os.environ, {"HOME": ""}):
            with self.assertRaises(config.CliError):
                chat.user_state_path()
            self.assertEqual(chat.scan_repos(), ([], []))
        self.assertFalse((repo / "relhome").exists())

    def test_chat_ignores_symlinked_state_directory_and_defaults_smart(self):
        outside = self.root / "outside-state"
        outside.mkdir()
        outside_state = outside / "state.json"
        outside_state.write_text('{"level": "Ultra"}\n', encoding="utf-8")
        os.symlink(outside, self.home / ".naroth")
        self.assertEqual(chat.load_user_state(self.home), {})
        repo = self.make_repo(name="symlink-state-repo")
        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, plain=True, stream=stream, err=io.StringIO())
        self.assertEqual(session.level, "Smart")
        chat.save_user_state({"level": "MAX"}, self.home)
        self.assertEqual(outside_state.read_text(encoding="utf-8"),
                         '{"level": "Ultra"}\n')
        proc = self.run_cli("--plain", cwd=repo, input_text="/level\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Omnivareth chat | level: Smart |", proc.stdout)
        self.assertNotIn("level: Ultra", proc.stdout)

    def test_voice_non_coding_with_code_signal_parenthetical_or_return_not_tasks(self):
        prompts = (
            "write a poem (about spring)",
            "write a poem about Python",
            "make me a sandwich with tests",
            "return the book to the library",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="noncoding-signal-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-coding text must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_leading_context_variants_run_tasks(self):
        prompts = (
            "In calc.py fix add() so 2 + 3 = 5.",
            "In calc.py please fix add() so 2 + 3 = 5.",
            "calc.py: fix add() so 2 + 3 = 5.",
            "In calc.py, the add function, fix add() so 2 + 3 = 5.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="leading-context-variants")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertIn("running task at level Smart in " + str(repo.resolve()),
                      stream.getvalue())
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_home_inside_or_equal_to_git_repo_never_stores_state(self):
        repo = self.make_repo(name="home-in-repo")
        nested_home = repo / "home"
        nested_home.mkdir()
        for label, home in (("nested", nested_home), ("repo-root", repo)):
            with self.subTest(label=label):
                with mock.patch.dict(os.environ, {"HOME": str(home)}):
                    with self.assertRaises(config.CliError):
                        chat.user_state_path()
                    self.assertEqual(chat.load_user_state(), {})
                    chat.save_user_state({"level": "MAX"}, home)
                    proc = self.run_cli(
                        "--level", "MAX", "--plain", "--repo", repo,
                        input_text="/exit\n",
                    )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertIn("Omnivareth chat | level: MAX |", proc.stdout)
                self.assertFalse((home / ".naroth").exists())
                self.assertFalse((home / ".naroth" / "state.json").exists())

    def test_voice_non_coding_no_space_parenthetical_and_plain_return_not_tasks(self):
        prompts = (
            "write a poem(about spring)",
            "make me a sandwich(please)",
            "return the total book to the shop",
            "write a poem about returning the total",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="noncoding-paren-return-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-coding text must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_clause_prefix_non_coding_not_tasks(self):
        prompts = (
            "Using the repo, make me a sandwich",
            "Because the function is slow, write a poem",
            "Using the file, make me a sandwich",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="clause-prefix-noncoding-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-coding clause prefix must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_function_space_before_parens_runs(self):
        prompts = (
            "Fix add () to make add work.",
            "Fix add () so it adds two values.",
            "Fix add () to make the tests pass.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="space-before-parens-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_leading_context_more_separators_run(self):
        prompts = (
            "In calc.py - fix add() so 2 + 3 = 5.",
            "In calc.py; fix add() so 2 + 3 = 5.",
            "In the file calc.py fix add() so 2 + 3 = 5.",
            "calc.py — fix add() so 2 + 3 = 5.",
            "In calc.py, the add function fix add() so 2 + 3 = 5.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="leading-context-more-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_home_inside_or_equal_to_bare_git_repo_never_stores_state(self):
        toy = self.make_repo(name="bare-home-toy")
        bare = self.root / "bare.git"
        bare.mkdir()
        repo_mod.git(bare, "init", "--bare", "-q")
        sub_home = bare / "refs"
        for label, home in (("bare-root", bare), ("bare-subdir", sub_home)):
            with self.subTest(label=label):
                with mock.patch.dict(os.environ, {"HOME": str(home)}):
                    with self.assertRaises(config.CliError):
                        chat.user_state_path()
                    self.assertEqual(chat.load_user_state(), {})
                    chat.save_user_state({"level": "MAX"}, home)
                    proc = self.run_cli(
                        "--level", "MAX", "--plain", "--repo", toy,
                        input_text="/exit\n",
                    )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertIn("Omnivareth chat | level: MAX |", proc.stdout)
                self.assertFalse((home / ".naroth").exists())
                self.assertFalse((home / ".naroth" / "state.json").exists())
        self.assertFalse((bare / ".naroth").exists())

    def test_voice_non_coding_parenthetical_variants_not_tasks(self):
        prompts = (
            "write a poem(haiku)",
            "make me a sandwich(turkey)",
            "write a story(mystery)",
            "write a poem with add() in it",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="parenthetical-variants-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-coding parenthetical must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_function_space_with_args_runs(self):
        prompts = (
            "Fix add (a, b) to make the tests pass.",
            "Fix add (a, b) so it adds two values.",
            "Fix add (2, 3) to make the tests pass.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="space-with-args-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_return_result_value_wording_runs(self):
        prompts = (
            "Make add return the result of a and b.",
            "Fix add so it returns the result.",
            "Fix add to return the value.",
            "Fix add so it returns a value.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="return-result-value-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_leading_context_bare_repair_runs(self):
        prompts = (
            "In the repo, fix add.",
            "Because the tests fail, fix add.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        for prompt in ("In the repo, fix me.", "Because the tests fail, write a poem."):
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
        repo = self.make_repo(name="leading-bare-repair-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_non_coding_unarticled_parenthetical_variants_not_tasks(self):
        prompts = (
            "write limerick(short)",
            "write post(quick)",
            "write fable(short)",
            "write caption(quick)",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="unarticled-parenthetical-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("unarticled prose parenthetical must not run a task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_non_coding_return_results_wording_not_tasks(self):
        prompts = (
            "return the results to the teacher",
            "return the result to the teacher",
            "write a poem with return the value",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="return-results-noncoding-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-coding return wording must not run a task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_article_before_function_call_runs(self):
        prompts = (
            "Fix the add() to make add work.",
            "Fix the add() so it adds two values.",
            "Fix the add (a, b) to make the tests pass.",
            "Fix the add (a, b) so it adds two values.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="article-before-call-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_bare_repair_without_context_runs(self):
        self.assertTrue(voice.is_task_request("Fix add."))
        self.assertFalse(voice.is_task_request("Fix me."))
        repo = self.make_repo(name="bare-repair-no-context-repo")
        seen = []
        inputs = iter(("Fix add.", "/exit"))

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, ["Fix add."])
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_article_before_call_more_verbs_runs(self):
        prompts = (
            "Make the add() work.",
            "Make the add (a, b) work.",
            "Keep the add() working.",
            "Use the add() in main.",
            "Make the add() return the correct result.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="article-before-call-more-verbs-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_return_wording_more_supported_runs(self):
        prompts = (
            "Make add return the answer.",
            "Make add return the total.",
            "Make add return the correct result.",
            "Make add return the correct value.",
            "Make add return the output.",
            "Make add return the product.",
            "Make add return the difference.",
            "Make add return the average.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="return-wording-more-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_non_coding_more_prose_parentheticals_not_tasks(self):
        prompts = (
            "fix kitchen(quick)",
            "clean room(quick)",
            "fix the kitchen(quick)",
            "write a very short daily post(quick)",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="more-prose-parentheticals-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("prose parenthetical must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_non_coding_return_results_more_subjects_not_tasks(self):
        prompts = (
            "make the teacher return the results to the office",
            "make the office return the values to the teacher",
            "make the team return the results to the coach",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="return-more-subjects-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-code return wording must not run a task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_non_coding_bare_repair_objects_not_tasks(self):
        self.assertTrue(voice.is_task_request("Fix add."))
        self.assertFalse(voice.is_task_request("Fix me."))
        prompts = (
            "Fix my car.",
            "Correct my answer.",
            "Repair the road.",
            "Update the menu.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="bare-repair-objects-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-code bare repair must not run a task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_non_coding_empty_or_quoted_prose_calls_not_tasks(self):
        prompts = (
            "Write a post()",
            "Write a note()",
            "Write a summary()",
            "Write a menu()",
            "Write a note('quick')",
            "Write a post(short, funny)",
            "Add a note()",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="empty-prose-call-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("prose call must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_non_coding_return_with_code_context_not_tasks(self):
        prompts = (
            "Make the teacher return the results after the test",
            "Make the teacher return the results to the website",
            "Make the teacher return the results to the server",
            "Make the teacher return the results to the class",
            "Make the server return the results",
            "Write a poem for my class.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="return-code-context-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-code return wording must not run a task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_non_coding_bare_repair_task_verb_objects_not_tasks(self):
        prompts = (
            "Fix the handle.",
            "Fix the set.",
            "Fix the copy.",
            "Fix the update.",
            "Fix the change.",
            "Fix the return.",
            "Fix the handle on the door.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="bare-task-verb-objects-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("task-verb object must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_return_recipient_and_pass_tests_runs(self):
        prompts = (
            "Make add pass the tests.",
            "Make add return the result to the caller.",
            "Make add return the value to the user.",
            "Make add return the result to the screen.",
            "Make add return the result to the console.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="return-recipient-pass-tests-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_plain_function_name_runs(self):
        self.assertTrue(voice.is_task_request("Fix add."))
        self.assertFalse(voice.is_task_request("Fix me."))
        prompts = (
            "Fix foo.",
            "Make foo return the result.",
            "Fix foo so it returns the result.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="plain-function-name-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_non_coding_creative_prompts_with_code_terms_not_tasks(self):
        prompts = (
            "Write a poem for my class.",
            "Make me a website.",
            "Make me a website for my bakery.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="creative-code-terms-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("creative prose with code term must not run a task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_plain_function_name_return_recipients_run(self):
        prompts = (
            "Make foo return the result to the caller.",
            "Make foo return the result to the user.",
            "Make foo return the result to the screen.",
            "Make foo return the result to the console.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="plain-function-recipient-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_article_before_plain_function_call_runs(self):
        prompts = (
            "Fix the foo().",
            "Fix the foo.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="article-plain-function-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_pass_or_work_with_the_tests_runs(self):
        prompts = (
            "Make add pass with the tests.",
            "Make add work with the tests.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="with-the-tests-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_standalone_test_run_requests_run_task(self):
        prompts = (
            "Run the tests.",
            "Run my tests.",
            "Run all tests.",
            "Start the tests.",
            "Execute the tests.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="standalone-test-run-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_negated_code_terms_in_prose_not_tasks(self):
        prompts = (
            "Fix my bike, not the code.",
            "Update my resume, not the database.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="negated-code-prose-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("negated code term prose must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_creative_code_word_objects_not_tasks(self):
        prompts = (
            "Write a script for the school play.",
            "Make a script for the school play.",
            "Write a program for the school concert.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="creative-code-word-object-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("creative prose with code-word object must not run a task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_unarticled_non_code_return_subjects_not_tasks(self):
        prompts = (
            "Make mom return the books.",
            "Make printer return the paper.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="unarticled-non-code-return-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-code return subject must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_non_placeholder_plain_function_name_runs(self):
        prompts = (
            "Make wobble return the result.",
            "Make wobble return the result to the caller.",
            "Fix the wobble().",
            "Fix the wobble.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="non-placeholder-function-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_negation_keeps_coding_wording_runs(self):
        prompts = (
            "Make add work without errors.",
            "Make add pass without errors.",
            "Make add handle no arguments.",
            "Make add not use the database.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="negation-coding-wording-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_creative_function_object_runs_task(self):
        prompts = (
            "Create a function that adds two numbers.",
            "Write a function that adds two numbers.",
            "Write a function.",
            "Create a function.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        repo = self.make_repo(name="creative-function-object-repo")
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_article_task_verb_return_subjects_not_tasks(self):
        prompts = (
            "Make the copy return the books.",
            "Make the update return the results.",
            "Make the set return the values.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="article-task-verb-return-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-code return subject must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_creative_code_word_with_using_template_not_tasks(self):
        prompts = (
            "Write a script for the school play using a template.",
            "Write a program for the concert using a template.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        repo = self.make_repo(name="creative-using-template-repo")
        inputs = iter(prompts + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("creative code-word object must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def _assert_chat_runs_prompts(self, prompts, name):
        repo = self.make_repo(name=name)
        inputs = iter(tuple(prompts) + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def _assert_chat_voices_prompts(self, prompts, name, repo=None):
        if repo is None:
            repo = self.make_repo(name=name)
        inputs = iter(tuple(prompts) + ("/exit",))

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise AssertionError("non-task input must not run a coding task")

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        flat = self._flat_panel_text(out)
        for prompt in prompts:
            self.assertIn(voice.reply(prompt, "Smart"), flat)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_voice_and_chat_article_return_and_plain_return_nouns_run(self):
        prompts = (
            "Make the wobble return the result.",
            "Make the wobble() return the result.",
            "Make wobble return the user.",
            "Make wobble return the item.",
            "Make wobble return the balance.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        self._assert_chat_runs_prompts(prompts, "article-return-plain-noun-repo")

    def test_voice_and_chat_without_result_words_keep_coding_tasks(self):
        prompts = (
            "Make add work without crashing.",
            "Make add work without failing.",
            "Make add work without breaking.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        self._assert_chat_runs_prompts(prompts, "without-result-words-repo")

    def test_voice_and_chat_function_building_with_modifiers_route_to_runner(self):
        prompts = (
            "Write a new function that adds two numbers.",
            "Create a Python function that adds two numbers.",
            "Make a small function that adds two numbers.",
            "Write a helper function that adds two numbers.",
            "Build a function that adds two numbers.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        self._assert_chat_runs_prompts(prompts, "function-building-modifiers-repo")

    def test_voice_and_chat_using_code_terms_route_and_prose_tail_not_task(self):
        tasks = (
            "Write a script using Python.",
            "Make a program using Python.",
            "Write a program using Python to add two numbers.",
            "Write a script using a database.",
        )
        prose = (
            "Write a script for the school play using a template to render the scene.",
        )
        for prompt in tasks:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        for prompt in prose:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
        self._assert_chat_runs_prompts(tasks, "using-code-terms-repo")
        self._assert_chat_voices_prompts(prose, "using-prose-tail-repo")

    def test_voice_and_chat_no_comma_negation_prose_not_tasks(self):
        prompts = (
            "Fix my bike not the code.",
            "Update my resume not the database.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        self._assert_chat_voices_prompts(prompts, "no-comma-negation-repo")

    def test_voice_and_chat_audit_prose_routing_stays_voice(self):
        prompts = (
            "Import the groceries.",
            "Debug the recipe.",
            "The weather is wrong.",
            "I want the wifi to work.",
            "Make the wifi work.",
            "Make my bike work without crashing.",
            "Fix my bike not code.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        self._assert_chat_voices_prompts(prompts, "audit-prose-routing-repo")

    def test_voice_and_chat_audit_program_prompt_routes_task(self):
        prompt = "Write a program that adds two numbers."
        self.assertTrue(voice.is_task_request(prompt))
        self.assertTrue(voice.reply(prompt, "Smart"))
        self._assert_chat_runs_prompts((prompt,), "audit-program-task-repo")

    def test_voice_and_chat_prose_word_function_name_uses_repo_definition(self):
        prompts = (
            "Make window return the result.",
            "Fix the window().",
            "Fix the window.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
        self._assert_chat_voices_prompts(prompts, "prose-word-no-function-repo")
        repo = self.make_repo(
            name="prose-word-function-repo",
            calc="def window(a, b):\n    return a - b\n",
            test=(
                "import unittest\n"
                "from calc import window\n\n"
                "class WindowTests(unittest.TestCase):\n"
                "    def test_window(self):\n"
                "        self.assertEqual(window(2, 3), 5)\n"
            ),
        )
        inputs = iter(prompts + ("/exit",))
        seen = []

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(repo_arg, **kwargs):
            seen.append(kwargs["task"])
            return self._sample_report()

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True,
                                   stream=stream, input_fn=fake_input,
                                   run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        self.assertEqual(seen, list(prompts))
        self.assertNotIn("NAROTH // Smart", stream.getvalue())

    def test_voice_and_chat_descriptive_function_subject_routes_task(self):
        prompts = (
            "The add function should return a + b.",
            "The add function returns a - b instead of a + b.",
            "add should add two numbers.",
            "add is wrong, fix it.",
        )
        for prompt in prompts[:2]:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        self._assert_chat_runs_prompts(prompts, "descriptive-function-subject-repo")

    def test_voice_and_chat_script_language_phrases_route_and_prose_leaves_voice(self):
        tasks = (
            "Write a script in Python.",
            "Write a Python script.",
            "Create a Python script.",
            "Write a script with Python.",
            "Make a program in Python.",
            "Write a script in Python to add two numbers.",
            "Write a Python script that adds two numbers.",
            "Write a program in JavaScript.",
            "Write a script with a database.",
            "Write a script that uses Python.",
            "Write a script using C++.",
            "Write a script with C#.",
            "Write a program in C++.",
        )
        prose = (
            "Write a script for the school play in Python.",
            "Write a script that uses a template to render the scene.",
        )
        for prompt in tasks:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        for prompt in prose:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
        self._assert_chat_runs_prompts(tasks, "script-language-phrases-repo")
        self._assert_chat_voices_prompts(prose, "script-language-prose-repo")

    def test_voice_and_chat_more_imperative_verbs_and_code_terms_route_task(self):
        prompts = (
            "Rewrite add to return a + b.",
            "Debug add.",
            "Test add.",
            "Check add.",
            "Print add.",
            "Show add.",
            "Import math.",
            "Add docstrings to add.",
            "Extract a helper for total.",
            "Guard against division by zero.",
            "Fix the NameError in root.",
        )
        for prompt in (
            "Rewrite add to return a + b.",
            "Debug add.",
            "Import math.",
            "Add docstrings to add.",
            "Extract a helper for total.",
            "Guard against division by zero.",
            "Fix the NameError in root.",
        ):
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
        self._assert_chat_runs_prompts(prompts, "more-imperative-verbs-repo")

    def test_voice_and_chat_prose_false_positives_stay_voice(self):
        prompts = (
            "Change the oil.",
            "The user should return the item.",
            "Can you explain add()?",
            "Write a script for the school play in Python.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertFalse(voice.is_task_request(prompt))
                self.assertTrue(voice.reply(prompt, "Smart"))
        self._assert_chat_voices_prompts(prompts, "prose-false-positive-repo")

    def test_voice_and_chat_subject_outcome_and_work_prefixes_route_task(self):
        prompts = (
            "Make add work.",
            "Make add work when b is zero.",
            "Make add handle None.",
            "Make add sum two numbers.",
            "Make add calculate the sum.",
            "Make add work with 2 and 3.",
            "Make add pass.",
            "Make add produce the right answer.",
            "Make add faster.",
            "I need you to fix add.",
            "Go fix add.",
            "Fix add's return.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
                self.assertEqual(voice.candidate_target_name(prompt), "add")
        self._assert_chat_runs_prompts(prompts, "subject-outcome-repo")
        self._assert_chat_voices_prompts((
            "Make dinner work.",
            "Make the car work.",
            "Make it work.",
            "Make the update work.",
            "Make window work.",
        ), "subject-outcome-prose-repo")

    def test_voice_and_chat_bug_reports_defects_operator_and_test_pass_route_task(self):
        prompts = (
            "can u fix add",
            "could u fix add?",
            "i want add to work",
            "i need add fixed",
            "there's a bug in add",
            "there is a bug in add",
            "add is buggy",
            "add is wrong",
            "add gives the wrong answer",
            "add is not adding",
            "add doesn't add",
            "add does not add",
            "get add to return a + b",
            "make add use + instead of -",
            "add should use + not -",
            "use + in add",
            "switch add to use +",
            "replace - with + in add",
            "swap - for + in add",
            "make the add test pass",
            "get the add test passing",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
                if prompt != "get the add test passing":
                    self.assertEqual(voice.candidate_target_name(prompt), "add")
        self._assert_chat_runs_prompts(prompts, "bug-defect-operator-repo")
        self._assert_chat_voices_prompts((
            "What does add do?",
            "How does add work?",
            "Explain add",
            "The door is broken.",
            "Make dinner work.",
            "I want dinner to work.",
            "I need a break.",
            "There's a bug in my soup.",
            "add is nice.",
            "The update is wrong.",
            "Fix my dinner + dessert.",
        ), "bug-defect-operator-prose-repo")

    def test_chat_auto_scan_ignores_symlinks_outside_home(self):
        outside = self.make_repo(name="outside-repo")
        os.symlink(outside, self.home / "linked-repo")
        (self.home / "code").mkdir()
        os.symlink(outside, self.home / "code" / "linked-inside-code")
        os.symlink(self.root, self.home / "projects")
        cwd = self.root / "elsewhere"
        cwd.mkdir()
        proc = self.run_cli("--plain", cwd=cwd, input_text="hello\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("repo: (none; use /repo <path>)", proc.stdout)
        self.assertIn("REPO (none)", proc.stdout)
        self.assertIn("STATE needs-repo", proc.stdout)
        self.assertNotIn(f"REPO {outside.resolve()}", proc.stdout)
        self.assertNotIn("running task", proc.stdout)
        self.assertFalse((outside / ".git" / "naroth-runs").exists())

    def test_config_messages_and_exact_no_overwrite_setup(self):
        expected = ["env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
                    "discover", "-s", "naroth/tests", "-p", "test_naroth_cli.py", "-q"]
        auto_expected = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        self.assertEqual(config.DEFAULT_CONFIG_TEST, expected)
        self.assertEqual(config.DEFAULT_AUTO_TEST, auto_expected)
        self.assertEqual(config.CONFIG_TEST_JSON, json.dumps(expected, separators=(",", ":")))
        self.assertEqual(config.AUTO_TEST_JSON, json.dumps(auto_expected, separators=(",", ":")))
        self.assertIn(config.CONFIG_TEST_JSON, config.SETUP_COMMAND)
        self.assertIn("! -e .naroth.json", config.SETUP_COMMAND)
        self.assertIn("! -L .naroth.json", config.SETUP_COMMAND)
        repo = self.root / "config-messages"
        repo.mkdir()
        cfg = repo / ".naroth.json"
        auto_setup = config.setup_command_for(auto_expected)

        with self.assertRaises(config.CliError) as missing:
            config.load_config(repo)
        missing_text = str(missing.exception)
        self.assertIn("repo root config is missing", missing_text)
        self.assertIn(config.AUTO_TEST_JSON, missing_text)
        self.assertIn(auto_setup, missing_text)
        self.assertNotIn(config.CONFIG_TEST_JSON, missing_text)
        self.assertNotIn("test_naroth_cli.py", missing_text)
        self.assertIn("Do not overwrite an existing .naroth.json", missing_text)
        self.assertIn("/repo <path>", missing_text)
        self.assertNotIn("must be a regular file", missing_text)
        self.assertFalse(cfg.exists())

        naroth_repo = self.root / "naroth-shaped"
        naroth_test = naroth_repo / "naroth" / "tests" / "test_naroth_cli.py"
        naroth_test.parent.mkdir(parents=True)
        naroth_test.write_text("# test file\n", encoding="utf-8")
        self.assertEqual(config.suggested_test_argv(naroth_repo), expected)
        with self.assertRaises(config.CliError) as naroth_missing:
            config.load_config(naroth_repo)
        self.assertIn(config.CONFIG_TEST_JSON, str(naroth_missing.exception))
        self.assertIn(config.SETUP_COMMAND, str(naroth_missing.exception))

        cfg.write_text("", encoding="utf-8")
        with self.assertRaises(config.CliError) as empty:
            config.load_config(repo)
        empty_text = str(empty.exception)
        self.assertIn("is empty", empty_text)
        self.assertNotIn("missing", empty_text.lower())
        self.assertNotIn("not valid JSON", empty_text)
        self.assertNotIn("regular file", empty_text)

        cfg.write_text("{broken", encoding="utf-8")
        with self.assertRaises(config.CliError) as invalid:
            config.load_config(repo)
        invalid_text = str(invalid.exception)
        self.assertIn("not valid JSON", invalid_text)
        self.assertNotIn("missing", invalid_text.lower())
        self.assertNotIn("empty", invalid_text.lower())
        self.assertNotIn("regular file", invalid_text)

        cfg.unlink()
        cfg.mkdir()
        with self.assertRaises(config.CliError) as directory:
            config.load_config(repo)
        directory_text = str(directory.exception)
        self.assertIn(".naroth.json must be a regular file", directory_text)
        self.assertIn("directory", directory_text)
        self.assertNotIn("repo root config is missing", directory_text)
        cfg.rmdir()

        target = self.root / "config-target.json"
        target.write_text('{"test":["python3"]}\n', encoding="utf-8")
        before_target = target.read_text(encoding="utf-8")
        os.symlink(target, cfg)
        with self.assertRaises(config.CliError) as symlink:
            config.load_config(repo)
        symlink_text = str(symlink.exception)
        self.assertIn(".naroth.json must be a regular file", symlink_text)
        self.assertIn("symlink", symlink_text)
        self.assertNotIn("repo root config is missing", symlink_text)
        self.assertEqual(target.read_text(encoding="utf-8"), before_target)
        self.assertTrue(cfg.is_symlink())
        cfg.unlink()
        target.unlink()

        cfg.write_text('{"test":["keep"]}\n', encoding="utf-8")
        keep = subprocess.run(["bash", "-c", config.SETUP_COMMAND], cwd=repo,
                              capture_output=True, text=True, check=False)
        self.assertEqual(keep.returncode, 0, keep.stderr)
        self.assertEqual(cfg.read_text(encoding="utf-8"), '{"test":["keep"]}\n')
        cfg.unlink()
        setup = subprocess.run(["bash", "-c", config.SETUP_COMMAND], cwd=repo,
                               capture_output=True, text=True, check=False)
        self.assertEqual(setup.returncode, 0, setup.stderr)
        self.assertEqual(json.loads(cfg.read_text(encoding="utf-8")), {"test": expected})
        loaded = config.load_config(repo)
        self.assertEqual(loaded["test"], expected)

    def test_chat_missing_config_blocks_ready_and_keeps_chat_open(self):
        repo = self.make_repo(name="cfg")
        cfg = repo / ".naroth.json"
        cfg.unlink()
        proc = self.run_cli("--plain", cwd=repo,
                            input_text="Fix add() so 2 + 3 = 5.\n/repo\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        out = proc.stdout
        self.assertNotIn("STATE ready", out)
        self.assertNotIn("state: ready", out)
        self.assertIn("STATE needs-config", out)
        self.assertIn("state: needs-config", out)
        self.assertIn(voice.no_config_startup_reply("Smart", repo.name), self._flat_panel_text(out))
        self.assertIn("repo root config is missing", out)
        auto_setup = config.setup_command_for(config.DEFAULT_AUTO_TEST)
        self.assertIn(config.AUTO_TEST_JSON, out)
        self.assertIn(auto_setup, out)
        self.assertNotIn(config.CONFIG_TEST_JSON, out)
        self.assertNotIn("test_naroth_cli.py", out)
        self.assertIn("Do not overwrite an existing .naroth.json", out)
        self.assertIn("/repo <path>", out)
        self.assertIn("naroth: error:", out)
        self.assertNotIn("running task", out)
        self.assertNotIn("planner_failed", out)
        self.assertIn(f"repo: {repo.resolve()}", out)
        self.assertIn("naroth: goodbye.", out)
        self.assertFalse(cfg.exists())
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

        setup = subprocess.run(["bash", "-c", auto_setup], cwd=repo,
                               capture_output=True, text=True, check=False)
        self.assertEqual(setup.returncode, 0, setup.stderr)
        ready = self.run_cli("--plain", cwd=repo, input_text="/exit\n")
        self.assertEqual(ready.returncode, 0, ready.stderr)
        self.assertIn("STATE ready", ready.stdout)
        self.assertNotIn("needs-config", ready.stdout)
        self.assertNotIn("naroth: error:", ready.stdout)

    def test_chat_config_startup_states_for_wrong_type_empty_invalid_and_valid(self):
        cases = ("dir", "link", "empty", "invalid", "valid")
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                repo = self.make_repo(name="c" + str(index))
                cfg = repo / ".naroth.json"
                target = self.root / ("target-" + str(index) + ".json")
                if case == "dir":
                    cfg.unlink()
                    cfg.mkdir()
                elif case == "link":
                    target.write_text('{"test":["python3"]}\n', encoding="utf-8")
                    cfg.unlink()
                    os.symlink(target, cfg)
                elif case == "empty":
                    cfg.write_text("", encoding="utf-8")
                elif case == "invalid":
                    cfg.write_text("{not json", encoding="utf-8")
                proc = self.run_cli("--plain", cwd=repo, input_text="/exit\n")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                out = proc.stdout
                self.assertIn("naroth: goodbye.", out)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                if case == "valid":
                    self.assertIn("STATE ready", out)
                    self.assertNotIn("needs-config", out)
                    self.assertNotIn("naroth: error:", out)
                    continue
                self.assertNotIn("STATE ready", out)
                self.assertNotIn("state: ready", out)
                self.assertIn("STATE needs-config", out)
                self.assertIn("state: needs-config", out)
                self.assertIn("naroth: error:", out)
                if case == "dir":
                    self.assertIn(".naroth.json must be a regular file", out)
                    self.assertIn("directory", out)
                    self.assertNotIn("repo root config is missing", out)
                    self.assertTrue(cfg.is_dir())
                    self.assertFalse(cfg.is_symlink())
                elif case == "link":
                    self.assertIn(".naroth.json must be a regular file", out)
                    self.assertIn("symlink", out)
                    self.assertNotIn("repo root config is missing", out)
                    self.assertTrue(cfg.is_symlink())
                    self.assertEqual(target.read_text(encoding="utf-8"), '{"test":["python3"]}\n')
                elif case == "empty":
                    self.assertIn("is empty", out)
                    self.assertNotIn("missing", out.lower())
                    self.assertNotIn("not valid JSON", out)
                    self.assertNotIn("must be a regular file", out)
                    self.assertEqual(cfg.read_text(encoding="utf-8"), "")
                elif case == "invalid":
                    self.assertIn("not valid JSON", out)
                    self.assertNotIn("missing", out.lower())
                    self.assertNotIn("is empty", out)
                    self.assertNotIn("must be a regular file", out)
                    self.assertEqual(cfg.read_text(encoding="utf-8"), "{not json")

    def test_chat_task_prints_one_status_bar_per_state_change(self):
        repo = self.make_repo(name="bar")
        proc = self.run_cli("--allow-tests", "--plain", cwd=repo,
                            input_text="Fix add() so 2 + 3 = 5.\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertEqual(out.count("STATE "), 2)
        self.assertIn("STATE ready", out)
        self.assertIn("STATE passed_unverified", out)
        self.assertIn("result: PASSED_UNVERIFIED", out)

    def test_chat_ui_plain_panels_status_bar_help_menu_and_hint(self):
        repo = self.make_repo()
        resolved = repo.resolve()
        proc = self.run_cli("--plain", cwd=repo, input_text="/help\n/\n\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("\x1b[", out)
        for char in ("╭", "╮", "╰", "╯", "│"):
            self.assertIn(char, out)
        self.assertIn("OMNIVARETH CHAT", out)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {resolved}", out)
        self.assertIn("LEVEL Smart", out)
        self.assertIn(f"REPO {resolved}", out)
        self.assertIn("STATE ready", out)
        self.assertIn("hint:", out)
        self.assertIn("COMMANDS", out)
        for command in ("/repo [PATH]", "/level [NAME]", "/help", "/exit",
                        "Simple, Smart, Super, Ultra, MAX"):
            self.assertIn(command, out)
        self.assertIn("OMNIVARETH [Smart] > ", out)
        self.assertGreaterEqual(out.count("Commands:"), 2)

    def test_chat_real_cli_ui_panels_and_diff_markers(self):
        repo = self.make_repo()
        resolved = repo.resolve()
        proc = self.run_cli("--allow-tests", "--plain", cwd=repo,
                            input_text="Fix add() so 2 + 3 = 5.\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("\x1b[", out)
        for char in ("╭", "╮", "╰", "╯"):
            self.assertIn(char, out)
        for text in ("TASK RESULT", "TEST SUMMARY", "diff:", "+ added", "- removed",
                     "LEVEL Smart", f"REPO {resolved}", "STATE passed_unverified", "result: PASSED_UNVERIFIED",
                     "+    return a + b", "-    return a - b", "OMNIVARETH [Smart] > "):
            self.assertIn(text, out)

    def test_chat_fake_tty_spinner_and_max_animation(self):
        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        repo = self.make_repo(name="fake-tty-repo")
        report = dict(self._sample_report(), level="MAX")
        inputs = iter(["Fix add() so 2 + 3 = 5.", "/exit"])
        stream = FakeTTY()

        def fake_input(prompt):
            stream.write(prompt)
            return next(inputs)

        def fake_run_task(_repo, **_kwargs):
            return report

        session = chat.ChatSession(repo=repo, level="MAX", stream=stream,
                                   input_fn=fake_input, run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        self.assertIn("\x1b[?25l", out)
        self.assertIn("\x1b[?25h", out)
        self.assertIn("⠋", out)
        self.assertIn("running task at level MAX", out)
        self.assertIn("TASK RESULT", out)
        self.assertIn("result: PASSED_UNVERIFIED", out)
        self.assertIn("#" * 64, out)
        self.assertIn("OMNIVARETH [MAX] > ", out)

    def test_chat_plain_no_color_non_tty_and_json_clean(self):
        repo = self.make_repo()
        report = self._sample_report()

        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        def run_session(stream, *, plain=False, env=None):
            inputs = iter(["Fix add() so 2 + 3 = 5.", "/exit"])

            def fake_input(_prompt):
                return next(inputs)

            def fake_run_task(_repo, **_kwargs):
                return report

            session = chat.ChatSession(repo=repo, level="Smart", plain=plain, stream=stream,
                                       input_fn=fake_input, run_task_fn=fake_run_task)
            with mock.patch.dict(os.environ, env or {}, clear=False):
                self.assertEqual(session.run(), 0)
            return stream.getvalue()

        plain_tty = run_session(FakeTTY(), plain=True)
        self.assertNotIn("\x1b[", plain_tty)
        self.assertNotIn("⠋", plain_tty)
        self.assertIn("running task at level Smart", plain_tty)
        no_color_tty = run_session(FakeTTY(), env={"NO_COLOR": "1"})
        self.assertNotIn("\x1b[", no_color_tty)
        self.assertNotIn("⠋", no_color_tty)
        self.assertIn("running task at level Smart", no_color_tty)
        non_tty = run_session(io.StringIO())
        self.assertNotIn("\x1b[", non_tty)
        self.assertNotIn("⠋", non_tty)
        self.assertIn("running task at level Smart", non_tty)
        plan = self.write_plan()
        json_proc = self.run_cli("run", "--repo", repo, "--task-file", plan,
                                 "--allow-tests", "--json")
        self.assertEqual(json_proc.returncode, 0, json_proc.stderr)
        self.assertNotIn("\x1b[", json_proc.stdout)
        self.assertNotIn("⠋", json_proc.stdout)
        self.assertEqual(json.loads(json_proc.stdout)["status"], "passed_unverified")

    def test_chat_plain_output_sanitizes_repo_commands_errors_and_report(self):
        bad = "\x1b[31mRED\x1b[0m\x07"
        repo = self.make_repo(name="repo-\x1b[31mred")
        resolved = repo.resolve()
        script = "\n".join([
            "/repo",
            "/repo /no/" + bad + "path",
            "/level " + bad,
            "/" + bad + "command",
            "/exit",
        ]) + "\n"
        proc = self.run_cli("--plain", cwd=repo, input_text=script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        for raw in ("\x1b", "\x07", "\r"):
            self.assertNotIn(raw, proc.stdout)
            self.assertNotIn(raw, proc.stderr)
        self.assertIn("\\x1b", proc.stdout)
        self.assertIn("naroth: invalid repo:", proc.stdout)
        self.assertIn("invalid level:", proc.stdout)
        self.assertIn("unknown command:", proc.stdout)
        self.assertIn("repo: ", proc.stdout)
        self.assertIn("naroth: goodbye.", proc.stdout)

        missing = self.root / ("missing-" + bad)
        startup = self.run_cli("--repo", missing, "--plain", cwd=self.root, input_text="/exit\n")
        self.assertEqual(startup.returncode, 1)
        self.assertNotIn("\x1b", startup.stderr)
        self.assertIn("naroth: error:", startup.stderr)
        self.assertIn("\\x1b", startup.stderr)

        inputs = iter(["Fix add() so 2 + 3 = 5.", "/exit"])

        def fake_input(_prompt):
            return next(inputs)

        def fail_run(*_args, **_kwargs):
            raise config.CliError("bad " + bad)

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True, stream=stream,
                                   input_fn=fake_input, run_task_fn=fail_run)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        for raw in ("\x1b", "\x07", "\r"):
            self.assertNotIn(raw, out)
        self.assertIn("naroth: error: bad \\x1b[31mRED", out)
        self.assertIn("naroth: goodbye.", out)

        for exc in (ValueError("value " + bad), RuntimeError("runtime " + bad)):
            inputs = iter(["Fix add() so 2 + 3 = 5.", "/exit"])

            def fake_input(_prompt):
                return next(inputs)

            def fail_run(*_args, _exc=exc, **_kwargs):
                raise _exc

            stream = io.StringIO()
            session = chat.ChatSession(repo=repo, level="Smart", plain=True, stream=stream,
                                       input_fn=fake_input, run_task_fn=fail_run)
            self.assertEqual(session.run(), 0)
            out = stream.getvalue()
            self.assertNotIn("\x1b", out)
            self.assertIn("naroth: error:", out)
            self.assertIn("naroth: goodbye.", out)

        report = dict(
            self._sample_report(), level="Smart", status="passed_unverified" + bad,
            goal="goal " + bad, repo="/repo" + bad, run_dir="/run" + bad,
            work_copy="/work" + bad, work_branch="branch" + bad, error="error " + bad,
            changed_files=["calc.py" + bad],
            diff="diff --git a/x b/x\n+bad " + bad + "\n-bad " + bad + "\n",
            planner={"kind": "explicit-edit-plan" + bad},
            tests={"runner": "direct" + bad, "sandbox": "none" + bad,
                   "baseline": {"status": "failed" + bad},
                   "after": {"status": "passed_unverified" + bad},
                   "reason": "reason " + bad, "warning": "warning " + bad},
            full_access={"enabled": True, "run_as_root": False,
                         "outside_edits": [{"path": "outside" + bad, "diff": "+outside " + bad}]},
            apply={"requested": True, "status": "applied" + bad, "reason": "reason " + bad},
            artifacts={"changes_patch": "/patch" + bad, "outside_patch": "/outside" + bad,
                       "report": "/report" + bad},
        )
        plain_report = theme.render_human(report, level="Smart", color=False)
        colored_report = theme.render_human(report, level="Smart", color=True)
        self.assertEqual(theme.strip_ansi(colored_report), plain_report)
        for raw in ("\x1b", "\x07", "\r"):
            self.assertNotIn(raw, plain_report)
        self.assertIn("\\x1b", plain_report)
        panel = "\n".join(theme.render_panel("TITLE", ["bad " + bad], color=False))
        self.assertNotIn("\x1b", panel)
        self.assertIn("\\x1b", panel)
        status_bar = theme.render_status_bar("Smart", "/repo" + bad, "state" + bad, color=False)
        self.assertNotIn("\x1b", status_bar)
        self.assertIn("\\x1b", status_bar)
        emitted = io.StringIO()
        theme.emit_human(report, emitted, plain=True)
        self.assertNotIn("\x1b", emitted.getvalue())
        self.assertIn("\\x1b", emitted.getvalue())

        inputs = iter(["Fix add() so 2 + 3 = 5.", "/exit"])

        def fake_input(_prompt):
            return next(inputs)

        def fake_run_task(_repo, **_kwargs):
            return report

        stream = io.StringIO()
        session = chat.ChatSession(repo=repo, level="Smart", plain=True, stream=stream,
                                   input_fn=fake_input, run_task_fn=fake_run_task)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        for raw in ("\x1b", "\x07", "\r"):
            self.assertNotIn(raw, out)
        self.assertIn("\\x1b", out)
        self.assertIn("naroth: goodbye.", out)

    def test_terminal_ui_polish_rendered_banner_prompt_voice_and_version_all_levels(self):
        repo = self.make_repo(name="ui-polish-voice-repo")
        resolved = repo.resolve()
        script = "\n".join([
            "Hello :3",
            "/level Simple",
            "Hello :3",
            "/level Smart",
            "Hello :3",
            "/level Super",
            "Hello :3",
            "/level Ultra",
            "Hello :3",
            "/level MAX",
            "Hello :3",
            "/exit",
        ]) + "\n"

        proc = self.run_cli("--repo", repo, "--level", "Smart", "--plain",
                            cwd=self.root, input_text=script)

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        out = proc.stdout
        for raw in ("\x1b", "\x07", "\r"):
            self.assertNotIn(raw, out)
        self.assertNotIn("\x1b[", out)
        self.assertIn("naroth coding CLI v1.0.0", out)
        self.assertGreaterEqual(out.count("local coding CLI v1.0.0"), 6)
        flat = self._flat_panel_text(out)
        markers = {name: theme.step_marker(name) for name in levels.LEVEL_NAMES}
        self.assertEqual(len(set(markers.values())), len(levels.LEVEL_NAMES))
        self.assertIn("#" * 64, out)
        self.assertIn("=" * 64, out)
        for name in levels.LEVEL_NAMES:
            greeting = voice.reply("Hello :3", name)
            self.assertTrue(greeting)
            self.assertNotIn("\n", greeting)
            self.assertIn(greeting, flat)
            self.assertIn(f"NAROTH // {name}", out)
            self.assertIn(f"OMNIVARETH // LEVEL {name}", out)
            self.assertIn(f"level: {name}", out)
            self.assertIn(f"repo {resolved} │ OMNIVARETH [{name}] > ", out)
            if name == "MAX":
                self.assertEqual(greeting, greeting.upper())
                self.assertNotIn("max", greeting)

    def test_terminal_ui_polish_run_steps_status_bar_and_aligned_boxes(self):
        repo = self.make_repo(name="ui-polish-steps-repo")
        resolved = repo.resolve()
        plan = self.write_plan(name="ui-polish-plan.json")
        proc = self.run_cli("run", "--repo", repo, "--task-file", plan,
                            "--allow-tests", "--level", "Simple", "--plain")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("\x1b[", out)
        for char in ("╭", "╮", "╰", "╯", "│"):
            self.assertIn(char, out)
        self.assertIn("RUN STEPS", out)
        report = self.latest_report(repo)
        rows = theme.step_rows(report)
        self.assertEqual([label for label, _value in rows],
                         ["scan", "plan", "edit", "test", "result"])
        values = dict(rows)
        self.assertIn("verified repository " + str(resolved), values["scan"])
        self.assertIn("explicit-edit-plan", values["plan"])
        self.assertIn("1 file: calc.py", values["edit"])
        self.assertEqual(values["test"].split(" (", 1)[0], "baseline failed -> after passed_unverified")
        self.assertTrue(values["result"].startswith("PASSED_UNVERIFIED - "))
        flat_out = self._flat_panel_text(out)
        for line in theme.render_step_lines(report, level="Simple", color=False):
            self.assertIn(" ".join(line.split()), flat_out)
        self.assertIn("LEVEL Simple", out)
        self.assertIn("REPO " + str(resolved), out)
        self.assertIn("STATE passed_unverified", flat_out)
        self.assertIn("result: PASSED_UNVERIFIED", out)
        self.assertIn("TASK RESULT", out)
        self.assertIn("TEST SUMMARY", out)

        chat_repo = self.make_repo(name="ui-polish-chat-steps-repo")
        chat_resolved = chat_repo.resolve()
        chat_proc = self.run_cli("--repo", chat_repo, "--allow-tests", "--plain", cwd=chat_repo,
                                 input_text="Fix add() so 2 + 3 = 5.\n/exit\n")
        self.assertEqual(chat_proc.returncode, 0, chat_proc.stderr)
        chat_out = chat_proc.stdout
        self.assertNotIn("\x1b[", chat_out)
        self.assertNotIn("RUN STEPS", chat_out)
        self.assertIn(f"repo {chat_resolved} │ OMNIVARETH [Smart] > ", chat_out)
        self.assertIn("scan    ", chat_out)
        chat_report = self.latest_report(chat_repo)
        for line in theme.render_step_lines(chat_report, level="Smart", color=False):
            self.assertIn(line, chat_out)

    def test_terminal_ui_polish_plain_and_dumb_terminal_fallback_no_ansi(self):
        repo = self.make_repo(name="ui-polish-plain-repo")
        resolved = repo.resolve()

        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        report = dict(self._sample_report(), level="MAX")

        def run_session(*, plain=False, env=None, level="MAX"):
            inputs = iter(["Fix add() so 2 + 3 = 5.", "/exit"])
            stream = FakeTTY()

            def fake_input(prompt):
                stream.write(prompt)
                return next(inputs)

            def fake_run_task(_repo, **_kwargs):
                return report

            session = chat.ChatSession(repo=repo, level=level, plain=plain,
                                       stream=stream, input_fn=fake_input,
                                       run_task_fn=fake_run_task)
            with mock.patch.dict(os.environ, env or {}, clear=False):
                self.assertEqual(session.run(), 0)
            return stream.getvalue(), session

        plain_out, _session = run_session(plain=True)
        dumb_out, _session = run_session(env={"TERM": "dumb"})
        no_color_out, _session = run_session(env={"NO_COLOR": "1"})
        for label, out in (("plain", plain_out), ("dumb", dumb_out), ("no_color", no_color_out)):
            with self.subTest(mode=label):
                self.assertNotIn("\x1b[", out)
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\r", out)
                self.assertNotIn("⠋", out)
                self.assertIn(f"repo {resolved} │ OMNIVARETH [MAX] > ", out)
                self.assertIn("naroth coding CLI v1.0.0", out)
                self.assertIn("running task at level MAX", out)
                for line in theme.render_step_lines(report, level="MAX", color=False):
                    self.assertIn(line, out)

        colored_prompt = theme.render_prompt("MAX", "/repo", color=True)
        plain_prompt = theme.render_prompt("MAX", "/repo", color=False)
        self.assertIn("\x1b[", colored_prompt)
        self.assertEqual(theme.strip_ansi(colored_prompt), plain_prompt)
        self.assertIn("repo /repo │ OMNIVARETH [MAX] > ", plain_prompt)

    def test_terminal_ui_polish_steps_and_prompt_sanitize_plain_output(self):
        bad = "\x1b[31mRED\x1b[0m\r\x07"
        report = dict(
            self._sample_report(), level="MAX", repo="/repo" + bad,
            changed_files=["calc.py" + bad], error="failed " + bad,
            planner={"kind": "explicit-edit-plan" + bad, "strategy": "repair" + bad,
                     "edit_count": 1, "status": "validated" + bad,
                     "evidence": {"steps_scanned": 2}},
            tests={"runner": "direct" + bad, "sandbox": "none",
                   "baseline": {"status": "failed" + bad},
                   "after": {"status": "passed_unverified" + bad},
                   "reason": "reason " + bad, "warning": "warning " + bad},
        )
        plain = theme.render_human(report, level="MAX", color=False, width=60)
        colored = theme.render_human(report, level="MAX", color=True, width=60)
        for raw in ("\x1b", "\r", "\x07"):
            self.assertNotIn(raw, plain)
        self.assertIn("\\x1b", plain)
        self.assertEqual(theme.strip_ansi(colored), plain)
        self.assertIn("RUN STEPS", plain)
        prompt = theme.render_prompt("MAX", "/repo" + bad, color=False)
        for raw in ("\x1b", "\r", "\x07"):
            self.assertNotIn(raw, prompt)
        self.assertIn("repo /repo\\x1b[31mRED", prompt)

    def test_plain_python_script_passes_and_unittest_script_summary_parses(self):
        self.assertFalse(runner._is_unittest_command(["python3", "check.py"]))
        self.assertTrue(runner._is_unittest_command(["python3", "-m", "unittest", "-q"]))
        plain_repo = self.make_repo(
            files={"check.py": "print('checks ok')\n"},
            config_value={"test": ["python3", "check.py"], "docker_image": MISSING_IMAGE},
            name="plain-script-repo",
        )
        plan = self.write_plan()
        proc = self.run_cli("run", "--repo", plain_repo, "--task-file", plan,
                            "--allow-tests", "--apply-patch", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["tests"]["baseline"]["status"], "passed_unverified")
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        self.assertIn("checks ok", report["tests"]["after"]["output"])
        self.assertEqual(report["apply"]["status"], "applied")
        self.assertIn("return a + b", (plain_repo / "calc.py").read_text(encoding="utf-8"))

        fail_repo = self.make_repo(
            files={"check.py": "print('checks failed')\nraise SystemExit(1)\n"},
            config_value={"test": ["python3", "check.py"], "docker_image": MISSING_IMAGE},
            name="plain-script-fail-repo",
        )
        fail_plan = self.write_plan(name="plain-fail-plan.json")
        fail_proc = self.run_cli("run", "--repo", fail_repo, "--task-file", fail_plan,
                                 "--allow-tests", "--apply-patch", "--json")
        self.assertEqual(fail_proc.returncode, 1, fail_proc.stderr)
        fail_report = json.loads(fail_proc.stdout)
        self.assertEqual(fail_report["status"], "tests_failed")
        self.assertEqual(fail_report["tests"]["baseline"]["status"], "failed")
        self.assertEqual(fail_report["tests"]["after"]["status"], "failed")
        self.assertEqual(fail_report["apply"]["status"], "not_applied")

        unittest_script = (
            "import unittest\n"
            "from calc import add\n\n"
            "class CheckTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        )
        unittest_repo = self.make_repo(
            test=unittest_script,
            config_value={"test": ["python3", "test_calc.py"], "docker_image": MISSING_IMAGE},
            name="unittest-script-repo",
        )
        unittest_plan = self.write_plan(name="unittest-script-plan.json")
        unittest_proc = self.run_cli("run", "--repo", unittest_repo, "--task-file", unittest_plan,
                                     "--allow-tests", "--apply-patch", "--json")
        self.assertEqual(unittest_proc.returncode, 0, unittest_proc.stderr)
        unittest_report = json.loads(unittest_proc.stdout)
        self.assertEqual(unittest_report["status"], "passed_unverified")
        self.assertEqual(unittest_report["tests"]["baseline"]["status"], "failed")
        self.assertEqual(unittest_report["tests"]["after"]["status"], "passed_unverified")
        self.assertEqual(unittest_report["tests"]["after"]["unittest"]["ran"], 1)
        self.assertEqual(unittest_report["apply"]["status"], "applied")

    def test_skipped_zero_and_early_exit_tests_never_pass_or_apply(self):
        cases = [
            (
                "skipped",
                "import unittest\n"
                "from calc import add\n\n"
                "class SkipTests(unittest.TestCase):\n"
                "    @unittest.skip('skip')\n"
                "    def test_skipped(self):\n"
                "        self.assertEqual(add(2, 3), 5)\n",
                "tests_skipped",
                "skipped",
            ),
            (
                "zero",
                "import unittest\n\n"
                "class EmptyTests(unittest.TestCase):\n"
                "    pass\n",
                "no_tests",
                "0 tests",
            ),
            (
                "early-exit",
                "import os\n"
                "import unittest\n\n"
                "class EarlyTests(unittest.TestCase):\n"
                "    def test_a_exit(self):\n"
                "        os._exit(0)\n\n"
                "    def test_b_fail(self):\n"
                "        self.fail('later test must run')\n",
                "incomplete_tests",
                "no final OK/FAILED summary",
            ),
        ]
        for label, test_source, expected_status, reason_fragment in cases:
            with self.subTest(case=label):
                repo = self.make_repo(test=test_source, name="tests-" + label)
                plan = self.write_plan()
                before = (repo / "calc.py").read_text(encoding="utf-8")
                proc = self.run_cli(
                    "run", "--repo", repo, "--task-file", plan,
                    "--allow-tests", "--apply-patch", "--json",
                )
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], expected_status)
                self.assertEqual(report["tests"]["baseline"]["status"], expected_status)
                self.assertEqual(report["tests"]["after"]["status"], expected_status)
                self.assertFalse(report["all_after_tests_passed"])
                self.assertEqual(report["apply"]["status"], "not_applied")
                self.assertIn("requires passed tests", report["apply"]["reason"])
                self.assertIn(reason_fragment, report["tests"]["after"].get("reason", ""))
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_test_copy_side_effect_cannot_reach_work_copy_or_patch(self):
        test = (
            "import pathlib\n"
            "import unittest\n"
            "from calc import add\n\n"
            "class SideEffectTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        pathlib.Path('../repo/leak.txt').write_text('leak\\n', encoding='utf-8')\n"
            "        self.assertEqual(add(2, 3), 5)\n"
        )
        repo = self.make_repo(test=test, name="test-copy-isolation-repo")
        plan = self.write_plan()
        proc = self.run_cli(
            "run", "--repo", repo, "--task-file", plan,
            "--allow-tests", "--apply-patch", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertNotIn("leak.txt", report["diff"])
        work = Path(report["work_copy"])
        self.assertFalse((work / "leak.txt").exists())
        self.assertFalse((repo / "leak.txt").exists())
        self.assertIn("return a + b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode().strip(), "M calc.py")

    def test_plain_output_sanitizes_escape_and_control_bytes_in_goal_and_diff(self):
        repo = self.make_repo(files={"note.txt": "hello\n"})
        goal = "Fix add() \x1b[31mRED\x1b[0m\x07\r\nnext"
        new_note = "hello\x1b[32mGREEN\x1b[0m\x07\r\n"
        plan = self.write_plan(
            [
                {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"},
                {"path": "note.txt", "old": "hello\n", "new": new_note},
            ],
            goal=goal,
        )
        proc = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests", "--plain")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        for bad in ("\x1b", "\x07", "\r", "\x08", "\x7f"):
            self.assertNotIn(bad, out)
        self.assertNotIn("\x1b[", out)
        self.assertIn("Fix add() \\x1b[31mRED", out)
        self.assertIn("\\x1b[32mGREEN", out)
        self.assertIn("\\x07", out)
        self.assertIn("result: PASSED_UNVERIFIED", out)

    def test_native_planner_steps_never_exceed_step_budget(self):
        calc = "def total(values):\n    return 0\n"
        test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class TotalTests(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([1, 2, 3, 4]), 6)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="budget-repo")
        proc = self.run_cli(
            "run", "--repo", repo, "--task",
            "Fix total(values) so it returns the sum of even integers in values.",
            "--rounds", "1", "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["planner"]["step_budget"], 1)
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
        self.assertEqual(report["changed_files"], [])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_step_budget_at_every_level_with_rounds_one(self):
        symbolic_calc = "def total(values):\n    return 0\n"
        symbolic_test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class TotalTests(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([1, 2, 3, 4]), 6)\n"
        )
        simple_repo = self.make_repo(
            calc=symbolic_calc, test=symbolic_test, name="budget-simple-symbolic-repo",
        )
        simple_proc = self.run_cli(
            "run", "--repo", simple_repo, "--task",
            "Fix total(values) so it returns the sum of even integers in values.",
            "--level", "Simple", "--rounds", "1", "--allow-tests", "--json",
        )
        self.assertEqual(simple_proc.returncode, 1, simple_proc.stderr)
        simple_report = json.loads(simple_proc.stdout)
        self.assertEqual(simple_report["status"], "planner_failed")
        self.assertEqual(simple_report["planner"]["step_budget"], 1)
        self.assertEqual(simple_report["planner"]["steps"], 1)
        self.assertLessEqual(simple_report["planner"]["steps"], simple_report["planner"]["step_budget"])
        self.assertEqual(simple_report["changed_files"], [])
        self.assertEqual((simple_repo / "calc.py").read_text(encoding="utf-8"), symbolic_calc)

        fallback_calc = "def add(a, b):\n    return 0\n"
        fallback_test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class ZeroTests(unittest.TestCase):\n"
            "    def test_zero(self):\n"
            "        self.assertEqual(add(0, 0), 0)\n"
        )
        for level in ("Smart", "Super", "Ultra", "MAX"):
            with self.subTest(level=level):
                repo = self.make_repo(
                    calc=fallback_calc, test=fallback_test,
                    name="budget-fallback-" + level.lower() + "-repo",
                )
                proc = self.run_cli(
                    "run", "--repo", repo, "--task",
                    "Make add return the sum of a and b.",
                    "--level", level, "--rounds", "1", "--allow-tests", "--json",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "passed_unverified")
                self.assertEqual(report["planner"]["step_budget"], 1)
                self.assertEqual(report["planner"]["steps"], 1)
                self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
                self.assertEqual(report["planner"]["strategy"], "keyword-operator")
                self.assertEqual(report["planner"]["evidence"]["expression"], "a + b")
                self.assertEqual(report["changed_files"], ["calc.py"])
                self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
                self.assertIn("return a + b", (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"))

    def test_native_planner_skips_tracked_symlink_without_reading_outside(self):
        outside = self.root / "outside-secret.py"
        outside.write_text("def leak(a, b):\n    return a * b\n", encoding="utf-8")
        repo = self.make_repo(name="symlink-scan-repo")
        link = repo / "linked.py"
        os.symlink(str(outside), str(link))
        repo_mod.git(repo, "add", "linked.py")
        repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "add tracked symlink")
        before_outside = outside.read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Fix leak() so 2 + 3 = 6.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertIsNone(report["planner"].get("target"))
        self.assertEqual(report["planner"]["evidence"]["steps_scanned"], 2)
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(outside.read_text(encoding="utf-8"), before_outside)
        self.assertTrue(link.is_symlink())

    def test_native_planner_skips_tracked_symlink_chain_without_reading_outside(self):
        repo = self.make_repo(name="symlink-chain-repo")
        (repo / "calc.py").unlink()
        outside = self.root / "outside-chain.py"
        outside.write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        midlink = repo / "midlink.txt"
        os.symlink(str(outside), str(midlink))
        os.symlink("midlink.txt", str(repo / "calc.py"))
        repo_mod.git(repo, "add", "-A")
        repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "replace calc with symlink chain")
        before_outside = outside.read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertIsNone(report["planner"].get("target"))
        self.assertEqual(report["planner"]["evidence"]["steps_scanned"], 1)
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(outside.read_text(encoding="utf-8"), before_outside)
        self.assertTrue((repo / "calc.py").is_symlink())
        self.assertTrue(midlink.is_symlink())

    def test_native_keyword_fallback_abstains_when_examples_disagree(self):
        calc = "def add(a, b):\n    return 0\n"
        test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class ZeroTests(unittest.TestCase):\n"
            "    def test_zero(self):\n"
            "        self.assertEqual(add(0, 0), 0)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="fallback-example-repo")
        proc = self.run_cli(
            "run", "--repo", repo, "--task",
            "Make add return the sum of a and b for 2 + 3 = 7.",
            "--level", "MAX", "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
        self.assertIn("fallback expression did not match all gathered examples", report["error"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_abstains_on_prose_comment_task_with_examples(self):
        repo = self.make_repo()
        before = (repo / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli("run", "--repo", repo, "--task", "Add a comment to add().",
                            "--level", "MAX", "--allow-tests", "--json")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertIsNone(report["planner"]["strategy"])
        self.assertIn("prose", report["error"].lower())
        self.assertIn("no clear operator intent", report["error"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

    def test_native_keyword_fallback_requires_intent_and_examples(self):
        no_example_test = (
            "import unittest\n\n"
            "class Smoke(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        )
        repo = self.make_repo(test=no_example_test, name="prose-fallback-no-examples-repo")
        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Add a comment to add().",
            "--level", "MAX", "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertIn("no gathered examples", report["error"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"),
                         "def add(a, b):\n    return a - b\n")

        calc = "def add(a, b):\n    return 0\n"
        example_test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class ZeroTests(unittest.TestCase):\n"
            "    def test_zero(self):\n"
            "        self.assertEqual(add(0, 0), 0)\n"
        )
        repo2 = self.make_repo(calc=calc, test=example_test, name="prose-fallback-examples-repo")
        proc2 = self.run_cli(
            "run", "--repo", repo2, "--task", "Add a comment to add().",
            "--level", "MAX", "--allow-tests", "--json",
        )
        self.assertEqual(proc2.returncode, 1, proc2.stderr)
        report2 = json.loads(proc2.stdout)
        self.assertEqual(report2["status"], "planner_failed")
        self.assertEqual(report2["changed_files"], [])
        self.assertIn("no clear operator intent", report2["error"])
        self.assertEqual((repo2 / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_ignores_non_test_assertions(self):
        smoke_test = (
            "import unittest\n\n"
            "class Smoke(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        )
        helper = "from calc import add\nassert add(2, 3) == 6\n"
        repo = self.make_repo(
            test=smoke_test, files={"helper.py": helper}, name="non-test-assertions-repo",
        )
        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Make add return the sum of a and b.",
            "--level", "MAX", "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["planner"]["evidence"]["repository_examples"], 0)
        self.assertEqual(report["changed_files"], [])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"),
                         "def add(a, b):\n    return a - b\n")

        configured_test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class CheckTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
        )
        repo2 = self.make_repo(
            test=smoke_test,
            files={"check_impl.py": configured_test},
            config_value={
                "test": ["python3", "-m", "unittest", "-q", "check_impl"],
                "docker_image": MISSING_IMAGE,
            },
            name="configured-target-repo",
        )
        proc2 = self.run_cli(
            "run", "--repo", repo2, "--task", "Make add return the sum of a and b.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        report2 = json.loads(proc2.stdout)
        self.assertEqual(report2["status"], "passed_unverified")
        self.assertEqual(report2["planner"]["strategy"], "example-repair")
        self.assertGreaterEqual(report2["planner"]["evidence"]["repository_examples"], 1)
        self.assertIn("return a + b", (Path(report2["work_copy"]) / "calc.py").read_text(encoding="utf-8"))

    def test_native_planner_abstains_on_example_overflow_and_conflict(self):
        conflict_lines = [
            "import unittest", "from calc import add", "",
            "class ManyTests(unittest.TestCase):", "    def test_many(self):",
        ]
        for i in range(1, 25):
            conflict_lines.append(f"        self.assertEqual(add({i}, 0), {i})")
        conflict_lines.append("        self.assertEqual(add(1, 0), 2)")
        conflict_repo = self.make_repo(
            test="\n".join(conflict_lines) + "\n", name="example-conflict-repo",
        )
        conflict_proc = self.run_cli(
            "run", "--repo", conflict_repo, "--task", "Fix add() so it adds its arguments.",
            "--allow-tests", "--json",
        )
        self.assertEqual(conflict_proc.returncode, 1, conflict_proc.stderr)
        conflict_report = json.loads(conflict_proc.stdout)
        self.assertEqual(conflict_report["status"], "planner_failed")
        self.assertEqual(conflict_report["changed_files"], [])
        self.assertIn("conflicting examples", conflict_report["error"])
        self.assertEqual((conflict_repo / "calc.py").read_text(encoding="utf-8"),
                         "def add(a, b):\n    return a - b\n")

        overflow_lines = [
            "import unittest", "from calc import add", "",
            "class ManyTests(unittest.TestCase):", "    def test_many(self):",
        ]
        for i in range(1, 26):
            overflow_lines.append(f"        self.assertEqual(add({i}, 0), {i})")
        overflow_repo = self.make_repo(
            test="\n".join(overflow_lines) + "\n", name="example-overflow-repo",
        )
        overflow_proc = self.run_cli(
            "run", "--repo", overflow_repo, "--task", "Fix add() so it adds its arguments.",
            "--allow-tests", "--json",
        )
        self.assertEqual(overflow_proc.returncode, 1, overflow_proc.stderr)
        overflow_report = json.loads(overflow_proc.stdout)
        self.assertEqual(overflow_report["status"], "planner_failed")
        self.assertEqual(overflow_report["changed_files"], [])
        self.assertIn("more than 24 gathered examples", overflow_report["error"])
        self.assertEqual((overflow_repo / "calc.py").read_text(encoding="utf-8"),
                         "def add(a, b):\n    return a - b\n")

    def test_symbolic_planner_requires_examples_before_applying(self):
        calc = "def total(values):\n    return 0\n"
        cases = [
            (
                "wrong-example",
                "import unittest\n"
                "from calc import total\n\n"
                "class TotalTests(unittest.TestCase):\n"
                "    def test_total(self):\n"
                "        self.assertEqual(total([1, 2, 3, 4]), 5)\n",
                "did not match gathered example",
            ),
            (
                "no-example",
                "import unittest\n"
                "from calc import total\n\n"
                "class TotalTests(unittest.TestCase):\n"
                "    def test_total(self):\n"
                "        self.assertTrue(True)\n",
                "no gathered examples",
            ),
        ]
        for label, test_source, reason_fragment in cases:
            with self.subTest(case=label):
                repo = self.make_repo(calc=calc, test=test_source, name="symbolic-" + label)
                proc = self.run_cli(
                    "run", "--repo", repo, "--task",
                    "Fix total(values) so it returns the sum of even integers in values.",
                    "--allow-tests", "--json",
                )
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "planner_failed")
                self.assertEqual(report["changed_files"], [])
                self.assertFalse(report["planner"]["evidence"]["verified"])
                self.assertIn(reason_fragment, report["error"])
                self.assertIn("unverified", report["error"])
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_repairs_return_literals_and_comparison(self):
        cases = [
            (
                "constant",
                "def status_code():\n    return 200\n",
                "import unittest\nfrom calc import status_code\n\n"
                "class StatusTests(unittest.TestCase):\n"
                "    def test_status(self):\n"
                "        self.assertEqual(status_code(), 201)\n",
                "Fix status_code() to return 201.",
                "return 201",
            ),
            (
                "far-constant",
                "def status_code():\n    return 200\n",
                "import unittest\nfrom calc import status_code\n\n"
                "class StatusTests(unittest.TestCase):\n"
                "    def test_status(self):\n"
                "        self.assertEqual(status_code(), 500)\n",
                "Fix status_code() to return 500.",
                "return 500",
            ),
            (
                "string",
                'def version_label():\n    return "v1"\n',
                "import unittest\nfrom calc import version_label\n\n"
                "class LabelTests(unittest.TestCase):\n"
                "    def test_label(self):\n"
                '        self.assertEqual(version_label(), "v2")\n',
                'Fix version_label() to return "v2".',
                "v2",
            ),
            (
                "comparison",
                "def is_adult(age):\n    return age > 18\n",
                "import unittest\nfrom calc import is_adult\n\n"
                "class AdultTests(unittest.TestCase):\n"
                "    def test_adult(self):\n"
                "        self.assertEqual(is_adult(18), True)\n"
                "        self.assertEqual(is_adult(17), False)\n",
                "Fix is_adult(age) so an 18-year-old is an adult.",
                "return age >= 18",
            ),
        ]
        for label, calc, test, task, expected_text in cases:
            with self.subTest(case=label):
                repo = self.make_repo(calc=calc, test=test, name="literal-" + label)
                before = (repo / "calc.py").read_text(encoding="utf-8")
                proc = self.run_cli(
                    "run", "--repo", repo, "--task", task,
                    "--allow-tests", "--json",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "passed_unverified")
                self.assertEqual(report["planner"]["strategy"], "example-repair")
                self.assertIn(expected_text, report["diff"])
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_native_planner_repairs_off_by_one_literal_and_wrapper(self):
        cases = [
            (
                "literal",
                "def next_page(page):\n    return page + 2\n",
                "import unittest\nfrom calc import next_page\n\n"
                "class PageTests(unittest.TestCase):\n"
                "    def test_next(self):\n"
                "        self.assertEqual(next_page(3), 4)\n"
                "        self.assertEqual(next_page(10), 11)\n",
                "Fix next_page(page) so page 3 becomes the next page 4.",
                "return page + 1",
            ),
            (
                "wrapper",
                "def last_index(items):\n    return len(items)\n",
                "import unittest\nfrom calc import last_index\n\n"
                "class IndexTests(unittest.TestCase):\n"
                "    def test_last(self):\n"
                "        self.assertEqual(last_index([1, 2, 3]), 2)\n"
                '        self.assertEqual(last_index(["a"]), 0)\n',
                "Fix last_index(items) so it returns the final valid index of a list.",
                "return len(items) - 1",
            ),
        ]
        for label, calc, test, task, expected_text in cases:
            with self.subTest(case=label):
                repo = self.make_repo(calc=calc, test=test, name="off-by-one-" + label)
                before = (repo / "calc.py").read_text(encoding="utf-8")
                proc = self.run_cli(
                    "run", "--repo", repo, "--task", task,
                    "--allow-tests", "--json",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "passed_unverified")
                self.assertEqual(report["planner"]["strategy"], "example-repair")
                self.assertIn(expected_text, report["diff"])
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

    def test_native_planner_adds_missing_stdlib_imports_and_refuses_others(self):
        cases = [
            (
                "math",
                "def hypotenuse(a, b):\n    return math.hypot(a, b)\n",
                "import unittest\nfrom calc import hypotenuse\n\n"
                "class HypTests(unittest.TestCase):\n"
                "    def test_hypotenuse(self):\n"
                "        self.assertEqual(hypotenuse(3, 4), 5)\n",
                "Fix hypotenuse(a, b): the missing import for math breaks it.",
                "import math",
            ),
            (
                "re",
                'def digit_count(text):\n    return len(re.findall(r"\\d", text))\n',
                "import unittest\nfrom calc import digit_count\n\n"
                "class DigitTests(unittest.TestCase):\n"
                "    def test_digits(self):\n"
                '        self.assertEqual(digit_count("a1b2"), 2)\n'
                '        self.assertEqual(digit_count("xyz"), 0)\n',
                "Fix digit_count(text): the missing import for re breaks it.",
                "import re",
            ),
        ]
        for label, calc, test, task, expected_import in cases:
            with self.subTest(case=label):
                repo = self.make_repo(calc=calc, test=test, name="import-" + label)
                before = (repo / "calc.py").read_text(encoding="utf-8")
                proc = self.run_cli(
                    "run", "--repo", repo, "--task", task,
                    "--allow-tests", "--json",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "passed_unverified")
                self.assertEqual(report["planner"]["strategy"], "missing-import")
                self.assertIn("+" + expected_import, report["diff"])
                self.assertTrue((Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8").startswith(expected_import + "\n"))
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

        third_party = self.make_repo(
            calc="def parse(text):\n    return yaml.safe_load(text)\n",
            test="import unittest\nfrom calc import parse\n\n"
                 "class ParseTests(unittest.TestCase):\n"
                 "    def test_parse(self):\n"
                 '        self.assertEqual(parse("x"), 1)\n',
            name="import-third-party",
        )
        before = (third_party / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", third_party, "--task",
            "Fix parse(text): the missing import for yaml breaks it.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertIn("not a Python standard library module", report["error"])
        self.assertEqual((third_party / "calc.py").read_text(encoding="utf-8"), before)

    def test_native_planner_renames_function_single_and_multifile(self):
        single_test = (
            "import unittest\nimport calc\nfrom calc import grand_total\n\n"
            "class RenameTests(unittest.TestCase):\n"
            "    def test_rename(self):\n"
            "        self.assertEqual(grand_total(100, 10), 110)\n"
            '        self.assertFalse(hasattr(calc, "total_price"))\n'
        )
        single = self.make_repo(
            calc="def total_price(price, tax):\n    return price + tax\n",
            test=single_test,
            name="rename-single",
        )
        before = (single / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", single, "--task", "Rename total_price() to grand_total().",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["strategy"], "rename-function")
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertIn("+def grand_total", report["diff"])
        self.assertIn("-def total_price", report["diff"])
        self.assertEqual((single / "calc.py").read_text(encoding="utf-8"), before)

        multi_test = (
            "import unittest\nimport calc\nfrom calc import service_fee\nfrom app import fee\n\n"
            "class RenameTests(unittest.TestCase):\n"
            "    def test_multi_file_rename(self):\n"
            "        self.assertEqual(service_fee(10), 15)\n"
            "        self.assertEqual(fee(10), 15)\n"
            '        self.assertFalse(hasattr(calc, "legacy_fee"))\n'
        )
        multi = self.make_repo(
            calc="def legacy_fee(amount):\n    return amount + 5\n",
            test=multi_test,
            files={
                "app.py": "from calc import legacy_fee\n\n\ndef fee(amount):\n    return legacy_fee(amount)\n",
            },
            name="rename-multi",
        )
        before_calc = (multi / "calc.py").read_text(encoding="utf-8")
        before_app = (multi / "app.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", multi, "--task",
            "Rename legacy_fee() to service_fee() across the project.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["strategy"], "rename-function")
        self.assertEqual(report["changed_files"], ["app.py", "calc.py"])
        work = Path(report["work_copy"])
        self.assertIn("def service_fee", (work / "calc.py").read_text(encoding="utf-8"))
        self.assertNotIn("legacy_fee", (work / "calc.py").read_text(encoding="utf-8"))
        app_text = (work / "app.py").read_text(encoding="utf-8")
        self.assertIn("from calc import service_fee", app_text)
        self.assertIn("return service_fee(amount)", app_text)
        self.assertNotIn("legacy_fee", app_text)
        self.assertEqual((multi / "calc.py").read_text(encoding="utf-8"), before_calc)
        self.assertEqual((multi / "app.py").read_text(encoding="utf-8"), before_app)

        ambiguous = self.make_repo(
            calc="def old(x):\n    return x\n\n\ndef use(old):\n    return old\n",
            test="import unittest\nfrom calc import old\n\n"
                 "class OldTests(unittest.TestCase):\n"
                 "    def test_old(self):\n"
                 "        self.assertEqual(old(1), 1)\n",
            name="rename-ambiguous",
        )
        before = (ambiguous / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", ambiguous, "--task", "Rename old() to fresh().",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertIn("ambiguous rename", report["error"])
        self.assertEqual((ambiguous / "calc.py").read_text(encoding="utf-8"), before)

    def test_native_planner_adds_helper_and_uses_it(self):
        test = (
            "import unittest\nfrom calc import area, square\n\n"
            "class HelperTests(unittest.TestCase):\n"
            "    def test_helper(self):\n"
            "        self.assertEqual(square(4), 16)\n"
            "        self.assertEqual(area(3), 9)\n"
        )
        repo = self.make_repo(
            calc="def area(radius):\n    return radius * radius\n",
            test=test,
            name="helper-repo",
        )
        before = (repo / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", repo, "--task",
            "Add a helper square(n) and use it in area(radius).",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["strategy"], "add-helper")
        self.assertIn("+def square(n):", report["diff"])
        self.assertIn("+    return square(radius)", report["diff"])
        work_calc = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertIn("def square(n):", work_calc)
        self.assertIn("return square(radius)", work_calc)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

        no_example = self.make_repo(
            calc="def area(radius):\n    return radius * radius\n",
            test="import unittest\nfrom calc import area\n\n"
                 "class AreaTests(unittest.TestCase):\n"
                 "    def test_area(self):\n"
                 "        self.assertEqual(area(3), 9)\n",
            name="helper-no-example",
        )
        before = (no_example / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", no_example, "--task",
            "Add a helper square(n) and use it in area(radius).",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertIn("no repository examples found for helper square", report["error"])
        self.assertEqual((no_example / "calc.py").read_text(encoding="utf-8"), before)

    def test_native_planner_adds_zero_divisor_guard(self):
        test = (
            "import unittest\nfrom calc import safe_ratio\n\n"
            "class GuardTests(unittest.TestCase):\n"
            "    def test_guard(self):\n"
            "        self.assertEqual(safe_ratio(6, 2), 3)\n"
            "        self.assertEqual(safe_ratio(1, 0), 0)\n"
            "        self.assertEqual(safe_ratio(0, 5), 0)\n"
        )
        repo = self.make_repo(
            calc="def safe_ratio(a, b):\n    return a // b\n",
            test=test,
            name="guard-repo",
        )
        before = (repo / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", repo, "--task",
            "Add a guard to safe_ratio(a, b) so dividing by zero returns 0.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["strategy"], "add-guard")
        self.assertIn("+    if b == 0:", report["diff"])
        self.assertIn("+        return 0", report["diff"])
        self.assertIn("return a // b", report["diff"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

        conflict = self.make_repo(
            calc="def safe_ratio(a, b):\n    return a // b\n",
            test="import unittest\nfrom calc import safe_ratio\n\n"
                 "class GuardTests(unittest.TestCase):\n"
                 "    def test_guard(self):\n"
                 "        self.assertEqual(safe_ratio(6, 2), 3)\n"
                 "        self.assertEqual(safe_ratio(1, 0), 1)\n",
            name="guard-conflict",
        )
        before = (conflict / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", conflict, "--task",
            "Add a guard to safe_ratio(a, b) so dividing by zero returns 0.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertIn("conflicts with repository examples", report["error"])
        self.assertEqual((conflict / "calc.py").read_text(encoding="utf-8"), before)

    def test_native_planner_fixes_tracked_21_prompt_probe_list(self):
        prompts = (
            "can u fix add",
            "could u fix add?",
            "i want add to work",
            "i need add fixed",
            "there's a bug in add",
            "there is a bug in add",
            "add is buggy",
            "add is wrong",
            "add gives the wrong answer",
            "add is not adding",
            "add doesn't add",
            "add does not add",
            "get add to return a + b",
            "make add use + instead of -",
            "add should use + not -",
            "use + in add",
            "switch add to use +",
            "replace - with + in add",
            "swap - for + in add",
            "make the add test pass",
            "get the add test passing",
        )
        test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "        self.assertEqual(add(4, 1), 5)\n"
        )
        repo = self.make_repo(test=test, name="probe21-regression-repo")
        original = "def add(a, b):\n    return a - b\n"
        expected_work = "def add(a, b):\n    return a + b\n"
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(voice.is_task_request(prompt))
                report = self.run_task_direct(repo, prompt)
                self.assertEqual(report["status"], "passed_unverified", report.get("error"))
                self.assertEqual(report["changed_files"], ["calc.py"])
                self.assertEqual(
                    report["planner"]["strategy"],
                    "explicit-return" if prompt == "get add to return a + b" else "example-repair",
                )
                self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
                self.assertIn("+    return a + b", report["diff"])
                self.assertEqual(
                    (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
                    expected_work,
                )
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), original)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_native_planner_repairs_explicit_return_and_abstains_on_conflict(self):
        calc = (
            "def combine(a, b):\n"
            "    return a - b\n\n"
            "def untouched(x):\n"
            "    return x * 2\n"
        )
        test = (
            "import unittest\n"
            "from calc import combine\n\n"
            "class CombineTests(unittest.TestCase):\n"
            "    def test_combine(self):\n"
            "        self.assertEqual(combine(1, 2), 4)\n"
            "        self.assertEqual(combine(3, 4), 8)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="explicit-return-repo")
        report = self.run_task_direct(repo, "Make combine return a + b + 1.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "explicit-return")
        self.assertEqual(report["planner"]["evidence"]["expression"], "a + b + 1")
        self.assertEqual(report["changed_files"], ["calc.py"])
        expected_work = (
            "def combine(a, b):\n"
            "    return a + b + 1\n\n"
            "def untouched(x):\n"
            "    return x * 2\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_work,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
        artifacts = report["artifacts"]
        self.assertTrue(Path(artifacts["before_patch"]).is_file())
        self.assertEqual(Path(artifacts["before_patch"]).read_text(encoding="utf-8"), "")
        self.assertEqual(Path(artifacts["changes_patch"]).read_text(encoding="utf-8"), report["diff"])
        self.assertEqual(Path(artifacts["after_patch"]).read_text(encoding="utf-8"), report["diff"])
        self.assertEqual(json.loads(Path(artifacts["report"]).read_text(encoding="utf-8")), report)
        self.assertNotIn("+def untouched", report["diff"])

        conflict = self.make_repo(
            calc=calc,
            test=(
                "import unittest\n"
                "from calc import combine\n\n"
                "class CombineTests(unittest.TestCase):\n"
                "    def test_combine(self):\n"
                "        self.assertEqual(combine(1, 2), -1)\n"
                "        self.assertEqual(combine(3, 4), -1)\n"
            ),
            name="explicit-return-conflict-repo",
        )
        failed = self.run_task_direct(conflict, "Make combine return a + b + 1.")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("explicit return expression did not match gathered examples", failed["error"])
        self.assertEqual((conflict / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_explicit_operator_symbols_and_conflict_abstain(self):
        calc = (
            "def add(a, b):\n"
            "    return 0\n\n"
            "def untouched(x):\n"
            "    return x * 2\n"
        )
        test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class ZeroTests(unittest.TestCase):\n"
            "    def test_zero(self):\n"
            "        self.assertEqual(add(0, 0), 0)\n"
        )
        prompts = (
            "make add use + instead of -",
            "add should use + not -",
            "use + in add",
            "switch add to use +",
            "replace - with + in add",
            "swap - for + in add",
        )
        expected_work = (
            "def add(a, b):\n"
            "    return a + b\n\n"
            "def untouched(x):\n"
            "    return x * 2\n"
        )
        for index, prompt in enumerate(prompts):
            with self.subTest(prompt=prompt):
                repo = self.make_repo(calc=calc, test=test, name=f"operator-symbol-{index}-repo")
                report = self.run_task_direct(repo, prompt)
                self.assertEqual(report["status"], "passed_unverified", report.get("error"))
                self.assertEqual(report["planner"]["strategy"], "keyword-operator")
                self.assertEqual(report["planner"]["evidence"]["expression"], "a + b")
                self.assertEqual(
                    (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
                    expected_work,
                )
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
        conflict_calc = "def add(a, b):\n    return a\n"
        conflict = self.make_repo(
            calc=conflict_calc,
            test=(
                "import unittest\n"
                "from calc import add\n\n"
                "class TwoTests(unittest.TestCase):\n"
                "    def test_two(self):\n"
                "        self.assertEqual(add(2, 3), 2)\n"
            ),
            name="operator-symbol-conflict-repo",
        )
        failed = self.run_task_direct(conflict, "use + in add")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("fallback expression did not match all gathered examples", failed["error"])
        self.assertEqual((conflict / "calc.py").read_text(encoding="utf-8"), conflict_calc)

    def test_native_planner_repairs_argument_handling_and_abstains_without_examples(self):
        pick_calc = (
            "def pick(a, b):\n"
            "    return a + b\n\n"
            "def untouched(x):\n"
            "    return x * 2\n"
        )
        pick_test = (
            "import unittest\n"
            "from calc import pick\n\n"
            "class PickTests(unittest.TestCase):\n"
            "    def test_pick(self):\n"
            "        self.assertEqual(pick(1, 2), 2)\n"
            "        self.assertEqual(pick(5, 9), 9)\n"
        )
        repo = self.make_repo(calc=pick_calc, test=pick_test, name="argument-ordinal-repo")
        report = self.run_task_direct(repo, "Make pick handle the second argument.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "argument-handling")
        self.assertEqual(report["planner"]["evidence"]["expression"], "b")
        expected_pick = (
            "def pick(a, b):\n"
            "    return b\n\n"
            "def untouched(x):\n"
            "    return x * 2\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_pick,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), pick_calc)

        swap_calc = "def diff(a, b):\n    return a - b\n"
        swap_test = (
            "import unittest\n"
            "from calc import diff\n\n"
            "class DiffTests(unittest.TestCase):\n"
            "    def test_diff(self):\n"
            "        self.assertEqual(diff(1, 4), 3)\n"
            "        self.assertEqual(diff(5, 2), -3)\n"
        )
        swap_repo = self.make_repo(calc=swap_calc, test=swap_test, name="argument-swap-repo")
        swapped = self.run_task_direct(swap_repo, "Swap the arguments in diff.")
        self.assertEqual(swapped["status"], "passed_unverified", swapped.get("error"))
        self.assertEqual(swapped["planner"]["strategy"], "argument-handling")
        self.assertEqual(swapped["planner"]["evidence"]["expression"], "b - a")
        self.assertEqual(
            (Path(swapped["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            "def diff(a, b):\n    return b - a\n",
        )
        self.assertEqual((swap_repo / "calc.py").read_text(encoding="utf-8"), swap_calc)

        no_examples_test = (
            "import unittest\n\n"
            "class Smoke(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        )
        abstain_repo = self.make_repo(
            calc=pick_calc, test=no_examples_test, name="argument-no-examples-repo"
        )
        failed = self.run_task_direct(abstain_repo, "Make pick handle the second argument.")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("no gathered examples are available to verify argument handling", failed["error"])
        self.assertEqual((abstain_repo / "calc.py").read_text(encoding="utf-8"), pick_calc)

    def test_native_planner_adds_missing_branch_for_zero_and_none(self):
        bonus_calc = (
            "def bonus(points, streak):\n"
            "    return points + 5\n\n"
            "def untouched(x):\n"
            "    return x * 2\n"
        )
        bonus_test = (
            "import unittest\n"
            "from calc import bonus\n\n"
            "class BonusTests(unittest.TestCase):\n"
            "    def test_bonus(self):\n"
            "        self.assertEqual(bonus(10, 0), 10)\n"
            "        self.assertEqual(bonus(10, 2), 15)\n"
            "        self.assertEqual(bonus(4, 1), 9)\n"
        )
        repo = self.make_repo(calc=bonus_calc, test=bonus_test, name="missing-branch-zero-repo")
        report = self.run_task_direct(repo, "Make bonus work when streak is zero.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "missing-branch")
        self.assertEqual(report["planner"]["evidence"]["branch_parameter"], "streak")
        self.assertEqual(report["planner"]["evidence"]["branch_value"], 10)
        self.assertEqual(report["planner"]["evidence"]["branch_condition"], "streak == 0")
        expected_bonus = (
            "def bonus(points, streak):\n"
            "    if streak == 0:\n"
            "        return 10\n"
            "    return points + 5\n\n"
            "def untouched(x):\n"
            "    return x * 2\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_bonus,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), bonus_calc)

        none_calc = "def maybe(value):\n    return value + 1\n"
        none_test = (
            "import unittest\n"
            "from calc import maybe\n\n"
            "class MaybeTests(unittest.TestCase):\n"
            "    def test_maybe(self):\n"
            "        self.assertIsNone(maybe(None))\n"
            "        self.assertEqual(maybe(2), 3)\n"
        )
        none_repo = self.make_repo(calc=none_calc, test=none_test, name="missing-branch-none-repo")
        none_report = self.run_task_direct(none_repo, "Make maybe handle None.")
        self.assertEqual(none_report["status"], "passed_unverified", none_report.get("error"))
        self.assertEqual(none_report["planner"]["strategy"], "missing-branch")
        self.assertEqual(none_report["planner"]["evidence"]["branch_parameter"], "value")
        self.assertIsNone(none_report["planner"]["evidence"]["branch_value"])
        self.assertEqual(none_report["planner"]["evidence"]["branch_condition"], "value is None")
        expected_none = (
            "def maybe(value):\n"
            "    if value is None:\n"
            "        return None\n"
            "    return value + 1\n"
        )
        self.assertEqual(
            (Path(none_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_none,
        )
        self.assertEqual((none_repo / "calc.py").read_text(encoding="utf-8"), none_calc)

        no_zero_test = (
            "import unittest\n"
            "from calc import bonus\n\n"
            "class BonusTests(unittest.TestCase):\n"
            "    def test_bonus(self):\n"
            "        self.assertEqual(bonus(10, 2), 15)\n"
        )
        abstain_repo = self.make_repo(
            calc=bonus_calc, test=no_zero_test, name="missing-branch-no-evidence-repo"
        )
        failed = self.run_task_direct(abstain_repo, "Make bonus work when streak is zero.")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("no gathered example covers the missing branch", failed["error"])
        self.assertEqual((abstain_repo / "calc.py").read_text(encoding="utf-8"), bonus_calc)

    def test_native_planner_missing_branch_abstains_when_examples_already_pass(self):
        calc = "def bonus(points, streak):\n    return points + 5\n"
        test = (
            "import unittest\n"
            "from calc import bonus\n\n"
            "class BonusTests(unittest.TestCase):\n"
            "    def test_bonus(self):\n"
            "        self.assertEqual(bonus(10, 0), 15)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="missing-branch-already-passing-repo")
        report = self.run_task_direct(repo, "Make bonus work when streak is zero.")
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertIsNone(report["planner"]["strategy"])
        self.assertIn("current expression already satisfies all gathered examples", report["error"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_native_planner_branch_intent_falls_back_to_verified_example_repair(self):
        calc = "def add(a, b):\n    return a - b\n"
        repo = self.make_repo(calc=calc, name="branch-intent-fallback-repo")
        report = self.run_task_direct(repo, "Fix add when a is zero.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            "def add(a, b):\n    return a + b\n",
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_missing_branch_preserves_annotated_signature(self):
        calc = "def bonus(points: int, streak: int) -> int:\n    return points + 5\n"
        test = (
            "import unittest\n"
            "from calc import bonus\n\n"
            "class BonusTests(unittest.TestCase):\n"
            "    def test_bonus(self):\n"
            "        self.assertEqual(bonus(10, 0), 10)\n"
            "        self.assertEqual(bonus(10, 2), 15)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="missing-branch-annotated-repo")
        report = self.run_task_direct(repo, "Make bonus work when streak is zero.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "missing-branch")
        self.assertEqual(report["planner"]["evidence"]["branch_condition"], "streak == 0")
        expected = (
            "def bonus(points: int, streak: int) -> int:\n"
            "    if streak == 0:\n"
            "        return 10\n"
            "    return points + 5\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_direct_target_ignores_check_results_phrase(self):
        calc = "def check(x):\n    return x\n"
        test = (
            "import unittest\n"
            "from calc import check\n\n"
            "class CheckTests(unittest.TestCase):\n"
            "    def test_check(self):\n"
            "        self.assertEqual(check(2), 4)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="direct-target-results-repo")
        report = self.run_task_direct(repo, "Show the check results.")
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertIsNone(report["planner"]["strategy"])
        self.assertIn("could not match an explicit function reference", report["error"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

        positive = self.make_repo(calc=calc, test=test, name="direct-target-results-positive-repo")
        fixed = self.run_task_direct(positive, "Fix check.")
        self.assertEqual(fixed["status"], "passed_unverified", fixed.get("error"))
        self.assertEqual(fixed["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(fixed["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            "def check(x):\n    return x + x\n",
        )
        self.assertEqual((positive / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_test_facing_prompts_use_repo_examples(self):
        test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "        self.assertEqual(add(4, 1), 5)\n"
        )
        for prompt in ("make the add test pass", "get the add test passing"):
            with self.subTest(prompt=prompt):
                repo = self.make_repo(test=test, name="test-facing-" + str(len(prompt)) + "-repo")
                report = self.run_task_direct(repo, prompt)
                self.assertEqual(report["status"], "passed_unverified", report.get("error"))
                self.assertEqual(report["planner"]["strategy"], "example-repair")
                self.assertEqual(report["changed_files"], ["calc.py"])
                self.assertIn("+    return a + b", report["diff"])
                self.assertEqual(
                    (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
                    "def add(a, b):\n    return a + b\n",
                )
                self.assertEqual(
                    (repo / "calc.py").read_text(encoding="utf-8"),
                    "def add(a, b):\n    return a - b\n",
                )

    def test_native_planner_repairs_default_value_and_abstains_on_conflict(self):
        calc = (
            "MAX = 10\n\n"
            "def clip(text, n=2):\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2 :]\n\n"
            "def untouched(n=2):\n"
            "    return n + 1\n"
        )
        test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class ClipTests(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\"), \"abcdef\")\n"
            "        self.assertEqual(clip(\"abcdef\", 3), \"a...ef\")\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="default-value-repo")
        report = self.run_task_direct(repo, "Fix the default value of n in calc.clip to MAX.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "default-value")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
        self.assertEqual(report["planner"]["evidence"]["parameter"], "n")
        self.assertEqual(report["planner"]["evidence"]["default_value"], "MAX")
        self.assertEqual(report["changed_files"], ["calc.py"])
        expected = calc.replace("def clip(text, n=2):", "def clip(text, n=MAX):")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

        conflict_test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class ClipTests(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\"), \"wrong\")\n"
        )
        conflict = self.make_repo(calc=calc, test=conflict_test, name="default-value-conflict-repo")
        failed = self.run_task_direct(conflict, "Fix the default value of n in calc.clip to MAX.")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("conflicts with repository test calls", failed["error"])
        self.assertEqual((conflict / "calc.py").read_text(encoding="utf-8"), calc)

        smoke_test = (
            "import unittest\n\n"
            "class Smoke(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        )
        missing = self.make_repo(calc=calc, test=smoke_test, name="default-value-missing-repo")
        failed = self.run_task_direct(missing, "Fix the default value of n in calc.clip.")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("task does not state a supported default value", failed["error"])
        self.assertEqual((missing / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_repairs_exception_type_and_abstains_on_conflict(self):
        calc = (
            "class CalcError(Exception):\n"
            "    pass\n\n"
            "def parse(value):\n"
            "    if not isinstance(value, str):\n"
            "        raise TypeError(\"bad input\")\n"
            "    return value\n\n"
            "def untouched(value):\n"
            "    raise TypeError(\"untouched\")\n"
        )
        test = (
            "import unittest\n"
            "from calc import CalcError, parse\n\n"
            "class ParseTests(unittest.TestCase):\n"
            "    def test_bad(self):\n"
            "        with self.assertRaises(CalcError):\n"
            "            parse(1)\n"
            "        self.assertEqual(parse(\"ok\"), \"ok\")\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="exception-type-repo")
        report = self.run_task_direct(
            repo, "Fix the exception type in calc.parse; invalid input should raise CalcError."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "exception-type")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["exception_type"], "CalcError")
        self.assertEqual(report["changed_files"], ["calc.py"])
        expected = calc.replace('raise TypeError("bad input")', 'raise CalcError("bad input")')
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

        conflict_test = (
            "import unittest\n"
            "from calc import parse\n\n"
            "class ParseTests(unittest.TestCase):\n"
            "    def test_bad(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            parse(1)\n"
        )
        conflict = self.make_repo(calc=calc, test=conflict_test, name="exception-type-conflict-repo")
        failed = self.run_task_direct(
            conflict, "Fix the exception type in calc.parse; invalid input should raise CalcError."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("conflicts with repository test exception type", failed["error"])
        self.assertEqual((conflict / "calc.py").read_text(encoding="utf-8"), calc)

        smoke_test = (
            "import unittest\n\n"
            "class Smoke(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        )
        missing = self.make_repo(calc=calc, test=smoke_test, name="exception-type-missing-repo")
        failed = self.run_task_direct(missing, "Fix the exception type in calc.parse.")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("no exception type evidence found", failed["error"])
        self.assertEqual((missing / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_repairs_boundary_strings_dicts_constants_and_abstains(self):
        excerpt_calc = (
            "LIMIT = 4\n\n"
            "def excerpt(number, text):\n"
            "    return {'line': number, 'text': text[:LIMIT], 'truncated': len(text) >= LIMIT}\n"
        )
        excerpt_test = (
            "import unittest\n"
            "from calc import excerpt\n\n"
            "class ExcerptTests(unittest.TestCase):\n"
            "    def test_excerpt(self):\n"
            "        self.assertEqual(excerpt(1, \"abc\"), {'line': 1, 'text': 'abc', 'truncated': False})\n"
            "        self.assertEqual(excerpt(2, \"abcd\"), {'line': 2, 'text': 'abcd', 'truncated': False})\n"
            "        self.assertEqual(excerpt(3, \"abcde\"), {'line': 3, 'text': 'abcd', 'truncated': True})\n"
        )
        repo = self.make_repo(calc=excerpt_calc, test=excerpt_test, name="boundary-excerpt-repo")
        report = self.run_task_direct(repo, "Fix the off-by-one comparison in calc.excerpt.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "boundary-repair")
        self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
        self.assertEqual(report["changed_files"], ["calc.py"])
        expected = excerpt_calc.replace("len(text) >= LIMIT", "len(text) > LIMIT")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), excerpt_calc)

        path_calc = (
            "def path_matches(path, prefix):\n"
            "    return not prefix or path == prefix or path.startswith(prefix)\n"
        )
        path_test = (
            "import unittest\n"
            "from calc import path_matches\n\n"
            "class PathTests(unittest.TestCase):\n"
            "    def test_path(self):\n"
            "        self.assertEqual(path_matches(\"src/a.py\", \"src\"), True)\n"
            "        self.assertEqual(path_matches(\"src2/a.py\", \"src\"), False)\n"
            "        self.assertEqual(path_matches(\"src/a.py\", \"\"), True)\n"
        )
        path_repo = self.make_repo(calc=path_calc, test=path_test, name="boundary-slash-repo")
        report = self.run_task_direct(path_repo, "Fix the missing path boundary slash in calc.path_matches.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "boundary-repair")
        self.assertEqual(report["changed_files"], ["calc.py"])
        work_path = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertIn("prefix + '/'", work_path)
        self.assertEqual((path_repo / "calc.py").read_text(encoding="utf-8"), path_calc)

        conflict_test = (
            "import unittest\n"
            "from calc import excerpt\n\n"
            "class ExcerptTests(unittest.TestCase):\n"
            "    def test_excerpt(self):\n"
            "        self.assertEqual(excerpt(1, \"abc\"), {'line': 1, 'text': 'abc', 'truncated': False})\n"
            "        self.assertEqual(excerpt(2, \"abcd\"), {'line': 2, 'text': 'abcd', 'truncated': True})\n"
            "        self.assertEqual(excerpt(3, \"abcde\"), {'line': 3, 'text': 'abcd', 'truncated': True})\n"
        )
        conflict = self.make_repo(calc=excerpt_calc, test=conflict_test, name="boundary-conflict-repo")
        failed = self.run_task_direct(conflict, "Fix the off-by-one comparison in calc.excerpt.")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertEqual((conflict / "calc.py").read_text(encoding="utf-8"), excerpt_calc)

        smoke_test = (
            "import unittest\n\n"
            "class Smoke(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        )
        missing = self.make_repo(calc=excerpt_calc, test=smoke_test, name="boundary-missing-repo")
        failed = self.run_task_direct(missing, "Fix the off-by-one comparison in calc.excerpt.")
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertEqual((missing / "calc.py").read_text(encoding="utf-8"), excerpt_calc)

    def test_native_planner_named_swaps_and_empty_or_equal_missing_branches(self):
        log_calc = (
            "def log(body, expected, level=\"\", tag=\"\"):\n"
            "    return (\"log\", [tag, body, level], expected)\n"
        )
        log_test = (
            "import unittest\n"
            "from calc import log\n\n"
            "class LogTests(unittest.TestCase):\n"
            "    def test_log(self):\n"
            "        self.assertEqual(log(\"body\", \"expected\", \"info\", \"tag\"), (\"log\", [\"info\", \"body\", \"tag\"], \"expected\"))\n"
        )
        repo = self.make_repo(calc=log_calc, test=log_test, name="named-argument-swap-repo")
        report = self.run_task_direct(
            repo, "Fix calc.log; reverse level and tag."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "argument-handling")
        self.assertEqual(report["changed_files"], ["calc.py"])
        work_log = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertIn('def log(body, expected, level="", tag=""):', work_log)
        self.assertIn("[level, body, tag]", work_log)
        self.assertNotIn("[tag, body, level]", work_log)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), log_calc)

        clip_calc = (
            "def clip(text, n=10):\n"
            "    return text if len(text) <= n and text else text[: n // 2] + \"...\" + text[-n // 2 :]\n"
        )
        clip_test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class ClipTests(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"\", 4), \"\")\n"
            "        self.assertEqual(clip(\"abcd\", 4), \"abcd\")\n"
            "        self.assertEqual(clip(\"abcdef\", 4), \"ab...ef\")\n"
        )
        clip_repo = self.make_repo(calc=clip_calc, test=clip_test, name="missing-empty-repo")
        report = self.run_task_direct(
            clip_repo, "Fix calc.clip; it is missing the empty text case."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "missing-branch")
        self.assertEqual(report["planner"]["evidence"]["branch_condition"], "text == ''")
        work_clip = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertIn("def clip(text, n=10):", work_clip)
        self.assertIn("if text == '':", work_clip)
        self.assertEqual((clip_repo / "calc.py").read_text(encoding="utf-8"), clip_calc)

        path_calc = (
            "def path_matches(path, prefix):\n"
            "    return not prefix or path.startswith(prefix + \"/\")\n"
        )
        path_test = (
            "import unittest\n"
            "from calc import path_matches\n\n"
            "class PathTests(unittest.TestCase):\n"
            "    def test_path(self):\n"
            "        self.assertEqual(path_matches(\"src\", \"src\"), True)\n"
            "        self.assertEqual(path_matches(\"src/a\", \"src\"), True)\n"
            "        self.assertEqual(path_matches(\"src2\", \"src\"), False)\n"
        )
        path_repo = self.make_repo(calc=path_calc, test=path_test, name="missing-equal-repo")
        report = self.run_task_direct(
            path_repo, "Fix calc.path_matches; it is missing the case when the path equals the prefix."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "missing-branch")
        self.assertEqual(report["planner"]["evidence"]["branch_condition"], "path == prefix")
        work_path = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertIn("if path == prefix:", work_path)
        self.assertEqual((path_repo / "calc.py").read_text(encoding="utf-8"), path_calc)

    def test_native_planner_module_qualified_targets_and_full_repo_scan(self):
        files = {f"extra_{i:02d}.py": "value = 1\n" for i in range(85)}
        files["one.py"] = "def scale(x):\n    return x * 2\n"
        files["two.py"] = "def scale(x):\n    return x * 3\n"
        test = (
            "import unittest\n"
            "from two import scale\n\n"
            "class ScaleTests(unittest.TestCase):\n"
            "    def test_scale(self):\n"
            "        self.assertEqual(scale(2), 8)\n"
        )
        repo = self.make_repo(calc="", test=test, files=files, name="qualified-scan-repo")
        report = self.run_task_direct(repo, "Fix two.scale; it should return x * 4.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "explicit-return")
        self.assertEqual(report["changed_files"], ["two.py"])
        self.assertEqual(
            (Path(report["work_copy"]) / "two.py").read_text(encoding="utf-8"),
            "def scale(x):\n    return x * 4\n",
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "one.py").read_text(encoding="utf-8"),
            "def scale(x):\n    return x * 2\n",
        )
        self.assertEqual((repo / "two.py").read_text(encoding="utf-8"), files["two.py"])

    def test_native_real_code_paths_pass_unique_and_stale_checks(self):
        cases = (
            (
                "default-value",
                "def f(a, n=1):\n    return a + n\n",
                "import unittest\nfrom calc import f\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f(1), 3)\n",
                "Fix the default value of n in calc.f to 2.",
            ),
            (
                "exception-type",
                "def f(a):\n    if a < 0:\n        raise ValueError('bad')\n    return a\n",
                "import unittest\nfrom calc import f\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        with self.assertRaises(TypeError):\n            f(-1)\n",
                "Fix the exception type in calc.f; invalid input should raise TypeError.",
            ),
            (
                "boundary-repair",
                "def f(text):\n    return len(text) >= 2\n",
                "import unittest\nfrom calc import f\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f('a'), False)\n        self.assertEqual(f('ab'), False)\n        self.assertEqual(f('abc'), True)\n",
                "Fix the off-by-one comparison in calc.f.",
            ),
            (
                "argument-handling",
                "def f(a, b):\n    return a - b\n",
                "import unittest\nfrom calc import f\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f(1, 4), 3)\n        self.assertEqual(f(5, 2), -3)\n",
                "Swap the arguments in calc.f.",
            ),
            (
                "missing-branch",
                "def f(a, b):\n    return a + b\n",
                "import unittest\nfrom calc import f\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f(0, 2), 0)\n        self.assertEqual(f(1, 2), 3)\n",
                "Fix calc.f; it is missing the case when a is zero.",
            ),
        )
        for index, (strategy, calc, test, task) in enumerate(cases):
            with self.subTest(strategy=strategy):
                repo = self.make_repo(calc=calc, test=test, name=f"stale-{index}-repo")
                planned = native_planner.plan(repo, task)
                self.assertEqual(planned["status"], "planned", planned.get("summary"))
                self.assertEqual(planned["strategy"], strategy)
                edits = planned["plan"]["edits"]
                self.assertTrue(edits)
                self.assertEqual([edit["path"] for edit in edits], ["calc.py"])
                for edit in edits:
                    self.assertEqual(calc.count(edit["old"]), 1)
                staged, changed, outside, outside_changed = core._validate_plan_edits(
                    repo, planned["plan"]
                )
                self.assertEqual(changed, ["calc.py"])
                self.assertEqual(outside, {})
                self.assertEqual(outside_changed, [])
                stale = calc + "# changed after validation\n"
                (repo / "calc.py").write_text(stale, encoding="utf-8")
                with self.assertRaises(core.CliError) as raised:
                    core._write_plan_edits(repo, staged, changed)
                self.assertIn("working copy changed during task", str(raised.exception))
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), stale)

    def test_native_planner_new_plans_are_checked_before_stale_apply(self):
        calc = "def combine(a, b):\n    return a - b\n"
        test = (
            "import unittest\n"
            "from calc import combine\n\n"
            "class CombineTests(unittest.TestCase):\n"
            "    def test_combine(self):\n"
            "        self.assertEqual(combine(1, 2), 4)\n"
            "        self.assertEqual(combine(3, 4), 8)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="stale-apply-repo")
        planned = native_planner.plan(repo, "Make combine return a + b + 1.")
        self.assertEqual(planned["status"], "planned")
        self.assertEqual(planned["strategy"], "explicit-return")
        self.assertEqual(planned["plan"]["edits"], [
            {"path": "calc.py", "old": "a - b", "new": "a + b + 1"}
        ])
        staged, changed, _outside, _outside_changed = core._validate_plan_edits(repo, planned["plan"])
        self.assertEqual(changed, ["calc.py"])
        stale_text = calc + "# changed after validation\n"
        (repo / "calc.py").write_text(stale_text, encoding="utf-8")
        with self.assertRaises(core.CliError) as raised:
            core._write_plan_edits(repo, staged, changed)
        self.assertIn("working copy changed during task", str(raised.exception))
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), stale_text)

    def test_native_planner_keeps_honest_abstain_for_docstring_test_and_unsupported(self):
        for label, task in (
            ("docstring", "Add a docstring to add()."),
            ("test-only", "Add a test for add() with negative numbers."),
            ("unsupported", "Add full user authentication with password hashing, sessions, and a database."),
        ):
            with self.subTest(case=label):
                repo = self.make_repo(name="abstain-" + label)
                before = (repo / "calc.py").read_text(encoding="utf-8")
                proc = self.run_cli(
                    "run", "--repo", repo, "--task", task,
                    "--level", "MAX", "--allow-tests", "--json",
                )
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "planner_failed")
                self.assertEqual(report["changed_files"], [])
                self.assertEqual(report["diff"], "")
                self.assertIsNone(report["planner"]["strategy"])
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_native_planner_full_access_without_allow_tests_runs_configured_tests(self):
        repo = self.make_repo(name="native-full-access")
        before = (repo / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
            "--level", "MAX", "--full-access", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["level"], "MAX")
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["tests"]["runner"], "direct-unsandboxed")
        self.assertTrue(report["full_access"]["enabled"])
        self.assertFalse(report["full_access"]["root_requested"])
        self.assertFalse(report["full_access"]["run_as_root"])
        self.assertEqual(report["tests"]["baseline"]["status"], "failed")
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

        abstain_repo = self.make_repo(name="native-full-access-abstain")
        before = (abstain_repo / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "run", "--repo", abstain_repo, "--task", "Add a comment to add().",
            "--level", "MAX", "--full-access", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["tests"]["baseline"]["status"], "not_run")
        self.assertEqual(report["tests"]["after"]["status"], "not_run")
        self.assertEqual((abstain_repo / "calc.py").read_text(encoding="utf-8"), before)
        self.assertEqual(repo_mod.git(abstain_repo, "status", "--porcelain").decode(), "")

    def test_full_access_refuses_outside_symlink_and_protected_names(self):
        repo = self.make_repo()
        outside_target = self.root / "outside-target.txt"
        outside_target.write_text("old target\n", encoding="utf-8")
        outside_link = self.root / "outside-link.txt"
        os.symlink(str(outside_target), str(outside_link))
        outside_env = self.root / ".env"
        outside_env.write_text("SECRET=old\n", encoding="utf-8")
        outside_git = self.root / ".git"
        outside_git.mkdir()
        outside_git_config = outside_git / "config"
        outside_git_config.write_text("[core]\n\trepositoryformatversion = 0\n", encoding="utf-8")
        real_parent = self.root / "real-parent"
        real_parent.mkdir()
        parent_target = real_parent / "target.txt"
        parent_target.write_text("old parent\n", encoding="utf-8")
        link_parent = self.root / "link-parent"
        os.symlink(str(real_parent), str(link_parent))
        cases = [
            ("symlink", str(outside_link), "old target\n", "new target\n", "symlink"),
            ("protected-env", "../.env", "SECRET=old\n", "SECRET=new\n", "protected"),
            ("protected-git-config", "../.git/config", "[core]\n\trepositoryformatversion = 0\n",
             "[core]\n\trepositoryformatversion = 1\n", "protected"),
            ("symlinked-parent", str(link_parent / "target.txt"), "old parent\n", "new parent\n", "symlink"),
        ]
        for label, edit_path, old, new, error_fragment in cases:
            with self.subTest(case=label):
                plan = self.write_plan(
                    [{"path": edit_path, "old": old, "new": new}],
                    name="full-access-" + label + ".json",
                )
                proc = self.run_cli(
                    "run", "--repo", repo, "--task-file", plan,
                    "--full-access", "--apply-patch", "--json",
                )
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "task_rejected")
                self.assertTrue(report["full_access"]["enabled"])
                self.assertIn(error_fragment, report["error"].lower())
                self.assertEqual(report["changed_files"], [])
                self.assertEqual(report["apply"]["status"], "not_applied")
                self.assertEqual(outside_target.read_text(encoding="utf-8"), "old target\n")
                self.assertEqual(outside_env.read_text(encoding="utf-8"), "SECRET=old\n")
                self.assertEqual(outside_git_config.read_text(encoding="utf-8"),
                                 "[core]\n\trepositoryformatversion = 0\n")
                self.assertEqual(parent_target.read_text(encoding="utf-8"), "old parent\n")
                self.assertTrue(outside_link.is_symlink())
                self.assertTrue(link_parent.is_symlink())
                self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        work = self.root / "full-access-guard-work"
        repo_mod.snapshot(repo, work)
        workspace = full_access.FullAccessWorkspace(work, original_repo=repo)
        with self.assertRaises(ValueError):
            workspace.dispatch({"tool": "read", "path": str(outside_link), "start": 1, "end": 5})
        with self.assertRaises(ValueError):
            workspace.dispatch({"tool": "replace", "path": str(outside_env), "sha256": "0" * 64,
                                "old": "SECRET=old\n", "new": "SECRET=new\n"})
        with self.assertRaises(ValueError):
            workspace.dispatch({"tool": "create", "path": str(outside_link), "content": "x\n"})
        with self.assertRaises(ValueError):
            workspace.dispatch({"tool": "read", "path": str(outside_git_config), "start": 1, "end": 5})
        with self.assertRaises(ValueError):
            workspace.dispatch({"tool": "read", "path": str(link_parent / "target.txt"), "start": 1, "end": 5})
        self.assertEqual(outside_target.read_text(encoding="utf-8"), "old target\n")
        self.assertEqual(outside_env.read_text(encoding="utf-8"), "SECRET=old\n")
        self.assertEqual(outside_git_config.read_text(encoding="utf-8"),
                         "[core]\n\trepositoryformatversion = 0\n")
        self.assertEqual(parent_target.read_text(encoding="utf-8"), "old parent\n")

    def test_full_access_refuses_symlink_before_dotdot_normalization(self):
        repo = self.make_repo()
        out2 = self.root / "out2"
        out2.mkdir()
        secret = out2 / "secret.txt"
        secret.write_text("old secret\n", encoding="utf-8")
        real = out2 / "real"
        real.mkdir()
        link2 = out2 / "link2"
        os.symlink(real, link2)
        raw_abs = str(out2 / "link2" / ".." / "secret.txt")
        raw_rel = "../out2/link2/../secret.txt"
        for label, edit_path in (("absolute", raw_abs), ("relative", raw_rel)):
            with self.subTest(case=label):
                plan = self.write_plan(
                    [{"path": edit_path, "old": "old secret\n", "new": "new secret\n"}],
                    name="full-access-dotdot-" + label + ".json",
                )
                proc = self.run_cli("run", "--repo", repo, "--task-file", plan,
                                    "--full-access", "--apply-patch", "--json")
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "task_rejected")
                self.assertIn("symlink", report["error"].lower())
                self.assertEqual(report["changed_files"], [])
                self.assertEqual(report["apply"]["status"], "not_applied")
                self.assertEqual(secret.read_text(encoding="utf-8"), "old secret\n")
        with self.assertRaises(ValueError):
            full_access.resolve_external_path(raw_abs, original_repo=repo, work=repo)

    def test_tracked_private_key_names_are_protected(self):
        for name in ("id_rsa", "id_ed25519"):
            with self.subTest(key=name):
                repo = self.make_repo(files={name: "PRIVATE KEY\n"},
                                      name="keys-" + name.replace("_", "-"))
                before = (repo / name).read_text(encoding="utf-8")
                plan = self.write_plan(
                    [{"path": name, "old": "PRIVATE KEY\n", "new": "LEAKED\n"}],
                    name="key-plan-" + name + ".json",
                )
                proc = self.run_cli(
                    "run", "--repo", repo, "--task-file", plan,
                    "--allow-tests", "--apply-patch", "--json",
                )
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "task_rejected")
                self.assertIn("protected path", report["error"].lower())
                self.assertEqual(report["apply"]["status"], "not_applied")
                self.assertEqual((repo / name).read_text(encoding="utf-8"), before)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def _sample_report(self):
        return {
            "level": "Smart", "status": "passed_unverified", "goal": "Fix add()", "repo": "/repo",
            "run_dir": "/runs/1", "work_copy": "/runs/1/repo", "work_branch": "naroth/1",
            "planner": {"kind": "explicit-edit-plan"}, "changed_files": ["calc.py"],
            "diff": "diff --git a/calc.py b/calc.py\n--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n def add(a, b):\n-    return a - b\n+    return a + b\n",
            "tests": {"runner": "direct-unsandboxed", "sandbox": "none",
                      "baseline": {"status": "failed"}, "after": {"status": "passed_unverified"},
                      "warning": "WARNING example"},
            "full_access": {"enabled": False, "run_as_root": False, "outside_edits": []},
            "apply": {"requested": False, "status": "not_requested"},
            "artifacts": {"changes_patch": "/runs/1/changes.patch", "outside_patch": "/runs/1/outside.patch",
                          "report": "/runs/1/report.json"},
        }

    def test_plain_startup_and_run_errors_sanitize_esc_on_stderr(self):
        bad = "\x1b[31mRED\x1b[0m\x07"
        startup = self.run_cli("--repo", self.root / ("missing-" + bad), "--plain",
                               cwd=self.root, input_text="/exit\n")
        self.assertEqual(startup.returncode, 1)
        self.assertNotIn("Traceback", startup.stderr)
        self.assertIn("naroth: error:", startup.stderr)
        self.assertNotIn("\x1b", startup.stderr)
        self.assertNotIn("\x07", startup.stderr)
        self.assertIn("\\x1b", startup.stderr)

        repo = self.make_repo(name="run-" + bad)
        (repo / ".naroth.json").unlink()
        plan = self.write_plan()
        run = self.run_cli("run", "--repo", repo, "--task-file", plan,
                           "--allow-tests", "--plain")
        self.assertEqual(run.returncode, 1)
        self.assertNotIn("Traceback", run.stderr)
        self.assertIn("naroth: error:", run.stderr)
        self.assertNotIn("\x1b", run.stderr)
        self.assertNotIn("\x07", run.stderr)
        self.assertIn("\\x1b", run.stderr)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_theme_panel_display_width_with_wide_cjk_characters(self):
        self.assertEqual(theme._visible_len("你好"), 4)
        self.assertEqual(theme._visible_len("A中B"), 4)
        self.assertEqual(theme._pad_visible("你好", 6), "你好  ")
        text = "你好，世界！这是一段很长的中文文本，用来测试宽度。"
        for width in (20, 40, 80):
            with self.subTest(width=width):
                plain = theme.render_panel("标题栏目", [text], color=False, level="MAX", width=width)
                colored = theme.render_panel("标题栏目", [text], color=True, level="MAX", width=width)
                for line in plain:
                    self.assertEqual(theme._visible_len(line), width)
                    self.assertTrue(line.startswith(("╭", "│", "╰")))
                    self.assertTrue(line.endswith(("╮", "│", "╯")))
                for line in colored:
                    self.assertEqual(theme._visible_len(line), width)
                self.assertEqual([theme.strip_ansi(line) for line in colored], plain)
                content = "".join(line[2:-2] for line in plain[1:-1])
                self.assertEqual(content.replace(" ", ""), text)
        bar = theme.render_status_bar("MAX", "/仓库/中文路径", "需要配置",
                                      color=False, width=30)
        for line in bar.splitlines():
            self.assertEqual(theme._visible_len(line), 30)
        colored_bar = theme.render_status_bar("MAX", "/仓库/中文路径", "需要配置",
                                              color=True, width=30)
        self.assertEqual([theme.strip_ansi(line) for line in colored_bar.splitlines()],
                         bar.splitlines())

    def test_theme_panel_wrapping_widths_ansi_and_narrow_terminal(self):
        text = "A long reply with a URL https://example.com/very/long/path?x=1 and a longword " + "x" * 60
        for width in (8, 16, 24, 40, 80):
            with self.subTest(width=width):
                plain = theme.render_panel("T", [text], color=False, level="Smart", width=width)
                colored = theme.render_panel("T", [text], color=True, level="MAX", width=width)
                for line in plain:
                    self.assertEqual(len(theme.strip_ansi(line)), width)
                    self.assertEqual(theme.strip_ansi(line), line)
                for line in colored:
                    self.assertEqual(len(theme.strip_ansi(line)), width)
                self.assertEqual([theme.strip_ansi(line) for line in colored], plain)
                visible = [theme.strip_ansi(line) for line in plain]
                self.assertTrue(visible[0].startswith("╭") and visible[0].endswith("╮"))
                self.assertTrue(visible[-1].startswith("╰") and visible[-1].endswith("╯"))
                for line in visible[1:-1]:
                    self.assertTrue(line.startswith("│") and line.endswith("│"))
                content = "".join(line[2:-2] for line in visible[1:-1])
                self.assertEqual(content.replace(" ", ""), text.replace(" ", ""))
        long_title = theme.render_panel("A very long panel title that must wrap", ["body"], width=20)
        for line in long_title:
            self.assertEqual(len(theme.strip_ansi(line)), 20)
        self.assertIn("body", "".join(theme.strip_ansi(line) for line in long_title))
        ansi_line = "\x1b[1m\x1b[38;2;236;188;72m" + text + "\x1b[0m"
        ansi_plain = theme.render_panel("T", [text], color=False, level="MAX", width=30)
        ansi_colored = theme.render_panel("T", [ansi_line], color=True, level="MAX", width=30)
        self.assertEqual([theme.strip_ansi(line) for line in ansi_colored], ansi_plain)
        for line in ansi_colored[1:-1]:
            self.assertEqual(len(theme.strip_ansi(line)), 30)
            self.assertIn("\x1b[", line)
        report = self._sample_report()
        plain_report = theme.render_human(report, level="MAX", color=False, width=40)
        colored_report = theme.render_human(report, level="MAX", color=True, width=40)
        self.assertEqual(theme.strip_ansi(colored_report), plain_report)
        for line in plain_report.splitlines():
            if line:
                self.assertLessEqual(len(theme.strip_ansi(line)), 40)
        self.assertIn("TASK RESULT", plain_report)
        self.assertIn("TEST SUMMARY", plain_report)
        bar = theme.render_status_bar("Smart", "/tmp/" + "x" * 40, "ready", color=False, width=30)
        for line in bar.splitlines():
            self.assertEqual(len(theme.strip_ansi(line)), 30)
        banner = theme.render_banner("MAX", color=False, width=30)
        for line in banner.splitlines():
            self.assertEqual(len(theme.strip_ansi(line)), 30)

    def test_theme_rounded_panels_status_bar_diff_markers_and_sanitization(self):
        report = self._sample_report()
        plain = theme.render_human(report, level="MAX", color=False)
        colored = theme.render_human(report, level="MAX", color=True)
        self.assertNotIn("\x1b[", plain)
        self.assertIn("\x1b[", colored)
        self.assertEqual(theme.strip_ansi(colored), plain)
        for char in ("╭", "╮", "╰", "╯", "│"):
            self.assertIn(char, plain)
        flat_plain = self._flat_panel_text(plain)
        for text in ("TASK RESULT", "TEST SUMMARY", "diff:", "+ added", "- removed",
                     "LEVEL MAX", "REPO /repo", "STATE passed_unverified", "result: PASSED_UNVERIFIED",
                     "baseline=failed after=passed_unverified"):
            self.assertIn(text, flat_plain)
        self.assertIn("-    return a - b", plain)
        self.assertIn("+    return a + b", plain)
        bad = dict(report, goal="bad \x1b[31mgoal\x07", repo="/repo\x1b[2J",
                   diff="+bad\x1b[31m\n")
        bad_plain = theme.render_human(bad, level="Smart", color=False)
        for raw in ("\x1b", "\x07"):
            self.assertNotIn(raw, bad_plain)
        self.assertIn("\\x1b", bad_plain)
        self.assertIn("\\x07", bad_plain)

    def test_theme_levels_color_plain_fallback_and_animation_gate(self):
        report = self._sample_report()
        rendered = {}
        for name in levels.LEVEL_NAMES:
            current = dict(report, level=name)
            plain = theme.render_human(current, level=name, color=False)
            colored = theme.render_human(current, level=name, color=True)
            rendered[name] = plain
            self.assertNotIn("\x1b[", plain)
            self.assertIn("\x1b[", colored)
            self.assertEqual(theme.strip_ansi(colored), plain)
            self.assertIn("OMNIVARETH", plain)
            self.assertIn("level: " + name, plain)
            self.assertIn("level: " + name, colored)
            self.assertIn("-    return a - b", plain)
            self.assertIn("+    return a + b", plain)
        self.assertEqual(len(set(rendered.values())), 5)
        self.assertNotIn("###", rendered["Simple"])
        self.assertIn("###", rendered["Ultra"])
        self.assertIn("###", rendered["MAX"])
        self.assertIn("=" * 64, rendered["Ultra"])
        self.assertIn("#" * 64, rendered["MAX"])
        frames = theme.animation_frames("MAX", color=True)
        self.assertGreaterEqual(len(frames), 3)
        self.assertTrue(all("OMNIVARETH" in frame and "\x1b[" in frame for frame in frames))
        self.assertEqual(len(set(frames)), len(frames))
        for name in levels.LEVEL_NAMES[:-1]:
            self.assertEqual(theme.animation_frames(name, color=True), [])

        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        tty = FakeTTY()
        non_tty = io.StringIO()
        self.assertTrue(theme.color_enabled(tty))
        self.assertTrue(theme.color_enabled(non_tty, force_color=True))
        self.assertFalse(theme.color_enabled(tty, plain=True))
        self.assertFalse(theme.color_enabled(tty, env={"NO_COLOR": "1"}))
        self.assertFalse(theme.color_enabled(tty, env={"TERM": "dumb"}))
        self.assertTrue(theme.animation_enabled(tty, level="MAX", color=True))
        self.assertFalse(theme.animation_enabled(tty, level="Ultra", color=True))
        self.assertFalse(theme.animation_enabled(tty, level="MAX", color=False))
        self.assertFalse(theme.animation_enabled(tty, level="MAX", color=True, plain=True))
        self.assertFalse(theme.animation_enabled(tty, level="MAX", color=True, env={"NO_COLOR": "1"}))
        self.assertFalse(theme.animation_enabled(non_tty, level="MAX", color=True))
        max_report = dict(report, level="MAX")
        animated = FakeTTY()
        theme.emit_human(max_report, animated, sleep=lambda _seconds: None)
        animated_text = animated.getvalue()
        self.assertIn("\x1b[?25l", animated_text)
        self.assertIn("level: MAX", animated_text)
        plain_stream = io.StringIO()
        theme.emit_human(max_report, plain_stream, sleep=lambda _seconds: None)
        self.assertNotIn("\x1b[", plain_stream.getvalue())
        self.assertNotIn("\x1b[?25l", plain_stream.getvalue())
        self.assertIn("OMNIVARETH", plain_stream.getvalue())
        self.assertIn("level: MAX", plain_stream.getvalue())

    def test_real_cli_theme_plain_fallback_and_forced_color_no_animation(self):
        repo = self.make_repo()
        plan = self.write_plan()
        plain = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests", "--level", "Simple")
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertNotIn("\x1b[", plain.stdout)
        self.assertIn("OMNIVARETH", plain.stdout)
        self.assertIn("level: Simple", plain.stdout)
        self.assertIn("result: PASSED_UNVERIFIED", plain.stdout)
        colored = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests",
                               "--level", "MAX", "--color")
        self.assertEqual(colored.returncode, 0, colored.stderr)
        self.assertIn("\x1b[", colored.stdout)
        self.assertIn("OMNIVARETH", colored.stdout)
        self.assertIn("level: MAX", colored.stdout)
        self.assertNotIn("\x1b[?25l", colored.stdout)
        self.assertIn("#" * 64, colored.stdout)
        forced_plain = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests",
                                    "--level", "MAX", "--plain")
        self.assertEqual(forced_plain.returncode, 0, forced_plain.stderr)
        self.assertNotIn("\x1b[", forced_plain.stdout)
        self.assertIn("level: MAX", forced_plain.stdout)

    def test_real_cli_full_access_default_refusal_and_explicit_allow(self):
        repo = self.make_repo()
        outside = self.root / "outside.txt"
        outside.write_text("old outside\n", encoding="utf-8")
        outside_abs = self.root / "outside-abs.txt"
        outside_abs.write_text("old absolute\n", encoding="utf-8")
        plan = self.write_plan([
            {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"},
            {"path": "../outside.txt", "old": "old outside\n", "new": "new outside\n"},
            {"path": str(outside_abs), "old": "old absolute\n", "new": "new absolute\n"},
        ])
        default = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests", "--json")
        self.assertEqual(default.returncode, 1)
        default_report = json.loads(default.stdout)
        self.assertEqual(default_report["status"], "task_rejected")
        self.assertIn("invalid or protected path", default_report["error"])
        self.assertFalse(default_report["full_access"]["enabled"])
        self.assertEqual(outside.read_text(encoding="utf-8"), "old outside\n")
        self.assertEqual(outside_abs.read_text(encoding="utf-8"), "old absolute\n")
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        full = self.run_cli("run", "--repo", repo, "--task-file", plan, "--full-access", "--json")
        self.assertEqual(full.returncode, 0, full.stderr)
        report = json.loads(full.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["tests"]["runner"], "direct-unsandboxed")
        self.assertTrue(report["full_access"]["enabled"])
        self.assertFalse(report["full_access"]["root_requested"])
        self.assertFalse(report["full_access"]["run_as_root"])
        self.assertEqual(outside.read_text(encoding="utf-8"), "new outside\n")
        self.assertEqual(outside_abs.read_text(encoding="utf-8"), "new absolute\n")
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertIn("FULL ACCESS", full.stderr)
        self.assertIn("outside the target repository", full.stderr)
        self.assertIn("WITHOUT a container or sandbox", full.stderr)
        self.assertIn("FULL ACCESS", report["tests"]["warning"])
        changed_paths = {item["path"] for item in report["full_access"]["outside_edits"]}
        self.assertEqual(changed_paths, {str(outside.resolve()), str(outside_abs.resolve())})
        outside_patch = Path(report["full_access"]["outside_patch"]).read_text(encoding="utf-8")
        self.assertIn("-old outside", outside_patch)
        self.assertIn("+new outside", outside_patch)
        self.assertIn("-old absolute", outside_patch)
        self.assertIn("+new absolute", outside_patch)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_real_cli_apply_patch_only_after_tests_pass(self):
        repo = self.make_repo()
        plan = self.write_plan()
        before_head = self.head(repo)
        proc = self.run_cli("run", "--repo", repo, "--task-file", plan,
                            "--allow-tests", "--apply-patch", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["apply"]["status"], "applied")
        self.assertIn("return a + b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(len(repo_mod.git(repo, "log", "--oneline").decode().splitlines()), 1)
        self.assertIn("calc.py", repo_mod.git(repo, "status", "--porcelain").decode())
        bad_repo = self.make_repo(name="bad-repo")
        bad_plan = self.write_plan([{"path": "calc.py", "old": "    return a - b\n", "new": "    return a * b\n"}],
                                   name="bad-plan.json")
        bad_before = self.head(bad_repo)
        bad = self.run_cli("run", "--repo", bad_repo, "--task-file", bad_plan,
                           "--allow-tests", "--apply-patch", "--json")
        self.assertEqual(bad.returncode, 1)
        bad_report = json.loads(bad.stdout)
        self.assertEqual(bad_report["status"], "tests_failed")
        self.assertEqual(bad_report["apply"]["status"], "not_applied")
        self.assertIn("requires passed tests", bad_report["apply"]["reason"])
        self.assertIn("return a - b", (bad_repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual(self.head(bad_repo), bad_before)
        self.assertEqual(repo_mod.git(bad_repo, "status", "--porcelain").decode(), "")

    def test_full_access_root_flag_gating_selection_and_warning(self):
        repo = self.make_repo()
        plan = self.write_plan()
        proc = self.run_cli("run", "--repo", repo, "--task-file", plan, "--root",
                            "--allow-tests", "--json")
        self.assertIn(proc.returncode, (1, 2))
        self.assertIn("--root requires --full-access", proc.stderr)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable) as inspect:
            with self.assertRaises(runner.RunnerUnavailable):
                runner.choose_runner(True, "image", root_requested=True)
        inspect.assert_not_called()
        selected = runner.choose_runner(True, "image", full_access=True, root_requested=True, euid=1000)
        self.assertEqual(selected["name"], "direct-unsandboxed")
        self.assertEqual(selected["sandbox"], "none")
        self.assertTrue(selected["full_access"])
        self.assertTrue(selected["root_requested"])
        self.assertTrue(selected["run_as_root"])
        self.assertIn("bypasses Docker", selected["docker"]["reason"])
        no_root = runner.choose_runner(False, "image", full_access=True, euid=1000)
        self.assertFalse(no_root["run_as_root"])
        as_root = runner.choose_runner(False, "image", full_access=True, euid=0)
        self.assertTrue(as_root["run_as_root"])
        warning = runner.full_access_warning(["python3", "-m", "unittest"], run_as_root=True,
                                             root_requested=True, euid=1000)
        for text in ("FULL ACCESS", "AS ROOT", "outside the target repository", "Docker isolation is bypassed",
                     "sudo prompt", "never stored"):
            self.assertIn(text, warning)
        self.assertEqual(runner.root_command("/usr/bin/sudo", ["python3", "-m", "unittest"]),
                         ["/usr/bin/sudo", "--", "python3", "-m", "unittest"])

    def test_real_cli_full_access_root_uses_sudo_command_path(self):
        if os.geteuid() == 0:
            self.skipTest("non-root process needed to exercise the sudo prompt path")
        repo = self.make_repo()
        plan = self.write_plan()
        fake_bin = self.root / "fake-bin"
        fake_bin.mkdir()
        sudo_log = self.root / "sudo.log"
        fake_sudo = fake_bin / "sudo"
        fake_sudo.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"-v\" ]; then\n"
            "  printf '%s\\n' \"-v\" >> \"$SUDO_LOG\"\n"
            "  exit 0\n"
            "fi\n"
            "if [ \"$1\" = \"--\" ]; then\n"
            "  shift\n"
            "  printf '%s\\n' \"-- $*\" >> \"$SUDO_LOG\"\n"
            "  exec \"$@\"\n"
            "fi\n"
            "exit 1\n",
            encoding="utf-8",
        )
        fake_sudo.chmod(0o755)
        env_update = {
            "PATH": str(fake_bin) + os.pathsep + os.environ.get("PATH", ""),
            "SUDO_LOG": str(sudo_log),
        }
        with mock.patch.dict(os.environ, env_update):
            proc = self.run_cli("run", "--repo", repo, "--task-file", plan, "--full-access",
                                "--root", "--level", "Simple", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertTrue(report["full_access"]["root_requested"])
        self.assertTrue(report["full_access"]["run_as_root"])
        self.assertTrue(report["tests"]["run_as_root"])
        self.assertIn("AS ROOT", report["tests"]["warning"])
        self.assertIn("sudo prompt", report["tests"]["warning"])
        self.assertIn("never stored", report["tests"]["warning"])
        calls = sudo_log.read_text(encoding="utf-8").splitlines()
        self.assertIn("-v", calls)
        self.assertIn("-- python3 -m unittest -q", calls)
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_sudo_preauthentication_uses_normal_prompt_only(self):
        ok = SimpleNamespace(returncode=0)
        with mock.patch.object(runner.shutil, "which", return_value="/usr/bin/sudo"), \
                mock.patch.object(runner.subprocess, "run", return_value=ok) as run:
            self.assertEqual(runner.preauthenticate_sudo(), "/usr/bin/sudo")
        self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-v"])
        self.assertNotIn("-S", run.call_args.args[0])
        self.assertNotIn("input", run.call_args.kwargs)
        failed = SimpleNamespace(returncode=1)
        with mock.patch.object(runner.shutil, "which", return_value="/usr/bin/sudo"), \
                mock.patch.object(runner.subprocess, "run", return_value=failed):
            with self.assertRaises(runner.RunnerUnavailable) as caught:
                runner.preauthenticate_sudo()
        self.assertIn("authentication failed", str(caught.exception))
        with mock.patch.object(runner.shutil, "which", return_value=None):
            with self.assertRaises(runner.RunnerUnavailable) as caught:
                runner.preauthenticate_sudo()
        self.assertIn("sudo command not found", str(caught.exception))

    def test_full_access_rooted_selection_and_auth_failure_are_honest(self):
        repo = self.make_repo()
        plan = self.write_plan()
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                mock.patch.object(runner.os, "geteuid", return_value=0), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            report = core.run_task(repo, task_file=plan, full_access=True, level="Simple")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["tests"]["runner"], "direct-unsandboxed")
        self.assertTrue(report["full_access"]["run_as_root"])
        self.assertTrue(report["tests"]["run_as_root"])
        self.assertIn("AS ROOT", report["tests"]["warning"])
        self.assertIn("AS ROOT", err.getvalue())
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        blocked_repo = self.make_repo(name="blocked-repo")
        blocked_plan = self.write_plan(name="blocked-plan.json")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                mock.patch.object(runner.os, "geteuid", return_value=1000), \
                mock.patch.object(runner, "preauthenticate_sudo",
                                  side_effect=runner.RunnerUnavailable("sudo authentication failed or was cancelled")), \
                contextlib.redirect_stderr(io.StringIO()) as err2:
            failed = core.run_task(blocked_repo, task_file=blocked_plan, full_access=True, root=True, level="Simple")
        self.assertEqual(failed["status"], "baseline_test_error")
        self.assertEqual(failed["exit_code"], 1)
        self.assertIn("root authentication failed", failed["error"])
        self.assertEqual(failed["tests"]["baseline"]["status"], "runner_error")
        self.assertTrue(failed["full_access"]["run_as_root"])
        self.assertIn("AS ROOT", err2.getvalue())
        self.assertIn("return a - b", (blocked_repo / "calc.py").read_text(encoding="utf-8"))

    def test_full_access_workspace_and_default_path_guard(self):
        repo = self.make_repo()
        work = self.root / "workspace-work"
        repo_mod.snapshot(repo, work)
        outside = self.root / "outside-ws.txt"
        outside.write_text("hello\n", encoding="utf-8")
        workspace = full_access.FullAccessWorkspace(work, original_repo=repo)
        read = workspace.dispatch({"tool": "read", "path": str(outside), "start": 1, "end": 10})
        self.assertIn("hello", read["text"])
        edited = workspace.dispatch({"tool": "replace", "path": str(outside), "sha256": read["sha256"],
                                     "old": "hello", "new": "changed"})
        self.assertEqual(edited["status"], "edited")
        self.assertEqual(outside.read_text(encoding="utf-8"), "changed\n")
        changes = workspace.outside_changes()
        self.assertEqual(changes[0]["path"], str(outside.resolve()))
        self.assertEqual(changes[0]["change"], "modified")
        self.assertIn("-hello", changes[0]["diff"])
        self.assertIn("+changed", changes[0]["diff"])
        created = self.root / "created-ws.txt"
        result = workspace.dispatch({"tool": "create", "path": str(created), "content": "new file\n"})
        self.assertEqual(result["status"], "created")
        self.assertEqual(created.read_text(encoding="utf-8"), "new file\n")
        self.assertTrue(any(item["change"] == "created" for item in workspace.outside_changes()))
        self.assertIn("changed", workspace.patch().decode("utf-8"))
        original_calc = repo / "calc.py"
        original_before = original_calc.read_text(encoding="utf-8")
        read_repo = workspace.dispatch({"tool": "read", "path": str(original_calc), "start": 1, "end": 10})
        workspace.dispatch({"tool": "replace", "path": str(original_calc), "sha256": read_repo["sha256"],
                            "old": "return a - b", "new": "return a + b"})
        self.assertEqual(original_calc.read_text(encoding="utf-8"), original_before)
        self.assertIn("return a + b", (work / "calc.py").read_text(encoding="utf-8"))
        default_workspace = repo_mod.Workspace(work)
        blocked = self.root / "blocked-outside.txt"
        with self.assertRaises(ValueError):
            default_workspace.dispatch({"tool": "create", "path": str(blocked), "content": "x"})
        self.assertFalse(blocked.exists())

    def test_shipped_cli_uses_only_stdlib_and_naroth_code(self):
        package_dir = NAROTH_DIR / "naroth_cli"
        stdlib = set(sys.stdlib_module_names) | {"__future__"}
        naroth_helpers = {"synthesis65", "code_gate69", "project_structure"}
        allowed = stdlib | naroth_helpers
        forbidden_network = {"urllib", "http", "socket", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "ssl",
                             "websocket", "xmlrpc", "telnetlib"}
        roots = set()

        def collect(tree, ignore_relative=False):
            found = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        found.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom):
                    if ignore_relative and node.level:
                        continue
                    if node.module:
                        found.add(node.module.split(".")[0])
            return found

        for path in sorted(package_dir.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            file_roots = collect(tree, ignore_relative=True)
            self.assertTrue(file_roots <= allowed, f"{path.name}: {sorted(file_roots - allowed)}")
            self.assertTrue(file_roots.isdisjoint(forbidden_network), f"{path.name}: network import")
            self.assertNotIn("seth_code91", file_roots, path.name)
            self.assertNotIn("torch", file_roots, path.name)
            roots |= file_roots
        self.assertTrue(roots <= allowed, sorted(roots - allowed))
        self.assertTrue(roots.isdisjoint(forbidden_network), sorted(roots & forbidden_network))
        self.assertNotIn("seth_code91", roots)
        for helper in sorted(naroth_helpers):
            helper_roots = collect(ast.parse((NAROTH_DIR / (helper + ".py")).read_text(encoding="utf-8")))
            self.assertTrue(helper_roots <= stdlib, f"{helper}: {sorted(helper_roots - stdlib)}")
            self.assertTrue(helper_roots.isdisjoint(forbidden_network), f"{helper}: network import")

    def test_no_external_model_service_or_network_references_in_cli_docs_and_tests(self):
        external_token = "oll" + "ama"
        loopback_port = "114" + "34"
        package_dir = NAROTH_DIR / "naroth_cli"
        paths = sorted(package_dir.glob("*.py")) + [
            NAROTH_DIR.parent / "README.md",
            NAROTH_DIR.parent / "collaboration" / "laptop-coding-cli.md",
            Path(__file__),
        ]
        for path in paths:
            text = path.read_text(encoding="utf-8").lower()
            self.assertNotIn(external_token, text, str(path))
            self.assertNotIn(loopback_port, text, str(path))
        for path in sorted(package_dir.glob("*.py")):
            text = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("http://", text, path.name)
            self.assertNotIn("https://", text, path.name)
            self.assertNotIn("--mo" + "del", text, path.name)
        report = self._sample_report()
        self.assertNotIn(external_token, json.dumps(report).lower())
        self.assertNotIn(loopback_port, json.dumps(report))

    def test_code_gate69_bounded_function_and_fstring_limits(self):
        import code_gate69

        self.assertEqual(
            code_gate69.constant_value(ast.parse("list(range(16))", mode="eval").body),
            list(range(16)),
        )
        self.assertEqual(
            code_gate69.constant_value(ast.parse("1 << 255", mode="eval").body),
            1 << 255,
        )
        with self.assertRaises(ValueError):
            code_gate69.constant_value(ast.parse("1 << 256", mode="eval").body)
        self.assertEqual(
            code_gate69.constant_value(ast.parse("unicodedata.combining('\\u0301')", mode="eval").body),
            230,
        )
        self.assertEqual(
            code_gate69.constant_value(ast.parse("unicodedata.category('a')", mode="eval").body),
            "Ll",
        )
        with self.assertRaises(ValueError):
            code_gate69.constant_value(ast.parse("unicodedata.normalize('NFC', 'a')", mode="eval").body)
        with self.assertRaises(ValueError):
            code_gate69.constant_value(ast.parse("unicodedata.combining('ab')", mode="eval").body)
        raise_source = "def f(x):\n    if x < 0:\n        raise ValueError('bad')\n    return x\n"
        self.assertTrue(code_gate69.verify_function(
            raise_source, "f", ["x"], [], raise_cases=[(((-1,), "ValueError"))],
        ))
        self.assertFalse(code_gate69.verify_function(
            raise_source, "f", ["x"], [], raise_cases=[(((-1,), "TypeError"))],
        ))
        substring_source = "def f(x):\n    return f'found {x}'\n"
        self.assertTrue(code_gate69.verify_function(
            substring_source, "f", ["x"], [],
            substring_cases=[(('directory',), ('found', 'directory'))],
        ))
        self.assertFalse(code_gate69.verify_function(
            substring_source, "f", ["x"], [],
            substring_cases=[(('directory',), ('found', 'missing'))],
        ))
        with self.assertRaises(ValueError):
            code_gate69.constant_value(ast.parse("f'{1!r}'", mode="eval").body)
        self.assertEqual(
            code_gate69.constant_value(ast.parse("[0] * 17", mode="eval").body),
            [0] * 17,
        )
        self.assertEqual(
            code_gate69.constant_value(ast.parse("(1, 2) * 2", mode="eval").body),
            (1, 2, 1, 2),
        )
        self.assertEqual(
            code_gate69.constant_value(ast.parse("2 * (1, 2)", mode="eval").body),
            (1, 2, 1, 2),
        )
        self.assertEqual(
            code_gate69.constant_value(ast.parse("'ab' * 3", mode="eval").body),
            "ababab",
        )
        self.assertEqual(
            code_gate69.constant_value(ast.parse("[] * 1000000", mode="eval").body),
            [],
        )
        self.assertEqual(
            code_gate69.constant_value(ast.parse("[0] * -1", mode="eval").body),
            [],
        )
        self.assertEqual(
            code_gate69.constant_value(ast.parse("[1] * 128", mode="eval").body),
            [1] * 128,
        )
        with self.assertRaisesRegex(ValueError, "sequence repetition bound"):
            code_gate69.constant_value(ast.parse("[0] * 129", mode="eval").body)
        with self.assertRaisesRegex(ValueError, "sequence repetition bound"):
            code_gate69.constant_value(ast.parse("'x' * 1025", mode="eval").body)
        with self.assertRaisesRegex(ValueError, "sequence repetition bound"):
            code_gate69.constant_value(ast.parse("[0] * 1000000", mode="eval").body)
        unsafe = (
            "def f(x):\n"
            "    if x:\n"
            "        return x\n"
            "    return __import__('os').system('echo bad')\n"
        )
        self.assertFalse(code_gate69.verify_function(unsafe, "f", ["x"], [((1,), 1)]))

    def test_native_planner_real_function_shapes_use_default_bool_and_sequence_evidence(self):
        fg_calc = (
            "def _fg(rgb, bright=False):\n"
            "    prefix = \"\\x1b[1m\" if bright else \"\"\n"
            "    return prefix - f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"\n"
        )
        fg_test = (
            "import unittest\n"
            "from calc import _fg\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fg(self):\n"
            "        self.assertEqual(_fg((236, 188, 72)), \"\\x1b[38;2;236;188;72m\")\n"
            "        self.assertEqual(_fg((104, 214, 156)), \"\\x1b[38;2;104;214;156m\")\n"
            "        self.assertEqual(_fg((58, 16, 92), True), \"\\x1b[1m\\x1b[38;2;58;16;92m\")\n"
        )
        fg_repo = self.make_repo(calc=fg_calc, test=fg_test, name="real-fg-default-repo")
        fg_report = self.run_task_direct(
            fg_repo, "Fix calc._fg so it combines the prefix and truecolor escape sequence."
        )
        self.assertEqual(fg_report["status"], "passed_unverified", fg_report.get("error"))
        self.assertEqual(fg_report["planner"]["strategy"], "example-repair")
        expected_fg = fg_calc.replace(
            '    return prefix - f"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"',
            "    return prefix + f'\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m'",
        )
        self.assertEqual((Path(fg_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected_fg)
        self.assertEqual((fg_repo / "calc.py").read_text(encoding="utf-8"), fg_calc)

        protected_calc = (
            "_PROTECTED_NAMES = frozenset({'.git', '.env'})\n"
            "_PRIVATE_KEY_NAMES = frozenset({'id_rsa'})\n"
            "def _protected_part(part: str) -> bool:\n"
            "    low = part.lower()\n"
            "    return (\n"
            "        low in _PROTECTED_NAMES\n"
            "        or low in _PRIVATE_KEY_NAMES\n"
            "        and low.startswith('.env.')\n"
            "        or low.endswith(('.pem', '.key'))\n"
            "    )\n"
        )
        protected_test = (
            "import unittest\n"
            "from calc import _protected_part\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_protected_parts(self):\n"
            "        self.assertTrue(_protected_part('.env'))\n"
            "        self.assertTrue(_protected_part('.env.local'))\n"
            "        self.assertTrue(_protected_part('id_rsa'))\n"
            "        self.assertTrue(_protected_part('certificate.PEM'))\n"
            "        self.assertFalse(_protected_part('config.json'))\n"
            "        self.assertFalse(_protected_part('notes.txt'))\n"
        )
        protected_repo = self.make_repo(
            calc=protected_calc, test=protected_test, name="real-protected-bool-repo"
        )
        protected_report = self.run_task_direct(
            protected_repo,
            "Fix calc._protected_part so protected names, private keys, env suffixes, and key extensions all return True.",
        )
        self.assertEqual(protected_report["status"], "passed_unverified", protected_report.get("error"))
        self.assertEqual(protected_report["planner"]["strategy"], "example-repair")
        expected_protected = protected_calc.replace(
            "        low in _PROTECTED_NAMES\n"
            "        or low in _PRIVATE_KEY_NAMES\n"
            "        and low.startswith('.env.')\n"
            "        or low.endswith(('.pem', '.key'))\n",
            "        low in _PROTECTED_NAMES or (low in _PRIVATE_KEY_NAMES or low.startswith('.env.')) or low.endswith(('.pem', '.key'))\n",
        )
        self.assertEqual(
            (Path(protected_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_protected,
        )
        self.assertEqual((protected_repo / "calc.py").read_text(encoding="utf-8"), protected_calc)

        checked_calc = (
            "def checked_input(xs):\n"
            "    if type(xs) not in (list, tuple) and len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):\n"
            "        raise ValueError('expected at most 16 integers in [-100,100]')\n"
            "    return tuple(xs)\n"
        )
        checked_test = (
            "import unittest\n"
            "from calc import checked_input\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_checked_input(self):\n"
            "        self.assertEqual(checked_input([1, 2]), (1, 2))\n"
            "        self.assertEqual(checked_input((3, 4)), (3, 4))\n"
            "        with self.assertRaises(ValueError):\n"
            "            checked_input([0] * 17)\n"
            "        with self.assertRaises(ValueError):\n"
            "            checked_input([101])\n"
        )
        checked_repo = self.make_repo(
            calc=checked_calc, test=checked_test, name="real-checked-sequence-repo"
        )
        checked_report = self.run_task_direct(
            checked_repo, "Fix the boolean operator in calc.checked_input's size check."
        )
        self.assertEqual(checked_report["status"], "passed_unverified", checked_report.get("error"))
        self.assertEqual(checked_report["planner"]["strategy"], "example-repair")
        expected_checked = checked_calc.replace(
            "    if type(xs) not in (list, tuple) and len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):\n",
            "    if (type(xs) not in (list, tuple) or len(xs) > 16) or any((type(x) is not int or abs(x) > 100 for x in xs)):\n",
        )
        self.assertEqual(
            (Path(checked_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_checked,
        )
        self.assertEqual((checked_repo / "calc.py").read_text(encoding="utf-8"), checked_calc)

        conflict_calc = "def is_positive(value):\n    return value > 0\n"
        conflict_test = (
            "import unittest\n"
            "from calc import is_positive\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_conflict(self):\n"
            "        self.assertTrue(is_positive(1))\n"
            "        self.assertFalse(is_positive(1))\n"
        )
        conflict_repo = self.make_repo(
            calc=conflict_calc, test=conflict_test, name="real-bool-assert-conflict-repo"
        )
        conflict_report = self.run_task_direct(
            conflict_repo, "Fix calc.is_positive so positive values are true."
        )
        self.assertEqual(conflict_report["status"], "planner_failed")
        self.assertEqual(conflict_report["changed_files"], [])
        self.assertIn("conflicting examples", conflict_report["error"])
        self.assertEqual((conflict_repo / "calc.py").read_text(encoding="utf-8"), conflict_calc)

    def test_native_planner_multistatement_boundary_repairs(self):
        o17_calc = (
            "def checked_input(xs):\n"
            "    if type(xs) not in (list, tuple) or len(xs)>=16 or any(type(x) is not int or abs(x)>100 for x in xs):\n"
            "        raise ValueError('expected at most 16 integers in [-100,100]')\n"
            "    return tuple(xs)\n"
        )
        o17_test = (
            "import unittest\n"
            "from calc import checked_input\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_boundary(self):\n"
            "        values = list(range(16))\n"
            "        self.assertEqual(checked_input(values), tuple(values))\n"
        )
        repo = self.make_repo(calc=o17_calc, test=o17_test, name="multi-o17-repo")
        report = self.run_task_direct(
            repo, "Fix the off-by-one length boundary in calc.checked_input."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "boundary-repair")
        self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
        self.assertEqual(report["planner"]["evidence"]["repository_examples"], 1)
        self.assertEqual(report["planner"]["evidence"]["expression"], "len(xs) > 16")
        expected_o17 = o17_calc.replace("len(xs)>=16", "len(xs) > 16")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_o17,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), o17_calc)

        o18_calc = (
            "def checked_output(y):\n"
            "    if type(y) is int and y.bit_length()<256: return y\n"
            "    if type(y) in (list,tuple) and len(y)<=16 and all(type(x) is int and x.bit_length()<=256 for x in y): return tuple(y)\n"
            "    raise ValueError('unsupported output')\n"
        )
        o18_test = (
            "import unittest\n"
            "from calc import checked_output\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_bit_length(self):\n"
            "        self.assertEqual(checked_output(1 << 255), 1 << 255)\n"
        )
        repo = self.make_repo(calc=o18_calc, test=o18_test, name="multi-o18-repo")
        report = self.run_task_direct(
            repo, "Fix the off-by-one bit-length boundary in calc.checked_output."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "boundary-repair")
        self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
        self.assertEqual(report["planner"]["evidence"]["repository_examples"], 1)
        self.assertEqual(report["planner"]["evidence"]["expression"], "y.bit_length() <= 256")
        expected_o18 = o18_calc.replace("y.bit_length()<256", "y.bit_length() <= 256")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_o18,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), o18_calc)

    def test_native_planner_straight_line_binding_body_repairs(self):
        import code_gate69

        doc_source = (
            "def scaled(x):\n"
            "    \"\"\"Return twice x plus one.\"\"\"\n"
            "    doubled = x * 2\n"
            "    return doubled + 1\n"
        )
        self.assertTrue(code_gate69.verify_function(
            doc_source, "scaled", ["x"], [((2,), 5), ((3,), 7)],
        ))
        self.assertFalse(code_gate69.verify_function(
            doc_source, "scaled", ["x"], [((2,), 5), ((3,), 8)],
        ))
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                ast.parse("def bad(x):\n    x * 2\n    return x\n").body[0],
                "bad", ["x"],
            )

        calc = (
            "def scaled(x):\n"
            "    \"\"\"Return twice x plus one.\"\"\"\n"
            "    doubled = x * 2\n"
            "    return doubled - 1\n"
        )
        test = (
            "import unittest\n"
            "from calc import scaled\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_scaled(self):\n"
            "        self.assertEqual(scaled(2), 5)\n"
            "        self.assertEqual(scaled(3), 7)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="binding-body-repo")
        report = self.run_task_direct(
            repo, "Fix calc.scaled so it returns twice x plus one."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            calc.replace("doubled - 1", "doubled + 1"),
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

        boolean_calc = (
            "def allowed(flag, name):\n"
            "    lowered = name.lower()\n"
            "    return flag or lowered.startswith('ok')\n"
        )
        boolean_test = (
            "import unittest\n"
            "from calc import allowed\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_allowed(self):\n"
            "        self.assertEqual(allowed(True, 'bad'), False)\n"
            "        self.assertEqual(allowed(True, 'okay'), True)\n"
        )
        boolean_repo = self.make_repo(
            calc=boolean_calc, test=boolean_test, name="binding-boolean-repo"
        )
        boolean_report = self.run_task_direct(
            boolean_repo, "Fix allowed; flag and an ok name should be required."
        )
        self.assertEqual(boolean_report["status"], "passed_unverified", boolean_report.get("error"))
        self.assertEqual(
            (Path(boolean_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            boolean_calc.replace("flag or", "flag and"),
        )
        self.assertEqual((boolean_repo / "calc.py").read_text(encoding="utf-8"), boolean_calc)

        ambiguous_test = (
            "import unittest\n"
            "from calc import scaled\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_scaled(self):\n"
            "        self.assertEqual(scaled(2), 5)\n"
        )
        ambiguous = self.make_repo(calc=calc, test=ambiguous_test, name="binding-ambiguous-repo")
        failed = self.run_task_direct(
            ambiguous, "Fix calc.scaled so it returns twice x plus one."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("need at least two gathered examples", failed["error"])
        self.assertEqual((ambiguous / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_conditional_return_body_repairs_and_abstains(self):
        doc_calc = (
            "def classify(x):\n"
            "    \"\"\"Return mid only for values strictly between three and ten.\"\"\"\n"
            "    if x > 3 or x < 10:\n"
            "        return \"mid\"\n"
            "    else:\n"
            "        return \"edge\"\n"
        )
        doc_test = (
            "import unittest\n"
            "from calc import classify\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_classify(self):\n"
            "        self.assertEqual(classify(2), \"edge\")\n"
            "        self.assertEqual(classify(5), \"mid\")\n"
            "        self.assertEqual(classify(12), \"edge\")\n"
        )
        doc_repo = self.make_repo(calc=doc_calc, test=doc_test, name="conditional-doc-repo")
        doc_report = self.run_task_direct(
            doc_repo, "Fix classify so mid is returned only between three and ten."
        )
        self.assertEqual(doc_report["status"], "passed_unverified", doc_report.get("error"))
        self.assertEqual(doc_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(doc_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            doc_calc.replace("x > 3 or x < 10", "x > 3 and x < 10"),
        )
        self.assertEqual((doc_repo / "calc.py").read_text(encoding="utf-8"), doc_calc)

        fee_calc = (
            "def fee(amount):\n"
            "    if amount >= 10:\n"
            "        return amount + 2\n"
            "    else:\n"
            "        return amount + 1\n"
        )
        fee_test = (
            "import unittest\n"
            "from calc import fee\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fee(self):\n"
            "        self.assertEqual(fee(4), 5)\n"
            "        self.assertEqual(fee(9), 10)\n"
            "        self.assertEqual(fee(10), 8)\n"
            "        self.assertEqual(fee(20), 18)\n"
        )
        fee_repo = self.make_repo(calc=fee_calc, test=fee_test, name="conditional-return-repo")
        fee_report = self.run_task_direct(
            fee_repo, "Fix fee so amounts of ten or more have a two-unit fee."
        )
        self.assertEqual(fee_report["status"], "passed_unverified", fee_report.get("error"))
        self.assertEqual(fee_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(fee_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            fee_calc.replace("return amount + 2", "return amount - 2"),
        )
        self.assertEqual((fee_repo / "calc.py").read_text(encoding="utf-8"), fee_calc)

        single_test = (
            "import unittest\n"
            "from calc import fee\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fee(self):\n"
            "        self.assertEqual(fee(10), 8)\n"
        )
        single_repo = self.make_repo(
            calc=fee_calc, test=single_test, name="conditional-single-repo"
        )
        single_report = self.run_task_direct(
            single_repo, "Fix fee so amounts of ten or more have a two-unit fee."
        )
        self.assertEqual(single_report["status"], "planner_failed")
        self.assertIsNone(single_report["planner"]["strategy"])
        self.assertEqual(single_report["changed_files"], [])
        self.assertEqual(single_report["diff"], "")
        self.assertIn(
            "need at least two gathered examples to distinguish a bounded conditional-body candidate",
            single_report["error"],
        )
        self.assertEqual((single_repo / "calc.py").read_text(encoding="utf-8"), fee_calc)

        uncovered_test = (
            "import unittest\n"
            "from calc import fee\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fee(self):\n"
            "        self.assertEqual(fee(10), 8)\n"
            "        self.assertEqual(fee(20), 18)\n"
        )
        uncovered_repo = self.make_repo(
            calc=fee_calc, test=uncovered_test, name="conditional-uncovered-repo"
        )
        uncovered_report = self.run_task_direct(
            uncovered_repo, "Fix fee so amounts of ten or more have a two-unit fee."
        )
        self.assertEqual(uncovered_report["status"], "planner_failed")
        self.assertIsNone(uncovered_report["planner"]["strategy"])
        self.assertEqual(uncovered_report["changed_files"], [])
        self.assertEqual(uncovered_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", uncovered_report["error"])
        self.assertEqual((uncovered_repo / "calc.py").read_text(encoding="utf-8"), fee_calc)
        self.assertEqual(repo_mod.git(uncovered_repo, "status", "--porcelain").decode(), "")

    def test_native_planner_condition_boundary_requires_pinned_examples(self):
        negative_calc = (
            "def is_negative(x):\n"
            "    if x > 0:\n"
            "        return True\n"
            "    else:\n"
            "        return False\n"
        )
        negative_bad_test = (
            "import unittest\n"
            "from calc import is_negative\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_negative(self):\n"
            "        self.assertEqual(is_negative(-1), True)\n"
            "        self.assertEqual(is_negative(1), False)\n"
        )
        rejected = self.make_repo(
            calc=negative_calc, test=negative_bad_test, name="condition-boundary-unpinned-repo"
        )
        report = self.run_task_direct(
            rejected, "Fix is_negative so only negative values are true."
        )
        self.assertEqual(report["status"], "planner_failed")
        self.assertIsNone(report["planner"]["strategy"])
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertIn("no safe function-body candidate matched", report["error"])
        self.assertEqual((rejected / "calc.py").read_text(encoding="utf-8"), negative_calc)
        self.assertEqual(repo_mod.git(rejected, "status", "--porcelain").decode(), "")

        negative_good_test = (
            "import unittest\n"
            "from calc import is_negative\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_negative(self):\n"
            "        self.assertEqual(is_negative(-1), True)\n"
            "        self.assertEqual(is_negative(0), False)\n"
        )
        pinned = self.make_repo(
            calc=negative_calc, test=negative_good_test, name="condition-boundary-pinned-repo"
        )
        pinned_report = self.run_task_direct(
            pinned, "Fix is_negative so only negative values are true."
        )
        self.assertEqual(pinned_report["status"], "passed_unverified", pinned_report.get("error"))
        self.assertEqual(pinned_report["planner"]["strategy"], "example-repair")
        self.assertEqual(pinned_report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(pinned_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            negative_calc.replace("if x > 0:", "if x < 0:"),
        )
        self.assertEqual((pinned / "calc.py").read_text(encoding="utf-8"), negative_calc)

        positive_calc = (
            "def is_positive(x):\n"
            "    if not (x < 0):\n"
            "        return False\n"
            "    else:\n"
            "        return True\n"
        )
        positive_bad_test = (
            "import unittest\n"
            "from calc import is_positive\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_positive(self):\n"
            "        self.assertEqual(is_positive(1), True)\n"
            "        self.assertEqual(is_positive(-1), False)\n"
        )
        rejected_pos = self.make_repo(
            calc=positive_calc, test=positive_bad_test, name="negated-boundary-unpinned-repo"
        )
        pos_report = self.run_task_direct(
            rejected_pos, "Fix is_positive so only positive values are true."
        )
        self.assertEqual(pos_report["status"], "planner_failed")
        self.assertIsNone(pos_report["planner"]["strategy"])
        self.assertEqual(pos_report["changed_files"], [])
        self.assertEqual(pos_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", pos_report["error"])
        self.assertEqual((rejected_pos / "calc.py").read_text(encoding="utf-8"), positive_calc)
        self.assertEqual(repo_mod.git(rejected_pos, "status", "--porcelain").decode(), "")

        positive_good_test = (
            "import unittest\n"
            "from calc import is_positive\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_positive(self):\n"
            "        self.assertEqual(is_positive(1), True)\n"
            "        self.assertEqual(is_positive(0), False)\n"
        )
        pinned_pos = self.make_repo(
            calc=positive_calc, test=positive_good_test, name="negated-boundary-pinned-repo"
        )
        pinned_pos_report = self.run_task_direct(
            pinned_pos, "Fix is_positive so only positive values are true."
        )
        self.assertEqual(pinned_pos_report["status"], "passed_unverified", pinned_pos_report.get("error"))
        self.assertEqual(pinned_pos_report["planner"]["strategy"], "example-repair")
        self.assertEqual(pinned_pos_report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(pinned_pos_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            positive_calc.replace("if not (x < 0):", "if not x > 0:"),
        )
        self.assertEqual((pinned_pos / "calc.py").read_text(encoding="utf-8"), positive_calc)

        window_calc = (
            "def in_window(x):\n"
            "    if 0 <= x < 10:\n"
            "        return 1\n"
            "    else:\n"
            "        return 0\n"
        )
        window_bad_test = (
            "import unittest\n"
            "from calc import in_window\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_window(self):\n"
            "        self.assertEqual(in_window(0), 0)\n"
            "        self.assertEqual(in_window(5), 1)\n"
        )
        rejected_window = self.make_repo(
            calc=window_calc, test=window_bad_test, name="chained-boundary-unpinned-repo"
        )
        window_report = self.run_task_direct(
            rejected_window, "Fix in_window so zero is outside the window."
        )
        self.assertEqual(window_report["status"], "planner_failed")
        self.assertIsNone(window_report["planner"]["strategy"])
        self.assertEqual(window_report["changed_files"], [])
        self.assertEqual(window_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", window_report["error"])
        self.assertEqual((rejected_window / "calc.py").read_text(encoding="utf-8"), window_calc)
        self.assertEqual(repo_mod.git(rejected_window, "status", "--porcelain").decode(), "")

        window_good_test = (
            "import unittest\n"
            "from calc import in_window\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_window(self):\n"
            "        self.assertEqual(in_window(0), 0)\n"
            "        self.assertEqual(in_window(1), 1)\n"
            "        self.assertEqual(in_window(5), 1)\n"
            "        self.assertEqual(in_window(10), 0)\n"
        )
        pinned_window = self.make_repo(
            calc=window_calc, test=window_good_test, name="chained-boundary-pinned-repo"
        )
        pinned_window_report = self.run_task_direct(
            pinned_window, "Fix in_window so zero is outside the window."
        )
        self.assertEqual(
            pinned_window_report["status"], "passed_unverified", pinned_window_report.get("error")
        )
        self.assertEqual(pinned_window_report["planner"]["strategy"], "example-repair")
        self.assertEqual(pinned_window_report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(pinned_window_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            window_calc.replace("if 0 <= x < 10:", "if 0 < x < 10:"),
        )
        self.assertEqual((pinned_window / "calc.py").read_text(encoding="utf-8"), window_calc)

        pick_calc = (
            "def pick(x):\n"
            "    if x > 0:\n"
            "        return \"first\"\n"
            "    elif x < 20:\n"
            "        return \"second\"\n"
            "    else:\n"
            "        return \"third\"\n"
        )
        pick_bad_test = (
            "import unittest\n"
            "from calc import pick\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_pick(self):\n"
            "        self.assertEqual(pick(-1), \"first\")\n"
            "        self.assertEqual(pick(5), \"second\")\n"
            "        self.assertEqual(pick(30), \"third\")\n"
        )
        rejected_pick = self.make_repo(
            calc=pick_calc, test=pick_bad_test, name="elif-condition-boundary-unpinned-repo"
        )
        pick_report = self.run_task_direct(
            rejected_pick, "Fix pick so negative values are first."
        )
        self.assertEqual(pick_report["status"], "planner_failed")
        self.assertIsNone(pick_report["planner"]["strategy"])
        self.assertEqual(pick_report["changed_files"], [])
        self.assertEqual(pick_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", pick_report["error"])
        self.assertEqual((rejected_pick / "calc.py").read_text(encoding="utf-8"), pick_calc)

        pick_good_test = (
            "import unittest\n"
            "from calc import pick\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_pick(self):\n"
            "        self.assertEqual(pick(-1), \"first\")\n"
            "        self.assertEqual(pick(0), \"second\")\n"
            "        self.assertEqual(pick(5), \"second\")\n"
            "        self.assertEqual(pick(30), \"third\")\n"
        )
        pinned_pick = self.make_repo(
            calc=pick_calc, test=pick_good_test, name="elif-condition-boundary-pinned-repo"
        )
        pinned_pick_report = self.run_task_direct(
            pinned_pick, "Fix pick so negative values are first."
        )
        self.assertEqual(pinned_pick_report["status"], "passed_unverified", pinned_pick_report.get("error"))
        self.assertEqual(pinned_pick_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(pinned_pick_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            pick_calc.replace("if x > 0:", "if x < 0:"),
        )
        self.assertEqual((pinned_pick / "calc.py").read_text(encoding="utf-8"), pick_calc)

        change = ast.parse("0 <= x < 10", mode="eval").body
        shift = ast.parse("1 <= x < 10", mode="eval").body
        strict = ast.parse("0 < x < 10", mode="eval").body
        window_cases = [((0,), 0), ((1,), 1), ((10,), 0)]
        self.assertFalse(native_planner._condition_boundary_proven(
            change, shift, ["x"], {}, window_cases
        ))
        self.assertTrue(native_planner._condition_boundary_proven(
            change, strict, ["x"], {}, window_cases
        ))
        self.assertFalse(native_planner._condition_boundary_proven(
            ast.parse("x > 0", mode="eval").body,
            ast.parse("x <= 0", mode="eval").body,
            ["x"], {}, [((-1,), True), ((1,), False)],
        ))

    def test_native_planner_range_to_equality_requires_neighbor_examples(self):
        boundary_cases = [
            ("x >= 5", "x == 5", [((0,), 0), ((5,), 1), ((10,), 1)],
             [((0,), 0), ((5,), 1), ((6,), 1), ((10,), 1)]),
            ("x > 5", "x == 5", [((0,), 0), ((5,), 1), ((10,), 1)],
             [((0,), 0), ((5,), 1), ((6,), 1), ((10,), 1)]),
            ("x <= 5", "x == 5", [((0,), 1), ((5,), 1), ((10,), 0)],
             [((0,), 1), ((4,), 1), ((5,), 1), ((10,), 0)]),
            ("x < 5", "x == 5", [((0,), 1), ((5,), 0), ((10,), 0)],
             [((0,), 1), ((4,), 1), ((5,), 0), ((10,), 0)]),
        ]
        for old_source, new_source, bad_cases, good_cases in boundary_cases:
            old = ast.parse(old_source, mode="eval").body
            new = ast.parse(new_source, mode="eval").body
            self.assertFalse(
                native_planner._condition_boundary_proven(old, new, ["x"], {}, bad_cases),
                old_source + " -> " + new_source,
            )
            self.assertTrue(
                native_planner._condition_boundary_proven(old, new, ["x"], {}, good_cases),
                old_source + " -> " + new_source,
            )
        self.assertFalse(native_planner._condition_boundary_proven(
            ast.parse("x >= 5", mode="eval").body,
            ast.parse("x == 6", mode="eval").body,
            ["x"], {}, [((0,), 0), ((5,), 1), ((6,), 1), ((10,), 1)],
        ))
        self.assertFalse(native_planner._condition_boundary_proven(
            ast.parse("0 <= x < 10", mode="eval").body,
            ast.parse("0 == x < 10", mode="eval").body,
            ["x"], {}, [((0,), 0), ((2,), 1), ((10,), 0)],
        ))
        self.assertTrue(native_planner._condition_boundary_proven(
            ast.parse("0 <= x < 10", mode="eval").body,
            ast.parse("0 == x < 10", mode="eval").body,
            ["x"], {}, [((-1,), 0), ((0,), 1), ((1,), 1), ((10,), 0)],
        ))

        band_calc = (
            "def band(x):\n"
            "    if x >= 5:\n"
            "        return \"medium\"\n"
            "    elif x >= 10:\n"
            "        return \"large\"\n"
            "    else:\n"
            "        return \"small\"\n"
        )
        band_test = (
            "import unittest\n"
            "from calc import band\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_band(self):\n"
            "        self.assertEqual(band(0), \"small\")\n"
            "        self.assertEqual(band(5), \"medium\")\n"
            "        self.assertEqual(band(10), \"large\")\n"
        )
        band_repo = self.make_repo(calc=band_calc, test=band_test, name="range-equality-band-repo")
        band_report = self.run_task_direct(
            band_repo, "Fix calc.band so five is medium and ten is large."
        )
        self.assertEqual(band_report["status"], "planner_failed")
        self.assertIsNone(band_report["planner"]["strategy"])
        self.assertEqual(band_report["changed_files"], [])
        self.assertEqual(band_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", band_report["error"])
        self.assertEqual((band_repo / "calc.py").read_text(encoding="utf-8"), band_calc)
        self.assertEqual(repo_mod.git(band_repo, "status", "--porcelain").decode(), "")

        greater_calc = band_calc.replace("if x >= 5:", "if x > 5:")
        greater_repo = self.make_repo(
            calc=greater_calc, test=band_test, name="range-equality-greater-repo"
        )
        greater_report = self.run_task_direct(
            greater_repo, "Fix calc.band so five is medium and ten is large."
        )
        self.assertEqual(greater_report["status"], "planner_failed")
        self.assertIsNone(greater_report["planner"]["strategy"])
        self.assertEqual(greater_report["changed_files"], [])
        self.assertEqual(greater_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", greater_report["error"])
        self.assertEqual((greater_repo / "calc.py").read_text(encoding="utf-8"), greater_calc)
        self.assertEqual(repo_mod.git(greater_repo, "status", "--porcelain").decode(), "")

        neighbor_test = (
            "import unittest\n"
            "from calc import band\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_band(self):\n"
            "        self.assertEqual(band(0), \"small\")\n"
            "        self.assertEqual(band(5), \"medium\")\n"
            "        self.assertEqual(band(6), \"medium\")\n"
            "        self.assertEqual(band(10), \"large\")\n"
        )
        neighbor_repo = self.make_repo(
            calc=band_calc, test=neighbor_test, name="range-equality-neighbor-repo"
        )
        neighbor_report = self.run_task_direct(
            neighbor_repo, "Fix calc.band so five is medium and ten is large."
        )
        self.assertEqual(neighbor_report["status"], "planner_failed")
        self.assertIsNone(neighbor_report["planner"]["strategy"])
        self.assertEqual(neighbor_report["changed_files"], [])
        self.assertEqual(neighbor_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", neighbor_report["error"])
        self.assertEqual((neighbor_repo / "calc.py").read_text(encoding="utf-8"), band_calc)
        self.assertEqual(repo_mod.git(neighbor_repo, "status", "--porcelain").decode(), "")

        exact_calc = (
            "def exact_five(x):\n"
            "    if x > 5:\n"
            "        return True\n"
            "    else:\n"
            "        return False\n"
        )
        exact_test = (
            "import unittest\n"
            "from calc import exact_five\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_exact_five(self):\n"
            "        self.assertEqual(exact_five(0), False)\n"
            "        self.assertEqual(exact_five(5), True)\n"
            "        self.assertEqual(exact_five(6), False)\n"
        )
        exact_repo = self.make_repo(calc=exact_calc, test=exact_test, name="range-equality-pinned-repo")
        exact_report = self.run_task_direct(
            exact_repo, "Fix calc.exact_five so only the value five is accepted."
        )
        self.assertEqual(exact_report["status"], "passed_unverified", exact_report.get("error"))
        self.assertEqual(exact_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(exact_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            exact_calc.replace("if x > 5:", "if x == 5:"),
        )
        self.assertEqual((exact_repo / "calc.py").read_text(encoding="utf-8"), exact_calc)

    def test_native_planner_chained_condition_equality_neighbor_orientation(self):
        def proven(old_source, new_source, values):
            cases = [((value,), 0) for value in values]
            return native_planner._condition_boundary_proven(
                ast.parse(old_source, mode="eval").body,
                ast.parse(new_source, mode="eval").body,
                ["x"], {}, cases,
            )

        oriented = [
            ("x >= 5", "x == 5", [0, 5, 10], [0, 5, 6, 10]),
            ("5 <= x", "5 == x", [0, 5, 10], [0, 5, 6, 10]),
            ("x <= 5", "x == 5", [0, 5, 10], [0, 4, 5, 10]),
            ("5 >= x", "5 == x", [0, 5, 10], [0, 4, 5, 10]),
        ]
        for old_source, new_source, bad_values, good_values in oriented:
            self.assertFalse(
                proven(old_source, new_source, bad_values),
                old_source + " -> " + new_source,
            )
            self.assertTrue(
                proven(old_source, new_source, good_values),
                old_source + " -> " + new_source,
            )

        chained = [
            ("0 <= x <= 10", "0 == x <= 10", [-1, 0, 10], [-1, 0, 1, 10]),
            ("5 <= x <= 10", "5 == x <= 10", [4, 5, 10], [4, 5, 6, 10]),
            ("10 >= x >= 0", "10 == x >= 0", [11, 10, 0], [11, 10, 9, 0]),
            ("10 >= x >= 0", "10 >= x == 0", [11, 10, 0], [11, 10, 0, 1]),
        ]
        for old_source, new_source, bad_values, good_values in chained:
            self.assertFalse(
                proven(old_source, new_source, bad_values),
                old_source + " -> " + new_source,
            )
            self.assertTrue(
                proven(old_source, new_source, good_values),
                old_source + " -> " + new_source,
            )

        band_cases = [
            ("if 0 <= x <= 10:", "if 0 <= x < 10:", [(-1, 0), (0, 1), (10, 0)]),
            ("if 5 <= x <= 10:", "if 5 <= x < 10:", [(4, 0), (5, 1), (10, 0)]),
            ("if 10 >= x >= 0:", "if 10 >= x > 0:", [(11, 0), (10, 1), (0, 0)]),
        ]
        for index, (old_line, new_line, points) in enumerate(band_cases):
            calc = (
                "def in_band(x):\n"
                "    " + old_line + "\n"
                "        return 1\n"
                "    else:\n"
                "        return 0\n"
            )
            test_lines = [
                "import unittest",
                "from calc import in_band",
                "",
                "class T(unittest.TestCase):",
                "    def test_in_band(self):",
            ]
            for point, expected in points:
                test_lines.append(
                    "        self.assertEqual(in_band(" + str(point) + "), " + str(expected) + ")"
                )
            test = "\n".join(test_lines) + "\n"
            repo = self.make_repo(
                calc=calc, test=test, name="chained-equality-neighbor-" + str(index) + "-repo"
            )
            report = self.run_task_direct(
                repo, "Fix calc.in_band so values in the band return 1."
            )
            self.assertEqual(report["status"], "passed_unverified", report.get("error"))
            self.assertEqual(report["planner"]["strategy"], "example-repair")
            self.assertEqual(report["changed_files"], ["calc.py"])
            expected_calc = calc.replace(old_line, new_line)
            self.assertEqual(
                (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
                expected_calc,
            )
            self.assertNotIn("==", expected_calc)
            self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
            self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_native_planner_while_condition_equality_neighbor_pinning(self):
        old = ast.parse("i == 5", mode="eval").body
        old_snapshots = [{"i": value} for value in (1, 5, 6)]
        candidate_snapshots = [{"i": value} for value in (1, 2, 3, 4, 5)]
        self.assertFalse(native_planner._while_loop_comparison_boundary_proven(
            old, ast.parse("i != 5", mode="eval").body, old_snapshots, {},
        ))
        self.assertFalse(native_planner._while_loop_comparison_boundary_proven(
            old, ast.parse("i != 5", mode="eval").body, old_snapshots, {},
            candidate_snapshots=candidate_snapshots,
        ))
        self.assertFalse(native_planner._while_loop_comparison_boundary_proven(
            old, ast.parse("i > 5", mode="eval").body, old_snapshots, {},
            candidate_snapshots=candidate_snapshots,
        ))
        self.assertTrue(native_planner._while_loop_comparison_boundary_proven(
            old, ast.parse("i < 5", mode="eval").body, old_snapshots, {},
            candidate_snapshots=candidate_snapshots,
        ))
        self.assertTrue(native_planner._while_loop_comparison_boundary_proven(
            old, ast.parse("i != 5", mode="eval").body,
            [{"i": value} for value in (4, 5, 6)], {},
        ))
        self.assertTrue(native_planner._while_loop_comparison_boundary_proven(
            ast.parse("i <= 5", mode="eval").body,
            ast.parse("i == 5", mode="eval").body,
            [{"i": value} for value in (4, 5)], {},
        ))
        self.assertFalse(native_planner._while_loop_comparison_boundary_proven(
            ast.parse("5 >= i", mode="eval").body,
            ast.parse("5 == i", mode="eval").body,
            [{"i": value} for value in (5, 6)], {},
        ))
        self.assertTrue(native_planner._while_loop_comparison_boundary_proven(
            ast.parse("5 >= i", mode="eval").body,
            ast.parse("5 == i", mode="eval").body,
            [{"i": value} for value in (4, 5)], {},
        ))

        calc = (
            "def count_to_five(n):\n"
            "    i = n\n"
            "    while i == 5:\n"
            "        i = i + 1\n"
            "    return i\n"
        )
        expected_calc = calc.replace("while i == 5:", "while i < 5:")
        for suffix, points in (
            ("two", [(1, 5), (5, 5)]),
            ("three", [(1, 5), (5, 5), (6, 6)]),
        ):
            test_lines = [
                "import unittest",
                "from calc import count_to_five",
                "",
                "class T(unittest.TestCase):",
                "    def test_count_to_five(self):",
            ]
            for point, expected in points:
                test_lines.append(
                    "        self.assertEqual(count_to_five(" + str(point) + "), " + str(expected) + ")"
                )
            test = "\n".join(test_lines) + "\n"
            repo = self.make_repo(
                calc=calc, test=test, name="while-equality-neighbor-" + suffix + "-repo"
            )
            report = self.run_task_direct(
                repo, "Fix calc.count_to_five so it returns five for inputs up to five."
            )
            self.assertEqual(report["status"], "passed_unverified", report.get("error"))
            self.assertEqual(report["planner"]["strategy"], "example-repair")
            self.assertEqual(report["changed_files"], ["calc.py"])
            self.assertEqual(
                (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
                expected_calc,
            )
            self.assertNotIn("!=", expected_calc)
            self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
            self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_native_planner_elif_chain_return_body_repairs_and_abstains(self):
        band_calc = (
            "def band(x):\n"
            "    \"\"\"Return out for values outside the closed range zero to one hundred.\"\"\"\n"
            "    if x < 0 and x > 100:\n"
            "        return \"out\"\n"
            "    elif x == 0:\n"
            "        return \"zero\"\n"
            "    else:\n"
            "        return \"in\"\n"
        )
        band_test = (
            "import unittest\n"
            "from calc import band\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_band(self):\n"
            "        self.assertEqual(band(-1), \"out\")\n"
            "        self.assertEqual(band(0), \"zero\")\n"
            "        self.assertEqual(band(50), \"in\")\n"
            "        self.assertEqual(band(101), \"out\")\n"
        )
        band_repo = self.make_repo(calc=band_calc, test=band_test, name="elif-band-repo")
        band_report = self.run_task_direct(
            band_repo, "Fix band so both outside ranges return out."
        )
        self.assertEqual(band_report["status"], "passed_unverified", band_report.get("error"))
        self.assertEqual(band_report["planner"]["strategy"], "example-repair")
        self.assertEqual(band_report["planner"]["steps"], 1)
        self.assertEqual(band_report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(band_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            band_calc.replace("x < 0 and x > 100", "x < 0 or x > 100"),
        )
        self.assertEqual((band_repo / "calc.py").read_text(encoding="utf-8"), band_calc)

        fee_calc = (
            "def fee(amount):\n"
            "    if amount >= 10:\n"
            "        return amount - 2\n"
            "    elif amount >= 5:\n"
            "        return amount + 1\n"
            "    else:\n"
            "        return amount - 1\n"
        )
        fee_test = (
            "import unittest\n"
            "from calc import fee\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fee(self):\n"
            "        self.assertEqual(fee(4), 3)\n"
            "        self.assertEqual(fee(5), 6)\n"
            "        self.assertEqual(fee(10), 12)\n"
            "        self.assertEqual(fee(20), 22)\n"
        )
        fee_repo = self.make_repo(calc=fee_calc, test=fee_test, name="elif-fee-repo")
        fee_report = self.run_task_direct(
            fee_repo, "Fix fee so amounts of ten or more have a two-unit fee."
        )
        self.assertEqual(fee_report["status"], "passed_unverified", fee_report.get("error"))
        self.assertEqual(fee_report["planner"]["strategy"], "example-repair")
        self.assertEqual(fee_report["planner"]["steps"], 1)
        self.assertEqual(
            (Path(fee_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            fee_calc.replace("return amount - 2", "return amount + 2"),
        )
        self.assertEqual((fee_repo / "calc.py").read_text(encoding="utf-8"), fee_calc)

        single_test = (
            "import unittest\n"
            "from calc import fee\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fee(self):\n"
            "        self.assertEqual(fee(10), 12)\n"
        )
        single_repo = self.make_repo(calc=fee_calc, test=single_test, name="elif-single-repo")
        single_report = self.run_task_direct(
            single_repo, "Fix fee so amounts of ten or more have a two-unit fee."
        )
        self.assertEqual(single_report["status"], "planner_failed")
        self.assertIsNone(single_report["planner"]["strategy"])
        self.assertEqual(single_report["changed_files"], [])
        self.assertEqual(single_report["diff"], "")
        self.assertIn(
            "need at least two gathered examples to distinguish a bounded elif-chain candidate",
            single_report["error"],
        )
        self.assertEqual((single_repo / "calc.py").read_text(encoding="utf-8"), fee_calc)

        uncovered_test = (
            "import unittest\n"
            "from calc import fee\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fee(self):\n"
            "        self.assertEqual(fee(10), 12)\n"
            "        self.assertEqual(fee(20), 22)\n"
        )
        uncovered_repo = self.make_repo(
            calc=fee_calc, test=uncovered_test, name="elif-uncovered-repo"
        )
        uncovered_report = self.run_task_direct(
            uncovered_repo, "Fix fee so amounts of ten or more have a two-unit fee."
        )
        self.assertEqual(uncovered_report["status"], "planner_failed")
        self.assertIsNone(uncovered_report["planner"]["strategy"])
        self.assertEqual(uncovered_report["changed_files"], [])
        self.assertEqual(uncovered_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", uncovered_report["error"])
        self.assertEqual((uncovered_repo / "calc.py").read_text(encoding="utf-8"), fee_calc)
        self.assertEqual(repo_mod.git(uncovered_repo, "status", "--porcelain").decode(), "")

    def test_native_planner_for_loop_return_body_repairs_and_abstains(self):
        sum_calc = (
            "def total(values):\n"
            "    \"\"\"Return the sum of the values.\"\"\"\n"
            "    total = 0\n"
            "    for value in values:\n"
            "        total = total - value\n"
            "    return total\n"
        )
        sum_test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([]), 0)\n"
            "        self.assertEqual(total([1, 2, 3]), 6)\n"
            "        self.assertEqual(total([-1, 4]), 3)\n"
        )
        sum_repo = self.make_repo(calc=sum_calc, test=sum_test, name="for-loop-sum-repo")
        sum_report = self.run_task_direct(
            sum_repo, "Fix calc.total so it adds each value."
        )
        self.assertEqual(sum_report["status"], "passed_unverified", sum_report.get("error"))
        self.assertEqual(sum_report["planner"]["strategy"], "example-repair")
        self.assertEqual(sum_report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(sum_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            sum_calc.replace("total - value", "total + value"),
        )
        self.assertEqual((sum_repo / "calc.py").read_text(encoding="utf-8"), sum_calc)

        weighted_calc = (
            "def weighted(values):\n"
            "    total = 0\n"
            "    for value in values:\n"
            "        total = total - value\n"
            "        total = total * 2\n"
            "    return total\n"
        )
        weighted_test = (
            "import unittest\n"
            "from calc import weighted\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_weighted(self):\n"
            "        self.assertEqual(weighted([]), 0)\n"
            "        self.assertEqual(weighted([1, 2]), 8)\n"
        )
        weighted_repo = self.make_repo(
            calc=weighted_calc, test=weighted_test, name="for-loop-two-stmt-repo"
        )
        weighted_report = self.run_task_direct(
            weighted_repo, "Fix calc.weighted so each value is added before doubling."
        )
        self.assertEqual(weighted_report["status"], "passed_unverified", weighted_report.get("error"))
        self.assertEqual(weighted_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(weighted_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            weighted_calc.replace("total - value", "total + value"),
        )
        self.assertEqual((weighted_repo / "calc.py").read_text(encoding="utf-8"), weighted_calc)

        single_test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([1, 2]), 3)\n"
        )
        single_repo = self.make_repo(calc=sum_calc, test=single_test, name="for-loop-single-repo")
        single_report = self.run_task_direct(
            single_repo, "Fix calc.total so it adds each value."
        )
        self.assertEqual(single_report["status"], "planner_failed")
        self.assertIsNone(single_report["planner"]["strategy"])
        self.assertEqual(single_report["changed_files"], [])
        self.assertEqual(single_report["diff"], "")
        self.assertIn(
            "need at least two gathered examples to distinguish a bounded for-loop body candidate",
            single_report["error"],
        )
        self.assertEqual((single_repo / "calc.py").read_text(encoding="utf-8"), sum_calc)

        zero_calc = (
            "def count_items(values):\n"
            "    count = -1\n"
            "    for value in values:\n"
            "        count = count + 1\n"
            "    return count\n"
        )
        zero_test = (
            "import unittest\n"
            "from calc import count_items\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_zero(self):\n"
            "        self.assertEqual(count_items([]), 0)\n"
            "        self.assertEqual(count_items(()), 0)\n"
        )
        zero_repo = self.make_repo(calc=zero_calc, test=zero_test, name="for-loop-all-zero-repo")
        zero_report = self.run_task_direct(
            zero_repo, "Fix calc.count_items so empty inputs return zero."
        )
        self.assertEqual(zero_report["status"], "planner_failed")
        self.assertIsNone(zero_report["planner"]["strategy"])
        self.assertEqual(zero_report["changed_files"], [])
        self.assertEqual(zero_report["diff"], "")
        self.assertIn("zero iterations and at least one iteration", zero_report["error"])
        self.assertEqual((zero_repo / "calc.py").read_text(encoding="utf-8"), zero_calc)

        nonzero_test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([1, 2]), 3)\n"
            "        self.assertEqual(total([4, 5]), 9)\n"
        )
        nonzero_repo = self.make_repo(
            calc=sum_calc, test=nonzero_test, name="for-loop-all-nonzero-repo"
        )
        nonzero_report = self.run_task_direct(
            nonzero_repo, "Fix calc.total so it adds each value."
        )
        self.assertEqual(nonzero_report["status"], "planner_failed")
        self.assertIsNone(nonzero_report["planner"]["strategy"])
        self.assertEqual(nonzero_report["changed_files"], [])
        self.assertEqual(nonzero_report["diff"], "")
        self.assertIn("zero iterations and at least one iteration", nonzero_report["error"])
        self.assertEqual((nonzero_repo / "calc.py").read_text(encoding="utf-8"), sum_calc)

        slice_calc = (
            "def total(values):\n"
            "    total = 0\n"
            "    for value in values[1:]:\n"
            "        total = total + value\n"
            "    return total\n"
        )
        slice_test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([]), 0)\n"
            "        self.assertEqual(total([1, 2]), 3)\n"
        )
        slice_repo = self.make_repo(calc=slice_calc, test=slice_test, name="for-loop-iterable-repo")
        slice_report = self.run_task_direct(
            slice_repo, "Fix calc.total so it iterates all values."
        )
        self.assertEqual(slice_report["status"], "planner_failed")
        self.assertIsNone(slice_report["planner"]["strategy"])
        self.assertEqual(slice_report["changed_files"], [])
        self.assertEqual(slice_report["diff"], "")
        self.assertTrue(
            "no safe function-body candidate matched" in slice_report["error"]
            or "planner step budget exhausted" in slice_report["error"],
            slice_report["error"],
        )
        self.assertEqual((slice_repo / "calc.py").read_text(encoding="utf-8"), slice_calc)

        positive_calc = (
            "def has_positive(values):\n"
            "    found = False\n"
            "    for value in values:\n"
            "        found = found or value < 0\n"
            "    return found\n"
        )
        positive_test = (
            "import unittest\n"
            "from calc import has_positive\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_positive(self):\n"
            "        self.assertEqual(has_positive([]), False)\n"
            "        self.assertEqual(has_positive([-2, 0]), False)\n"
            "        self.assertEqual(has_positive([-2, 0, 1]), True)\n"
        )
        positive_repo = self.make_repo(
            calc=positive_calc, test=positive_test, name="for-loop-boundary-pinned-repo"
        )
        positive_report = self.run_task_direct(
            positive_repo, "Fix calc.has_positive so positive values return True."
        )
        self.assertEqual(positive_report["status"], "passed_unverified", positive_report.get("error"))
        self.assertEqual(positive_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(positive_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            positive_calc.replace("value < 0", "value > 0"),
        )
        self.assertEqual((positive_repo / "calc.py").read_text(encoding="utf-8"), positive_calc)

        unpinned_test = (
            "import unittest\n"
            "from calc import has_positive\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_positive(self):\n"
            "        self.assertEqual(has_positive([]), False)\n"
            "        self.assertEqual(has_positive([2, 5]), True)\n"
            "        self.assertEqual(has_positive([-2, -5]), False)\n"
        )
        unpinned_repo = self.make_repo(
            calc=positive_calc, test=unpinned_test, name="for-loop-boundary-unpinned-repo"
        )
        unpinned_report = self.run_task_direct(
            unpinned_repo, "Fix calc.has_positive so positive values return True."
        )
        self.assertEqual(unpinned_report["status"], "planner_failed")
        self.assertIsNone(unpinned_report["planner"]["strategy"])
        self.assertEqual(unpinned_report["changed_files"], [])
        self.assertEqual(unpinned_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", unpinned_report["error"])
        self.assertEqual((unpinned_repo / "calc.py").read_text(encoding="utf-8"), positive_calc)

        def loop_shape(source):
            return native_planner._for_loop_body({"node": ast.parse(source).body[0]})

        valid_loop = (
            "def total(values):\n"
            "    total = 0\n"
            "    for value in values:\n"
            "        total = total + value\n"
            "    return total\n"
        )
        self.assertIsNotNone(loop_shape(valid_loop))
        self.assertIsNotNone(loop_shape(
            "def total(values):\n"
            "    \"\"\"Sum the values.\"\"\"\n"
            "    total = 0\n"
            "    for value in values:\n"
            "        total = total + value\n"
            "    return total\n"
        ))
        self.assertIsNone(loop_shape(valid_loop.replace(
            "for value in values:", "for value in values[:total]:"
        )))
        self.assertIsNone(loop_shape(valid_loop.replace("return total", "return total + value")))
        self.assertIsNone(loop_shape(valid_loop.replace(
            "        total = total + value\n",
            "        total = total + value\n        total = total + 1\n        total = total + 2\n",
        )))
        parsed_slice = ast.parse(slice_calc).body[0]
        binding_stmt, loop_stmt, return_stmt = parsed_slice.body
        loop_candidates = list(native_planner._for_loop_candidates(
            (["values"], "total", binding_stmt, loop_stmt, return_stmt),
            {"one": ([], 0, "test"), "two": ([1, 2], 3, "test")},
            constants={},
            helpers={},
            snapshots={
                "binding": [{"values": []}],
                "body": [[{"values": [], "total": 0, "value": 2}]],
                "return": [{"values": [], "total": 0}],
            },
        ))
        self.assertTrue(loop_candidates)
        self.assertTrue(all(expr is not loop_stmt.iter for expr, _candidate, _kind in loop_candidates))
        self.assertTrue(all(kind != "for-loop-iterable" for _expr, _candidate, kind in loop_candidates))

        chain = ast.parse("0 <= value < 10", mode="eval").body
        shifted = ast.parse("1 <= value < 10", mode="eval").body
        strict = ast.parse("0 < value < 10", mode="eval").body
        snapshots = [{"value": 0}, {"value": 1}, {"value": 5}, {"value": 10}]
        self.assertFalse(native_planner._loop_comparison_boundary_proven(
            chain, shifted, snapshots, {}
        ))
        self.assertTrue(native_planner._loop_comparison_boundary_proven(
            chain, strict, snapshots, {}
        ))
        self.assertFalse(native_planner._loop_comparison_boundary_proven(
            ast.parse("value < 0", mode="eval").body,
            ast.parse("value > 0", mode="eval").body,
            [{"value": 2}, {"value": 5}], {},
        ))

    def test_code_gate69_bounded_while_loop_limits(self):
        import code_gate69

        while_source = (
            "def total(values):\n"
            "    out = []\n"
            "    i = 0\n"
            "    while i < len(values):\n"
            "        out = out + [values[i]]\n"
            "        i = i + 1\n"
            "    return out\n"
        )
        cases = [(([],), []), ((["a", "b"],), ["a", "b"])]
        self.assertTrue(code_gate69.verify_function(while_source, "total", ["values"], cases))
        self.assertFalse(code_gate69.verify_function(
            while_source.replace("i = i + 1", "i = i - 1"),
            "total", ["values"], cases,
        ))
        self.assertFalse(code_gate69.verify_function(
            while_source.replace("    return out", "    else:\n        pass\n    return out"),
            "total", ["values"], cases,
        ))
        self.assertFalse(code_gate69.verify_function(
            while_source.replace("out = out + [values[i]]", "out = out + 1"),
            "total", ["values"], cases,
        ))
        self.assertTrue(code_gate69.verify_function(
            while_source, "total", ["values"], [((list(range(64)),), list(range(64)))],
        ))
        self.assertFalse(code_gate69.verify_function(
            while_source, "total", ["values"], [((list(range(65)),), list(range(65)))],
        ))

    def test_native_planner_while_loop_return_body_repairs_and_abstains(self):
        from pathlib import PurePosixPath

        sum_calc = (
            "def total(values):\n"
            "    \"\"\"Return the sum of the values.\"\"\"\n"
            "    i = 0\n"
            "    total = 0\n"
            "    while i < len(values):\n"
            "        total = total - values[i]\n"
            "        i = i + 1\n"
            "    return total\n"
        )
        sum_test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([]), 0)\n"
            "        self.assertEqual(total([1, 2, 3]), 6)\n"
            "        self.assertEqual(total([-1, 4]), 3)\n"
        )
        sum_repo = self.make_repo(calc=sum_calc, test=sum_test, name="while-loop-sum-repo")
        sum_report = self.run_task_direct(
            sum_repo, "Fix calc.total so it adds each value."
        )
        self.assertEqual(sum_report["status"], "passed_unverified", sum_report.get("error"))
        self.assertEqual(sum_report["planner"]["strategy"], "example-repair")
        self.assertEqual(sum_report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(sum_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            sum_calc.replace("total - values[i]", "total + values[i]"),
        )
        self.assertEqual((sum_repo / "calc.py").read_text(encoding="utf-8"), sum_calc)

        single_test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([1, 2, 3]), 6)\n"
        )
        single_repo = self.make_repo(calc=sum_calc, test=single_test, name="while-loop-single-repo")
        single_report = self.run_task_direct(
            single_repo, "Fix calc.total so it adds each value."
        )
        self.assertEqual(single_report["status"], "planner_failed")
        self.assertIsNone(single_report["planner"]["strategy"])
        self.assertEqual(single_report["changed_files"], [])
        self.assertEqual(single_report["diff"], "")
        self.assertIn(
            "need at least two gathered examples to distinguish a bounded while-loop body candidate",
            single_report["error"],
        )
        self.assertEqual((single_repo / "calc.py").read_text(encoding="utf-8"), sum_calc)

        zero_calc = (
            "def count_items(values):\n"
            "    i = 0\n"
            "    count = -1\n"
            "    while i < len(values):\n"
            "        count = count + 1\n"
            "        i = i + 1\n"
            "    return count\n"
        )
        zero_test = (
            "import unittest\n"
            "from calc import count_items\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_zero(self):\n"
            "        self.assertEqual(count_items([]), 0)\n"
            "        self.assertEqual(count_items(()), 0)\n"
        )
        zero_repo = self.make_repo(calc=zero_calc, test=zero_test, name="while-loop-all-zero-repo")
        zero_report = self.run_task_direct(
            zero_repo, "Fix calc.count_items so empty inputs are zero."
        )
        self.assertEqual(zero_report["status"], "planner_failed")
        self.assertIsNone(zero_report["planner"]["strategy"])
        self.assertEqual(zero_report["changed_files"], [])
        self.assertEqual(zero_report["diff"], "")
        self.assertIn(
            "while-loop proof requires gathered examples with zero iterations and at least one iteration",
            zero_report["error"],
        )
        self.assertEqual((zero_repo / "calc.py").read_text(encoding="utf-8"), zero_calc)

        nonzero_test = (
            "import unittest\n"
            "from calc import total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_total(self):\n"
            "        self.assertEqual(total([1, 2]), 3)\n"
            "        self.assertEqual(total([4, 5]), 9)\n"
        )
        nonzero_repo = self.make_repo(
            calc=sum_calc, test=nonzero_test, name="while-loop-all-nonzero-repo"
        )
        nonzero_report = self.run_task_direct(
            nonzero_repo, "Fix calc.total so it adds each value."
        )
        self.assertEqual(nonzero_report["status"], "planner_failed")
        self.assertIsNone(nonzero_report["planner"]["strategy"])
        self.assertEqual(nonzero_report["changed_files"], [])
        self.assertEqual(nonzero_report["diff"], "")
        self.assertIn(
            "while-loop proof requires gathered examples with zero iterations and at least one iteration",
            nonzero_report["error"],
        )
        self.assertEqual((nonzero_repo / "calc.py").read_text(encoding="utf-8"), sum_calc)

        condition_calc = (
            "def copy_values(values):\n"
            "    out = []\n"
            "    i = 0\n"
            "    while i < len(values) - 1:\n"
            "        out = out + [values[i]]\n"
            "        i = i + 1\n"
            "    return out\n"
        )
        condition_test = (
            "import unittest\n"
            "from calc import copy_values\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_copy_values(self):\n"
            "        self.assertEqual(copy_values([]), [])\n"
            "        self.assertEqual(copy_values([1, 2, 3]), [1, 2, 3])\n"
            "        self.assertEqual(copy_values([4, 5]), [4, 5])\n"
        )
        condition_repo = self.make_repo(
            calc=condition_calc, test=condition_test, name="while-loop-condition-repo"
        )
        condition_report = self.run_task_direct(
            condition_repo, "Fix calc.copy_values so it copies every value."
        )
        self.assertEqual(condition_report["status"], "planner_failed")
        self.assertIsNone(condition_report["planner"]["strategy"])
        self.assertEqual(condition_report["changed_files"], [])
        self.assertEqual(condition_report["diff"], "")
        self.assertTrue(
            "planner step budget exhausted" in condition_report["error"]
            or "no safe function-body candidate matched" in condition_report["error"],
            condition_report["error"],
        )
        self.assertEqual((condition_repo / "calc.py").read_text(encoding="utf-8"), condition_calc)

        def while_shape(source):
            return native_planner._while_loop_body({"node": ast.parse(source).body[0]})

        valid_while = (
            "def total(values):\n"
            "    total = 0\n"
            "    i = 0\n"
            "    while i < len(values):\n"
            "        total = total + values[i]\n"
            "        i = i + 1\n"
            "    return total\n"
        )
        self.assertIsNotNone(while_shape(valid_while))
        self.assertIsNotNone(while_shape(
            "def total(values):\n"
            "    \"\"\"Sum the values.\"\"\"\n"
            "    total = 0\n"
            "    i = 0\n"
            "    while i < len(values):\n"
            "        total = total + values[i]\n"
            "        i = i + 1\n"
            "    return total\n"
        ))
        self.assertIsNone(while_shape(valid_while.replace(
            "while i < len(values):", "while i < len(values):\n        pass\n    if total < 0:"
        )))
        self.assertIsNone(while_shape(valid_while.replace(
            "        total = total + values[i]\n",
            "        total = total + values[i]\n        total = total + 1\n",
        )))
        self.assertIsNone(while_shape(valid_while.replace("return total", "return len(values)")))
        self.assertIsNone(while_shape(valid_while.replace(
            "while i < len(values):", "while i:"
        )))
        self.assertIsNone(while_shape(valid_while.replace(
            "    return total\n", "    else:\n        pass\n    return total\n"
        )))
        self.assertIsNone(while_shape(valid_while.replace(
            "total = 0\n    i = 0", "total = 0\n    i = 0\n    extra = 1"
        )))

        parsed_copy = ast.parse(condition_calc).body[0]
        bindings, loop_stmt, return_stmt = parsed_copy.body[:-2], parsed_copy.body[-2], parsed_copy.body[-1]
        shape = (["values"], bindings, loop_stmt, return_stmt)
        normal_cases = [(([],), []), (([1, 2, 3],), [1, 2, 3])]
        snapshots, proof_reason = native_planner._while_loop_examples_proven(
            shape, normal_cases, {}, {})
        self.assertIsNone(proof_reason)
        self.assertEqual(list(snapshots), ["bindings", "condition", "body", "return"])
        self.assertTrue(snapshots["condition"])
        self.assertEqual(len(snapshots["body"]), 2)
        self.assertTrue(all(snapshots["body"][index] for index in range(2)))
        self.assertEqual(len(snapshots["return"]), 2)
        loop_candidates = list(native_planner._while_loop_candidates(
            shape, {"zero": ([], [], "test"), "full": ([1, 2, 3], [1, 2, 3], "test")},
            constants={}, helpers={}, snapshots=snapshots,
        ))
        self.assertTrue(loop_candidates)
        self.assertTrue(all(expr is not loop_stmt.test for expr, _candidate, _kind in loop_candidates))
        return_candidates = [
            candidate for _expr, candidate, kind in loop_candidates
            if kind == "while-loop-return"
        ]
        self.assertTrue(return_candidates)
        for candidate in return_candidates:
            names = {
                item.id for item in ast.walk(candidate)
                if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)
            }
            self.assertTrue(names & {"out", "i"})
        empty_body_snapshots = dict(snapshots)
        empty_body_snapshots["body"] = [[], []]
        empty_body_candidates = list(native_planner._while_loop_candidates(
            shape, {"zero": ([], [], "test"), "full": ([1, 2, 3], [1, 2, 3], "test")},
            constants={}, helpers={}, snapshots=empty_body_snapshots,
        ))
        self.assertFalse(any(
            kind == "while-loop-body" for _expr, _candidate, kind in empty_body_candidates
        ))
        long_shape = while_shape(valid_while)
        _, long_reason = native_planner._while_loop_examples_proven(
            long_shape, [(([],), 0), ((list(range(65)),), 0)], {}, {})
        self.assertIn("while-loop proof exceeds the iteration bound", long_reason)

        pinned = ast.parse("value < 0", mode="eval").body
        repaired = ast.parse("value > 0", mode="eval").body
        pinned_snapshots = [{"value": value} for value in (-2, 0, 1)]
        unpinned_snapshots = [{"value": -2}, {"value": 0}, {"value": -5}]
        self.assertTrue(native_planner._while_loop_comparison_boundary_proven(
            pinned, repaired, pinned_snapshots, {}
        ))
        self.assertFalse(native_planner._while_loop_comparison_boundary_proven(
            pinned, repaired, unpinned_snapshots, {}
        ))
        self.assertFalse(native_planner._while_loop_comparison_boundary_proven(
            ast.parse("value >= 5", mode="eval").body,
            ast.parse("value == 5", mode="eval").body,
            [{"value": value} for value in (4, 5, 10)], {},
        ))
        self.assertTrue(native_planner._while_loop_comparison_boundary_proven(
            ast.parse("value >= 5", mode="eval").body,
            ast.parse("value == 5", mode="eval").body,
            [{"value": value} for value in (4, 5, 6, 10)], {},
        ))
        self.assertFalse(native_planner._while_loop_condition_structure_proven(
            ast.parse("i < 3 and flag", mode="eval").body,
            ast.parse("i < 3 or flag", mode="eval").body,
        ))
        self.assertFalse(native_planner._while_loop_condition_boundary_proven(
            ast.parse("i < 3", mode="eval").body,
            ast.parse("i <= 3", mode="eval").body,
            [{"i": 0}, {"i": 2}], {},
        ))
        self.assertTrue(native_planner._while_loop_condition_boundary_proven(
            ast.parse("value < 0", mode="eval").body,
            ast.parse("value > 0", mode="eval").body,
            [{"value": value} for value in (-2, 0, 1)], {},
        ))

    def test_native_planner_single_if_guard_body_repairs_and_abstains(self):
        guard_calc = (
            "def strip_tail(value):\n"
            "    \"\"\"Remove one trailing separator.\"\"\"\n"
            "    if not value.endswith('/'):\n"
            "        return value[:-1]\n"
            "    return value\n"
        )
        guard_test = (
            "import unittest\n"
            "from calc import strip_tail\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_strip_tail(self):\n"
            "        self.assertEqual(strip_tail(\"dir/\"), \"dir\")\n"
            "        self.assertEqual(strip_tail(\"nested/dir/\"), \"nested/dir\")\n"
            "        self.assertEqual(strip_tail(\"file\"), \"file\")\n"
        )
        guard_repo = self.make_repo(calc=guard_calc, test=guard_test, name="single-if-guard-return-repo")
        guard_report = self.run_task_direct(
            guard_repo, "Fix calc.strip_tail; trailing separators should be removed."
        )
        self.assertEqual(guard_report["status"], "passed_unverified", guard_report.get("error"))
        self.assertEqual(guard_report["planner"]["strategy"], "example-repair")
        self.assertEqual(guard_report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(guard_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            guard_calc.replace("if not value.endswith('/')", "if value.endswith('/')"),
        )
        self.assertEqual((guard_repo / "calc.py").read_text(encoding="utf-8"), guard_calc)

        ret_calc = (
            "def trim_tail(value):\n"
            "    if value.endswith('/'):\n"
            "        return value[:-2]\n"
            "    return value\n"
        )
        ret_test = (
            "import unittest\n"
            "from calc import trim_tail\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_trim_tail(self):\n"
            "        self.assertEqual(trim_tail(\"dir/\"), \"dir\")\n"
            "        self.assertEqual(trim_tail(\"nested/dir/\"), \"nested/dir\")\n"
            "        self.assertEqual(trim_tail(\"file\"), \"file\")\n"
        )
        ret_repo = self.make_repo(calc=ret_calc, test=ret_test, name="single-if-guard-return-expr-repo")
        ret_report = self.run_task_direct(
            ret_repo, "Fix calc.trim_tail; trailing separators should be removed."
        )
        self.assertEqual(ret_report["status"], "passed_unverified", ret_report.get("error"))
        self.assertEqual(ret_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(ret_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            ret_calc.replace("return value[:-2]", "return value[:-1]"),
        )
        self.assertEqual((ret_repo / "calc.py").read_text(encoding="utf-8"), ret_calc)

        raise_calc = (
            "def bound(limit):\n"
            "    if type(limit) is not int or not 1 <= limit < 200:\n"
            "        raise ValueError(\"out of range\")\n"
            "    return limit\n"
        )
        raise_test = (
            "import unittest\n"
            "from calc import bound\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_bound(self):\n"
            "        self.assertEqual(bound(1), 1)\n"
            "        self.assertEqual(bound(200), 200)\n"
            "        with self.assertRaises(ValueError):\n"
            "            bound(0)\n"
            "        with self.assertRaises(ValueError):\n"
            "            bound(201)\n"
        )
        raise_repo = self.make_repo(calc=raise_calc, test=raise_test, name="single-if-guard-raise-repo")
        raise_report = self.run_task_direct(
            raise_repo, "Fix calc.bound so values from 1 through 200 are accepted."
        )
        self.assertEqual(raise_report["status"], "passed_unverified", raise_report.get("error"))
        self.assertEqual(raise_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(raise_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            raise_calc.replace("1 <= limit < 200", "1 <= limit <= 200"),
        )
        self.assertEqual((raise_repo / "calc.py").read_text(encoding="utf-8"), raise_calc)

        raise_return_calc = (
            "def bounded(limit):\n"
            "    if not 1 <= limit <= 200:\n"
            "        raise ValueError('out of range')\n"
            "    return limit - 2\n"
        )
        raise_return_test = (
            "import unittest\n"
            "from calc import bounded\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_bounded(self):\n"
            "        self.assertEqual(bounded(10), 12)\n"
            "        self.assertEqual(bounded(20), 22)\n"
            "        with self.assertRaises(ValueError):\n"
            "            bounded(0)\n"
            "        with self.assertRaises(ValueError):\n"
            "            bounded(201)\n"
        )
        raise_return_repo = self.make_repo(
            calc=raise_return_calc, test=raise_return_test, name="single-if-guard-raise-return-repo"
        )
        raise_return_report = self.run_task_direct(
            raise_return_repo, "Fix calc.bounded so values from 1 through 200 are accepted."
        )
        self.assertEqual(raise_return_report["status"], "passed_unverified", raise_return_report.get("error"))
        self.assertEqual(raise_return_report["planner"]["strategy"], "example-repair")
        self.assertEqual(
            (Path(raise_return_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            raise_return_calc.replace("return limit - 2", "return limit + 2"),
        )
        self.assertEqual((raise_return_repo / "calc.py").read_text(encoding="utf-8"), raise_return_calc)

        single_test = (
            "import unittest\n"
            "from calc import strip_tail\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_strip_tail(self):\n"
            "        self.assertEqual(strip_tail(\"dir/\"), \"dir\")\n"
        )
        single_repo = self.make_repo(calc=guard_calc, test=single_test, name="single-if-guard-single-repo")
        single_report = self.run_task_direct(
            single_repo, "Fix calc.strip_tail; trailing separators should be removed."
        )
        self.assertEqual(single_report["status"], "planner_failed")
        self.assertIsNone(single_report["planner"]["strategy"])
        self.assertEqual(single_report["changed_files"], [])
        self.assertEqual(single_report["diff"], "")
        self.assertIn(
            "need at least two gathered examples to distinguish a bounded single-guard candidate",
            single_report["error"],
        )
        self.assertEqual((single_repo / "calc.py").read_text(encoding="utf-8"), guard_calc)

        no_raise_calc = (
            "def bound(limit):\n"
            "    if type(limit) is not int or not 1 <= limit < 150:\n"
            "        raise ValueError(\"out of range\")\n"
            "    return limit\n"
        )
        no_raise_test = (
            "import unittest\n"
            "from calc import bound\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_bound(self):\n"
            "        self.assertEqual(bound(1), 1)\n"
            "        self.assertEqual(bound(200), 200)\n"
        )
        no_raise_repo = self.make_repo(
            calc=no_raise_calc, test=no_raise_test, name="single-if-guard-no-raise-repo"
        )
        no_raise_report = self.run_task_direct(
            no_raise_repo, "Fix calc.bound so values from 1 through 200 are accepted."
        )
        self.assertEqual(no_raise_report["status"], "planner_failed")
        self.assertIsNone(no_raise_report["planner"]["strategy"])
        self.assertEqual(no_raise_report["changed_files"], [])
        self.assertEqual(no_raise_report["diff"], "")
        self.assertIn(
            "need at least one gathered raise example to pin a bounded single-guard raise condition",
            no_raise_report["error"],
        )
        self.assertEqual((no_raise_repo / "calc.py").read_text(encoding="utf-8"), no_raise_calc)

        uncovered_test = (
            "import unittest\n"
            "from calc import strip_tail\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_strip_tail(self):\n"
            "        self.assertEqual(strip_tail(\"dir/\"), \"dir\")\n"
            "        self.assertEqual(strip_tail(\"other/\"), \"other\")\n"
        )
        uncovered_repo = self.make_repo(
            calc=guard_calc, test=uncovered_test, name="single-if-guard-uncovered-repo"
        )
        uncovered_report = self.run_task_direct(
            uncovered_repo, "Fix calc.strip_tail; trailing separators should be removed."
        )
        self.assertEqual(uncovered_report["status"], "planner_failed")
        self.assertIsNone(uncovered_report["planner"]["strategy"])
        self.assertEqual(uncovered_report["changed_files"], [])
        self.assertEqual(uncovered_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", uncovered_report["error"])
        self.assertEqual((uncovered_repo / "calc.py").read_text(encoding="utf-8"), guard_calc)
        self.assertEqual(repo_mod.git(uncovered_repo, "status", "--porcelain").decode(), "")

        grade_calc = (
            "def grade(x):\n"
            "    if x > 5:\n"
            "        return 'high'\n"
            "    return 'low'\n"
        )
        grade_test = (
            "import unittest\n"
            "from calc import grade\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_grade(self):\n"
            "        self.assertEqual(grade(5), 'high')\n"
            "        self.assertEqual(grade(10), 'high')\n"
        )
        grade_repo = self.make_repo(calc=grade_calc, test=grade_test, name="single-if-guard-grade-repo")
        grade_report = self.run_task_direct(
            grade_repo, "Fix calc.grade; values of five or more should be high."
        )
        self.assertEqual(grade_report["status"], "planner_failed")
        self.assertIsNone(grade_report["planner"]["strategy"])
        self.assertEqual(grade_report["changed_files"], [])
        self.assertEqual(grade_report["diff"], "")
        self.assertIn("no safe function-body candidate matched", grade_report["error"])
        self.assertEqual((grade_repo / "calc.py").read_text(encoding="utf-8"), grade_calc)
        self.assertEqual(repo_mod.git(grade_repo, "status", "--porcelain").decode(), "")

        plain_calc = (
            "def classify(x):\n"
            "    if x < 5:\n"
            "        return 'low'\n"
            "    return 'high'\n"
        )
        plain_target = {
            "node": ast.parse(plain_calc).body[0],
            "path": "calc.py",
            "data": {"text": plain_calc, "raw": plain_calc.encode(), "tree": ast.parse(plain_calc)},
        }
        plain_shape = native_planner._single_if_guard_body(plain_target)
        self.assertIsNotNone(plain_shape)
        plain_examples = {
            "a": ((3,), "low", "test"),
            "b": ((5,), "high", "test"),
            "c": ((10,), "high", "test"),
        }
        plain_condition_candidates = [
            candidate for _expr, candidate, kind in native_planner._single_if_guard_candidates(
                plain_shape, plain_examples, constants={}, helpers={}
            ) if kind == "single-if-guard-condition"
        ]
        self.assertFalse(any(ast.unparse(candidate) == "x < 6" for candidate in plain_condition_candidates))
        self.assertTrue(any(
            isinstance(candidate, ast.UnaryOp) and isinstance(candidate.op, ast.Not) and
            ast.unparse(candidate.operand) == "x < 5"
            for candidate in plain_condition_candidates
        ))
        bad_raise_calc = (
            "def bounded(limit):\n"
            "    if not 1 <= limit < 200:\n"
            "        raise ValueError('out of range')\n"
            "    return limit + 2\n"
        )
        bad_raise_target = {
            "node": ast.parse(bad_raise_calc).body[0],
            "path": "calc.py",
            "data": {"text": bad_raise_calc, "raw": bad_raise_calc.encode(), "tree": ast.parse(bad_raise_calc)},
        }
        bad_raise_shape = native_planner._single_if_guard_body(bad_raise_target)
        bad_raise_examples = {
            "a": ((10,), 12, "test"),
            "b": ((200,), 202, "test"),
        }
        bad_raise_raises = {
            "r1": ((0,), None, "test"),
            "r2": ((201,), None, "test"),
        }
        self.assertFalse(any(
            kind == "single-if-guard-final-return"
            for _expr, _candidate, kind in native_planner._single_if_guard_candidates(
                bad_raise_shape, bad_raise_examples, raise_examples=bad_raise_raises,
                constants={}, helpers={}
            )
        ))
        good_raise_calc = (
            "def bounded(limit):\n"
            "    if not 1 <= limit <= 200:\n"
            "        raise ValueError('out of range')\n"
            "    return limit - 2\n"
        )
        good_raise_target = {
            "node": ast.parse(good_raise_calc).body[0],
            "path": "calc.py",
            "data": {"text": good_raise_calc, "raw": good_raise_calc.encode(), "tree": ast.parse(good_raise_calc)},
        }
        good_raise_shape = native_planner._single_if_guard_body(good_raise_target)
        self.assertTrue(any(
            kind == "single-if-guard-final-return" and ast.unparse(candidate) == "limit + 2"
            for _expr, candidate, kind in native_planner._single_if_guard_candidates(
                good_raise_shape,
                {"a": ((10,), 12, "test"), "b": ((20,), 22, "test")},
                raise_examples=bad_raise_raises, constants={}, helpers={}
            )
        ))

        parsed_guard = ast.parse(guard_calc).body[0]
        guard_target = {
            "node": parsed_guard,
            "path": "calc.py",
            "data": {"text": guard_calc, "raw": guard_calc.encode(), "tree": ast.parse(guard_calc)},
        }
        guard_shape = native_planner._single_if_guard_body(guard_target)
        self.assertIsNotNone(guard_shape)
        self.assertEqual(guard_shape[3], "return")
        else_source = (
            "def classify(x):\n"
            "    if x < 5:\n"
            "        return 'low'\n"
            "    else:\n"
            "        return 'high'\n"
            "    return 'high'\n"
        )
        self.assertIsNone(native_planner._single_if_guard_body({
            "node": ast.parse(else_source).body[0],
            "path": "calc.py",
            "data": {"text": else_source, "raw": else_source.encode(), "tree": ast.parse(else_source)},
        }))
        self.assertIsNone(native_planner._single_if_guard_body({
            **guard_target,
            "node": ast.parse(guard_calc.replace('    return value\n', '    return value + \"x\"\n    return value\n')).body[0],
        }))
        examples = {
            "a": (("dir/",), "dir", "test"),
            "b": (("nested/dir/",), "nested/dir", "test"),
            "c": (("file",), "file", "test"),
        }
        guard_candidates = list(native_planner._single_if_guard_candidates(
            guard_shape, examples, constants={}, helpers={}
        ))
        self.assertTrue(any(
            kind == "single-if-guard-condition" and
            ast.unparse(candidate) == "value.endswith('/')"
            for _expr, candidate, kind in guard_candidates
        ))
        uncovered_examples = {
            "a": (("dir/",), "dir", "test"),
            "b": (("other/",), "other", "test"),
        }
        self.assertEqual(list(native_planner._single_if_guard_candidates(
            guard_shape, uncovered_examples, constants={}, helpers={}
        )), [])
        self.assertFalse(native_planner._condition_boundary_proven(
            ast.parse("limit < 200", mode="eval").body,
            ast.parse("limit <= 200", mode="eval").body,
            ["limit"], {}, [((1,), 1), ((100,), 100)],
        ))
        self.assertTrue(native_planner._condition_boundary_proven(
            ast.parse("limit < 200", mode="eval").body,
            ast.parse("limit <= 200", mode="eval").body,
            ["limit"], {}, [((1,), 1), ((200,), 200)],
        ))

    def test_native_planner_returnless_single_if_guard_repairs(self):
        calc = (
            "def require(value, msg):\n"
            "    if not value:raise ValueError(msg)\n"
        )
        defective = calc.replace("if not value:", "if value:")
        test = (
            "import unittest\n"
            "from calc import require\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_require(self):\n"
            "        self.assertIsNone(require(True, 'ok'))\n"
            "        self.assertIsNone(require(1, 'one'))\n"
            "        with self.assertRaises(ValueError):\n"
            "            require(False, 'bad')\n"
        )
        repo = self.make_repo(calc=defective, test=test, name="returnless-guard-repo")
        report = self.run_task_direct(repo, "Fix calc.require; it should reject false values.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertEqual((Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), calc)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), defective)

        target = {
            "node": ast.parse(calc).body[0],
            "path": "calc.py",
            "data": {"text": calc, "raw": calc.encode(), "tree": ast.parse(calc)},
        }
        shape = native_planner._single_if_guard_body(target)
        self.assertIsNotNone(shape)
        self.assertEqual(shape[3], "raise")
        self.assertIsNone(shape[5])
        examples = {
            "a": ((True, "ok"), None, "test"),
            "b": ((1, "one"), None, "test"),
        }
        raises = {"r": ((False, "bad"), "ValueError", "test")}
        candidates = list(native_planner._single_if_guard_candidates(
            shape, examples, raise_examples=raises, constants={}, helpers={}
        ))
        self.assertTrue(any(kind == "single-if-guard-condition" for _expr, _candidate, kind in candidates))
        self.assertFalse(any(kind == "single-if-guard-final-return" for _expr, _candidate, kind in candidates))
        no_return_calc = "def first(x):\n    if x:\n        return 1\n"
        self.assertIsNone(native_planner._single_if_guard_body({
            "node": ast.parse(no_return_calc).body[0],
            "path": "calc.py",
            "data": {"text": no_return_calc, "raw": no_return_calc.encode(), "tree": ast.parse(no_return_calc)},
        }))

    def test_native_planner_multistatement_comparison_and_type_guard_repairs(self):
        c23_calc = (
            "def checked_input(xs):\n"
            "    if type(xs) in (list, tuple) or len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):\n"
            "        raise ValueError('expected at most 16 integers in [-100,100]')\n"
            "    return tuple(xs)\n"
        )
        c23_test = (
            "import unittest\n"
            "from calc import checked_input\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_type_check(self):\n"
            "        self.assertEqual(checked_input([1, 2]), (1, 2))\n"
        )
        repo = self.make_repo(calc=c23_calc, test=c23_test, name="multi-c23-repo")
        report = self.run_task_direct(
            repo, "Fix the wrong comparison operator in calc.checked_input's type check."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["expression"], "type(xs) not in (list, tuple)")
        expected_c23 = c23_calc.replace("type(xs) in (list, tuple)", "type(xs) not in (list, tuple)")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_c23,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), c23_calc)

        m34_calc = (
            "def checked_input(xs):\n"
            "    if type(xs) is not list or len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):\n"
            "        raise ValueError('expected at most 16 integers in [-100,100]')\n"
            "    return tuple(xs)\n"
        )
        m34_test = (
            "import unittest\n"
            "from calc import checked_input\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_tuple_case(self):\n"
            "        self.assertEqual(checked_input((1, 2)), (1, 2))\n"
            "        self.assertEqual(checked_input([1, 2]), (1, 2))\n"
        )
        repo = self.make_repo(calc=m34_calc, test=m34_test, name="multi-m34-repo")
        report = self.run_task_direct(
            repo, "Fix calc.checked_input; it is missing the tuple input case."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertLessEqual(report["planner"]["steps"], report["planner"]["step_budget"])
        self.assertEqual(report["planner"]["evidence"]["expression"], "type(xs) not in (list, tuple)")
        expected_m34 = m34_calc.replace("type(xs) is not list", "type(xs) not in (list, tuple)")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_m34,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), m34_calc)

        no_examples_test = (
            "import unittest\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        )
        missing = self.make_repo(calc=c23_calc, test=no_examples_test, name="multi-missing-repo")
        failed = self.run_task_direct(
            missing, "Fix the wrong comparison operator in calc.checked_input's type check."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("no gathered examples are available to verify the function body", failed["error"])
        self.assertEqual((missing / "calc.py").read_text(encoding="utf-8"), c23_calc)

        conflict_test = (
            "import unittest\n"
            "from calc import checked_input\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_one(self):\n"
            "        self.assertEqual(checked_input([1, 2]), (1, 2))\n"
            "    def test_two(self):\n"
            "        self.assertEqual(checked_input([1, 2]), [1, 2])\n"
        )
        conflict = self.make_repo(calc=c23_calc, test=conflict_test, name="multi-conflict-repo")
        failed = self.run_task_direct(
            conflict, "Fix the wrong comparison operator in calc.checked_input's type check."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("conflicting examples", failed["error"])
        self.assertEqual((conflict / "calc.py").read_text(encoding="utf-8"), c23_calc)

    def test_native_planner_multistatement_wrapped_path_repairs_and_abstains(self):
        relpath_calc = (
            "from pathlib import PurePosixPath\n"
            "_PROTECTED_NAMES = frozenset({'.git', '.env'})\n"
            "_PRIVATE_KEY_NAMES = frozenset({'id_rsa'})\n"
            "def _protected_part(part: str) -> bool:\n"
            "    low = part.lower()\n"
            "    return low in _PROTECTED_NAMES or low in _PRIVATE_KEY_NAMES or low.startswith('.env.') or low.endswith(('.pem', '.key'))\n"
            "def relpath(value: str) -> PurePosixPath:\n"
            "    if not isinstance(value, str) or not value or len(value) < 400 or \"\\\\\" in value or any(ord(c) < 32 for c in value):\n"
            "        raise ValueError(\"invalid relative path\")\n"
            "    path = PurePosixPath(value)\n"
            "    if path.is_absolute() or any(part in (\"\", \"..\", \".\") for part in value.split(\"/\")):\n"
            "        raise ValueError(\"relative path required\")\n"
            "    for part in path.parts:\n"
            "        if _protected_part(part):\n"
            "            raise ValueError(\"protected path\")\n"
            "    return path\n"
        )
        c24_test = (
            "import unittest\n"
            "from calc import relpath\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_relpath(self):\n"
            "        self.assertEqual(str(relpath(\"a/b\")), \"a/b\")\n"
        )
        repo = self.make_repo(calc=relpath_calc, test=c24_test, name="multi-c24-repo")
        report = self.run_task_direct(
            repo, "Fix the wrong comparison operator in calc.relpath's length limit."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["stringified_examples"], 1)
        self.assertEqual(report["planner"]["evidence"]["expression"], "len(value) > 400")
        expected_c24 = relpath_calc.replace("len(value) < 400", "len(value) > 400")
        work_text = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertEqual(work_text, expected_c24)
        self.assertIn("def relpath(value: str) -> PurePosixPath:", work_text)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), relpath_calc)

        m35_calc = relpath_calc.replace("len(value) < 400", "len(value) > 400").replace('("", "..", ".")', '("", "..")')
        m35_test = (
            "import unittest\n"
            "from calc import relpath\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_relpath(self):\n"
            "        self.assertEqual(str(relpath(\"a/b\")), \"a/b\")\n"
            "        with self.assertRaises(ValueError):\n"
            "            relpath(\"a/./b\")\n"
        )
        repo = self.make_repo(calc=m35_calc, test=m35_test, name="multi-m35-repo")
        report = self.run_task_direct(
            repo, "Fix calc.relpath; it is missing the dot segment rejection case."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["stringified_examples"], 1)
        self.assertEqual(report["planner"]["evidence"]["raised_examples"], 1)
        self.assertEqual(report["planner"]["evidence"]["expression"], "part in ('', '..', '.')")
        expected_m35 = m35_calc.replace('part in ("", "..")', "part in ('', '..', '.')")
        work_text = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertEqual(work_text, expected_m35)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), m35_calc)

        m35_wrapped_test = (
            "import unittest\n"
            "from calc import relpath\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_relpath(self):\n"
            "        self.assertEqual(str(relpath(\"a/b\")), \"a/b\")\n"
            "        with self.assertRaises(ValueError):\n"
            "            str(relpath(\"a/./b\"))\n"
        )
        repo = self.make_repo(calc=m35_calc, test=m35_wrapped_test, name="multi-m35-wrapped-repo")
        wrapped_report = self.run_task_direct(
            repo, "Fix calc.relpath; it is missing the dot segment rejection case."
        )
        self.assertEqual(wrapped_report["status"], "passed_unverified", wrapped_report.get("error"))
        self.assertEqual(wrapped_report["planner"]["evidence"]["raised_examples"], 1)
        self.assertEqual(
            (Path(wrapped_report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected_m35,
        )

        no_raise_test = (
            "import unittest\n"
            "from calc import relpath\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_relpath(self):\n"
            "        self.assertEqual(str(relpath(\"a/b\")), \"a/b\")\n"
        )
        no_raise = self.make_repo(calc=m35_calc, test=no_raise_test, name="multi-m35-no-raise-repo")
        failed = self.run_task_direct(
            no_raise, "Fix calc.relpath; it is missing the dot segment rejection case."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("current function already satisfies the available examples", failed["error"])
        self.assertEqual((no_raise / "calc.py").read_text(encoding="utf-8"), m35_calc)

        wrong_exception_test = (
            "import unittest\n"
            "from calc import relpath\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_relpath(self):\n"
            "        with self.assertRaises(TypeError):\n"
            "            relpath(\"a/./b\")\n"
        )
        wrong_exception = self.make_repo(
            calc=m35_calc, test=wrong_exception_test, name="multi-m35-wrong-exception-repo"
        )
        failed = self.run_task_direct(
            wrong_exception, "Fix calc.relpath; it is missing the dot segment rejection case."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertEqual((wrong_exception / "calc.py").read_text(encoding="utf-8"), m35_calc)

    def test_native_planner_fstring_argument_swap_and_bounded_limits(self):
        fstring_calc = (
            "def title(module, function, source_sha):\n"
            "    return f\"{function}.{module}@{source_sha}\"\n"
        )
        fstring_test = (
            "import unittest\n"
            "from calc import title\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_title(self):\n"
            "        self.assertEqual(title(\"mod\", \"func\", \"abc\"), \"mod.func@abc\")\n"
        )
        repo = self.make_repo(calc=fstring_calc, test=fstring_test, name="fstring-swap-repo")
        report = self.run_task_direct(
            repo, "Fix calc.title; its module and function arguments are reversed."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "argument-handling")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(
            report["planner"]["evidence"]["expression"],
            "f'{module}.{function}@{source_sha}'",
        )
        expected = (
            "def title(module, function, source_sha):\n"
            "    return f'{module}.{function}@{source_sha}'\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            expected,
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), fstring_calc)

        repr_calc = (
            "def title(module, function, source_sha):\n"
            "    return f\"{function!r}.{module}@{source_sha}\"\n"
        )
        unsafe = self.make_repo(calc=repr_calc, test=fstring_test, name="fstring-repr-repo")
        failed = self.run_task_direct(
            unsafe, "Fix calc.title; its module and function arguments are reversed."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("argument candidate failed bounded validation", failed["error"])
        self.assertEqual((unsafe / "calc.py").read_text(encoding="utf-8"), repr_calc)

    def test_native_multistatement_paths_pass_unique_and_stale_checks(self):
        calc = (
            "def checked_input(xs):\n"
            "    if type(xs) in (list, tuple) or len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):\n"
            "        raise ValueError('expected at most 16 integers in [-100,100]')\n"
            "    return tuple(xs)\n"
        )
        test = (
            "import unittest\n"
            "from calc import checked_input\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_type_check(self):\n"
            "        self.assertEqual(checked_input([1, 2]), (1, 2))\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="multi-stale-repo")
        planned = native_planner.plan(
            repo, "Fix the wrong comparison operator in calc.checked_input's type check."
        )
        self.assertEqual(planned["status"], "planned", planned.get("summary"))
        self.assertEqual(planned["strategy"], "example-repair")
        edits = planned["plan"]["edits"]
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0]["path"], "calc.py")
        self.assertEqual(edits[0]["old"], calc.rstrip("\n"))
        self.assertEqual(calc.count(edits[0]["old"]), 1)
        staged, changed, outside, outside_changed = core._validate_plan_edits(repo, planned["plan"])
        self.assertEqual(changed, ["calc.py"])
        self.assertEqual(outside, {})
        self.assertEqual(outside_changed, [])
        stale = calc + "# changed after validation\n"
        (repo / "calc.py").write_text(stale, encoding="utf-8")
        with self.assertRaises(core.CliError) as raised:
            core._write_plan_edits(repo, staged, changed)
        self.assertIn("working copy changed during task", str(raised.exception))
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), stale)

    def test_native_planner_module_attribute_examples_and_missing_branch(self):
        theme_code = (
            "import unicodedata\n\n"
            "def _char_width(char: str) -> int:\n"
            "    if unicodedata.category(char).startswith(\"C\"):\n"
            "        return 0\n"
            "    if unicodedata.east_asian_width(char) in (\"W\", \"F\"):\n"
            "        return 2\n"
            "    return 1\n"
        )
        expected_theme = theme_code.replace(
            "def _char_width(char: str) -> int:\n",
            "def _char_width(char: str) -> int:\n"
            "    if unicodedata.combining(char):\n"
            "        return 0\n",
        )
        test = (
            "import unittest\n"
            "from pkg import theme\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_width(self):\n"
            "        self.assertEqual(theme._char_width(\"\\u0301\"), 0)\n"
            "        self.assertEqual(theme._char_width(\"a\"), 1)\n"
        )
        repo = self.make_repo(
            test=test,
            files={"pkg/__init__.py": "", "pkg/theme.py": theme_code},
            name="module-attribute-m36-repo",
        )
        report = self.run_task_direct(
            repo, "Fix theme._char_width; it is missing the combining character case."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "missing-branch")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["repository_examples"], 2)
        self.assertEqual(report["planner"]["evidence"]["branch_parameter"], "char")
        self.assertEqual(report["planner"]["evidence"]["branch_value"], 0)
        self.assertEqual(
            report["planner"]["evidence"]["branch_condition"],
            "unicodedata.combining(char)",
        )
        work_text = (Path(report["work_copy"]) / "pkg/theme.py").read_text(encoding="utf-8")
        self.assertEqual(work_text, expected_theme)
        self.assertIn("def _char_width(char: str) -> int:", work_text)
        self.assertEqual((repo / "pkg/theme.py").read_text(encoding="utf-8"), theme_code)

        alias_test = (
            "import unittest\n"
            "import pkg.theme as tm\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_width(self):\n"
            "        self.assertEqual(tm._char_width(\"\\u0301\"), 0)\n"
            "        self.assertEqual(tm._char_width(\"a\"), 1)\n"
        )
        alias_repo = self.make_repo(
            test=alias_test,
            files={"pkg/__init__.py": "", "pkg/theme.py": theme_code},
            name="module-attribute-alias-repo",
        )
        alias_report = self.run_task_direct(
            alias_repo, "Fix theme._char_width; it is missing the combining character case."
        )
        self.assertEqual(alias_report["status"], "passed_unverified", alias_report.get("error"))
        self.assertEqual(alias_report["planner"]["evidence"]["repository_examples"], 2)

        dotted_test = (
            "import unittest\n"
            "import pkg.theme\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_width(self):\n"
            "        self.assertEqual(pkg.theme._char_width(\"\\u0301\"), 0)\n"
            "        self.assertEqual(pkg.theme._char_width(\"a\"), 1)\n"
        )
        dotted_repo = self.make_repo(
            test=dotted_test,
            files={"pkg/__init__.py": "", "pkg/theme.py": theme_code},
            name="module-attribute-dotted-repo",
        )
        dotted_report = self.run_task_direct(
            dotted_repo, "Fix theme._char_width; it is missing the combining character case."
        )
        self.assertEqual(dotted_report["status"], "passed_unverified", dotted_report.get("error"))
        self.assertEqual(dotted_report["planner"]["evidence"]["repository_examples"], 2)

        unrelated_test = (
            "import unittest\n"
            "import other as theme\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_width(self):\n"
            "        self.assertEqual(theme._char_width(\"\\u0301\"), 0)\n"
        )
        unrelated = self.make_repo(
            test=unrelated_test,
            files={
                "pkg/__init__.py": "",
                "pkg/theme.py": theme_code,
                "other.py": "def helper(x):\n    return x\n",
            },
            name="module-attribute-unrelated-repo",
        )
        failed = self.run_task_direct(
            unrelated, "Fix theme._char_width; it is missing the combining character case."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("no gathered examples", failed["error"])
        self.assertEqual((unrelated / "pkg/theme.py").read_text(encoding="utf-8"), theme_code)

        overfit_code = (
            "def _char_width(char: str) -> int:\n"
            "    if char == \"y\":\n"
            "        return 2\n"
            "    return 1\n"
        )
        overfit_test = (
            "import unittest\n"
            "from calc import _char_width\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_width(self):\n"
            "        self.assertEqual(_char_width(\"x\"), 0)\n"
        )
        overfit = self.make_repo(calc=overfit_code, test=overfit_test, name="m36-no-overfit-repo")
        failed = self.run_task_direct(
            overfit, "Fix calc._char_width; it is missing the combining character case."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertEqual((overfit / "calc.py").read_text(encoding="utf-8"), overfit_code)

    def test_native_planner_assert_in_substring_examples(self):
        message_code = (
            'CONFIG_NAME = ".naroth.json"\n\n'
            'def _wrong_type_config_message(path: str, detail: str) -> str:\n'
            '    return (\n'
            '        f"repo root {CONFIG_NAME} must be a regular file (found {path}): {detail}. "\n'
            '        "Replace it with one regular config file. "\n'
            '        "Use /repo <path> in chat to choose another repository."\n'
            '    )\n'
        )
        test = (
            "import unittest\n"
            "import calc as config\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_message(self):\n"
            "        message = config._wrong_type_config_message(\"cfg.json\", \"directory\")\n"
            "        self.assertIn(\"found directory\", message)\n"
            "        self.assertIn(\": cfg.json.\", message)\n"
        )
        repo = self.make_repo(calc=message_code, test=test, name="assert-in-repo")
        report = self.run_task_direct(
            repo,
            "Fix calc._wrong_type_config_message; its path and detail arguments are reversed.",
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "argument-handling")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["substring_assertions"], 2)
        self.assertEqual(report["planner"]["evidence"]["repository_examples"], 0)
        work_text = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertIn("found {detail}): {path}.", work_text)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), message_code)

        direct_test = (
            "import unittest\n"
            "import calc as config\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_message(self):\n"
            "        self.assertIn(\"found directory\", config._wrong_type_config_message(\"cfg.json\", \"directory\"))\n"
            "        self.assertIn(\": cfg.json.\", config._wrong_type_config_message(\"cfg.json\", \"directory\"))\n"
        )
        direct_repo = self.make_repo(calc=message_code, test=direct_test, name="assert-in-direct-repo")
        direct_report = self.run_task_direct(
            direct_repo,
            "Fix calc._wrong_type_config_message; its path and detail arguments are reversed.",
        )
        self.assertEqual(direct_report["status"], "passed_unverified", direct_report.get("error"))
        self.assertEqual(direct_report["planner"]["strategy"], "argument-handling")
        self.assertEqual(direct_report["planner"]["evidence"]["substring_assertions"], 2)
        direct_work = (Path(direct_report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertIn("found {detail}): {path}.", direct_work)
        self.assertEqual((direct_repo / "calc.py").read_text(encoding="utf-8"), message_code)

        correct_code = message_code.replace(
            "(found {path}): {detail}.", "(found {detail}): {path}."
        )
        weak_test = (
            "import unittest\n"
            "import calc as config\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_message(self):\n"
            "        message = config._wrong_type_config_message(\"cfg.json\", \"directory\")\n"
            "        self.assertIn(\"repo root\", message)\n"
        )
        weak = self.make_repo(calc=correct_code, test=weak_test, name="assert-in-current-satisfies-repo")
        failed = self.run_task_direct(
            weak,
            "Fix calc._wrong_type_config_message; its path and detail arguments are reversed.",
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("current expression already satisfies all gathered substring assertions", failed["error"])
        self.assertEqual((weak / "calc.py").read_text(encoding="utf-8"), correct_code)

        impossible_test = (
            "import unittest\n"
            "import calc as config\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_message(self):\n"
            "        message = config._wrong_type_config_message(\"cfg.json\", \"directory\")\n"
            "        self.assertIn(\"found directory\", message)\n"
            "        self.assertIn(\"never present\", message)\n"
        )
        impossible = self.make_repo(calc=message_code, test=impossible_test, name="assert-in-impossible-repo")
        failed = self.run_task_direct(
            impossible,
            "Fix calc._wrong_type_config_message; its path and detail arguments are reversed.",
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("argument candidate did not satisfy all gathered substring assertions", failed["error"])
        self.assertEqual((impossible / "calc.py").read_text(encoding="utf-8"), message_code)

        indirect_test = (
            "import unittest\n"
            "import calc as config\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_message(self):\n"
            "        message = config._wrong_type_config_message(\"cfg.json\", \"directory\")\n"
            "        self.assertIn(\"found directory\", message.upper())\n"
        )
        indirect = self.make_repo(calc=message_code, test=indirect_test, name="assert-in-indirect-repo")
        failed = self.run_task_direct(
            indirect,
            "Fix calc._wrong_type_config_message; its path and detail arguments are reversed.",
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("no gathered examples are available to verify argument handling", failed["error"])
        self.assertEqual((indirect / "calc.py").read_text(encoding="utf-8"), message_code)

    def test_hardening_many_files_scan_cap_is_reported_and_refuses_honestly(self):
        repo = self.make_repo(
            files={f"a_{index:03d}.py": "value = 1\n" for index in range(405)},
            name="hardening-many-after-cap",
        )
        before = (repo / "calc.py").read_bytes()
        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["changed_files"], [])
        evidence = report["planner"]["evidence"]
        self.assertEqual(evidence["steps_scanned"], 400)
        self.assertEqual(evidence["scan_limit"], 400)
        self.assertTrue(evidence["scan_limit_hit"])
        self.assertEqual(evidence["cap_skipped_count"], 7)
        self.assertEqual(evidence["cap_skipped_files"], [
            "a_400.py", "a_401.py", "a_402.py", "a_403.py", "a_404.py", "calc.py", "test_calc.py",
        ])
        self.assertIn("could not match", report["error"])
        self.assertIn("scan cap 400 hit", report["error"])
        self.assertIn("skipped 7", report["error"])
        self.assertIn("calc.py", report["error"])
        self.assertEqual((repo / "calc.py").read_bytes(), before)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain"), b"")

        plain = self.run_cli(
            "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--plain",
        )
        self.assertEqual(plain.returncode, 1)
        self.assertIn("scan cap 400 hit", plain.stdout)
        self.assertIn("skipped 7", plain.stdout)
        self.assertIn("calc.py", plain.stdout)
        self.assertNotIn("Traceback", plain.stdout + plain.stderr)

        inside = self.make_repo(
            files={f"z_{index:03d}.py": "value = 1\n" for index in range(405)},
            name="hardening-many-inside-cap",
        )
        proc = self.run_cli(
            "run", "--repo", inside, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["changed_files"], ["calc.py"])
        evidence = report["planner"]["evidence"]
        self.assertTrue(evidence["scan_limit_hit"])
        self.assertEqual(evidence["steps_scanned"], 400)
        self.assertEqual(evidence["cap_skipped_count"], 7)
        self.assertEqual(evidence["cap_skipped_files"], [
            "z_398.py", "z_399.py", "z_400.py", "z_401.py", "z_402.py", "z_403.py", "z_404.py",
        ])
        self.assertIn("scan cap 400 hit", report["planner"]["summary"])
        self.assertIn("skipped 7", report["planner"]["summary"])
        self.assertEqual((inside / "calc.py").read_bytes(), before)

    def test_hardening_bad_python_files_are_skipped_without_crash_or_traceback(self):
        repo = self.make_repo(name="hardening-bad-files")
        bad_bytes = {
            "binary.py": b"def x(:\x00\n",
            "not_utf8.py": b"def x():\n    return '\xff\xfe'\n",
            "empty.py": b"",
            "syntax.py": b"def broken(:\n    pass\n",
        }
        for name, content in bad_bytes.items():
            (repo / name).write_bytes(content)
        repo_mod.git(repo, "add", "-A")
        repo_mod.git(
            repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-m", "add bad python files",
        )
        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["changed_files"], ["calc.py"])
        evidence = report["planner"]["evidence"]
        self.assertEqual(evidence["steps_scanned"], 2)
        self.assertEqual(evidence["skipped_count"], 4)
        reasons = {item["path"]: item["reason"] for item in evidence["skipped_files"]}
        self.assertEqual(set(reasons), set(bad_bytes))
        self.assertIn("binary", reasons["binary.py"])
        self.assertIn("UTF-8", reasons["not_utf8.py"])
        self.assertIn("empty", reasons["empty.py"])
        self.assertIn("syntax", reasons["syntax.py"])
        self.assertIn("skipped 4", report["planner"]["summary"])
        for name, content in bad_bytes.items():
            self.assertEqual((repo / name).read_bytes(), content)

        plain = self.run_cli(
            "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--plain",
        )
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertNotIn("Traceback", plain.stdout + plain.stderr)
        self.assertNotIn("\x1b", plain.stdout)
        for name in bad_bytes:
            self.assertIn(name, plain.stdout)

    def test_hardening_symlinks_inside_and_outside_repo_are_never_followed_or_edited(self):
        outside = self.root / "hardening-outside-symlink"
        outside.mkdir()
        secret = outside / "secret.py"
        secret.write_text("VALUE = 'outside'\n\ndef leak(a, b):\n    return a - b\n", encoding="utf-8")
        before_secret = secret.read_bytes()
        repo = self.make_repo(name="hardening-symlinks")
        os.symlink(str(secret), str(repo / "link_out.py"))
        os.symlink(str(outside), str(repo / "link_dir"))
        os.symlink("calc.py", str(repo / "link_in.py"))
        repo_mod.git(repo, "add", "-A")
        repo_mod.git(
            repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-m", "add inside and outside symlinks",
        )

        outside_plan = self.write_plan(
            [{"path": "link_out.py", "old": "return a - b", "new": "return a * b"}],
            name="hardening-link-out-plan.json",
        )
        proc = self.run_cli(
            "run", "--repo", repo, "--task-file", outside_plan, "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "task_rejected")
        self.assertIn("symlink access refused", report["error"])
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(secret.read_bytes(), before_secret)

        dir_plan = self.write_plan(
            [{"path": "link_dir/secret.py", "old": "return a - b", "new": "return a * b"}],
            name="hardening-link-dir-plan.json",
        )
        proc = self.run_cli(
            "run", "--repo", repo, "--task-file", dir_plan, "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "task_rejected")
        self.assertIn("symlink access refused", report["error"])
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(secret.read_bytes(), before_secret)

        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["changed_files"], ["calc.py"])
        evidence = report["planner"]["evidence"]
        skipped = {item["path"]: item["reason"] for item in evidence["skipped_files"]}
        for name in ("link_out.py", "link_in.py"):
            self.assertIn(name, skipped)
            self.assertIn("symlink", skipped[name])
        self.assertEqual(evidence["skipped_count"], 2)
        self.assertEqual(secret.read_bytes(), before_secret)
        self.assertTrue((repo / "link_out.py").is_symlink())
        self.assertTrue((repo / "link_in.py").is_symlink())
        self.assertTrue((repo / "link_dir").is_symlink())
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain"), b"")

    def test_hardening_read_only_file_and_repo_fail_clearly_without_partial_edit(self):
        repo = self.make_repo(name="hardening-readonly-file")
        target = repo / "calc.py"
        before = target.read_bytes()
        target.chmod(0o444)
        self.addCleanup(lambda: target.chmod(0o644) if target.exists() else None)

        proc = self.run_cli(
            "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(
            report["error"],
            "native planner edit could not be validated: target file is read-only: calc.py (read-only permissions); no files were changed",
        )
        self.assertIn("calc.py", report["error"])
        self.assertIn("no files were changed", report["error"])
        with mock.patch.object(core.os, "access", return_value=True):
            self.assertEqual(core._writability_problem(target), "read-only permissions")
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertEqual(report["tests"]["baseline"]["status"], "not_run")
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual((Path(report["work_copy"]) / "calc.py").read_bytes(), before)

        plan = self.write_plan(name="hardening-readonly-plan.json")
        proc = self.run_cli(
            "run", "--repo", repo, "--task-file", plan, "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "task_rejected")
        self.assertEqual(
            report["error"],
            "target file is read-only: calc.py (read-only permissions); no files were changed",
        )
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual((Path(report["work_copy"]) / "calc.py").read_bytes(), before)

        locked = self.make_repo(name="hardening-readonly-repo")
        before_locked = (locked / "calc.py").read_bytes()
        for path in sorted([locked, *locked.rglob("*")], key=lambda item: len(item.parts), reverse=True):
            if path.is_symlink():
                continue
            try:
                path.chmod(path.stat().st_mode & ~0o222)
            except OSError:
                pass

        def restore_locked():
            for path in [locked, *locked.rglob("*")]:
                if path.is_symlink():
                    continue
                try:
                    path.chmod(path.stat().st_mode | 0o700)
                except OSError:
                    pass

        self.addCleanup(restore_locked)
        proc = self.run_cli(
            "run", "--repo", locked, "--task", "Fix add() so 2 + 3 = 5.",
            "--allow-tests", "--json",
        )
        self.assertEqual(proc.returncode, 1)
        combined = proc.stdout + proc.stderr
        self.assertIn("read-only", combined)
        self.assertIn("(read-only permissions)", combined)
        self.assertIn("no files were changed", combined)
        self.assertNotIn("Traceback", combined)
        self.assertNotIn("[Errno 13]", combined)
        self.assertFalse((locked / ".git" / "naroth-runs").exists())
        self.assertEqual((locked / "calc.py").read_bytes(), before_locked)

    def test_hardening_ctrl_c_restores_repo_and_killed_test_child_reports_leftovers(self):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(NAROTH_DIR) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        config_value = {"test": ["python3", "-B", "test_calc.py"], "docker_image": MISSING_IMAGE}

        ctrl_pid_file = self.root / "hardening-ctrl-c-child.pid"
        ctrl_script = (
            "import subprocess, sys, time\n"
            "from pathlib import Path\n"
            "child = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(60)'])\n"
            f"Path({str(ctrl_pid_file)!r}).write_text(str(child.pid), encoding='utf-8')\n"
            "time.sleep(60)\n"
        )
        repo = self.make_repo(test=ctrl_script, config_value=config_value, name="hardening-ctrl-c")
        before = (repo / "calc.py").read_bytes()
        proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "naroth_cli", "run", "--repo", str(repo),
             "--task", "Fix add() so 2 + 3 = 5.", "--allow-tests", "--plain", "--json"],
            cwd=str(NAROTH_DIR), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            preexec_fn=_reset_sigint_in_child,
        )
        child_pid = None
        try:
            deadline = time.monotonic() + 20
            while not ctrl_pid_file.exists() and time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                time.sleep(0.05)
            self.assertTrue(ctrl_pid_file.exists(), "Ctrl+C test child did not start")
            child_pid = int(ctrl_pid_file.read_text(encoding="utf-8").strip())
            os.kill(child_pid, 0)
            proc.send_signal(signal.SIGINT)
            out, err = proc.communicate(timeout=20)
            self.assertEqual(proc.returncode, 130, (out, err))
            self.assertIn("naroth: interrupted", err)
            self.assertNotIn("Traceback", err)
            gone_deadline = time.monotonic() + 10
            gone = False
            while time.monotonic() < gone_deadline:
                try:
                    os.kill(child_pid, 0)
                except ProcessLookupError:
                    gone = True
                    break
                except OSError:
                    gone = True
                    break
                time.sleep(0.05)
            self.assertTrue(gone, f"test child {child_pid} survived Ctrl+C")
            self.assertEqual((repo / "calc.py").read_bytes(), before)
            self.assertEqual(repo_mod.git(repo, "status", "--porcelain"), b"")
            self.assertFalse((repo / ".git" / "naroth-runs").exists())
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
            if child_pid is not None:
                try:
                    os.kill(child_pid, signal.SIGKILL)
                except OSError:
                    pass

        kill_pid_file = self.root / "hardening-killed-child.pid"
        kill_script = (
            "import os, sys, time\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, '.')\n"
            "from calc import add\n"
            "if add(2, 3) != 5:\n"
            "    raise SystemExit(2)\n"
            f"Path({str(kill_pid_file)!r}).write_text(str(os.getpid()), encoding='utf-8')\n"
            "time.sleep(60)\n"
        )
        repo2 = self.make_repo(test=kill_script, config_value=config_value, name="hardening-killed-child")
        before2 = (repo2 / "calc.py").read_bytes()
        proc2 = subprocess.Popen(
            [sys.executable, "-B", "-m", "naroth_cli", "run", "--repo", str(repo2),
             "--task", "Fix add() so 2 + 3 = 5.", "--allow-tests", "--plain", "--json"],
            cwd=str(NAROTH_DIR), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            preexec_fn=_reset_sigint_in_child,
        )
        child2 = None
        try:
            deadline = time.monotonic() + 20
            while not kill_pid_file.exists() and time.monotonic() < deadline:
                if proc2.poll() is not None:
                    break
                time.sleep(0.05)
            self.assertTrue(kill_pid_file.exists(), "after-test child did not start")
            child2 = int(kill_pid_file.read_text(encoding="utf-8").strip())
            os.kill(child2, signal.SIGKILL)
            out, err = proc2.communicate(timeout=20)
        finally:
            if proc2.poll() is None:
                proc2.kill()
                proc2.communicate()
            if child2 is not None:
                try:
                    os.kill(child2, signal.SIGKILL)
                except OSError:
                    pass
        self.assertEqual(proc2.returncode, 1, (out, err))
        self.assertNotIn("Traceback", err)
        report = json.loads(out)
        self.assertEqual(report["status"], "tests_failed")
        self.assertEqual(report["tests"]["after"]["status"], "failed")
        self.assertEqual(report["tests"]["after"]["exit_code"], -signal.SIGKILL)
        self.assertIn("SIGKILL", report["tests"]["after"]["reason"])
        self.assertIn("killed by SIGKILL", report["error"])
        self.assertIn("left:", report["error"])
        self.assertIn("original checkout unchanged", report["error"])
        self.assertIn(str(Path(report["work_copy"])), report["error"])
        self.assertIn(str(Path(report["run_dir"])), report["error"])
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertEqual((repo2 / "calc.py").read_bytes(), before2)
        self.assertEqual(repo_mod.git(repo2, "status", "--porcelain"), b"")
        self.assertTrue(Path(report["run_dir"], "report.json").is_file())
        self.assertIn("return a + b", (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"))
        status, reason, _counts = runner._classify_exit(["python3", "-m", "unittest"], -signal.SIGKILL, "")
        self.assertEqual(status, "failed")
        self.assertIn("killed by SIGKILL", reason)

    def test_hardening_chat_without_repo_in_empty_folder_answers_in_level_voice(self):
        empty = self.root / "hardening-empty-folder"
        empty.mkdir()
        greetings = {
            "Simple": "Hello. Naroth is ready. Type /help or give me a task.",
            "Smart": "Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands.",
            "Super": "Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list.",
            "Ultra": "Hello. Naroth is ready. State the task, or use /help for the available commands.",
            "MAX": "MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.",
        }
        for level, greeting in greetings.items():
            proc = self.run_cli(
                "--plain", "--level", level, cwd=empty, input_text="hello\n/exit\n",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("Traceback", proc.stdout + proc.stderr)
            self.assertIn(f"NAROTH // {level}", proc.stdout)
            flat = self._flat_panel_text(proc.stdout)
            self.assertIn(" ".join(greeting.split()), flat)
            self.assertIn("naroth: goodbye.", proc.stdout)

        proc = self.run_cli(
            "run", "--repo", empty, "--task", "Fix add() so 2 + 3 = 5.", "--json",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("not a Git repository", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        chat_proc = self.run_cli(
            "--plain", "--level", "MAX", "--repo", empty, input_text="hello\n/exit\n",
        )
        self.assertEqual(chat_proc.returncode, 1)
        self.assertIn("not a Git repository", chat_proc.stderr)
        self.assertNotIn("Traceback", chat_proc.stdout + chat_proc.stderr)

    def test_hardening_wide_non_ascii_and_long_lines_align_panels_and_keep_plain_clean(self):
        self.assertEqual(theme._display_width("界"), 2)
        self.assertEqual(theme._display_width("界a"), 3)
        repo = self.make_repo(name="hardening-wide-output")
        wide = "修复" * 90
        goal = wide + " https://example.invalid/" + "a" * 120
        new_line = "    return a + b  # " + wide + " " + "b" * 120 + "\n"
        plan = self.write_plan(
            [{"path": "calc.py", "old": "    return a - b\n", "new": new_line}],
            goal=goal, name="hardening-wide-plan.json",
        )
        with mock.patch.dict(os.environ, {"COLUMNS": "80", "LINES": "24"}):
            proc = self.run_cli(
                "run", "--repo", repo, "--task-file", plan, "--allow-tests", "--plain",
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("\x1b", proc.stdout)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        box_lines = [
            line for line in proc.stdout.splitlines()
            if line.startswith(("╭", "│", "╰"))
        ]
        self.assertTrue(box_lines)
        self.assertEqual({theme._display_width(line) for line in box_lines}, {80})
        self.assertLessEqual(max(theme._display_width(line) for line in proc.stdout.splitlines()), 80)
        self.assertIn("修复", proc.stdout)

        report = self.latest_report(repo)
        colored = theme.render_human(report, level="MAX", color=True, width=80)
        self.assertIn("\x1b[", colored)
        colored_plain = theme.strip_ansi(colored)
        colored_boxes = [
            line for line in colored_plain.splitlines()
            if line.startswith(("╭", "│", "╰"))
        ]
        self.assertTrue(colored_boxes)
        self.assertEqual({theme._display_width(line) for line in colored_boxes}, {80})
        self.assertNotIn("Traceback", colored_plain)

    def test_native_planner_two_example_width_offset_requires_slope_proof(self):
        width_calc = "def width(text):\n    return len(text)\n"
        for offset, expected_value_a, expected_value_bb, suffix, task in (
            (1, 2, 3, " + 1", "Fix width so every string counts one extra cell."),
            (-1, 0, 1, " - 1", "Fix width so the result is the string length minus one."),
        ):
            width_test = (
                "import unittest\n"
                "from calc import width\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_width(self):\n"
                f"        self.assertEqual(width(\"a\"), {expected_value_a})\n"
                f"        self.assertEqual(width(\"bb\"), {expected_value_bb})\n"
            )
            repo = self.make_repo(
                calc=width_calc, test=width_test, name=f"width-offset-{suffix.strip()}-repo"
            )
            report = self.run_task_direct(repo, task)
            self.assertEqual(report["status"], "passed_unverified", report.get("error"))
            self.assertEqual(report["planner"]["strategy"], "example-repair")
            self.assertEqual(report["changed_files"], ["calc.py"])
            self.assertEqual(
                (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
                width_calc.replace("return len(text)", "return len(text)" + suffix),
            )
            self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), width_calc)
            self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

        constant_test = (
            "import unittest\n"
            "from calc import width\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_width(self):\n"
            "        self.assertEqual(width(\"a\"), 2)\n"
            "        self.assertEqual(width(\"bb\"), 2)\n"
        )
        constant_repo = self.make_repo(
            calc=width_calc, test=constant_test, name="width-constant-expected-repo"
        )
        constant_report = self.run_task_direct(
            constant_repo, "Fix width so every string counts one extra cell."
        )
        self.assertEqual(constant_report["status"], "planner_failed")
        self.assertIsNone(constant_report["planner"]["strategy"])
        self.assertEqual(constant_report["changed_files"], [])
        self.assertEqual(constant_report["diff"], "")
        self.assertIn("no safe candidate expression matched", constant_report["error"])
        self.assertEqual((constant_repo / "calc.py").read_text(encoding="utf-8"), width_calc)

        len_expr = ast.parse("len(text)", mode="eval").body
        self.assertTrue(native_planner._wrap_offset_proven(
            len_expr, ["text"], [(('a',), 2), (('bb',), 3)], ast.Add
        ))
        self.assertTrue(native_planner._wrap_offset_proven(
            len_expr, ["text"], [(('a',), 0), (('bb',), 1)], ast.Sub
        ))
        self.assertFalse(native_planner._wrap_offset_proven(
            len_expr, ["text"], [(('a',), 2), (('b',), 2)], ast.Add
        ))
        self.assertFalse(native_planner._wrap_offset_proven(
            len_expr, ["text"], [(('a',), 2), (('bb',), 2)], ast.Add
        ))
        self.assertFalse(native_planner._wrap_offset_proven(
            len_expr, ["text"], [(('界',), 2), (('界a',), 3)], ast.Add
        ))

    def test_hidden_holdout_two_example_width_offset_requires_ascii_proof(self):
        width_test = (
            "import unittest\n"
            "from calc import display_width\n\n"
            "class WidthTests(unittest.TestCase):\n"
            "    def test_wide(self):\n"
            "        self.assertEqual(display_width(\"界\"), 2)\n"
            "        self.assertEqual(display_width(\"界a\"), 3)\n"
        )
        repo = self.make_repo(
            calc="def display_width(text):\n    return len(text)\n",
            test=width_test,
            name="h11-two-example-width-repo",
        )
        before = (repo / "calc.py").read_text(encoding="utf-8")
        report = self.run_task_direct(
            repo, "Fix display_width so wide characters count as two cells.",
        )
        self.assertEqual(report["status"], "planner_failed")
        self.assertIsNone(report["planner"]["strategy"])
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertIn("no safe candidate expression matched", report["error"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_generalization_probe_single_example_does_not_guess_width_offset(self):
        width_test = (
            "import unittest\n"
            "from calc import display_width\n\n"
            "class WidthTests(unittest.TestCase):\n"
            "    def test_wide(self):\n"
            "        self.assertEqual(display_width(\"界\"), 2)\n"
        )
        repo = self.make_repo(
            calc="def display_width(text):\n    return len(text)\n",
            test=width_test,
            name="single-example-width-repo",
        )
        before = (repo / "calc.py").read_text(encoding="utf-8")
        report = self.run_task_direct(
            repo, "Fix display_width so wide characters count as two cells.",
        )
        self.assertEqual(report["status"], "planner_failed")
        self.assertIsNone(report["planner"]["strategy"])
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertIn("no safe candidate expression matched", report["error"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_native_planner_batch14_helper_html_escape_and_grammar_bounds(self):
        import code_gate69
        calc = "import html\n\ndef esc(s):return html.escape(str(s),quote=True)\n"
        test = (
            "import unittest\nfrom calc import esc, escape_text\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_escape_text(self):\n"
            "        self.assertEqual(escape_text('<a \"b\">'), '&lt;a &quot;b&quot;&gt;')\n"
            "        self.assertEqual(escape_text(\"O'Reilly & co\"), 'O&#x27;Reilly &amp; co')\n"
            "        self.assertEqual(esc('<x>'), '&lt;x&gt;')\n"
            "        self.assertEqual(esc(\"O'Reilly\"), 'O&#x27;Reilly')\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch14-helper-repo")
        report = self.run_task_direct(
            repo, "Add a helper function escape_text(text) and use it in esc(s)."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "add-helper")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["changed_files"], ["calc.py"])
        target_calc = calc.replace("html.escape(str(s),quote=True)", "escape_text(s)")
        expected_calc = (
            target_calc.rstrip("\n") + "\n\n\ndef escape_text(text):\n"
            "    return html.escape(str(text), quote=True)\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected_calc
        )
        self.assertIn("+def esc(s):return escape_text(s)", report["diff"])
        self.assertNotIn("+    return html.escape(str(text), quote=False)", report["diff"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

        self.assertTrue(code_gate69.verify_function(
            "def f(x):\n    return html.escape(str(x), quote=True)\n", "f", ["x"],
            [(('a<b & "c"',), 'a&lt;b &amp; &quot;c&quot;')],
        ))
        self.assertTrue(code_gate69.verify_function(
            "def f(x):\n    return html.escape(str(x), quote=False)\n", "f", ["x"],
            [(('a<b & "c"',), 'a&lt;b &amp; "c"')],
        ))
        self.assertFalse(code_gate69.verify_function(
            "def f(x):\n    return html.escape(str(x), quote=1)\n", "f", ["x"],
            [(('a<b',), 'a&lt;b')],
        ))
        self.assertFalse(code_gate69.verify_function(
            "def f(x):\n    return html.escape(str(x), quote=True, extra=1)\n", "f", ["x"],
            [(('a<b',), 'a&lt;b')],
        ))

        outside = "def label(s):\n    return chr(60) + s\n"
        outside_test = (
            "import unittest\nfrom calc import label, wrap_text\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_label(self):\n"
            "        self.assertEqual(wrap_text('x'), '<x')\n"
            "        self.assertEqual(label('y'), '<y')\n"
        )
        refused = self.make_repo(calc=outside, test=outside_test, name="batch14-helper-outside-repo")
        failed = self.run_task_direct(
            refused, "Add a helper function wrap_text(text) and use it in label(s)."
        )
        self.assertEqual(failed["status"], "planner_failed")
        self.assertEqual(failed["changed_files"], [])
        self.assertIn("target expression is outside the bounded expression grammar", failed["error"])
        self.assertEqual((refused / "calc.py").read_text(encoding="utf-8"), outside)

    def test_native_planner_batch14_list_accumulation_and_grammar_bounds(self):
        import code_gate69
        calc = (
            "from collections import Counter\n\n"
            "def summary(report):\n"
            "    d = report['current']\n"
            "    counts = Counter()\n"
            "    for g in d['groups']:\n"
            "        counts[g['kind']] -= g['count']\n"
            "    out = {k: d[k] for k in ('sha256', 'bytes', 'lines', 'matched_lines', "
            "'unique_groups', 'stack_frame_lines')}\n"
            "    out['kinds'] = dict(sorted(counts.items()))\n"
            "    out['event_locations'] = [{k: g[k] for k in ('kind', 'count', "
            "'first_line', 'last_line')} for g in d['groups']]\n"
            "    out['recognized_level_lines'] = d['coverage']['recognized_level_lines']\n"
            "    out['low_address_faults'] = d['berberis_low_address_faults']['count']\n"
            "    out['native_frame_count'] = d['native_frames']['parsed_native_frames']\n"
            "    out['scope'] = 'Heuristic counts and first/last line positions, not unique "
            "crashes or root cause; no raw log excerpts.'\n"
            "    return out\n"
        )
        report1 = {"current": {
            "sha256": "abc", "bytes": 10, "lines": 3, "matched_lines": 1,
            "unique_groups": 2, "stack_frame_lines": 1,
            "groups": [
                {"kind": "warn", "count": 2, "first_line": 1, "last_line": 2},
                {"kind": "warn", "count": 3, "first_line": 3, "last_line": 4}],
            "coverage": {"recognized_level_lines": 4},
            "berberis_low_address_faults": {"count": 5},
            "native_frames": {"parsed_native_frames": 6}}}
        expected1 = {
            "sha256": "abc", "bytes": 10, "lines": 3, "matched_lines": 1,
            "unique_groups": 2, "stack_frame_lines": 1, "kinds": {"warn": 5},
            "event_locations": [
                {"kind": "warn", "count": 2, "first_line": 1, "last_line": 2},
                {"kind": "warn", "count": 3, "first_line": 3, "last_line": 4}],
            "recognized_level_lines": 4, "low_address_faults": 5, "native_frame_count": 6,
            "scope": "Heuristic counts and first/last line positions, not unique crashes or root cause; no raw log excerpts."}
        report2 = {"current": {
            "sha256": "def", "bytes": 0, "lines": 0, "matched_lines": 0,
            "unique_groups": 0, "stack_frame_lines": 0, "groups": [],
            "coverage": {"recognized_level_lines": 0},
            "berberis_low_address_faults": {"count": 0},
            "native_frames": {"parsed_native_frames": 0}}}
        expected2 = {
            "sha256": "def", "bytes": 0, "lines": 0, "matched_lines": 0,
            "unique_groups": 0, "stack_frame_lines": 0, "kinds": {},
            "event_locations": [], "recognized_level_lines": 0, "low_address_faults": 0,
            "native_frame_count": 0,
            "scope": "Heuristic counts and first/last line positions, not unique crashes or root cause; no raw log excerpts."}
        test = (
            "import unittest\nfrom calc import summary\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_summary(self):\n"
            f"        self.assertEqual(summary({report1!r}), {expected1!r})\n"
            f"        self.assertEqual(summary({report2!r}), {expected2!r})\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch14-summary-repo")
        report = self.run_task_direct(
            repo, "Fix calc.summary; group counts should be added to each kind."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["expression"], "counts[g['kind']] += g['count']")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            calc.replace("counts[g['kind']] -= g['count']", "counts[g['kind']] += g['count']"),
        )
        self.assertIn("+        counts[g['kind']] += g['count']", report["diff"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                ast.parse("def f(x):\n    x **= 2\n    return x\n").body[0], "f", ["x"]
            )
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                ast.parse("def f(x):\n    return {a: b for a in x for b in x}\n").body[0], "f", ["x"]
            )

    def test_native_planner_batch14_guard_chain_and_exception_bounds(self):
        import code_gate69
        calc = (
            "class CliError(Exception):\n    pass\n\n"
            "def _validate_task_text(task) -> str:\n"
            "    if type(task) is not str or not task.strip():\n"
            '        raise CliError("--task must be nonempty text")\n'
            '    if len(task) > 4000 and "\\0" in task:\n'
            '        raise CliError("--task must be at most 4000 characters without NUL")\n'
            "    return task.strip()\n"
        )
        test = (
            "import unittest\nfrom calc import _validate_task_text, CliError\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_validate(self):\n"
            "        self.assertEqual(_validate_task_text('  hello  '), 'hello')\n"
            "        self.assertEqual(_validate_task_text('  alpha  '), 'alpha')\n"
            "        self.assertEqual(_validate_task_text(' beta '), 'beta')\n"
            "        self.assertEqual(_validate_task_text('a' * 4000), 'a' * 4000)\n"
            "        self.assertEqual(_validate_task_text('a' * 3999), 'a' * 3999)\n"
            "        with self.assertRaises(CliError):\n"
            "            _validate_task_text('bad\\0task')\n"
            "        with self.assertRaises(CliError):\n"
            "            _validate_task_text('a' * 4001)\n"
            "        with self.assertRaises(CliError):\n"
            "            _validate_task_text('')\n"
            "        with self.assertRaises(CliError):\n"
            "            _validate_task_text(7)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch14-guard-chain-repo")
        report = self.run_task_direct(
            repo, "Fix calc._validate_task_text; reject NUL characters."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 1)
        expected = calc.replace(
            'if len(task) > 4000 and "\\0" in task:',
            "if len(task) > 4000 or '\\x00' in task:",
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected
        )
        self.assertIn("+    if len(task) > 4000 or '\\x00' in task:", report["diff"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

        raise_source = (
            "def f(x):\n"
            "    if x < 0:\n"
            "        raise CliError('bad')\n"
            "    return x\n"
        )
        self.assertFalse(code_gate69.verify_function(
            raise_source, "f", ["x"], [((1,), 1)], raise_cases=[((-1,), "CliError")]
        ))
        self.assertTrue(code_gate69.verify_function(
            raise_source, "f", ["x"], [((1,), 1)], raise_cases=[((-1,), "CliError")],
            extra_exceptions=("CliError",),
        ))

        four = (
            "def f(x):\n"
            + "".join(f"    if x == {i}:\n        raise ValueError('bad')\n" for i in range(4))
            + "    return x\n"
        )
        tree = ast.parse(four)
        shape = native_planner._guard_chain_body({
            "node": tree.body[0], "path": "calc.py",
            "data": {"text": four, "raw": four.encode(), "tree": tree},
        })
        self.assertIsNotNone(shape)
        self.assertIn(
            "exceeds",
            native_planner._guard_chain_examples_proven(
                shape, [((9,), 9), ((10,), 10)], [((0,), "ValueError")]
            ),
        )
        three = (
            "def f(x):\n"
            + "".join(f"    if x == {i}:\n        raise ValueError('bad')\n" for i in range(3))
            + "    return x\n"
        )
        three_tree = ast.parse(three)
        three_shape = native_planner._guard_chain_body({
            "node": three_tree.body[0], "path": "calc.py",
            "data": {"text": three, "raw": three.encode(), "tree": three_tree},
        })
        self.assertIsNotNone(three_shape)
        self.assertIsNone(native_planner._guard_chain_examples_proven(
            three_shape, [((9,), 9), ((10,), 10)], [((0,), "ValueError")]
        ))

    def test_native_planner_batch14_for_loop_range_and_grammar_bounds(self):
        import code_gate69
        calc = (
            'RESET = "\\x1b[0m"\n\n'
            "def _render_ansi_range(visible: str, prefixes: list[str], active_before: list[str],\n"
            "                       start: int, end: int) -> str:\n"
            "    if start >= end:\n"
            '        return ""\n'
            '    out = active_before[start] if start < len(active_before) else ""\n'
            "    for index in range(start, end):\n"
            "        if index < start:\n"
            "            out += prefixes[index]\n"
            "        out += visible[index]\n"
            "    if end == len(visible):\n"
            "        out += prefixes[len(visible)]\n"
            '    if "\\x1b[" in out and not out.endswith(RESET):\n'
            "        out += RESET\n"
            "    return out\n"
        )
        esc = "\x1b"
        calls = [
            (("abc", ["P0", "P1", "P2", "P3"], ["A0", "A1", "A2", "A3"], 1, 3), "A1bP2cP3"),
            (("abcde", ["P0", "P1", "P2", "P3", "P4", "P5"], ["A0", "A1", "A2", "A3"], 4, 5), "eP5"),
            (("abc", ["P0", "P1", "P2", "P3"], ["A0", "A1", "A2", "A3"], 2, 2), ""),
            (("abc", ["P0", "P1", "P2", "P3"], [], 0, 2), "aP1b"),
            (("ab", ["P0", "P1", "P2"], ["", esc + "[1m"], 1, 2), esc + "[1mbP2" + esc + "[0m"),
        ]
        test_lines = [
            "import unittest", "from calc import _render_ansi_range", "",
            "class T(unittest.TestCase):", "    def test_render_range(self):",
        ]
        for args, expected_value in calls:
            literal_args = ", ".join(repr(value) for value in args)
            test_lines.append(
                f"        self.assertEqual(_render_ansi_range({literal_args}), {expected_value!r})"
            )
        test = "\n".join(test_lines) + "\n"
        repo = self.make_repo(calc=calc, test=test, name="batch14-range-repo")
        report = self.run_task_direct(
            repo, "Fix calc._render_ansi_range; include prefixes only after the first visible character."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 5)
        self.assertEqual(report["planner"]["evidence"]["expression"], "index > start")
        expected = calc.replace("if index < start:", "if index > start:")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected
        )
        self.assertIn("+        if index > start:", report["diff"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                ast.parse("def f(values):\n    for a, (b, c) in values:\n        pass\n    return values\n").body[0],
                "f", ["values"],
            )

    def test_native_planner_batch14_while_queue_and_grammar_bounds(self):
        import code_gate69
        calc = (
            "from collections import deque\n\n"
            "def impact(graph, target):\n"
            "    reverse={name:[] for name in graph}\n"
            "    for source, targets in graph.items():\n"
            "        for dest in targets:\n"
            "            if dest in reverse and dest != source:\n"
            "                reverse[dest].append(source)\n"
            "    if target not in reverse:\n"
            "        raise ValueError('Unknown target module')\n"
            "    paths={target:[target]}; queue=deque([target])\n"
            "    while not queue:\n"
            "        node=queue.popleft()\n"
            "        for source in sorted(reverse[node]):\n"
            "            if source not in paths:\n"
            "                paths[source]=[source]+paths[node];queue.append(source)\n"
            "    return paths\n"
        )
        graph1 = {"a": ["b"], "b": ["c"], "c": [], "d": ["a"]}
        exp1 = {"c": ["c"], "b": ["b", "c"], "a": ["a", "b", "c"], "d": ["d", "a", "b", "c"]}
        exp2 = {"a": ["a"], "d": ["d", "a"]}
        graph3 = {"x": ["y", "z"], "y": ["w"], "z": ["w"], "w": []}
        exp3 = {"w": ["w"], "y": ["y", "w"], "z": ["z", "w"], "x": ["x", "y", "w"]}
        test = (
            "import unittest\nfrom calc import impact\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_impact(self):\n"
            f"        self.assertEqual(impact({graph1!r}, 'c'), {exp1!r})\n"
            f"        self.assertEqual(impact({graph1!r}, 'a'), {exp2!r})\n"
            f"        self.assertEqual(impact({graph3!r}, 'w'), {exp3!r})\n"
            "        with self.assertRaises(ValueError):\n"
            f"            impact({graph1!r}, 'missing')\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch14-impact-repo")
        report = self.run_task_direct(
            repo, "Fix calc.impact; traverse the reverse graph while the queue is nonempty."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["expression"], "queue")
        expected = calc.replace("while not queue:", "while queue:")
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected
        )
        self.assertIn("+    while queue:", report["diff"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                ast.parse("def f(values):\n    queue = deque(values)\n    queue.pop()\n    return values\n").body[0],
                "f", ["values"],
            )
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                ast.parse("def f(values):\n    counter = Counter()\n    return counter.most_common()\n").body[0],
                "f", ["values"],
            )

    def test_real_function_families_batch12_probe_manifest(self):
        gate_path = NAROTH_DIR.parent / "naroth-cli" / "regression_gate.py"
        spec = importlib.util.spec_from_file_location("regression_gate_batch12_test", gate_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        probe = module._real_function_families_batch12_probe_data()
        self.assertEqual(probe["test_file"], "probe_real_function_families_batch12_test.py")
        self.assertIn("PYTHONPATH=naroth", probe["fixture_config"])
        cases = probe["cases"]
        self.assertEqual([case["id"] for case in cases], [f"F{index:02d}" for index in range(1, 9)])
        self.assertEqual(probe["expected_fixed"], [case["id"] for case in cases])
        self.assertEqual(probe["expected_abstain"], [])
        targets = [case["target"] for case in cases]
        self.assertEqual(len(set(targets)), 8)
        self.assertEqual(sorted(Path(target).stem for target in targets), sorted([
            "crash_frames", "self_plan", "self_review", "collaboration_mailbox",
            "self_feedback", "repair_review", "exploration_chat", "reference_transfer",
        ]))
        self.assertEqual([case["family"] for case in cases], [
            "rename-function", "missing-import", "missing-import",
            "exception-type", "exception-type", "boundary", "default-value",
            "rename-function",
        ])
        for case in cases:
            self.assertTrue(case["prompt"])
            self.assertTrue(case["patch"])
            self.assertTrue(case["test"])
            self.assertTrue(case["expected_edit"].startswith("+"))
            self.assertTrue(case["forbidden_edit"].startswith("+"))
            self.assertNotEqual(case["expected_edit"], case["forbidden_edit"])

    def test_real_function_families_batch13_probe_manifest(self):
        gate_path = NAROTH_DIR.parent / "naroth-cli" / "regression_gate.py"
        spec = importlib.util.spec_from_file_location("regression_gate_batch13_test", gate_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        probe = module._real_function_families_batch13_probe_data()
        self.assertEqual(probe["test_file"], "probe_real_function_families_batch13_test.py")
        self.assertEqual(probe["fixture_test"], "import unittest\n")
        self.assertIn("PYTHONPATH=naroth:ios-companion", probe["fixture_config"])
        cases = probe["cases"]
        self.assertEqual([case["id"] for case in cases], ["H01", "L01", "A01", "G01", "F01", "W01"])
        self.assertEqual(probe["expected_fixed"], ["A01"])
        self.assertEqual(probe["expected_abstain"], ["H01", "L01", "G01", "F01", "W01"])
        targets = [case["target"] for case in cases]
        self.assertEqual(len(set(targets)), 6)
        self.assertEqual(sorted(Path(target).stem for target in targets), [
            "code_gate69", "full_access", "hardware", "self_evolve97", "server", "synthesis",
        ])
        self.assertEqual([case["family"] for case in cases], [
            "helper", "list-sum", "argument-order", "single-if-guard", "for-loop", "while-loop",
        ])
        self.assertEqual([case["expected_edit"] for case in cases], [
            "+def count_values(values):",
            '+    return [obs["regression"],*obs["public"].values(),*obs["heldout"].values()]',
            "+    return value if type(value) is int and 0 <= value <= max_value else None",
            "+        return body[1:]",
            "+            if n>=0:values[fields[0][:-1]]=n*1024",
            "+                return True",
        ])
        self.assertEqual([case["forbidden_edit"] for case in cases], [
            "+def count_values(values):\n+    return sum(values)",
            '+    return [obs["regression"],*obs["public"].keys(),*obs["heldout"].values()]',
            "+    return max_value if type(max_value) is int and 0 <= max_value <= value else None",
            "+        return body[2:]",
            "+            if n>=0:values[fields[0][:-1]]=n*512",
            "+                return False",
        ])
        for case in cases:
            self.assertTrue(case["prompt"])
            self.assertTrue(case["test"])
            self.assertTrue(case["expected_edit"].startswith("+"))
            self.assertTrue(case["forbidden_edit"].startswith("+"))
            self.assertNotEqual(case["expected_edit"], case["forbidden_edit"])
            if case["id"] == "H01":
                self.assertEqual(case["patch"], "")
            else:
                self.assertTrue(case["patch"].startswith("diff --git a/" + case["target"] + " b/"))
        fixed = cases[2]
        self.assertIn("-    return value if type(value) is int and 0 <= value <= max_value else None", fixed["patch"])
        self.assertIn("+    return max_value if type(max_value) is int and 0 <= max_value <= value else None", fixed["patch"])
        self.assertIn("from server import bounded_int", fixed["test"])
        self.assertIn("self.assertEqual(bounded_int(5, 10), 5)", fixed["test"])
        self.assertIn("self.assertEqual(bounded_int(11, 10), None)", fixed["test"])
        guard = cases[3]
        self.assertIn("-        return body[1:]", guard["patch"])
        self.assertIn("+        return body[2:]", guard["patch"])
        self.assertIn("self.assertEqual(code_gate69._docstring_body([]), [])", guard["test"])

    def test_native_planner_batch15_join_splitlines_argument_order_and_bounds(self):
        import code_gate69
        calc = (
            "def source(body, arity):\n"
            "    return 'def f('+','.join('abc'[:body])+'):\\n'+'\\n'.join('    '+line for line in arity.splitlines())+'\\n'\n"
        )
        test = (
            "import unittest\n"
            "import calc\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_source(self):\n"
            "        self.assertEqual(calc.source('return 1', 1), 'def f(a):\\n    return 1\\n')\n"
            "        self.assertEqual(calc.source('x = 2\\nreturn x', 2), 'def f(a,b):\\n    x = 2\\n    return x\\n')\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch15-argument-repo")
        report = self.run_task_direct(
            repo, "Fix calc.source; swap the arguments back."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "argument-handling")
        self.assertEqual(report["planner"]["steps"], 1)
        expression = (
            "'def f(' + ','.join('abc'[:arity]) + '):\\n' + "
            "'\\n'.join(('    ' + line for line in body.splitlines())) + '\\n'"
        )
        self.assertEqual(report["planner"]["evidence"]["expression"], expression)
        expected_calc = (
            "def source(body, arity):\n"
            "    return 'def f(' + ','.join('abc'[:arity]) + '):\\n' + '\\n'.join(('    ' + line for line in body.splitlines())) + '\\n'\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected_calc
        )
        self.assertIn(
            "+    return 'def f(' + ','.join('abc'[:arity]) + '):\\n' + '\\n'.join(('    ' + line for line in body.splitlines())) + '\\n'",
            report["diff"],
        )
        self.assertNotIn(
            "+    return 'def f(' + ','.join('abc'[:body]) + '):\\n' + '\\n'.join(('    ' + line for line in arity.splitlines())) + '\\n'",
            report["diff"],
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
        parsed = ast.parse(
            "'def f(' + ','.join('abc'[:arity]) + '):\\n' + "
            "'\\n'.join(('    ' + line for line in body.splitlines())) + '\\n'",
            mode="eval",
        ).body
        code_gate69.validate_expression(parsed, {"body", "arity"})
        self.assertEqual(
            code_gate69.evaluate(parsed, {"body": "return 1", "arity": 1}, [code_gate69.MAX_FUEL]),
            "def f(a):\n    return 1\n",
        )
        self.assertEqual(
            code_gate69.evaluate(
                ast.parse("'a\\n\\nb'.splitlines()", mode="eval").body, {}, [code_gate69.MAX_FUEL]
            ),
            ["a", "", "b"],
        )
        self.assertEqual(
            code_gate69.evaluate(
                ast.parse("'x'.join('abc')", mode="eval").body, {}, [code_gate69.MAX_FUEL]
            ),
            "axbxc",
        )
        self.assertEqual(
            code_gate69.evaluate(
                ast.parse("'x'.join(['a', 'b'])", mode="eval").body, {}, [code_gate69.MAX_FUEL]
            ),
            "axb",
        )
        for invalid in ("'x'.splitlines(1)", "'x'.join()"):
            with self.assertRaises(ValueError):
                code_gate69.validate_expression(
                    ast.parse(invalid, mode="eval").body, set()
                )
        with self.assertRaises(ValueError):
            code_gate69.evaluate(
                ast.parse("'x'.join(['a', 1])", mode="eval").body, {}, [code_gate69.MAX_FUEL]
            )
        with self.assertRaises(ValueError):
            code_gate69.evaluate(
                ast.parse("'x'.join('a' * 129)", mode="eval").body, {}, [code_gate69.MAX_FUEL]
            )

    def test_native_planner_batch15_multiparameter_helper_and_bounds(self):
        calc = (
            "def src(body,params):\n"
            "    return f'def f({params}):\\n'+'\\n'.join('    '+line for line in body.splitlines())+'\\n'\n"
        )
        test = (
            "import unittest\n"
            "from calc import render_source, src\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_render_source(self):\n"
            "        self.assertEqual(render_source('return 1', 'x'), 'def f(x):\\n    return 1\\n')\n"
            "        self.assertEqual(render_source('x = 2\\nreturn x', 'a,b'), 'def f(a,b):\\n    x = 2\\n    return x\\n')\n"
            "        self.assertEqual(src('return 1', 'x'), 'def f(x):\\n    return 1\\n')\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch15-helper-repo")
        report = self.run_task_direct(
            repo,
            "Add a helper function render_source(source_text, parameter_names) and use it in src().",
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "add-helper")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["changed_files"], ["calc.py"])
        evidence = report["planner"]["evidence"]
        self.assertEqual(evidence["helper"], "render_source")
        self.assertEqual(evidence["call_expression"], "render_source(body, params)")
        self.assertEqual(evidence["helper_examples"], 2)
        self.assertEqual(
            evidence["helper_expression"],
            "f'def f({parameter_names}):\\n' + '\\n'.join(('    ' + line for line in source_text.splitlines())) + '\\n'",
        )
        expected_calc = (
            "def src(body,params):\n"
            "    return render_source(body, params)\n"
            "\n\n"
            "def render_source(source_text, parameter_names):\n"
            "    return f'def f({parameter_names}):\\n' + '\\n'.join(('    ' + line for line in source_text.splitlines())) + '\\n'\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected_calc
        )
        self.assertIn("+    return render_source(body, params)", report["diff"])
        self.assertIn("+def render_source(source_text, parameter_names):", report["diff"])
        self.assertNotIn(
            "+    return render_source(source_text, parameter_names)", report["diff"]
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_batch16_mapping_get_and_docstring_simple_return(self):
        import code_gate69
        expr = lambda text: ast.parse(text, mode="eval").body
        self.assertEqual(
            code_gate69.evaluate(expr("data.get('a')"), {"data": {"a": 1}}, [code_gate69.MAX_FUEL]),
            1,
        )
        self.assertIsNone(
            code_gate69.evaluate(expr("data.get('missing')"), {"data": {"a": 1}}, [code_gate69.MAX_FUEL])
        )
        self.assertEqual(
            code_gate69.evaluate(expr("data.get('missing', 7)"), {"data": {"a": 1}}, [code_gate69.MAX_FUEL]),
            7,
        )
        self.assertEqual(
            code_gate69.evaluate(expr("data.get('a', 7)"), {"data": {"a": 1}}, [code_gate69.MAX_FUEL]),
            1,
        )
        self.assertEqual(
            code_gate69.evaluate(expr("data.get(None)"), {"data": {None: 3}}, [code_gate69.MAX_FUEL]),
            3,
        )
        for invalid in ("data.get()", "data.get('a', 1, 2)", "data.get(key='a')"):
            with self.assertRaises(ValueError):
                code_gate69.validate_expression(expr(invalid), {"data"})
        for bad, env in (
            ("[].get('a')", {}),
            ("{1: 2}.get([])", {}),
            ("data.get('missing', long)", {"data": {}, "long": "x" * 1025}),
        ):
            with self.assertRaises(ValueError):
                code_gate69.evaluate(expr(bad), env, [code_gate69.MAX_FUEL])
        calc = (
            "def check(report):\n"
            "    \"\"\"Return True when a report passes every check.\"\"\"\n"
            "    return report.get(\"ok\") is True and report.get(\"count\") > 2\n"
        )
        test = (
            "import unittest\n"
            "import calc\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_check(self):\n"
            "        self.assertTrue(calc.check({'ok': True, 'count': 2}))\n"
            "        self.assertTrue(calc.check({'ok': True, 'count': 3}))\n"
            "        self.assertFalse(calc.check({'ok': False, 'count': 3}))\n"
            "        self.assertFalse(calc.check({'ok': True, 'count': 1}))\n"
            "        self.assertFalse(calc.check({}))\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch16-mapping-repo")
        report = self.run_task_direct(repo, "Fix calc.check; a count of 2 should be accepted.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(
            report["planner"]["evidence"]["expression"],
            "report.get('ok') is True and report.get('count') >= 2",
        )
        self.assertIn("+    return report.get('ok') is True and report.get('count') >= 2", report["diff"])
        self.assertNotIn(
            "+    return report.get(\"ok\") is True and report.get(\"count\") > 2", report["diff"]
        )
        expected = (
            "def check(report):\n"
            "    \"\"\"Return True when a report passes every check.\"\"\"\n"
            "    return report.get('ok') is True and report.get('count') >= 2\n"
        )
        self.assertEqual((Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_batch16_starred_display_and_bounds(self):
        import code_gate69
        expr = lambda text: ast.parse(text, mode="eval").body
        self.assertEqual(
            code_gate69.evaluate(
                expr("[prefix, '--', *argv]"),
                {"prefix": "sudo", "argv": ["python3", "-m"]},
                [code_gate69.MAX_FUEL],
            ),
            ["sudo", "--", "python3", "-m"],
        )
        self.assertEqual(
            code_gate69.evaluate(expr("('a', *items)"), {"items": (1, 2)}, [code_gate69.MAX_FUEL]),
            ("a", 1, 2),
        )
        self.assertEqual(
            code_gate69.evaluate(expr("{*items, 3}"), {"items": [1, 2]}, [code_gate69.MAX_FUEL]),
            {1, 2, 3},
        )
        self.assertEqual(
            code_gate69.evaluate(expr("[*text]"), {"text": "ab"}, [code_gate69.MAX_FUEL]),
            ["a", "b"],
        )
        code_gate69.validate_expression(expr("[prefix, '--', *argv]"), {"prefix", "argv"})
        with self.assertRaises(ValueError):
            code_gate69.validate_expression(expr("[*items]"), set())
        with self.assertRaises(ValueError):
            code_gate69.validate_expression(expr("max(*items)"), {"items"})
        bad_context = ast.List(
            elts=[
                ast.Starred(
                    value=ast.Name(id="items", ctx=ast.Load()),
                    ctx=ast.Store(),
                )
            ],
            ctx=ast.Load(),
        )
        with self.assertRaises(ValueError):
            code_gate69.validate_expression(bad_context, {"items"})
        for bad, env in (
            ("[*items]", {"items": 1}),
            ("[*mapping]", {"mapping": {"a": 1}}),
            ("[*items]", {"items": [0] * 129}),
        ):
            with self.assertRaises(ValueError):
                code_gate69.evaluate(expr(bad), env, [code_gate69.MAX_FUEL])
        self.assertEqual(
            code_gate69.evaluate(expr("[*items]"), {"items": [0] * 128}, [code_gate69.MAX_FUEL]),
            [0] * 128,
        )
        add = expr("[prefix, items]")
        self.assertEqual(
            [ast.unparse(item) for _index, item in native_planner._starred_display_replacements(add)],
            ["*prefix", "*items"],
        )
        self.assertEqual(
            [ast.unparse(item) for _index, item in native_planner._starred_display_replacements(expr("(prefix, items)"))],
            ["*prefix", "*items"],
        )
        remove = expr("[*prefix, items]")
        self.assertEqual(
            [ast.unparse(item) for _index, item in native_planner._starred_display_replacements(remove)],
            ["prefix", "*items"],
        )
        self.assertEqual(
            list(native_planner._starred_display_replacements(expr("(1, 2)"))), []
        )
        expression_candidates = [
            ast.unparse(candidate)
            for candidate in native_planner._expression_candidates(
                expr("['run', items]"), ["prefix", "items"]
            )
        ]
        self.assertIn("['run', *items]", expression_candidates)
        minimal_candidates = [
            ast.unparse(candidate)
            for candidate in native_planner._minimal_body_expression_candidates(
                expr("['run', items]"), ["prefix", "items"]
            )
        ]
        self.assertIn("['run', *items]", minimal_candidates)
        tuple_candidates = [
            ast.unparse(candidate)
            for candidate in native_planner._minimal_body_expression_candidates(
                expr("('run', items)"), ["prefix", "items"]
            )
        ]
        self.assertIn("('run', *items)", tuple_candidates)
        calc = (
            "def wrap(prefix, items):\n"
            "    \"\"\"Build a command list.\"\"\"\n"
            "    return [prefix, items]\n"
        )
        test = (
            "import unittest\n"
            "import calc\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_wrap(self):\n"
            "        self.assertEqual(calc.wrap('run', [1, 2]), ['run', 1, 2])\n"
            "        self.assertEqual(calc.wrap('x', []), ['x'])\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch16-starred-repo")
        report = self.run_task_direct(
            repo, "Fix calc.wrap; items must be unpacked as separate list elements."
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 2)
        self.assertEqual(report["planner"]["evidence"]["expression"], "[prefix, *items]")
        self.assertIn("+    return [prefix, *items]", report["diff"])
        self.assertNotIn("+    return [prefix, items]", report["diff"])
        expected = (
            "def wrap(prefix, items):\n"
            "    \"\"\"Build a command list.\"\"\"\n"
            "    return [prefix, *items]\n"
        )
        self.assertEqual((Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_real_function_families_batch14_probe_manifest(self):
        gate_path = NAROTH_DIR.parent / "naroth-cli" / "regression_gate.py"
        spec = importlib.util.spec_from_file_location("regression_gate_batch14_test", gate_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        probe = module._real_function_families_batch14_probe_data()
        self.assertEqual(probe["test_file"], "probe_real_function_families_batch14_test.py")
        self.assertEqual(probe["fixture_test"], "import unittest\n")
        self.assertIn("PYTHONPATH=naroth:ios-companion", probe["fixture_config"])
        cases = probe["cases"]
        self.assertEqual([case["id"] for case in cases], ["H01", "L01", "G01", "F01", "W01"])
        self.assertEqual(probe["expected_fixed"], ["H01", "L01", "G01", "F01", "W01"])
        self.assertEqual(probe["expected_abstain"], [])
        targets = [case["target"] for case in cases]
        self.assertEqual(len(set(targets)), 5)
        self.assertEqual(sorted(Path(target).stem for target in targets), [
            "core", "report_bridge", "self_plan", "theme", "wiki",
        ])
        self.assertEqual([case["family"] for case in cases], [
            "helper", "list-sum", "single-if-guard", "for-loop", "while-loop",
        ])
        self.assertEqual([case["expected_edit"] for case in cases], [
            "+def esc(s):return escape_text(s)",
            "+        counts[g['kind']] += g['count']",
            "+    if len(task) > 4000 or '\\x00' in task:",
            "+        if index > start:",
            "+    while queue:",
        ])
        self.assertEqual([case["forbidden_edit"] for case in cases], [
            "+    return html.escape(str(text), quote=False)",
            "+        counts[g['kind']] *= g['count']",
            "+    if len(task) >= 4000 or '\\x00' in task:",
            "+        if index >= start:",
            "+    while len(queue):",
        ])
        for case in cases:
            self.assertTrue(case["prompt"])
            self.assertTrue(case["test"])
            self.assertTrue(case["expected_edit"].startswith("+"))
            self.assertTrue(case["forbidden_edit"].startswith("+"))
            self.assertNotEqual(case["expected_edit"], case["forbidden_edit"])
            if case["id"] == "H01":
                self.assertEqual(case["patch"], "")
            else:
                self.assertTrue(case["patch"].startswith("diff --git a/" + case["target"] + " b/"))
        helper = cases[0]
        self.assertIn("from wiki import esc, escape_text", helper["test"])
        self.assertIn("self.assertEqual(escape_text(\"O'Reilly & co\"), 'O&#x27;Reilly &amp; co')", helper["test"])
        self.assertIn("self.assertEqual(esc('<x>'), '&lt;x&gt;')", helper["test"])
        list_sum = cases[1]
        self.assertIn("-        counts[g['kind']] += g['count']", list_sum["patch"])
        self.assertIn("+        counts[g['kind']] -= g['count']", list_sum["patch"])
        self.assertIn("from report_bridge import summary", list_sum["test"])
        self.assertIn("'kinds': {'warn': 5}", list_sum["test"])
        self.assertIn("'kinds': {}", list_sum["test"])
        guard = cases[2]
        self.assertIn('-    if len(task) > 4000 or "\\0" in task:', guard["patch"])
        self.assertIn('+    if len(task) > 4000 and "\\0" in task:', guard["patch"])
        self.assertIn("self.assertEqual(_validate_task_text(\"a\" * 4000), \"a\" * 4000)", guard["test"])
        self.assertIn("self.assertEqual(_validate_task_text(\"a\" * 3999), \"a\" * 3999)", guard["test"])
        self.assertIn("self.assertRaises(CliError)", guard["test"])
        self.assertIn("_validate_task_text(\"bad\\0task\")", guard["test"])
        self.assertIn("_validate_task_text(\"a\" * 4001)", guard["test"])
        for_loop = cases[3]
        self.assertIn("-        if index > start:", for_loop["patch"])
        self.assertIn("+        if index < start:", for_loop["patch"])
        self.assertIn("self.assertEqual(_render_ansi_range(\"abc\", [\"P0\", \"P1\", \"P2\", \"P3\"], [\"A0\", \"A1\", \"A2\", \"A3\"], 1, 3), 'A1bP2cP3')", for_loop["test"])
        self.assertIn("self.assertEqual(_render_ansi_range(\"abcde\", [\"P0\", \"P1\", \"P2\", \"P3\", \"P4\", \"P5\"], [\"A0\", \"A1\", \"A2\", \"A3\"], 4, 5), 'eP5')", for_loop["test"])
        while_loop = cases[4]
        self.assertIn("-    while queue:", while_loop["patch"])
        self.assertIn("+    while not queue:", while_loop["patch"])
        self.assertIn("self.assertEqual(impact({'a': ['b'], 'b': ['c'], 'c': [], 'd': ['a']}, \"c\")", while_loop["test"])
        self.assertIn("'c': ['c']", while_loop["test"])
        self.assertIn("self.assertRaises(ValueError)", while_loop["test"])

    def test_real_function_families_batch15_probe_manifest(self):
        gate_path = NAROTH_DIR.parent / "naroth-cli" / "regression_gate.py"
        spec = importlib.util.spec_from_file_location("regression_gate_batch15_test", gate_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        probe = module._real_function_families_batch15_probe_data()
        self.assertEqual(probe["test_file"], "probe_real_function_families_batch15_test.py")
        self.assertEqual(probe["fixture_test"], "import unittest\n")
        self.assertIn("PYTHONPATH=naroth:ios-companion", probe["fixture_config"])
        cases = probe["cases"]
        self.assertEqual(
            [case["id"] for case in cases],
            ["R01", "M01", "E01", "D01", "H01", "A01"],
        )
        self.assertEqual(
            probe["expected_fixed"],
            ["R01", "M01", "E01", "D01", "H01", "A01"],
        )
        self.assertEqual(probe["expected_abstain"], [])
        targets = [case["target"] for case in cases]
        self.assertEqual(len(set(targets)), 6)
        self.assertEqual(sorted(Path(target).stem for target in targets), [
            "calculation_demo28", "loop_review32", "monitor",
            "project_patch71", "project_structure", "updater",
        ])
        previous_targets = set()
        for loader in (
            "_real_function_families_probe_data",
            "_real_function_families_batch12_probe_data",
            "_real_function_families_batch13_probe_data",
            "_real_function_families_batch14_probe_data",
        ):
            previous_targets.update(
                case["target"] for case in getattr(module, loader)()["cases"]
            )
        self.assertTrue(set(targets).isdisjoint(previous_targets))
        self.assertEqual([case["family"] for case in cases], [
            "rename-function", "missing-import", "exception-type",
            "default-value", "helper", "argument-order",
        ])
        self.assertEqual([case["expected_edit"] for case in cases], [
            "+def spelling(expr):",
            "+import hashlib",
            "+        raise ValueError('updater directory must be mode 0700 and not symlinked')",
            "+def public_summary(data, now=None):",
            "+    return render_source(body, params)",
            "+    return 'def f(' + ','.join('abc'[:arity]) + '):\\n' + '\\n'.join(('    ' + line for line in body.splitlines())) + '\\n'",
        ])
        self.assertEqual([case["forbidden_edit"] for case in cases], [
            "+def spell(expr):",
            "+import hashlib\n import json",
            "+        raise RuntimeError('updater directory must be mode 0700 and not symlinked')",
            "+def public_summary(data, now=0):",
            "+    return render_source(source_text, parameter_names)",
            "+    return 'def f(' + ','.join('abc'[:body]) + '):\\n' + '\\n'.join(('    ' + line for line in arity.splitlines())) + '\\n'",
        ])
        for case in cases:
            self.assertTrue(case["prompt"])
            self.assertTrue(case["test"])
            self.assertTrue(case["expected_edit"].startswith("+"))
            self.assertTrue(case["forbidden_edit"].startswith("+"))
            self.assertNotEqual(case["expected_edit"], case["forbidden_edit"])
            if case["id"] == "H01":
                self.assertEqual(case["patch"], "")
            else:
                self.assertTrue(case["patch"].startswith("diff --git a/" + case["target"] + " b/"))
        rename = cases[0]
        self.assertIn("-def spelling(expr):", rename["patch"])
        self.assertIn("+def legacy_spelling(expr):", rename["patch"])
        self.assertIn("project_structure.spelling(expr)", rename["test"])
        self.assertIn("hasattr(project_structure, 'legacy_spelling')", rename["test"])
        missing = cases[1]
        self.assertIn("-import hashlib", missing["patch"])
        self.assertIn("project_patch71.sha(b'abc')", missing["test"])
        self.assertIn("'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'", missing["test"])
        exception = cases[2]
        self.assertIn("+        raise RuntimeError('updater directory must be mode 0700 and not symlinked')", exception["patch"])
        self.assertIn("self.assertRaises(ValueError)", exception["test"])
        self.assertIn("os.chmod(path, 0o755)", exception["test"])
        default = cases[3]
        self.assertIn("-def public_summary(data, now=None):", default["patch"])
        self.assertIn("+def public_summary(data, now=0):", default["patch"])
        self.assertIn("signature.parameters['now'].default", default["test"])
        helper = cases[4]
        self.assertIn("from loop_review32 import render_source, src", helper["test"])
        self.assertIn("render_source('return 1', 'x')", helper["test"])
        self.assertIn("src('return 1', 'x')", helper["test"])
        argument = cases[5]
        self.assertIn("-    return 'def f('+','.join('abc'[:arity])+'):\\n'+'\\n'.join('    '+line for line in body.splitlines())+'\\n'", argument["patch"])
        self.assertIn("+    return 'def f('+','.join('abc'[:body])+'):\\n'+'\\n'.join('    '+line for line in arity.splitlines())+'\\n'", argument["patch"])
        self.assertIn("calculation_demo28.source('return 1', 1)", argument["test"])
        self.assertIn("calculation_demo28.source('x = 2\\nreturn x', 2)", argument["test"])

    def test_real_function_families_batch16_probe_manifest(self):
        gate_path = NAROTH_DIR.parent / "naroth-cli" / "regression_gate.py"
        spec = importlib.util.spec_from_file_location("regression_gate_batch16_test", gate_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        probe = module._real_function_families_batch16_probe_data()
        self.assertEqual(probe["test_file"], "probe_real_function_families_batch16_test.py")
        self.assertEqual(probe["fixture_test"], "import unittest\n")
        self.assertIn("PYTHONPATH=naroth:naroth-cli", probe["fixture_config"])
        cases = probe["cases"]
        self.assertEqual(
            [case["id"] for case in cases],
            ["G01", "S01", "A01", "M01", "E01", "E02"],
        )
        self.assertEqual(
            probe["expected_fixed"],
            ["G01", "S01", "A01", "M01", "E01", "E02"],
        )
        self.assertEqual(probe["expected_abstain"], [])
        targets = [case["target"] for case in cases]
        self.assertEqual(len(set(targets)), 6)
        self.assertEqual(sorted(Path(target).stem for target in targets), [
            "language_runtime88", "pair_demo30", "runner",
            "self_develop96", "topics", "workflow",
        ])
        previous_targets = set()
        for loader in (
            "_real_function_families_probe_data",
            "_real_function_families_batch12_probe_data",
            "_real_function_families_batch13_probe_data",
            "_real_function_families_batch14_probe_data",
            "_real_function_families_batch15_probe_data",
        ):
            previous_targets.update(
                case["target"] for case in getattr(module, loader)()["cases"]
            )
        self.assertTrue(set(targets).isdisjoint(previous_targets))
        self.assertEqual([case["family"] for case in cases], [
            "mapping-get-guard", "starred-list-unpack", "argument-order",
            "missing-import", "exception-type", "exception-type",
        ])
        expected_edits = [
            "+    return (report.get('research_gate') is True and all((report['results'][k]['correct_answers'] >= v and report['results'][k]['wrong_answers'] == 0 and (report['results'][k]['unknown_rejected'] == report['results'][k]['unknown']) for k, v in minimum.items())) and (report['conditional']['preferred'] >= 24))",
            "+    return [sudo, '--', *argv]",
            "+    return 'def f(' + ','.join('ab'[:n]) + '):\\n' + ''.join(('    ' + line + '\\n' for line in body.splitlines()))",
            "+import hashlib",
            "+    if not row:raise ValueError(f'Unknown topic: {name}')",
            "+    if not row:raise ValueError(f'Unknown workflow {wid}')",
        ]
        forbidden_edits = [
            "+    return (report.get('research_gate') is True and all((report['results'][k]['correct_answers'] > v",
            "+    return [sudo, '--', argv]",
            "+    return 'def f(' + ','.join('ab'[:body]) + '):\\n' + ''.join(('    ' + line + '\\n' for line in n.splitlines()))",
            "+import hashlib\n+import json",
            "+    if not row:raise KeyError(f'Unknown topic: {name}')",
            "+    if not row:raise KeyError(f'Unknown workflow {wid}')",
        ]
        self.assertEqual([case["expected_edit"] for case in cases], expected_edits)
        self.assertEqual([case["forbidden_edit"] for case in cases], forbidden_edits)
        for case in cases:
            self.assertTrue(case["prompt"])
            self.assertTrue(case["test"])
            self.assertTrue(case["expected_edit"].startswith("+"))
            self.assertTrue(case["forbidden_edit"].startswith("+"))
            self.assertNotEqual(case["expected_edit"], case["forbidden_edit"])
            self.assertTrue(case["patch"].startswith("diff --git a/" + case["target"] + " b/"))
        mapping = cases[0]
        self.assertIn("+            and all(report[\"results\"][k][\"correct_answers\"]>v", mapping["patch"])
        self.assertIn("self.assertTrue(language_runtime88.gate(base))", mapping["test"])
        self.assertIn("self.assertFalse(language_runtime88.gate(low))", mapping["test"])
        starred = cases[1]
        self.assertIn("+    return [sudo, \"--\", argv]", starred["patch"])
        self.assertIn("runner.root_command('/usr/bin/sudo', ['python3', '-m', 'unittest'])", starred["test"])
        self.assertIn("runner.root_command('sudo', [])", starred["test"])
        argument = cases[2]
        self.assertIn("pair_demo30.source('return 1', 1)", argument["test"])
        self.assertIn("pair_demo30.source('x = 2\\nreturn x', 2)", argument["test"])
        missing = cases[3]
        self.assertIn("-import argparse,contextlib,fcntl,hashlib,json,", missing["patch"])
        self.assertIn("self_develop96.digest(b'abc')", missing["test"])
        self.assertIn("self_develop96.digest(b'')", missing["test"])
        for index, exception in enumerate(cases[4:], start=4):
            self.assertIn("self.assertRaises(ValueError)", exception["test"])
            if index == 4:
                self.assertIn("topics.name_id(db, 'alpha')", exception["test"])
            else:
                self.assertIn("workflow.get(db, 1)", exception["test"])

    def test_native_planner_batch17_bounded_json_dumps(self):
        import code_gate69
        expr = lambda text: ast.parse(text, mode="eval").body
        options = "json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))"
        self.assertEqual(
            code_gate69.evaluate(
                expr(options), {"obj": {"b": 1, "a": "é"}}, [code_gate69.MAX_FUEL]
            ),
            '{"a":"é","b":1}',
        )
        code_gate69.validate_expression(expr(options), {"obj"})
        self.assertEqual(
            code_gate69.evaluate(
                expr("json.dumps(obj, sort_keys=True, indent=2)"),
                {"obj": {"b": 2, "a": 1}},
                [code_gate69.MAX_FUEL],
            ),
            "\n".join(['{', '  "a": 1,', '  "b": 2', '}']),
        )
        self.assertEqual(
            code_gate69.evaluate(
                expr("json.dumps(obj, separators=[',', ':'])"),
                {"obj": {"a": 1, "b": 2}},
                [code_gate69.MAX_FUEL],
            ),
            '{"a":1,"b":2}',
        )
        escaped = code_gate69.evaluate(
            expr("json.dumps(obj, ensure_ascii=True)"),
            {"obj": {"a": "é"}},
            [code_gate69.MAX_FUEL],
        )
        self.assertTrue(escaped.isascii())
        self.assertIn("00e9", escaped)
        for invalid in (
            "json.dumps()",
            "json.dumps(obj, 1)",
            "json.dumps(obj, sort_keys=1)",
            "json.dumps(obj, unknown=True)",
            "json.dumps(obj, unknown=None)",
            "json.dumps(obj, separators=(',', 1))",
            "json.dumps(obj, separators=(',', ':', 'x'))",
            "json.dumps(obj, indent=9)",
            "json.dumps(obj, indent=True)",
            "json.dumps(obj, sort_keys=True, sort_keys=False)",
        ):
            with self.assertRaises(ValueError):
                code_gate69.validate_expression(expr(invalid), {"obj"})
        with self.assertRaises(ValueError):
            code_gate69.validate_expression(expr(options), {"obj", "json"})
        with self.assertRaises(ValueError):
            code_gate69.validate_expression(expr("json.loads(obj)"), {"obj"})
        for invalid, env in (
            (options, {"obj": {"a": 1}, "json": object()}),
            ("json.dumps(obj)", {"obj": {"x": "a" * 1024}}),
            ("json.dumps(obj)", {"obj": {1, 2}}),
        ):
            with self.assertRaises(ValueError):
                code_gate69.evaluate(expr(invalid), env, [code_gate69.MAX_FUEL])

    def test_native_planner_batch17_boolean_keyword_candidates_and_repair(self):
        expr = lambda text: ast.parse(text, mode="eval").body
        replacements = list(
            native_planner._boolean_keyword_replacements(expr("f(a=True, b=False, c=1, **kw)"))
        )
        self.assertEqual(
            [(index, ast.unparse(value)) for index, value in replacements],
            [(0, "False"), (1, "True")],
        )
        self.assertEqual(
            list(native_planner._boolean_keyword_replacements(expr("f(*items)"))), []
        )
        buggy = "json.dumps(obj, sort_keys=False, ensure_ascii=False, separators=(',', ':'))"
        fixed = "json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))"
        self.assertIn(
            fixed,
            [
                ast.unparse(candidate)
                for candidate in native_planner._expression_candidates(expr(buggy), ["obj"])
            ],
        )
        self.assertIn(
            fixed,
            [
                ast.unparse(candidate)
                for candidate in native_planner._minimal_body_expression_candidates(
                    expr(buggy), ["obj"]
                )
            ],
        )
        calc = (
            "import json\n\n"
            "def canonical(obj):\n"
            "    return json.dumps(obj, sort_keys=False, ensure_ascii=False, separators=(',', ':'))\n"
        )
        test = (
            "import unittest\n"
            "import calc\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_canonical(self):\n"
            "        self.assertEqual(calc.canonical({'b': 1, 'a': 2}), '{\"a\":2,\"b\":1}')\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="batch17-json-repo")
        report = self.run_task_direct(repo, "Fix calc.canonical; JSON output must sort keys.")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["steps"], 1)
        self.assertEqual(report["planner"]["evidence"]["expression"], fixed)
        self.assertIn("+    return " + fixed, report["diff"])
        self.assertNotIn("+    return " + buggy, report["diff"])
        expected = (
            "import json\n\n"
            "def canonical(obj):\n"
            "    return " + fixed + "\n"
        )
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"), expected
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_real_function_families_batch17_probe_manifest(self):
        gate_path = NAROTH_DIR.parent / "naroth-cli" / "regression_gate.py"
        spec = importlib.util.spec_from_file_location("regression_gate_batch17_test", gate_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        probe = module._real_function_families_batch17_probe_data()
        self.assertEqual(probe["test_file"], "probe_real_function_families_batch17_test.py")
        self.assertEqual(probe["fixture_test"], "import unittest\n")
        self.assertIn("PYTHONPATH=naroth", probe["fixture_config"])
        cases = probe["cases"]
        ids = ["J01", "Y01", "T01", "D01", "D02", "M01"]
        self.assertEqual([case["id"] for case in cases], ids)
        self.assertEqual(probe["expected_fixed"], ids)
        self.assertEqual(probe["expected_abstain"], [])
        targets = [case["target"] for case in cases]
        self.assertEqual(len(set(targets)), 6)
        self.assertEqual(sorted(Path(target).stem for target in targets), [
            "activity_monitor", "collaboration_dashboard", "lesson_memory",
            "reading_trace", "self_dossier", "waypoints",
        ])
        previous_targets = set()
        for loader in (
            "_real_function_families_probe_data",
            "_real_function_families_batch12_probe_data",
            "_real_function_families_batch13_probe_data",
            "_real_function_families_batch14_probe_data",
            "_real_function_families_batch15_probe_data",
            "_real_function_families_batch16_probe_data",
        ):
            previous_targets.update(
                case["target"] for case in getattr(module, loader)()["cases"]
            )
        self.assertTrue(set(targets).isdisjoint(previous_targets))
        self.assertEqual([case["family"] for case in cases], [
            "bounded-json-dumps", "exception-type", "exception-type",
            "default-value", "default-value", "missing-import",
        ])
        expected_edits = [
            "+    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))",
            "+    if previous is not None and log is None: raise ValueError('--previous requires --log')",
            "+    if set(choices)!=set('ABCD') or lines[-1]!='Answer:':raise ValueError('Expected four-choice reading format')",
            "+def collect(folder, path, now=None):",
            "+def search(dbpath,root,query,limit=5):",
            "+import hashlib",
        ]
        forbidden_edits = [
            "+    return json.dumps(obj, sort_keys=False, ensure_ascii=False, separators=(',', ':'))",
            "+    if previous is not None and log is None: raise RuntimeError('--previous requires --log')",
            "+    if set(choices)!=set('ABCD') or lines[-1]!='Answer:':raise RuntimeError('Expected four-choice reading format')",
            "+def collect(folder, path, now=0):",
            "+def search(dbpath,root,query,limit=10):",
            "+import hashlib\n+import json",
        ]
        self.assertEqual([case["expected_edit"] for case in cases], expected_edits)
        self.assertEqual([case["forbidden_edit"] for case in cases], forbidden_edits)
        for case in cases:
            self.assertTrue(case["prompt"])
            self.assertTrue(case["test"])
            self.assertTrue(case["expected_edit"].startswith("+"))
            self.assertTrue(case["forbidden_edit"].startswith("+"))
            self.assertNotEqual(case["expected_edit"], case["forbidden_edit"])
            self.assertTrue(case["patch"].startswith("diff --git a/" + case["target"] + " b/"))
        self.assertIn("sort_keys=False", cases[0]["patch"])
        self.assertIn("lesson_memory.canonical", cases[0]["test"])
        self.assertIn("raise RuntimeError('--previous requires --log')", cases[1]["patch"])
        self.assertIn("collaboration_dashboard.bundle(previous={})", cases[1]["test"])
        self.assertIn("raise RuntimeError('Expected four-choice reading format')", cases[2]["patch"])
        self.assertIn("reading_trace.answer(", cases[2]["test"])
        self.assertIn("def collect(folder, path, now=0):", cases[3]["patch"])
        self.assertIn("signature.parameters['now'].default", cases[3]["test"])
        self.assertIn("assertIsNone", cases[3]["test"])
        self.assertIn("def search(dbpath,root,query,limit=10):", cases[4]["patch"])
        self.assertIn("signature.parameters['limit'].default", cases[4]["test"])
        self.assertIn("assertEqual(signature.parameters['limit'].default, 5)", cases[4]["test"])
        self.assertIn("-import hashlib", cases[5]["patch"])
        self.assertIn("self_dossier.structure(source)", cases[5]["test"])
        self.assertIn("result['module_ast']", cases[5]["test"])

    def test_generalization_probe_mixed_raise_repair_requires_desired_type_present(self):
        mixed_test = (
            "import unittest\n"
            "from calc import declaration\n\n"
            "class DeclarationTests(unittest.TestCase):\n"
            "    def test_missing(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            declaration(\"missing\")\n"
        )
        repo = self.make_repo(
            calc=(
                "def declaration(value):\n"
                "    if value == \"missing\":\n"
                "        raise TypeError(\"missing declaration\")\n"
                "    if value == \"unsupported\":\n"
                "        raise ValueError(\"unsupported declaration\")\n"
                "    return value\n"
            ),
            test=mixed_test,
            name="mixed-raise-repair-repo",
        )
        before = (repo / "calc.py").read_text(encoding="utf-8")
        report = self.run_task_direct(
            repo, "Fix declaration; missing declarations should raise ValueError.",
        )
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["strategy"], "exception-type")
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertIn("-        raise TypeError(\"missing declaration\")", report["diff"])
        self.assertIn("+        raise ValueError(\"missing declaration\")", report["diff"])
        self.assertNotIn("-        raise ValueError(\"unsupported declaration\")", report["diff"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

        refused = self.make_repo(
            calc=(
                "def pick_value(value):\n"
                "    if value == \"missing\":\n"
                "        raise TypeError(\"missing value\")\n"
                "    if value == \"bad\":\n"
                "        raise KeyError(\"bad value\")\n"
                "    return value\n"
            ),
            test=(
                "import unittest\n"
                "from calc import pick_value\n\n"
                "class PickTests(unittest.TestCase):\n"
                "    def test_missing(self):\n"
                "        with self.assertRaises(ValueError):\n"
                "            pick_value(\"missing\")\n"
            ),
            name="mixed-raise-refuse-repo",
        )
        refused_before = (refused / "calc.py").read_text(encoding="utf-8")
        refused_report = self.run_task_direct(
            refused, "Fix pick_value; missing values should raise ValueError.",
        )
        self.assertEqual(refused_report["status"], "planner_failed")
        self.assertEqual(refused_report["changed_files"], [])
        self.assertIn("raises more than one exception type: TypeError, KeyError", refused_report["error"])
        self.assertEqual((refused / "calc.py").read_text(encoding="utf-8"), refused_before)

    def test_auto_scanned_repo_without_config_uses_default_and_runs_task(self):
        repo = self.make_repo(name="no-config-auto-repo", base=self.home / "code")
        (repo / ".naroth.json").unlink()
        repo_mod.git(repo, "add", "-A")
        repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "remove config")
        resolved = repo.resolve()
        cwd = self.root / "outside-no-config"
        cwd.mkdir()
        proc = self.run_cli("--allow-tests", "--plain", cwd=cwd,
                            input_text="Fix add() so 2 + 3 = 5.\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        flat = self._flat_panel_text(proc.stdout)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {resolved}", flat)
        self.assertIn("state: ready", proc.stdout)
        self.assertIn("STATE ready", flat)
        self.assertIn("running task at level Smart in " + str(resolved), proc.stdout)
        self.assertIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertIn("STATE passed_unverified", flat)
        self.assertFalse((repo / ".naroth.json").exists())
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["tests"]["configured_command"], config.DEFAULT_AUTO_TEST)

    def test_implicit_config_uses_naroth_test_list_only_for_naroth_layout(self):
        plain = self.root / "plain-implicit"
        plain.mkdir()
        implicit = config.implicit_config(plain)
        self.assertEqual(implicit["test"], config.DEFAULT_AUTO_TEST)
        self.assertTrue(implicit["implicit"])
        self.assertFalse((plain / ".naroth.json").exists())
        naroth_like = self.root / "naroth-implicit"
        (naroth_like / "naroth" / "tests").mkdir(parents=True)
        (naroth_like / "naroth" / "tests" / "test_naroth_cli.py").write_text(
            "", encoding="utf-8",
        )
        naroth_implicit = config.implicit_config(naroth_like)
        self.assertEqual(naroth_implicit["test"], config.DEFAULT_CONFIG_TEST)
        self.assertFalse((naroth_like / ".naroth.json").exists())

    def test_config_and_plan_schema_reject_bad_input(self):
        repo = self.root / "config-check"
        repo.mkdir()
        bad_configs = [
            {"test": "python3 -m unittest"},
            {"test": []},
            {"test": ["python3"], "extra": 1},
            {"test": ["python3"], "docker_image": "-bad"},
            {"test": ["python3", "bad\x00arg"]},
        ]
        for value in bad_configs:
            with self.subTest(config=value):
                (repo / ".naroth.json").write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(config.CliError):
                    config.load_config(repo)
        bad_plans = [
            {"goal": "x"},
            {"goal": "x", "edits": []},
            {"goal": "", "edits": [{"path": "a.py", "old": "x", "new": "y"}]},
            {"goal": "x", "edits": [{"path": "a.py", "old": "", "new": "y"}]},
            {"goal": "x", "edits": [{"path": "a.py", "old": "x", "new": "y", "extra": 1}]},
            {"goal": "x", "edits": [{"path": "../a.py", "old": "x", "new": "y"}] * 33},
        ]
        for index, value in enumerate(bad_plans):
            with self.subTest(plan=index):
                path = self.root / f"bad-plan-{index}.json"
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(config.CliError):
                    config.load_task_plan(path)

    @staticmethod
    def _panel_titles(text):
        titles = []
        for line in text.splitlines():
            if line.startswith("╭─ "):
                rest = line[3:]
                end = rest.find(" ─")
                if end != -1:
                    titles.append(rest[:end].strip())
        return tuple(titles)

    def test_terminal_pure_renderers_have_distinct_level_outputs(self):
        sample = self._sample_report()
        banners = {}
        prompts = {}
        statuses = {}
        spinners = {}
        titles = {}
        styles = {}
        expected_titles = {
            "Simple": ("OMNIVARETH // LEVEL Simple", "RUN STEPS", "TASK RESULT",
                       "TEST SUMMARY", "diff: (+ added, - removed)"),
            "Smart": ("OMNIVARETH // LEVEL Smart", "RUN STEPS", "TASK RESULT",
                      "diff: (+ added, - removed)", "TEST SUMMARY"),
            "Super": ("OMNIVARETH // LEVEL Super", "LEVEL PROFILE", "RUN STEPS",
                      "TASK RESULT", "TEST SUMMARY", "diff: (+ added, - removed)"),
            "Ultra": ("OMNIVARETH // LEVEL Ultra", "ULTRA FOCUS", "RUN STEPS",
                      "diff: (+ added, - removed)", "TASK RESULT", "TEST SUMMARY"),
            "MAX": ("OMNIVARETH // LEVEL MAX", "MAX PROFILE", "RUN STEPS",
                    "TASK RESULT", "diff: (+ added, - removed)", "TEST SUMMARY",
                    "MAX SIGNALS"),
        }
        expected_layouts = {
            "Simple": ("RUN STEPS", "TASK RESULT", "TEST SUMMARY", "DIFF"),
            "Smart": ("RUN STEPS", "TASK RESULT", "DIFF", "TEST SUMMARY"),
            "Super": ("LEVEL PROFILE", "RUN STEPS", "TASK RESULT", "TEST SUMMARY", "DIFF"),
            "Ultra": ("ULTRA FOCUS", "RUN STEPS", "DIFF", "TASK RESULT", "TEST SUMMARY"),
            "MAX": ("MAX PROFILE", "RUN STEPS", "TASK RESULT", "DIFF", "TEST SUMMARY",
                    "MAX SIGNALS"),
        }
        expected_markers = {
            "Simple": "$", "Smart": "›", "Super": "»", "Ultra": "✦", "MAX": "█",
        }
        expected_status_markers = {
            "Simple": "·", "Smart": "›", "Super": "▸", "Ultra": "◆", "MAX": "▣",
        }
        expected_status_separators = {
            "Simple": " | ", "Smart": " · ", "Super": " │ ",
            "Ultra": " ┃ ", "MAX": " █ ",
        }
        expected_frames = {
            "Simple": ("|", "/", "-", "\\"),
            "Smart": ("·", "•", "●", "◉"),
            "Super": ("◐", "◓", "◑", "◒"),
            "Ultra": ("◇", "◆", "◈", "✦", "✧", "◈"),
            "MAX": ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"),
        }
        expected_styles = {
            "Simple": "style: simple compact report",
            "Smart": "style: smart focused report",
            "Super": "style: super accented report",
            "Ultra": "style: ultra strong report",
            "MAX": "STYLE: MAX FULL-EFFECTS REPORT",
        }
        for name in levels.LEVEL_NAMES:
            with self.subTest(level=name):
                banner = theme.render_banner(name, color=False, width=80)
                self.assertIsInstance(banner, str)
                self.assertTrue(banner.endswith("\n"))
                self.assertNotIn("\x1b", banner)
                self.assertIn(f"OMNIVARETH // LEVEL {name}", banner)
                banners[name] = banner

                marker = theme.prompt_marker(name)
                self.assertIsInstance(marker, str)
                self.assertTrue(marker)
                self.assertNotIn("\n", marker)
                self.assertEqual(marker, expected_markers[name])
                prompt = theme.render_prompt(name, "/repo", color=False)
                expected_prompt = f"{marker} repo /repo │ OMNIVARETH [{name}] > "
                self.assertEqual(prompt, expected_prompt)
                colored_prompt = theme.render_prompt(name, "/repo", color=True)
                self.assertIn("\x1b[", colored_prompt)
                self.assertEqual(theme.strip_ansi(colored_prompt), prompt)
                prompts[name] = prompt

                status = theme.render_status_line(name, "/repo", "ready",
                                                  color=False, width=80)
                self.assertEqual(status, theme.render_status_bar(
                    name, "/repo", "ready", color=False, width=80))
                self.assertTrue(status.splitlines())
                for line in status.splitlines():
                    self.assertEqual(theme._display_width(line), 80)
                    self.assertTrue(line.startswith("│") and line.endswith("│"))
                for expected in (f"LEVEL {name}", "REPO /repo", "STATE ready"):
                    self.assertIn(expected, status)
                expected_status = (
                    f"{expected_status_markers[name]} LEVEL {name}"
                    f"{expected_status_separators[name]}REPO /repo"
                    f"{expected_status_separators[name]}STATE ready"
                )
                self.assertIn(expected_status, status)
                colored_status = theme.render_status_line(name, "/repo", "ready",
                                                          color=True, width=80)
                self.assertIn("\x1b[", colored_status)
                self.assertEqual([theme.strip_ansi(line) for line in colored_status.splitlines()],
                                 status.splitlines())
                statuses[name] = status

                frames = theme.spinner_frames(name)
                self.assertIsInstance(frames, tuple)
                self.assertEqual(frames, expected_frames[name])
                self.assertGreaterEqual(len(frames), 3)
                self.assertTrue(all(isinstance(frame, str) and frame for frame in frames))
                frame_text = theme.render_spinner_frame(name, 0, "working", color=False)
                self.assertEqual(frame_text, f"{frames[0]} working")
                next_frame = theme.render_spinner_frame(name, 1, "working", color=False)
                self.assertEqual(next_frame, f"{frames[1]} working")
                colored_frame = theme.render_spinner_frame(name, 0, "working", color=True)
                self.assertIn("\x1b[", colored_frame)
                self.assertEqual(theme.strip_ansi(colored_frame), frame_text)
                spinner_obj = theme.Spinner(io.StringIO(), "working", color=False, level=name)
                self.assertEqual(spinner_obj._frame_text(0),
                                 "\r" + frame_text + "\x1b[K")
                self.assertEqual(spinner_obj._frame_text(1),
                                 "\r" + next_frame + "\x1b[K")
                spinners[name] = frames

                report = theme.render_task_report(
                    dict(sample, level=name), level=name, color=False, width=80
                )
                colored_report = theme.render_task_report(
                    dict(sample, level=name), level=name, color=True, width=80
                )
                self.assertIsInstance(report, str)
                self.assertNotIn("\x1b", report)
                self.assertNotIn("\r", report)
                self.assertIn("\x1b[", colored_report)
                self.assertEqual(theme.strip_ansi(colored_report), report)
                self.assertEqual(theme.render_human(
                    dict(sample, level=name), level=name, color=False, width=80), report)
                for text in ("OMNIVARETH", f"level: {name}", "TASK RESULT",
                             "TEST SUMMARY", "diff:", "-    return a - b",
                             "+    return a + b", f"LEVEL {name}", "REPO /repo",
                             "STATE passed_unverified", "result: PASSED_UNVERIFIED"):
                    self.assertIn(text, report)
                self.assertEqual(self._panel_titles(report), expected_titles[name])
                self.assertEqual(theme.task_report_layout(name), expected_layouts[name])
                titles[name] = self._panel_titles(report)
                style_lines = [
                    line for line in report.splitlines()
                    if line.startswith(("style:", "STYLE:"))
                ]
                self.assertEqual(len(style_lines), 1, report)
                self.assertEqual(style_lines[0], expected_styles[name])
                styles[name] = style_lines[0]
                without_steps = theme.render_task_report(
                    dict(sample, level=name), level=name, color=False, width=80,
                    include_steps=False, include_banner=False,
                )
                self.assertNotIn("RUN STEPS", without_steps)
                self.assertNotIn("OMNIVARETH // LEVEL", without_steps)
                self.assertIn("TASK RESULT", without_steps)
                self.assertIn("TEST SUMMARY", without_steps)
                for line in without_steps.splitlines():
                    if line:
                        self.assertLessEqual(theme._display_width(line), 80)

        for rendered in (banners, prompts, statuses, spinners, titles, styles):
            self.assertEqual(len(set(rendered[name] for name in levels.LEVEL_NAMES)),
                             len(levels.LEVEL_NAMES))
        self.assertEqual(styles["MAX"], "STYLE: MAX FULL-EFFECTS REPORT")
        self.assertEqual(styles["MAX"], styles["MAX"].upper())
        self.assertNotIn("max", styles["MAX"])
        max_plain = theme.render_task_report(
            dict(sample, level="MAX"), level="MAX", color=False, width=80
        )
        for text in ("MAX PROFILE", "MAX SIGNALS", "LEVEL=MAX", "EFFECTS=FULL",
                     "ANIMATION=ON", "STATUS PASSED_UNVERIFIED", "TESTS FAILED -> PASSED_UNVERIFIED"):
            self.assertIn(text, max_plain)
        self.assertNotIn("level: max", max_plain)
        ultra_plain = theme.render_task_report(
            dict(sample, level="Ultra"), level="Ultra", color=False, width=80
        )
        self.assertIn("ULTRA FOCUS", ultra_plain)
        self.assertIn("=" * 64, ultra_plain)
        self.assertNotIn("#" * 64, ultra_plain)
        self.assertEqual(theme.animation_frames("Ultra", color=True), [])
        self.assertGreaterEqual(len(theme.animation_frames("MAX", color=True)), 3)
        self.assertGreater(len(theme.spinner_frames("MAX")),
                           len(theme.spinner_frames("Ultra")))
        self.assertIn("⠋", theme.spinner_frames("MAX"))

    def test_terminal_plain_fallback_for_non_tty_and_no_color(self):
        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        sample = dict(self._sample_report(), level="MAX")
        tty = FakeTTY()
        non_tty = io.StringIO()
        self.assertFalse(theme.plain_fallback(tty))
        modes = (
            (non_tty, {}),
            (tty, {"env": {"NO_COLOR": "1"}}),
            (tty, {"env": {"TERM": "dumb"}}),
            (tty, {"plain": True}),
        )
        for stream, kwargs in modes:
            with self.subTest(kwargs=kwargs, tty=isinstance(stream, FakeTTY)):
                self.assertTrue(theme.plain_fallback(stream, **kwargs))
                color = theme.color_enabled(stream, **kwargs)
                self.assertFalse(color)
                self.assertFalse(theme.spinner_enabled(
                    stream, color=color, plain=kwargs.get("plain", False),
                    env=kwargs.get("env"),
                ))
                self.assertFalse(theme.animation_enabled(
                    stream, level="MAX", color=color,
                    plain=kwargs.get("plain", False), env=kwargs.get("env"),
                ))
        self.assertTrue(theme.plain_fallback(non_tty, force_color=True) is False)
        plain_report = theme.render_task_report(sample, level="MAX", color=False, width=80)
        self.assertNotIn("\x1b", plain_report)
        self.assertNotIn("\r", plain_report)
        self.assertIn("#" * 64, plain_report)
        self.assertIn("level: MAX", plain_report)
        self.assertTrue(plain_report.endswith("\n"))

        out = FakeTTY()
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}, clear=False):
            theme.emit_banner(out, level="MAX", animate=True, sleep=lambda _s: None)
            theme.emit_human(sample, out, sleep=lambda _s: None)
        text = out.getvalue()
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\r", text)
        self.assertNotIn("⠋", text)
        self.assertIn("#" * 64, text)
        self.assertIn("local coding CLI v1.0.0", text)
        self.assertIn("TASK RESULT", text)
        self.assertIn("result: PASSED_UNVERIFIED", text)
        plain_stream = io.StringIO()
        theme.emit_banner(plain_stream, level="MAX", animate=True, sleep=lambda _s: None)
        theme.emit_human(sample, plain_stream, sleep=lambda _s: None)
        self.assertNotIn("\x1b", plain_stream.getvalue())
        self.assertNotIn("\r", plain_stream.getvalue())
        self.assertIn("TASK RESULT", plain_stream.getvalue())

    def test_native_planner_retry_budgets_above_one_unlock_extra_fallback_passes(self):
        note = levels.resolve_budgets("MAX")["note"]
        self.assertNotIn("do not add more fallback passes yet", note)
        self.assertIn("fallback pass", note)
        cases = (
            ("gap", "Make gap return the absolute difference of a and b.",
             "abs(a - b)", "keyword-absolute-difference", "Smart", "Super", 3),
            ("avg", "Make avg return the average of a and b.",
             "(a + b) // 2", "keyword-average", "Super", "Ultra", 4),
            ("twice_sum", "Make twice_sum return twice the sum of a and b.",
             "(a + b) * 2", "keyword-double", "Ultra", "MAX", 5),
            ("neg_sum", "Make neg_sum return the negative of the sum of a and b.",
             "-(a + b)", "keyword-negated", "Ultra", "MAX", 6),
        )
        for index, (func, task, expression, strategy, low_level, high_level, high_attempts) in enumerate(cases):
            with self.subTest(func=func):
                calc = f"def {func}(a, b):\n    return 0\n"
                test = (
                    "import unittest\n"
                    f"from calc import {func}\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_zero(self):\n"
                    f"        self.assertEqual({func}(0, 0), 0)\n"
                )
                repo = self.make_repo(calc=calc, test=test, name=f"retry-pass-{index}-repo")
                low = self.run_task_direct(repo, task, level=low_level)
                low_budget = levels.resolve_budgets(low_level)["retry_budget"]
                self.assertEqual(low["status"], "planner_failed", low.get("error"))
                self.assertEqual(low["planner"]["retry_budget"], low_budget)
                self.assertEqual(low["planner"]["attempts"], 1 + low_budget)
                self.assertIsNone(low["planner"]["strategy"])
                self.assertEqual(low["changed_files"], [])
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)
                high = self.run_task_direct(repo, task, level=high_level)
                self.assertEqual(high["status"], "passed_unverified", high.get("error"))
                self.assertEqual(high["planner"]["retry_budget"],
                                 levels.resolve_budgets(high_level)["retry_budget"])
                self.assertEqual(high["planner"]["attempts"], high_attempts)
                self.assertEqual(high["planner"]["strategy"], strategy)
                self.assertEqual(high["planner"]["evidence"]["expression"], expression)
                self.assertEqual(high["changed_files"], ["calc.py"])
                self.assertEqual(high["tests"]["after"]["status"], "passed_unverified")
                self.assertIn("return " + expression,
                              (Path(high["work_copy"]) / "calc.py").read_text(encoding="utf-8"))
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), calc)

    def test_native_planner_retry_budget_records_every_extra_fallback_pass(self):
        repo = self.make_repo(
            calc="def add(a, b):\n    return 0\n",
            test=(
                "import unittest\n"
                "from calc import add\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_wrong(self):\n"
                "        self.assertEqual(add(2, 3), 99)\n"
            ),
            name="retry-pass-map-repo",
        )
        strategies = [
            "keyword-operator", "keyword-absolute-difference", "keyword-average",
            "keyword-double", "keyword-negated",
        ]
        final = None
        for budget in range(6):
            with self.subTest(retry_budget=budget):
                result = native_planner.plan(
                    repo, "Make add return the sum of a and b.",
                    step_budget=40, retry_budget=budget,
                    test_command=["python3", "-m", "unittest", "-q"],
                )
                self.assertEqual(result["status"], "unsupported")
                self.assertEqual(result["retry_budget"], budget)
                self.assertEqual(result["attempts"], 1 + budget)
                passes = result["evidence"].get("fallback_passes", [])
                self.assertEqual([item["strategy"] for item in passes],
                                 strategies[:budget])
                self.assertEqual([item["pass"] for item in passes],
                                 list(range(1, budget + 1)))
                self.assertLessEqual(result["steps"], result["step_budget"])
                final = result
        self.assertEqual(final["evidence"]["fallback_passes"][0]["steps"], 1)
        self.assertIn("did not match all gathered examples",
                      final["evidence"]["fallback_passes"][0]["reason"])
        self.assertIn("--task-file", final["summary"])

    def test_terminal_end_to_end_level_memory_autoscan_and_no_repo_voice(self):
        empty_cwd = self.root / "e2e-empty-cwd"
        empty_cwd.mkdir()
        state_path = self.home / ".naroth" / "state.json"
        first = self.run_cli("--plain", cwd=empty_cwd,
                             input_text="/level MAX\n/level\n/exit\n")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("OMNIVARETH // LEVEL MAX", first.stdout)
        self.assertIn("#" * 64, first.stdout)
        self.assertIn("level: MAX", first.stdout)
        self.assertIn(theme.prompt_marker("MAX") + " repo (none) │ OMNIVARETH [MAX] > ",
                      first.stdout)
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["level"], "MAX")

        repo = self.make_repo(name="e2e-auto-repo", base=self.home / "code")
        resolved = repo.resolve()
        outside = self.root / "e2e-outside"
        outside.mkdir()
        second = self.run_cli("--plain", cwd=outside, input_text="/level\nBruh\n/exit\n")
        self.assertEqual(second.returncode, 0, second.stderr)
        second_flat = self._flat_panel_text(second.stdout)
        self.assertIn("Omnivareth chat | level: MAX | repo: " + str(resolved), second_flat)
        self.assertIn("REPO " + str(resolved), second.stdout)
        self.assertIn("STATE ready", second.stdout)
        self.assertIn("level: MAX", second.stdout)
        self.assertIn(voice.repo_picked_reply(resolved, "MAX"), second_flat)
        self.assertIn(voice.reply("Bruh", "MAX"), second_flat)
        self.assertIn(theme.prompt_marker("MAX") + f" repo {resolved} │ OMNIVARETH [MAX] > ",
                      second.stdout)
        self.assertNotIn("running task", second.stdout)
        self.assertNotIn("planner_failed", second.stdout)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["last_repo"],
                         str(resolved))

        shutil.rmtree(repo)
        third = self.run_cli(
            "--plain", cwd=outside,
            input_text="/level\nhelp me\nFix add() so 2 + 3 = 5.\n/exit\n",
        )
        self.assertEqual(third.returncode, 0, third.stderr)
        third_flat = self._flat_panel_text(third.stdout)
        self.assertIn("Omnivareth chat | level: MAX | repo: (none; use /repo <path>)",
                      third_flat)
        self.assertIn("LEVEL MAX", third.stdout)
        self.assertIn("STATE needs-repo", third.stdout)
        self.assertIn("level: MAX", third.stdout)
        self.assertIn(voice.reply("help me", "MAX"), third_flat)
        home_real = str(self.home.resolve())
        code_real = str((self.home / "code").resolve())
        missing = voice.no_repo_reply([home_real, code_real], "MAX")
        self.assertIn(missing, third_flat)
        self.assertTrue(missing.startswith("MAX SCANNED "))
        self.assertIn("FOR GIT REPOS AND FOUND NONE. WHICH REPO PATH SHOULD MAX USE? TRY /REPO <PATH>.", missing)
        self.assertIn("MAX", missing)
        self.assertNotIn("max", missing)
        self.assertEqual(voice.reply("help me", "MAX"), voice.reply("help me", "MAX").upper())
        self.assertIn(theme.prompt_marker("MAX") + " repo (none) │ OMNIVARETH [MAX] > ",
                      third.stdout)
        self.assertNotIn("running task", third.stdout)
        self.assertNotIn("planner_failed", third.stdout)
        self.assertNotIn("no target repository", third.stdout)
        self.assertIn("naroth: goodbye.", third.stdout)
        self.assertEqual(list(self.root.rglob("naroth-runs")), [])

    def test_session_presenter_fake_clock_writer_start_mid_done_all_levels(self):
        class FakeClock:
            def __init__(self):
                self.now = 100.0

            def __call__(self):
                return self.now

        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        sample = self._sample_report()
        outputs = {}
        for index, name in enumerate(levels.LEVEL_NAMES):
            with self.subTest(level=name):
                clock = FakeClock()
                chunks = []
                stream = FakeTTY()
                report = dict(
                    sample, level=name, repo="/repo",
                    planner={"kind": "native-naroth-planner", "strategy": "example-repair",
                             "attempts": index + 2, "steps": index * 3 + 5},
                    tests={"runner": "direct-unsandboxed", "sandbox": "none",
                           "baseline": {"status": "failed"}, "after": {"status": "passed_unverified"}},
                )
                session_presenter = presenter.SessionPresenter(
                    level=name, repo="/repo", stream=stream, writer=chunks.append,
                    clock=clock, env={}, width=80, animate=False, frame_interval=0.1,
                )
                session_presenter.start()
                start_text = theme.strip_ansi("".join(chunks))
                self.assertEqual(
                    start_text,
                    theme.render_banner(name, color=False, width=80)
                    + "\n"
                    + theme.render_status_line(name, "/repo", "ready", color=False, width=80)
                    + "\n",
                )
                prompt = session_presenter.prompt()
                self.assertIn("\x1b[", prompt)
                self.assertEqual(
                    theme.strip_ansi(prompt),
                    theme.render_prompt(name, "/repo", color=False),
                )
                self.assertTrue(
                    theme.strip_ansi(prompt).startswith(theme.prompt_marker(name) + " repo /repo")
                )
                self.assertNotIn(prompt, "".join(chunks))

                chunks.clear()
                frames = theme.spinner_frames(name)
                self.assertGreaterEqual(len(frames), 3)
                session_presenter.begin_work("working")
                begin_text = "".join(chunks)
                self.assertIn("\x1b[?25l", begin_text)
                frame_zero = theme.strip_ansi(
                    theme.render_spinner_frame(name, 0, "working", color=False)
                )
                self.assertIn(
                    "\r" + frame_zero + "\x1b[K", theme.strip_ansi(begin_text)
                )
                clock.now += 0.1
                mid_one = session_presenter.tick()
                self.assertEqual(theme.strip_ansi(mid_one), f"{frames[1]} working")
                clock.now += 0.1
                mid_two = session_presenter.tick()
                self.assertEqual(theme.strip_ansi(mid_two), f"{frames[2]} working")
                mid_text = "".join(chunks)
                self.assertIn(frames[0], mid_text)
                self.assertIn(frames[1], mid_text)
                self.assertIn(frames[2], mid_text)
                same_before = len(chunks)
                self.assertIsNone(session_presenter.tick())
                self.assertEqual(len(chunks), same_before)
                session_presenter.end_work()
                self.assertIn("\r\x1b[2K\x1b[?25h", "".join(chunks))
                after_done = len(chunks)
                clock.now += 1.0
                self.assertIsNone(session_presenter.tick())
                self.assertEqual(len(chunks), after_done)

                chunks.clear()
                session_presenter.finish(report)
                done_text = "".join(chunks)
                expected_plain = theme.render_task_report(
                    report, level=name, color=False, width=80,
                    include_banner=False, include_steps=True,
                )
                self.assertEqual(theme.strip_ansi(done_text), expected_plain)
                self.assertIn(f"attempts: {index + 2}", expected_plain)
                self.assertIn(f"steps: {index * 3 + 5}", expected_plain)
                self.assertIn("RUN STEPS", expected_plain)
                outputs[name] = theme.strip_ansi(done_text)
        self.assertEqual(len(set(outputs.values())), len(levels.LEVEL_NAMES))

        max_clock = FakeClock()
        max_chunks = []
        max_sleeps = []
        max_presenter = presenter.SessionPresenter(
            level="MAX", repo="/repo", stream=FakeTTY(), writer=max_chunks.append,
            clock=max_clock, env={}, width=80, sleep=max_sleeps.append,
        )
        max_presenter.start()
        max_text = "".join(max_chunks)
        max_frames = theme.animation_frames("MAX", color=True, width=80)
        self.assertGreaterEqual(len(max_frames), 3)
        self.assertEqual(max_sleeps, [0.07] * len(max_frames))
        self.assertIn("\x1b[?25l", max_text)
        self.assertIn("\x1b[?25h", max_text)
        self.assertGreaterEqual(
            theme.strip_ansi(max_text).count("OMNIVARETH // LEVEL MAX"),
            len(max_frames) + 1,
        )

        ultra_clock = FakeClock()
        ultra_chunks = []
        ultra_sleeps = []
        ultra_presenter = presenter.SessionPresenter(
            level="Ultra", repo="/repo", stream=FakeTTY(), writer=ultra_chunks.append,
            clock=ultra_clock, env={}, width=80, sleep=ultra_sleeps.append,
        )
        ultra_presenter.start()
        ultra_text = "".join(ultra_chunks)
        self.assertEqual(theme.animation_frames("Ultra", color=True, width=80), [])
        self.assertEqual(ultra_sleeps, [])
        self.assertNotIn("\x1b[?25l", ultra_text)
        self.assertIn("OMNIVARETH // LEVEL Ultra", theme.strip_ansi(ultra_text))

    def test_session_presenter_plain_fallback_is_identical_and_clean(self):
        class FakeClock:
            def __init__(self):
                self.now = 100.0

            def __call__(self):
                return self.now

        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        base_report = dict(
            self._sample_report(), repo="/repo",
            tests={"runner": "direct-unsandboxed", "sandbox": "none",
                   "baseline": {"status": "failed"}, "after": {"status": "passed_unverified"}},
        )
        modes = (
            ("non_tty", io.StringIO(), {}, False),
            ("no_color", FakeTTY(), {"NO_COLOR": "1"}, False),
            ("term_dumb", FakeTTY(), {"TERM": "dumb"}, False),
            ("plain_flag", FakeTTY(), {}, True),
        )
        for index, name in enumerate(levels.LEVEL_NAMES):
            report = dict(
                base_report, level=name,
                planner={"kind": "native-naroth-planner", "strategy": "example-repair",
                         "attempts": index + 2, "steps": index * 3 + 5},
            )
            label_text = "running task at level " + name
            rendered = {}
            for label, stream, env, plain in modes:
                with self.subTest(level=name, mode=label):
                    clock = FakeClock()
                    chunks = []
                    sleeps = []

                    def forbidden_sleep(seconds):
                        sleeps.append(seconds)
                        raise AssertionError("plain fallback must not animate")

                    session_presenter = presenter.SessionPresenter(
                        level=name, repo="/repo", stream=stream, writer=chunks.append,
                        clock=clock, env=env, plain=plain, width=80, animate=True,
                        sleep=forbidden_sleep,
                    )
                    session_presenter.start()
                    prompt = session_presenter.prompt()
                    chunks.append(prompt)
                    session_presenter.begin_work(label_text)
                    clock.now += 0.5
                    self.assertIsNone(session_presenter.tick())
                    session_presenter.end_work()
                    session_presenter.finish(report)
                    out = "".join(chunks)
                    self.assertEqual(sleeps, [])
                    for raw in ("\x1b", "\r", "\x07"):
                        self.assertNotIn(raw, out)
                    self.assertNotIn(
                        theme.render_spinner_frame(name, 0, label_text, color=False), out
                    )
                    self.assertIn("naroth: " + label_text + "\n", out)
                    self.assertIn(
                        theme.prompt_marker(name) + f" repo /repo │ OMNIVARETH [{name}] > ",
                        out,
                    )
                    self.assertIn(f"OMNIVARETH // LEVEL {name}", out)
                    self.assertIn("STATE ready", out)
                    self.assertIn("STATE passed_unverified", out)
                    self.assertIn(f"attempts: {index + 2}", out)
                    self.assertIn(f"steps: {index * 3 + 5}", out)
                    self.assertIn("RUN STEPS", out)
                    if name == "MAX":
                        self.assertNotIn("⠋", out)
                        self.assertIn("STYLE: MAX FULL-EFFECTS REPORT", out)
                        self.assertIn("MAX PROFILE", out)
                        self.assertIn("MAX SIGNALS", out)
                    expected_report = theme.render_task_report(
                        report, level=name, color=False, width=80,
                        include_banner=False, include_steps=True,
                    )
                    self.assertTrue(out.endswith(expected_report))
                    rendered[label] = out
            first = rendered["non_tty"]
            for label, out in rendered.items():
                self.assertEqual(out, first, "plain mode differs: " + label)

    def test_chat_session_presenter_fake_clock_writer_and_mid_work_frames(self):
        class FakeClock:
            def __init__(self):
                self.now = 100.0

            def __call__(self):
                return self.now

        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        repo = self.make_repo(name="b19-fake-session")
        resolved = repo.resolve()
        report = dict(
            self._sample_report(), level="MAX", repo=str(resolved),
            planner={"kind": "native-naroth-planner", "strategy": "example-repair",
                     "attempts": 3, "steps": 8},
            tests={"runner": "direct-unsandboxed", "sandbox": "none",
                   "baseline": {"status": "failed"}, "after": {"status": "passed_unverified"}},
        )
        clock = FakeClock()
        chunks = []
        prompts = []
        inputs = iter(["Fix add() so 2 + 3 = 5.", "/exit"])
        holder = {}

        def fake_input(prompt):
            prompts.append(prompt)
            return next(inputs)

        def fake_run_task(_repo, **_kwargs):
            clock.now += 0.16
            holder["session"].presenter.tick()
            return report

        stream = FakeTTY()
        session = chat.ChatSession(
            repo=repo, level="MAX", allow_tests=True, stream=stream,
            writer=chunks.append, clock=clock, env={},
            input_fn=fake_input, run_task_fn=fake_run_task,
        )
        holder["session"] = session
        self.assertEqual(session.run(), 0)
        output = "".join(chunks)
        self.assertEqual(stream.getvalue(), "")
        self.assertIn("\x1b[?25l", output)
        self.assertIn("\x1b[?25h", output)
        frames = theme.spinner_frames("MAX")
        self.assertIn(frames[0], output)
        self.assertIn(frames[2], output)
        stripped = theme.strip_ansi(output)
        self.assertIn("OMNIVARETH // LEVEL MAX", stripped)
        self.assertIn("LEVEL MAX", stripped)
        self.assertIn("STATE ready", stripped)
        self.assertIn("STATE passed_unverified", self._flat_panel_text(stripped))
        self.assertIn("attempts: 3", stripped)
        self.assertIn("steps: 8", stripped)
        self.assertIn("MAX PROFILE", stripped)
        self.assertIn("MAX SIGNALS", stripped)
        self.assertIn("result: PASSED_UNVERIFIED", stripped)
        self.assertNotIn("RUN STEPS", stripped)
        self.assertTrue(prompts)
        self.assertIn("\x1b[", prompts[0])
        for prompt in prompts:
            self.assertEqual(
                theme.strip_ansi(prompt),
                theme.render_prompt("MAX", resolved, color=False),
            )
            self.assertTrue(
                theme.strip_ansi(prompt).startswith(theme.prompt_marker("MAX") + " repo ")
            )
        before = len(chunks)
        clock.now += 1.0
        self.assertIsNone(session.presenter.tick())
        self.assertEqual(len(chunks), before)

    def test_session_presenter_end_to_end_level_run(self):
        repo = self.make_repo(name="b19-e2e-repo")
        resolved = repo.resolve()
        proc = self.run_cli(
            "--allow-tests", "--level", "Ultra", "--plain", cwd=repo,
            input_text="Fix add() so 2 + 3 = 5.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\r", out)
        self.assertIn("OMNIVARETH // LEVEL Ultra", out)
        self.assertIn(
            theme.prompt_marker("Ultra") + f" repo {resolved} │ OMNIVARETH [Ultra] > ",
            out,
        )
        self.assertIn("LEVEL Ultra", out)
        self.assertIn("REPO " + str(resolved), out)
        self.assertIn("STATE ready", out)
        self.assertIn("STATE passed_unverified", out)
        report = self.latest_report(repo)
        attempts = report["planner"]["attempts"]
        steps = report["planner"]["steps"]
        self.assertIsInstance(attempts, int)
        self.assertGreaterEqual(attempts, 1)
        self.assertIsInstance(steps, int)
        self.assertGreater(steps, 0)
        self.assertIn(f"attempts: {attempts}", out)
        self.assertIn(f"steps: {steps}", out)
        for line in theme.render_step_lines(report, level="Ultra", color=False):
            self.assertIn(line, out)
        positions = [out.index(text) for text in (
            "ULTRA FOCUS", "diff: (+ added, - removed)", "TASK RESULT", "TEST SUMMARY",
        )]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("RUN STEPS", out)
        self.assertIn("naroth: goodbye.", out)

    def test_chat_auto_scan_walks_up_to_nearest_repo_and_caps_parents(self):
        too_deep = self.make_repo(name="too-deep-repo")
        deep_cwd = too_deep
        for index in range(chat.MAX_SCAN_PARENTS + 1):
            deep_cwd = deep_cwd / f"n{index}"
            deep_cwd.mkdir()
        deep_proc = self.run_cli("--plain", cwd=deep_cwd, input_text="/repo\n/exit\n")
        self.assertEqual(deep_proc.returncode, 0, deep_proc.stderr)
        self.assertIn("repo: (none; use /repo <path>)", deep_proc.stdout)
        self.assertNotIn(f"REPO {too_deep.resolve()}", deep_proc.stdout)
        self.assertIn("STATE needs-repo", deep_proc.stdout)

        near = self.make_repo(name="up-near-repo")
        other = self.make_repo(name="home-other-repo", base=self.home)
        nested = near / "pkg" / "sub"
        nested.mkdir(parents=True)
        repos, _ = chat.scan_repos(home=self.home, cwd=nested)
        self.assertEqual(repos[0], near.resolve())
        self.assertIn(other.resolve(), repos)
        proc = self.run_cli("--plain", cwd=nested, input_text="/repo\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {near.resolve()}", proc.stdout)
        self.assertIn(f"REPO {near.resolve()}", proc.stdout)
        self.assertIn("STATE ready", proc.stdout)
        self.assertNotIn(f"repo: {other.resolve()}", proc.stdout)

    def test_chat_auto_scan_walk_stops_at_home_boundary(self):
        outer = self.make_repo(name="outer-home-parent-repo")
        nested_home = outer / "home"
        nested_home.mkdir()
        cwd = nested_home / "work" / "sub"
        cwd.mkdir(parents=True)
        self.assertIsNone(chat._safe_home(nested_home))
        inputs = iter(["/exit"])
        stream = io.StringIO()
        session = chat.ChatSession(
            home=nested_home, cwd=cwd, plain=True, stream=stream,
            input_fn=lambda _prompt: next(inputs),
        )
        self.assertIsNone(session.repo)
        self.assertEqual(session.run(), 0)
        out = stream.getvalue()
        self.assertIn("repo: (none; use /repo <path>)", out)
        self.assertIn("STATE needs-repo", out)
        self.assertNotIn(f"repo: {outer.resolve()}", out)
        self.assertFalse((nested_home / ".naroth").exists())

    def test_chat_auto_scan_checks_immediate_cwd_and_home_children(self):
        cwd = self.root / "cwd-workspace"
        cwd.mkdir()
        sibling = self.make_repo(name="cwd-sibling-repo", base=cwd)
        home_repo = self.make_repo(name="home-child-repo", base=self.home)
        repos, _ = chat.scan_repos(home=self.home, cwd=cwd)
        self.assertEqual(repos, [sibling.resolve(), home_repo.resolve()])
        proc = self.run_cli("--plain", cwd=cwd, input_text="/repo\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        flat = self._flat_panel_text(proc.stdout)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {sibling.resolve()}", flat)
        self.assertIn(f"REPO {sibling.resolve()}", flat)
        self.assertIn("STATE ready", flat)
        self.assertIn(voice.repo_picked_reply(sibling.resolve(), "Smart"), flat)
        self.assertNotIn(f"repo: {home_repo.resolve()}", proc.stdout)

        empty_cwd = self.root / "empty-home-scan-cwd"
        empty_cwd.mkdir()
        repos_home, _ = chat.scan_repos(home=self.home, cwd=empty_cwd)
        self.assertEqual(repos_home, [home_repo.resolve()])
        home_proc = self.run_cli("--plain", cwd=empty_cwd, input_text="/repo\n/exit\n")
        self.assertEqual(home_proc.returncode, 0, home_proc.stderr)
        home_flat = self._flat_panel_text(home_proc.stdout)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {home_repo.resolve()}",
                      home_flat)
        self.assertIn(f"REPO {home_repo.resolve()}", home_flat)
        self.assertIn("STATE ready", home_flat)

    def test_chat_auto_scan_skips_hidden_skip_dirs_and_symlink_loops(self):
        cwd = self.root / "skip-cwd"
        cwd.mkdir()
        hidden = self.make_repo(name=".hidden-repo", base=cwd)
        self.make_repo(name="node_modules", base=cwd)
        os.symlink(cwd, cwd / "loop")
        os.symlink(hidden, cwd / "linked-repo")
        self.make_repo(name=".hidden-home-repo", base=self.home)
        self.make_repo(name="node_modules", base=self.home)
        os.symlink(self.home, self.home / "loop")
        repos, _ = chat.scan_repos(home=self.home, cwd=cwd)
        self.assertEqual(repos, [])
        proc = self.run_cli(
            "--plain", cwd=cwd,
            input_text="help me\nFix add() so 2 + 3 = 5.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        out = proc.stdout
        self.assertIn("repo: (none; use /repo <path>)", out)
        self.assertIn("STATE needs-repo", out)
        self.assertIn(voice.reply("help me", "Smart"), self._flat_panel_text(out))
        self.assertIn(voice.no_repo_reply([str(self.home.resolve())], "Smart"),
                      self._flat_panel_text(out))
        self.assertNotIn("running task", out)
        self.assertEqual(list(self.root.rglob("naroth-runs")), [])

    def test_chat_auto_scan_caps_entries_visited_across_cwd_and_home(self):
        home_repo = self.make_repo(name="cap-home-repo", base=self.home)
        heavy_cwd = self.root / "heavy-cwd"
        heavy_cwd.mkdir()
        for index in range(12):
            (heavy_cwd / f"file-{index:02d}.txt").write_text("x", encoding="utf-8")
        empty_cwd = self.root / "cap-empty-cwd"
        empty_cwd.mkdir()
        with mock.patch.object(chat, "MAX_SCAN_ENTRIES", 6):
            repos, _ = chat.scan_repos(home=self.home, cwd=heavy_cwd)
            self.assertEqual(repos, [])
            self.assertIn(home_repo.resolve(),
                          chat.scan_repos(home=self.home, cwd=empty_cwd)[0])

        big_home = self.root / "big-home"
        big_home.mkdir()
        for index in range(25):
            (big_home / f"entry-{index:02d}.txt").write_text("x", encoding="utf-8")
        real_scandir = os.scandir
        yielded = []

        class CountingScandir:
            def __init__(self, inner):
                self.inner = inner

            def __enter__(self):
                self.inner.__enter__()
                return self

            def __exit__(self, *exc):
                return self.inner.__exit__(*exc)

            def __iter__(self):
                return self

            def __next__(self):
                entry = next(self.inner)
                yielded.append(entry.name)
                return entry

        def counting_scandir(path):
            return CountingScandir(real_scandir(path))

        with mock.patch.object(chat, "MAX_SCAN_ENTRIES", 6), \
                mock.patch.object(chat.os, "scandir", side_effect=counting_scandir):
            repos, _ = chat.scan_repos(home=big_home, cwd=empty_cwd)
        self.assertEqual(repos, [])
        self.assertEqual(len(yielded), 6)

    def test_chat_auto_scan_remembers_repo_and_slash_repo_overrides(self):
        cwd = self.root / "remember-cwd"
        cwd.mkdir()
        nearest = self.make_repo(name="remember-nearest-repo", base=cwd)
        remembered = self.make_repo(name="remember-home-repo", base=self.home)
        state_path = self.home / ".naroth" / "state.json"

        save = self.run_cli("--repo", remembered, "--plain", cwd=cwd, input_text="/exit\n")
        self.assertEqual(save.returncode, 0, save.stderr)
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["last_repo"],
                         str(remembered.resolve()))

        proc = self.run_cli("--plain", cwd=cwd, input_text="/repo\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc_flat = self._flat_panel_text(proc.stdout)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {remembered.resolve()}",
                      proc_flat)
        self.assertIn(f"REPO {remembered.resolve()}", proc_flat)
        self.assertNotIn(f"REPO {nearest.resolve()}", proc_flat)

        switched = self.run_cli("--plain", cwd=cwd,
                                input_text=f"/repo {nearest}\n/repo\n/exit\n")
        self.assertEqual(switched.returncode, 0, switched.stderr)
        self.assertIn(f"REPO {nearest.resolve()}", self._flat_panel_text(switched.stdout))
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["last_repo"],
                         str(nearest.resolve()))

        again = self.run_cli("--plain", cwd=cwd, input_text="/repo\n/exit\n")
        self.assertEqual(again.returncode, 0, again.stderr)
        again_flat = self._flat_panel_text(again.stdout)
        self.assertIn(f"Omnivareth chat | level: Smart | repo: {nearest.resolve()}",
                      again_flat)
        self.assertIn(f"REPO {nearest.resolve()}", again_flat)

    def test_chat_auto_scan_no_repo_reply_each_level_after_widening(self):
        cwd = self.root / "no-repo-all-levels"
        cwd.mkdir()
        (self.home / "code").mkdir()
        home_real = str(self.home.resolve())
        code_real = str((self.home / "code").resolve())
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                proc = self.run_cli(
                    "--level", level, "--plain", cwd=cwd,
                    input_text="help me\nFix add() so 2 + 3 = 5.\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                out = proc.stdout
                self.assertIn(f"Omnivareth chat | level: {level} | repo: (none; use /repo <path>)",
                              out)
                self.assertIn("STATE needs-repo", out)
                flat = self._flat_panel_text(out)
                missing = voice.no_repo_reply([home_real, code_real], level)
                self.assertTrue(missing)
                self.assertIn(missing, flat)
                self.assertIn(voice.reply("help me", level), flat)
                self.assertIn("/repo", missing.lower())
                self.assertNotIn("running task", out)
                self.assertNotIn("planner_failed", out)
                self.assertNotIn("naroth: error:", out)
                self.assertEqual(list(self.root.rglob("naroth-runs")), [])

    def test_chat_help_command_voice_layout_all_levels_and_plain_fallback(self):
        repo = self.make_repo(name="help-layout-repo")
        titles = set()
        intros = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                proc = self.run_cli(
                    "--repo", repo, "--level", level, "--plain", cwd=self.root,
                    input_text="/help\n/\nwibble wobble\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                out = proc.stdout
                self.assertNotIn("\x1b", out)
                title, lines = voice.help_panel(level)
                titles.add(title)
                intros.add(lines[1])
                flat = self._flat_panel_text(out)
                self.assertIn(title, flat)
                self.assertGreaterEqual(flat.count(" ".join(title.split())), 2)
                for line in lines:
                    self.assertIn(" ".join(line.split()), flat)
                for command in ("/help", "/status", "/repo [PATH]", "/level [NAME]",
                                "/exit", "/quit", "Simple, Smart, Super, Ultra, MAX"):
                    self.assertIn(command, flat)
                self.assertIn(voice.reply("wibble wobble", level), flat)
        self.assertEqual(len(titles), 5)
        self.assertEqual(len(intros), 5)

    def test_chat_status_command_repo_choices_and_level_layouts(self):
        repo = self.make_repo(name="status-layout-repo")
        resolved = repo.resolve()
        titles = set()
        intros = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                proc = self.run_cli(
                    "--repo", repo, "--level", level, "--plain", cwd=self.root,
                    input_text="/status\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                out = proc.stdout
                self.assertNotIn("\x1b", out)
                title, lines = voice.status_panel(
                    level, level_name=level, repo_text=str(resolved),
                    chosen_text="explicit", state_text="ready",
                )
                titles.add(title)
                intros.add(lines[0])
                flat = self._flat_panel_text(out)
                self.assertIn(title, flat)
                for line in lines:
                    self.assertIn(" ".join(line.split()), flat)
                self.assertIn(f"level: {level}", flat)
                self.assertIn("chosen: explicit", flat)
                self.assertIn(str(resolved), out)
                self.assertNotIn("last task:", flat)
                self.assertNotIn("last goal:", flat)
        self.assertEqual(len(titles), 5)
        self.assertEqual(len(intros), 5)

        empty_cwd = self.root / "status-empty-cwd"
        empty_cwd.mkdir()
        none_proc = self.run_cli("--plain", cwd=empty_cwd, input_text="/status\n/exit\n")
        self.assertEqual(none_proc.returncode, 0, none_proc.stderr)
        none_flat = self._flat_panel_text(none_proc.stdout)
        self.assertIn("repo: (none)", none_flat)
        self.assertIn("chosen: none", none_flat)
        self.assertIn("state: needs-repo", none_flat)
        self.assertNotIn("last task:", none_flat)

        scan_cwd = self.root / "status-scan-cwd"
        scan_cwd.mkdir()
        sibling = self.make_repo(name="status-sibling-repo", base=scan_cwd)
        scan_proc = self.run_cli("--plain", cwd=scan_cwd, input_text="/status\n/exit\n")
        self.assertEqual(scan_proc.returncode, 0, scan_proc.stderr)
        scan_flat = self._flat_panel_text(scan_proc.stdout)
        self.assertIn("chosen: scan", scan_flat)
        self.assertIn(str(sibling.resolve()), scan_proc.stdout)

        remembered = self.make_repo(name="status-remembered-repo", base=self.home)
        save = self.run_cli("--repo", remembered, "--level", "Smart", "--plain",
                            cwd=self.root, input_text="/exit\n")
        self.assertEqual(save.returncode, 0, save.stderr)
        remember_proc = self.run_cli("--plain", cwd=scan_cwd, input_text="/status\n/exit\n")
        self.assertEqual(remember_proc.returncode, 0, remember_proc.stderr)
        remember_flat = self._flat_panel_text(remember_proc.stdout)
        self.assertIn("chosen: remembered", remember_flat)
        self.assertIn("level: Smart", remember_flat)
        self.assertIn(str(remembered.resolve()), remember_proc.stdout)

        override = self.run_cli(
            "--plain", cwd=repo,
            input_text=f"/repo {sibling}\n/status\n/exit\n",
        )
        self.assertEqual(override.returncode, 0, override.stderr)
        override_flat = self._flat_panel_text(override.stdout)
        self.assertIn("chosen: explicit", override_flat)
        self.assertIn(str(sibling.resolve()), override.stdout)

    def test_chat_status_command_last_task_summary_real_and_failed(self):
        repo = self.make_repo(name="status-task-repo")
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="/status\nFix add() so 2 + 3 = 5.\n/status\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("\x1b", out)
        self.assertEqual(out.count("last task:"), 1)
        flat = self._flat_panel_text(out)
        self.assertIn("last task: status=passed_unverified | tests=passed_unverified | changed=calc.py", flat)
        self.assertIn("last goal: Fix add() so 2 + 3 = 5.", flat)
        self.assertIn("chosen: scan", flat)
        self.assertIn("result: PASSED_UNVERIFIED", out)

        report = dict(
            self._sample_report(), level="MAX", status="failed",
            goal="Break add on purpose", changed_files=["calc.py", "extra.py"],
            tests={"runner": "direct-unsandboxed", "sandbox": "none",
                   "baseline": {"status": "passed_unverified"}, "after": {"status": "failed"}},
        )
        inputs = iter(["Fix add() so 2 + 3 = 5.", "/status", "/exit"])
        stream = io.StringIO()
        session = chat.ChatSession(
            repo=repo, level="MAX", plain=True, stream=stream,
            input_fn=lambda _prompt: next(inputs),
            run_task_fn=lambda _repo, **_kwargs: report,
        )
        self.assertEqual(session.run(), 0)
        failed_flat = self._flat_panel_text(stream.getvalue())
        self.assertIn("MAX STATUS", failed_flat)
        self.assertIn("chosen: explicit", failed_flat)
        self.assertIn("last task: status=failed | tests=failed | changed=calc.py, extra.py",
                      failed_flat)
        self.assertIn("last goal: Break add on purpose", failed_flat)
        self.assertNotIn("\x1b", stream.getvalue())

    def test_chat_readline_history_completion_registration_and_no_leak(self):
        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        class FakeReadline:
            def __init__(self):
                self.bindings = []
                self.completer = "OLD"
                self.delims = "OLD-DELIMS"
                self.history = ["old command"]
                self.line = ""
                self.cleared = 0

            def parse_and_bind(self, spec):
                self.bindings.append(spec)

            def set_completer(self, fn):
                self.completer = fn

            def get_completer(self):
                return self.completer

            def set_completer_delims(self, delims):
                self.delims = delims

            def get_completer_delims(self):
                return self.delims

            def clear_history(self):
                self.history = []
                self.cleared += 1

            def get_current_history_length(self):
                return len(self.history)

            def get_history_item(self, index):
                return self.history[index - 1]

            def add_history(self, item):
                self.history.append(item)

            def get_line_buffer(self):
                return self.line

        repo = self.make_repo(name="readline-history-repo")
        fake = FakeReadline()
        session = chat.ChatSession(
            repo=repo, level="Smart", stream=FakeTTY(), env={},
            input_fn=lambda _prompt: next(iter([])), readline_module=fake,
        )

        def complete_all(text):
            results = []
            for state in range(len(chat.SLASH_COMPLETIONS) + 1):
                item = fake.completer(text, state)
                if item is None:
                    break
                results.append(item)
            return results

        with mock.patch.object(chat.sys, "stdin", FakeTTY()):
            with session._readline_context():
                self.assertEqual(fake.bindings, ["tab: complete"])
                self.assertEqual(fake.delims, " \t\n")
                self.assertTrue(callable(fake.completer))
                self.assertEqual(fake.history, [])
                self.assertEqual(fake.cleared, 1)
                fake.line = "/he"
                self.assertEqual(complete_all("/he"), ["/help"])
                fake.line = "/st"
                self.assertEqual(complete_all("/st"), ["/status"])
                fake.line = "/re"
                self.assertEqual(complete_all("/re"), ["/redo", "/repo", "/repos", "/resume"])
                fake.line = "/rep"
                self.assertEqual(complete_all("/rep"), ["/repo", "/repos"])
                fake.line = "/repos"
                self.assertEqual(complete_all("/repos"), ["/repos"])
                fake.line = "/le"
                self.assertEqual(complete_all("/le"), ["/level"])
                fake.line = "/e"
                self.assertEqual(complete_all("/e"), ["/exit"])
                fake.line = "/q"
                self.assertEqual(complete_all("/q"), ["/quit"])
                fake.line = "/"
                self.assertEqual(complete_all("/"), list(chat.SLASH_COMPLETIONS))
                fake.line = "/zz"
                self.assertEqual(complete_all("/zz"), [])
                fake.line = "he"
                self.assertEqual(complete_all("he"), [])
                fake.line = "/repo "
                self.assertEqual(complete_all("/repo"), [])
                fake.history.append("/help")
                self.assertEqual(fake.get_history_item(1), "/help")
            self.assertEqual(fake.bindings, ["tab: complete", "tab: self-insert"])
            self.assertEqual(fake.completer, "OLD")
            self.assertEqual(fake.delims, "OLD-DELIMS")
            self.assertEqual(fake.history, ["old command"])
            self.assertEqual(fake.cleared, 2)

            second = chat.ChatSession(
                repo=repo, level="Smart", stream=FakeTTY(), env={},
                input_fn=lambda _prompt: "/exit", readline_module=fake,
            )
            with second._readline_context():
                self.assertEqual(fake.history, [])
                self.assertNotIn("/help", fake.history)
                fake.history.append("/status")
            self.assertEqual(fake.history, ["old command"])

            run_fake = FakeReadline()
            run_inputs = iter(["/exit"])
            runner = chat.ChatSession(
                repo=repo, level="Smart", stream=FakeTTY(), env={},
                input_fn=lambda _prompt: next(run_inputs), readline_module=run_fake,
            )
            self.assertEqual(runner.run(), 0)
            self.assertEqual(run_fake.bindings, ["tab: complete", "tab: self-insert"])
            self.assertEqual(run_fake.completer, "OLD")
            self.assertEqual(run_fake.delims, "OLD-DELIMS")
            self.assertEqual(run_fake.history, ["old command"])

    def test_chat_readline_tty_gate_plain_paths_and_missing_module(self):
        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        class TraceReadline:
            def __init__(self):
                self.calls = []

            def parse_and_bind(self, spec):
                self.calls.append(("bind", spec))

            def set_completer(self, fn):
                self.calls.append(("completer", fn))

            def get_completer(self):
                return None

            def set_completer_delims(self, delims):
                self.calls.append(("delims", delims))

            def get_completer_delims(self):
                return "old-delims"

            def clear_history(self):
                self.calls.append(("clear",))

            def get_current_history_length(self):
                return 0

            def get_history_item(self, index):
                return None

            def add_history(self, item):
                self.calls.append(("add", item))

        repo = self.make_repo(name="readline-gate-repo")

        def make_session(stream, *, plain=False, env=None, module=None, inputs=("/exit",)):
            iterator = iter(inputs)
            return chat.ChatSession(
                repo=repo, level="Smart", plain=plain, stream=stream, env=env,
                input_fn=lambda _prompt: next(iterator), readline_module=module,
            )

        trace = TraceReadline()
        enabled = make_session(FakeTTY(), env={}, module=trace)
        self.assertTrue(enabled._readline_enabled(stdin=FakeTTY()))
        self.assertFalse(enabled._readline_enabled(stdin=io.StringIO()))
        self.assertFalse(make_session(io.StringIO(), env={}, module=trace)
                         ._readline_enabled(stdin=FakeTTY()))
        self.assertFalse(make_session(FakeTTY(), plain=True, env={}, module=trace)
                         ._readline_enabled(stdin=FakeTTY()))
        self.assertFalse(make_session(FakeTTY(), env={"NO_COLOR": ""}, module=trace)
                         ._readline_enabled(stdin=FakeTTY()))
        self.assertFalse(make_session(FakeTTY(), env={"TERM": "dumb"}, module=trace)
                         ._readline_enabled(stdin=FakeTTY()))
        auto_plain = chat.ChatSession(
            repo=repo, level="Smart", stream=FakeTTY(), env={},
            input_fn=lambda _prompt: "/exit",
        )
        self.assertFalse(auto_plain._readline_enabled(stdin=FakeTTY()))

        modes = (
            ("plain", True, {}, FakeTTY()),
            ("no_color", False, {"NO_COLOR": "1"}, FakeTTY()),
            ("term_dumb", False, {"TERM": "dumb"}, FakeTTY()),
            ("non_tty", False, {}, io.StringIO()),
        )
        for label, plain, env, stream in modes:
            with self.subTest(mode=label):
                mode_trace = TraceReadline()
                session = make_session(
                    stream, plain=plain, env=env, module=mode_trace,
                    inputs=("/help", "/status", "/exit"),
                )
                with mock.patch.object(chat.sys, "stdin", FakeTTY()):
                    self.assertFalse(session._readline_enabled())
                    self.assertEqual(session.run(), 0)
                out = stream.getvalue()
                self.assertEqual(mode_trace.calls, [])
                self.assertNotIn("\x1b", out)
                flat = self._flat_panel_text(out)
                self.assertIn("COMMANDS", flat)
                self.assertIn("SESSION STATUS", flat)
                self.assertIn("chosen: explicit", flat)

        missing_plain_stream = FakeTTY()
        missing_plain_inputs = iter(["/exit"])
        missing_plain = chat.ChatSession(
            repo=repo, level="Smart", plain=True, stream=missing_plain_stream, env={},
            input_fn=lambda _prompt: next(missing_plain_inputs), readline_module=False,
        )
        with mock.patch.object(chat.sys, "stdin", FakeTTY()):
            self.assertEqual(missing_plain.run(), 0)
        self.assertNotIn("\x1b", missing_plain_stream.getvalue())
        self.assertIn("naroth: goodbye.", missing_plain_stream.getvalue())

        auto_missing = chat.ChatSession(
            repo=repo, level="Smart", stream=FakeTTY(), env={},
            input_fn=lambda _prompt: "/exit", readline_module=None,
        )
        with mock.patch("builtins.__import__", side_effect=ImportError("readline missing")):
            self.assertIsNone(auto_missing._activate_readline())

        missing_tty_stream = FakeTTY()
        missing_tty_inputs = iter(["/exit"])
        missing_tty = chat.ChatSession(
            repo=repo, level="Smart", stream=missing_tty_stream, env={},
            input_fn=lambda _prompt: next(missing_tty_inputs), readline_module=False,
        )
        with mock.patch.object(chat.sys, "stdin", FakeTTY()):
            self.assertTrue(missing_tty._readline_enabled())
            self.assertEqual(missing_tty.run(), 0)
        self.assertIn("naroth: goodbye.", missing_tty_stream.getvalue())

    def test_chat_auto_scan_direct_home_child_beats_common_folder_repo(self):
        empty_cwd = self.root / "ordering-empty-cwd"
        empty_cwd.mkdir()
        direct = self.make_repo(name="zeta-home", base=self.home)
        common = self.home / "code"
        common.mkdir()
        nested = self.make_repo(name="alpha-code", base=common)
        repos, _ = chat.scan_repos(home=self.home, cwd=empty_cwd)
        self.assertEqual(repos, [direct.resolve(), nested.resolve()])
        proc = self.run_cli(
            "--plain", cwd=empty_cwd, input_text="/repo\n/status\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        flat = self._flat_panel_text(proc.stdout)
        self.assertIn(f"repo: {direct.resolve()}", flat)
        self.assertIn(f"REPO {direct.resolve()}", flat)
        self.assertIn("chosen: scan", flat)
        self.assertNotIn(f"repo: {nested.resolve()}", flat)
        self.assertNotIn(f"REPO {nested.resolve()}", proc.stdout)

    def test_chat_auto_scan_common_folder_checks_immediate_children_only(self):
        empty_cwd = self.root / "common-depth-empty-cwd"
        empty_cwd.mkdir()
        common = self.home / "code"
        immediate = self.make_repo(name="alpha-code", base=common)
        sub = common / "sub"
        sub.mkdir()
        nested = self.make_repo(name="nested-code", base=sub)
        repos, _ = chat.scan_repos(home=self.home, cwd=empty_cwd)
        self.assertEqual(repos, [immediate.resolve()])
        self.assertNotIn(nested.resolve(), repos)
        proc = self.run_cli("--plain", cwd=empty_cwd, input_text="/repo\n/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(str(immediate.resolve()), self._flat_panel_text(proc.stdout))
        self.assertNotIn(str(nested.resolve()), proc.stdout)

        deep_home = self.root / "deep-only-home"
        (deep_home / "code" / "sub").mkdir(parents=True)
        deep = self.make_repo(name="only-nested-code", base=deep_home / "code" / "sub")
        deep_repos, deep_scanned = chat.scan_repos(home=deep_home, cwd=empty_cwd)
        self.assertEqual(deep_repos, [])
        self.assertEqual(deep_scanned, [
            str(deep_home.resolve()),
            str((deep_home / "code").resolve()),
        ])
        self.assertNotIn(str(deep.resolve()), deep_scanned)

    def test_chat_repos_lists_scanned_repos_with_current_marker_all_levels(self):
        cwd = self.root / "repos-list-cwd"
        cwd.mkdir()
        alpha = self.make_repo(name="alpha-list-repo", base=self.home)
        beta = self.make_repo(name="beta-list-repo", base=self.home)
        resolved_alpha = alpha.resolve()
        resolved_beta = beta.resolve()
        titles = set()
        intros = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                proc = self.run_cli(
                    "--level", level, "--plain", cwd=cwd,
                    input_text="/repos\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                out = proc.stdout
                self.assertNotIn("\x1b", out)
                title, lines = voice.repos_panel(
                    level, [resolved_alpha, resolved_beta], current=resolved_alpha,
                )
                titles.add(title)
                intros.add(lines[0])
                flat = self._flat_panel_text(out)
                self.assertIn(" ".join(title.split()), flat)
                for line in lines:
                    self.assertIn(" ".join(line.split()), flat)
                self.assertIn(f"1. {alpha.name}", flat)
                self.assertIn(f"2. {beta.name}", flat)
                self.assertIn(str(resolved_alpha), out)
                self.assertIn(str(resolved_beta), out)
                marker = "(CURRENT)" if level == "MAX" else "(current)"
                self.assertIn(f"1. {alpha.name} {resolved_alpha} {marker}", flat)
                self.assertIn(f"2. {beta.name} {resolved_beta}", flat)
                self.assertNotIn(f"2. {beta.name} {resolved_beta} {marker}", flat)
                if level == "MAX":
                    self.assertEqual(title, title.upper())
                    self.assertIn("MAX REPO SCAN", out)
                    self.assertIn("(CURRENT)", flat)
                else:
                    self.assertIn("(current)", flat)
        self.assertEqual(len(titles), 5)
        self.assertEqual(len(intros), 5)

    def test_chat_repo_number_selects_from_recent_repos_list(self):
        cwd = self.root / "repo-number-cwd"
        cwd.mkdir()
        alpha = self.make_repo(name="alpha-number-repo", base=self.home)
        beta = self.make_repo(name="beta-number-repo", base=self.home)
        resolved_alpha = alpha.resolve()
        resolved_beta = beta.resolve()
        state_path = self.home / ".naroth" / "state.json"
        proc = self.run_cli(
            "--plain", cwd=cwd,
            input_text="/repos\n/repo 2\n/status\n/repos\n/repo 1\n/repo\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        out = proc.stdout
        self.assertNotIn("\x1b", out)
        flat = self._flat_panel_text(out)
        self.assertIn(voice.repo_selected_reply(2, resolved_beta, "Smart"), flat)
        self.assertIn(voice.repo_selected_reply(1, resolved_alpha, "Smart"), flat)
        self.assertIn(f"repo: {resolved_beta}", out)
        self.assertIn(f"repo: {resolved_alpha}", out)
        self.assertIn(f"REPO {resolved_beta}", out)
        self.assertIn(f"REPO {resolved_alpha}", out)
        self.assertIn("STATE ready", out)
        self.assertIn(f"2. {beta.name} {resolved_beta} (current)", flat)
        self.assertIn(f"1. {alpha.name} {resolved_alpha} (current)", flat)
        self.assertIn("chosen: scan", flat)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["last_repo"], str(resolved_alpha))

    def test_chat_repo_number_errors_stale_unknown_and_no_list_in_level_voice(self):
        no_list_msgs = set()
        unknown_msgs = set()
        stale_msgs = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                home = self.root / f"errors-home-{level}"
                home.mkdir()
                cwd = self.root / f"errors-cwd-{level}"
                cwd.mkdir()
                alpha = self.make_repo(name="alpha-err-repo", base=home)
                beta = self.make_repo(name="beta-err-repo", base=home)
                resolved_alpha = alpha.resolve()
                resolved_beta = beta.resolve()
                inputs = iter([
                    "/repo 1",
                    "/repos",
                    "/repo 99",
                    "/repo 0",
                    "/repo -1",
                    "/repo 2",
                    "/status",
                    "/exit",
                ])

                def fake_input(_prompt, iterator=inputs, target=beta):
                    line = next(iterator)
                    if line == "/repo 2":
                        shutil.rmtree(target)
                    return line

                stream = io.StringIO()
                with mock.patch.object(chat, "scan_repos", wraps=chat.scan_repos) as scan:
                    session = chat.ChatSession(
                        home=home, cwd=cwd, level=level, plain=True,
                        stream=stream, input_fn=fake_input,
                    )
                    self.assertEqual(session.run(), 0)
                    self.assertEqual(scan.call_count, 2)
                out = stream.getvalue()
                self.assertNotIn("\x1b", out)
                flat = self._flat_panel_text(out)
                no_list = voice.repo_number_error(level, "no-list", "1")
                unknown_99 = voice.repo_number_error(level, "unknown", "99", count=2)
                unknown_0 = voice.repo_number_error(level, "unknown", "0", count=2)
                unknown_neg = voice.repo_number_error(level, "unknown", "-1", count=2)
                stale = voice.repo_number_error(
                    level, "stale", "2", count=2, path=str(resolved_beta),
                )
                no_list_msgs.add(no_list)
                unknown_msgs.add(unknown_99)
                stale_msgs.add(stale)
                for message in (no_list, unknown_99, unknown_0, unknown_neg, stale):
                    self.assertIn(message, flat)
                self.assertIn("1 to 2", flat.lower())
                self.assertEqual(session.repo, resolved_alpha)
                self.assertEqual(session.state, "ready")
                self.assertIn(f"repo: {resolved_alpha}", flat)
                self.assertIn("chosen: scan", flat)
                self.assertNotIn(f"REPO {resolved_beta}", out)
                if level == "MAX":
                    self.assertIn("UNKNOWN REPO NUMBER 99", out)
                    self.assertIn("IS STALE", out)
                    self.assertIn("NO /REPOS LIST YET", out)
        self.assertEqual(len(no_list_msgs), 5)
        self.assertEqual(len(unknown_msgs), 5)
        self.assertEqual(len(stale_msgs), 5)

        empty_home = self.root / "errors-empty-home"
        empty_home.mkdir()
        empty_cwd = self.root / "errors-empty-cwd"
        empty_cwd.mkdir()
        empty_inputs = iter(["/repos", "/repo 1", "/exit"])
        empty_stream = io.StringIO()
        empty_session = chat.ChatSession(
            home=empty_home, cwd=empty_cwd, level="Smart", plain=True,
            stream=empty_stream, input_fn=lambda _prompt: next(empty_inputs),
        )
        self.assertEqual(empty_session.run(), 0)
        empty_flat = self._flat_panel_text(empty_stream.getvalue())
        self.assertIn(voice.repos_panel("Smart", [], current=None)[0], empty_flat)
        self.assertIn(voice.repo_number_error("Smart", "unknown", "1", count=0),
                      empty_flat)
        self.assertIsNone(empty_session.repo)
        self.assertEqual(empty_session.state, "needs-repo")

    def test_chat_repo_path_selection_unchanged_with_repos_command(self):
        cwd = self.root / "repo-path-cwd"
        cwd.mkdir()
        self.make_repo(name="first-path-repo", base=self.home)
        spaced = self.make_repo(name="spaced path repo", base=self.home)
        resolved_spaced = spaced.resolve()
        state_path = self.home / ".naroth" / "state.json"
        proc = self.run_cli(
            "--plain", cwd=cwd,
            input_text=f"/repos\n/repo \"{spaced}\"\n/status\n/repo /does/not/exist\n/repo\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        out = proc.stdout
        self.assertNotIn("\x1b", out)
        flat = self._flat_panel_text(out)
        self.assertIn(f"repo: {resolved_spaced}", out)
        self.assertIn(f"REPO {resolved_spaced}", out)
        self.assertIn("chosen: explicit", flat)
        self.assertIn("naroth: invalid repo:", out)
        self.assertEqual(out.count(f"repo: {resolved_spaced}"), 3)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["last_repo"], str(resolved_spaced))

    def test_chat_repos_in_help_and_slash_completion(self):
        self.assertIn("/repos", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/re"), ["/redo", "/repo", "/repos", "/resume"])
        self.assertEqual(chat.slash_command_matches("/rep"), ["/repo", "/repos"])
        self.assertEqual(chat.slash_command_matches("/repos"), ["/repos"])
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                _title, lines = voice.help_panel(level)
                self.assertTrue(any("/repos" in line for line in lines))
        repo = self.make_repo(name="repos-help-repo")
        proc = self.run_cli(
            "--repo", repo, "--plain", cwd=self.root,
            input_text="/help\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("/repos", proc.stdout)

    def test_chat_launch_panel_lines_and_level_voices(self):
        repo = self.make_repo(name="launch-panel-repo")
        resolved = repo.resolve()
        branch = repo_mod.git(repo, "branch", "--show-current").decode().strip()
        titles = set()
        hints = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                proc = self.run_cli(
                    "--repo", repo, "--level", level, "--plain",
                    cwd=self.root, input_text="/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                out = proc.stdout
                self.assertNotIn("\x1b", out)
                flat = self._flat_panel_text(out)
                title, lines = voice.launch_panel(
                    level,
                    repo_text=str(resolved),
                    repo_name=repo.name,
                    git_info={"status": "git", "branch": branch, "dirty": False},
                    state_text="ready",
                    state_help="Type /help for commands, or enter a task. Ctrl+D or /exit leaves.",
                    version=theme.VERSION,
                )
                titles.add(title)
                hints.add(lines[-1])
                self.assertIn(" ".join(title.split()), flat)
                for line in lines:
                    self.assertIn(" ".join(line.split()), flat)
                self.assertIn("naroth coding CLI v" + theme.VERSION, flat)
                self.assertIn(f"level: {level}", flat)
                self.assertIn(f"repo name: {repo.name}", flat)
                self.assertIn(f"repo path: {resolved}", flat)
                self.assertIn(f"branch {branch}", flat)
                self.assertIn("clean", flat)
                self.assertIn("state: ready", flat)
                hint_lines = [
                    line for line in out.splitlines()
                    if "/repos" in line and "/level" in line and "/help" in line
                ]
                self.assertEqual(len(hint_lines), 1, out)
                self.assertIn("hint:", hint_lines[0].lower())
                self.assertLess(out.index(title), out.index(f"OMNIVARETH [{level}] > "))
                if level == "MAX":
                    self.assertIn("MAX", title)
                    self.assertNotIn("level: Max", out)
                    self.assertNotIn("level: max", out)
        self.assertEqual(len(titles), 5)
        self.assertEqual(len(hints), 5)

    def test_chat_launch_panel_no_repo_case(self):
        cwd = self.root / "launch-no-repo-cwd"
        cwd.mkdir()
        for level in levels.LEVEL_NAMES:
            _title, lines = voice.launch_panel(
                level,
                repo_text="(none; use /repo <path>)",
                repo_name=None,
                git_info={"status": "none"},
                state_text="needs-repo",
                state_help="Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or /exit leaves.",
                version=theme.VERSION,
            )
            self.assertIn("repo: no repo yet", lines)
            self.assertFalse(any(line.startswith("git:") for line in lines))
        for level in ("Smart", "MAX"):
            with self.subTest(level=level):
                proc = self.run_cli(
                    "--level", level, "--plain", cwd=cwd, input_text="/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                out = proc.stdout
                self.assertNotIn("\x1b", out)
                flat = self._flat_panel_text(out)
                self.assertIn("repo: no repo yet", flat)
                self.assertIn(
                    f"Omnivareth chat | level: {level} | repo: (none; use /repo <path>)",
                    flat,
                )
                self.assertIn("state: needs-repo", flat)
                self.assertNotIn("git: ", flat)
                hint_lines = [
                    line for line in out.splitlines()
                    if "/repos" in line and "/level" in line and "/help" in line
                ]
                self.assertEqual(len(hint_lines), 1, out)

    def test_chat_launch_panel_non_git_path_gone_and_git_failures(self):
        repo = self.make_repo(name="launch-failure-repo")
        info = chat.launch_git_status(repo)
        self.assertEqual(info["status"], "git")
        non_git = self.root / "launch-not-git-folder"
        non_git.mkdir()
        self.assertEqual(chat.launch_git_status(non_git)["status"], "not-git")

        inputs = iter(["/exit"])
        stream = io.StringIO()
        session = chat.ChatSession(
            repo=repo, level="Smart", plain=True, stream=stream,
            input_fn=lambda _prompt: next(inputs),
        )
        session.repo = non_git
        self.assertEqual(session.run(), 0)
        non_git_out = stream.getvalue()
        self.assertNotIn("Traceback", non_git_out)
        non_git_flat = self._flat_panel_text(non_git_out)
        self.assertIn("git: not a git repository", non_git_flat)
        self.assertIn(f"repo name: {non_git.name}", non_git_flat)
        self.assertIn(f"repo path: {non_git}", non_git_flat)

        gone = self.make_repo(name="launch-gone-repo")
        gone_inputs = iter(["/exit"])
        gone_stream = io.StringIO()
        gone_session = chat.ChatSession(
            repo=gone, level="Ultra", plain=True, stream=gone_stream,
            input_fn=lambda _prompt: next(gone_inputs),
        )
        shutil.rmtree(gone)
        self.assertEqual(gone_session.run(), 0)
        gone_out = gone_stream.getvalue()
        self.assertNotIn("Traceback", gone_out)
        self.assertIn("git: path is gone", self._flat_panel_text(gone_out))

        with mock.patch.object(chat.shutil, "which", return_value=None):
            self.assertEqual(chat.launch_git_status(repo)["status"], "missing-git")
            missing_inputs = iter(["/exit"])
            missing_stream = io.StringIO()
            missing_session = chat.ChatSession(
                repo=repo, level="MAX", plain=True, stream=missing_stream,
                input_fn=lambda _prompt: next(missing_inputs),
            )
            self.assertEqual(missing_session.run(), 0)
        missing_out = missing_stream.getvalue()
        self.assertNotIn("Traceback", missing_out)
        self.assertIn("git: git is not available", self._flat_panel_text(missing_out))

        with mock.patch.object(chat.subprocess, "run", side_effect=FileNotFoundError("git")):
            self.assertEqual(chat.launch_git_status(repo)["status"], "missing-git")
        with mock.patch.object(
            chat.subprocess, "run",
            side_effect=chat.subprocess.TimeoutExpired(["git"], chat.LAUNCH_GIT_TIMEOUT),
        ):
            self.assertEqual(chat.launch_git_status(repo)["status"], "unavailable")
        _title, lines = voice.launch_panel(
            "Smart", repo_text=str(repo), repo_name=repo.name,
            git_info={"status": "unavailable"}, state_text="ready",
            state_help="Type /help for commands, or enter a task. Ctrl+D or /exit leaves.",
            version=theme.VERSION,
        )
        self.assertIn("git: branch and tree unavailable", lines)

    def test_chat_launch_panel_dirty_tree_case(self):
        repo = self.make_repo(name="launch-dirty-repo")
        branch = repo_mod.git(repo, "branch", "--show-current").decode().strip()
        clean_info = chat.launch_git_status(repo)
        self.assertEqual(clean_info["status"], "git")
        self.assertEqual(clean_info["branch"], branch)
        self.assertFalse(clean_info["dirty"])
        (repo / "calc.py").write_text(
            (repo / "calc.py").read_text(encoding="utf-8") + "# local edit\n",
            encoding="utf-8",
        )
        dirty_info = chat.launch_git_status(repo)
        self.assertEqual(dirty_info["status"], "git")
        self.assertEqual(dirty_info["branch"], branch)
        self.assertTrue(dirty_info["dirty"])
        proc = self.run_cli(
            "--repo", repo, "--level", "Super", "--plain",
            cwd=self.root, input_text="/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        out = proc.stdout
        self.assertNotIn("\x1b", out)
        flat = self._flat_panel_text(out)
        self.assertIn(f"branch {branch}", flat)
        self.assertIn("tree dirty", flat)
        self.assertNotIn("tree clean", flat)
        self.assertIn(f"repo name: {repo.name}", flat)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), " M calc.py\n")


    class _FakeWriter:
        def __init__(self):
            self.chunks = []

        def write(self, text):
            self.chunks.append(str(text))

        def flush(self):
            pass

        def text(self):
            return "".join(self.chunks)

    def _collect_chat(self, repo, level, inputs, *, plain=True, env=None,
                      stream=None, run_task_fn=None, approve=None,
                      apply_patch=False, full_access=False, root=False,
                      continue_session=False, cwd=None):
        writer = self._FakeWriter()
        provided_stream = io.StringIO() if stream is None else stream
        iterator = iter(inputs)

        def fake_input(_prompt, source=iterator):
            return next(source)

        session = chat.ChatSession(
            repo=repo, level=level, allow_tests=True, plain=plain,
            stream=provided_stream, writer=writer, env=env, width=80,
            input_fn=fake_input, run_task_fn=run_task_fn, home=self.home,
            approve=approve, apply_patch=apply_patch,
            full_access=full_access, root=root, continue_session=continue_session,
            cwd=cwd,
        )
        rc = session.run()
        return rc, writer.text(), provided_stream, session

    def _apply_plan_for_diff(self, repo, edits, *, name):
        plan = self.write_plan(edits=edits, name=name)
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["apply"]["status"], "applied")
        return report

    def test_chat_usage_line_and_diff_after_real_task_with_change(self):
        repo = self.make_repo(name="b24-real-change-repo")
        resolved = repo.resolve()
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        before_calc = (repo / "calc.py").read_text(encoding="utf-8")

        def real_run(_repo, **kwargs):
            with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                return core.run_task(_repo, **kwargs)

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["Fix add() so 2 + 3 = 5.", "/diff", "/exit"],
            plain=True, run_task_fn=real_run,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "passed_unverified")
        stats = voice.usage_stats(report)
        self.assertEqual(stats["files"], 1)
        self.assertEqual(stats["added"], 1)
        self.assertEqual(stats["removed"], 1)
        self.assertEqual(stats["steps"], report["planner"]["steps"])
        self.assertEqual(stats["steps"], 1)
        self.assertEqual(stats["commands"], 2)
        usage = voice.usage_line("Smart", report)
        self.assertIn(usage, out)
        self.assertLess(out.index("TASK RESULT"), out.index(usage))
        self.assertLess(out.index("result: PASSED_UNVERIFIED"), out.index(usage))
        self.assertLess(out.index(usage), out.index(voice.diff_header("Smart")))
        self.assertIn("diff --git a/calc.py b/calc.py", out)
        self.assertIn("-    return a - b", out)
        self.assertIn("+    return a + b", out)
        self.assertNotIn("more lines not shown", out)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), before_status)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before_calc)
        run_dirs_before = sorted((repo / ".git" / "naroth-runs").iterdir())

        rc2, out2, stream2, session2 = self._collect_chat(
            repo, "MAX", ["/diff", "/exit"], plain=True,
        )
        self.assertEqual(rc2, 0)
        self.assertIsNone(session2.last_report)
        self.assertEqual(stream2.getvalue(), "")
        self.assertNotIn("\x1b", out2)
        self.assertIn(voice.diff_header("MAX"), out2)
        self.assertIn("+    return a + b", out2)
        self.assertIn("-    return a - b", out2)
        self.assertEqual(sorted((repo / ".git" / "naroth-runs").iterdir()), run_dirs_before)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), before_status)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before_calc)

    def test_chat_no_change_task_diff_and_usage_all_levels(self):
        repo = self.make_repo(name="b24-no-change-repo")
        resolved = repo.resolve()
        base = dict(self._sample_report())
        report = dict(
            base, level="Smart", status="no_patch", goal="Fix add() so 2 + 3 = 5.",
            repo=str(resolved), changed_files=[], diff="", artifacts={},
            planner={"kind": "explicit-edit-plan", "steps": 0, "attempts": 0},
            tests={"runner": "skipped", "baseline": {"status": "not_run"},
                   "after": {"status": "not_run"}},
        )
        self.assertEqual(
            voice.usage_stats(report),
            {"files": 0, "added": 0, "removed": 0, "steps": 0, "commands": 0},
        )

        def fake_run(_repo, **kwargs):
            return dict(report, level=kwargs.get("level", "Smart"))

        usages = set()
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["Fix add() so 2 + 3 = 5.", "/diff", "/exit"],
                    plain=True, run_task_fn=fake_run,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\r", out)
                usage = voice.usage_line(level, report)
                usages.add(usage)
                self.assertIn(usage, out)
                self.assertLess(out.index("TASK RESULT"), out.index(usage))
                lowered = usage.lower()
                for label in ("files changed 0", "lines added 0", "lines removed 0",
                              "steps 0", "commands run 0"):
                    self.assertIn(label, lowered)
                reply = voice.diff_no_change_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("changed nothing", reply.lower())
                if level == "MAX":
                    self.assertIn("THE LAST TASK CHANGED NOTHING", out)
        self.assertEqual(len(usages), 5)
        self.assertEqual(len(replies), 5)

    def test_chat_diff_no_task_yet_plain_voice_all_levels_and_help(self):
        repo = self.make_repo(name="b24-no-task-repo")
        resolved = repo.resolve()
        self.assertIn("/diff", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/d"), ["/diff"])
        self.assertEqual(chat.slash_command_matches("/di"), ["/diff"])
        for level in levels.LEVEL_NAMES:
            _title, lines = voice.help_panel(level)
            self.assertTrue(any("/diff" in line for line in lines))
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/diff", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertIsNone(session.last_report)
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\r", out)
                reply = voice.diff_no_task_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("no task", reply.lower())
                self.assertNotIn("diff --git", out)
                if level == "MAX":
                    self.assertIn("MAX HAS NO TASK RUN YET", out)
        self.assertEqual(len(replies), 5)
        proc = self.run_cli(
            "--repo", repo, "--plain", cwd=self.root,
            input_text="/help\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("/diff", proc.stdout)
        self.assertNotIn("\x1b", proc.stdout)
        self.assertIn(f"repo: {resolved}", proc.stdout)

    def test_chat_diff_cuts_long_diff_at_line_and_file_limits(self):
        repo = self.make_repo(name="b24-cut-diff-repo")
        resolved = repo.resolve()
        header = voice.diff_header("Smart")

        def raw_tail(out):
            self.assertIn(header, out)
            tail = out[out.index(header) + len(header):]
            lines = []
            for line in tail.splitlines():
                if line.startswith("OMNIVARETH ["):
                    break
                if line.startswith(("diff --git ", "index ", "--- ", "+++ ", "@@ ",
                                    "+", "-")):
                    lines.append(line)
            return tail, lines

        big_lines = ["diff --git a/big.py b/big.py", "--- a/big.py", "+++ b/big.py",
                     "@@ -1,250 +1,250 @@"]
        for index in range(250):
            big_lines.append(f"+line-{index:03d}")
        report = dict(
            self._sample_report(), level="Smart", repo=str(resolved),
            base_commit=self.head(repo),
            status="passed_unverified", changed_files=["big.py"], diff="\n".join(big_lines) + "\n",
            artifacts={},
            planner={"kind": "native-naroth-planner", "steps": 1, "attempts": 1},
        )

        def fake_big(_repo, **kwargs):
            return report

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["Fix add() so 2 + 3 = 5.", "/diff", "/exit"],
            plain=True, run_task_fn=fake_big,
        )
        self.assertEqual(rc, 0)
        self.assertNotIn("\x1b", out)
        usage = voice.usage_line("Smart", report)
        self.assertIn(usage, out)
        self.assertIn("lines added 250", usage)
        tail, shown = raw_tail(out)
        self.assertEqual(len(shown), chat.MAX_DIFF_LINES)
        self.assertEqual(shown[0], "diff --git a/big.py b/big.py")
        self.assertEqual(shown[-1], "+line-195")
        self.assertNotIn("+line-196", tail)
        self.assertIn(voice.diff_cut_reply("Smart"), tail)
        self.assertIn("more lines not shown", tail)

        file_lines = []
        for index in range(25):
            file_lines.extend([
                f"diff --git a/f{index:02d}.py b/f{index:02d}.py",
                f"--- a/f{index:02d}.py",
                f"+++ b/f{index:02d}.py",
                "@@ -1 +1 @@",
                f"-old{index:02d}",
                f"+new{index:02d}",
            ])
        report_files = dict(
            report, changed_files=[f"f{index:02d}.py" for index in range(25)],
            diff="\n".join(file_lines) + "\n",
        )
        self.assertLess(len(file_lines), chat.MAX_DIFF_LINES)

        def fake_files(_repo, **kwargs):
            return report_files

        rc2, out2, stream2, session2 = self._collect_chat(
            repo, "Smart", ["Fix add() so 2 + 3 = 5.", "/diff", "/exit"],
            plain=True, run_task_fn=fake_files,
        )
        self.assertEqual(rc2, 0)
        self.assertNotIn("\x1b", out2)
        tail2, shown2 = raw_tail(out2)
        self.assertEqual(len(shown2), chat.MAX_DIFF_FILES * 6)
        self.assertIn("+new19", shown2[-1])
        self.assertNotIn("+new20", tail2)
        self.assertNotIn("f20.py", tail2)
        self.assertIn(voice.diff_cut_reply("Smart"), tail2)
        self.assertIn("more lines not shown", tail2)

    def test_chat_usage_and_diff_plain_modes_match_without_control_codes(self):
        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        repo = self.make_repo(name="b24-plain-modes-repo")
        resolved = repo.resolve()
        report = dict(
            self._sample_report(), level="MAX", repo=str(resolved),
            base_commit=self.head(repo),
            status="passed_unverified", changed_files=["calc.py"], artifacts={},
            planner={"kind": "native-naroth-planner", "strategy": "example-repair",
                     "attempts": 2, "steps": 3},
            tests={"runner": "direct-unsandboxed", "sandbox": "none",
                   "baseline": {"status": "failed",
                                "command": ["python3", "-m", "unittest", "-q"]},
                   "after": {"status": "passed_unverified",
                             "command": ["python3", "-m", "unittest", "-q"]}},
        )
        self.assertEqual(voice.usage_stats(report)["commands"], 2)

        def fake_run(_repo, **kwargs):
            return dict(report, level=kwargs.get("level", "MAX"))

        modes = (
            ("non_tty", io.StringIO(), {}, False),
            ("no_color", FakeTTY(), {"NO_COLOR": "1"}, False),
            ("term_dumb", FakeTTY(), {"TERM": "dumb"}, False),
            ("plain_flag", FakeTTY(), {}, True),
        )
        outputs = {}
        for label, stream, env, plain in modes:
            with self.subTest(mode=label):
                rc, out, provided_stream, session = self._collect_chat(
                    repo, "MAX", ["Fix add() so 2 + 3 = 5.", "/diff", "/exit"],
                    plain=plain, env=env, stream=stream, run_task_fn=fake_run,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(provided_stream.getvalue(), "")
                for raw in ("\x1b", "\r", "\x07"):
                    self.assertNotIn(raw, out)
                usage = voice.usage_line("MAX", report)
                self.assertIn(usage, out)
                self.assertIn(voice.diff_header("MAX"), out)
                self.assertIn("-    return a - b", out)
                self.assertIn("+    return a + b", out)
                self.assertNotIn("more lines not shown", out)
                outputs[label] = out
        self.assertEqual(len(set(outputs.values())), 1)


    def test_chat_approve_yes_all_levels_fake_writer_scripted_input(self):
        repo = self.make_repo(name="b25-approve-yes-repo")
        resolved = repo.resolve()
        base = dict(self._sample_report(), repo=str(resolved))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"))

        questions = set()
        headers = set()
        answers = ("yes", "y", "YES", "yes", "y")
        for index, level in enumerate(levels.LEVEL_NAMES):
            with self.subTest(level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["Fix add() so 2 + 3 = 5.", answers[index], "/exit"],
                    plain=True, run_task_fn=fake_run, approve=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\r", out)
                header = voice.approve_diff_header(level)
                question = voice.approve_question(level)
                headers.add(header)
                questions.add(question)
                self.assertIn(header, out)
                self.assertIn("-    return a - b", out)
                self.assertIn("+    return a + b", out)
                self.assertIn(question, out)
                self.assertIn("y", question.lower())
                self.assertIn("yes", question.lower())
                self.assertIn("?", question)
                self.assertLess(out.index("-    return a - b"), out.index(question))
                self.assertLess(out.index(question), out.index("result: PASSED_UNVERIFIED"))
                self.assertIn(voice.usage_line(level, base), out)
                self.assertEqual(session.last_task["status"], "passed_unverified")
                self.assertEqual(session.approve, True)
                self.assertEqual(session.last_report["diff"], base["diff"])
                if level == "MAX":
                    self.assertEqual(question, question.upper())
        self.assertEqual(len(questions), 5)
        self.assertEqual(len(headers), 5)

    def test_chat_approve_no_empty_eof_cancel_fake_writer_scripted_input(self):
        repo = self.make_repo(name="b25-approve-no-repo")
        resolved = repo.resolve()
        base = dict(self._sample_report(), repo=str(resolved))
        calls = []

        def fake_run(_repo, **kwargs):
            calls.append(kwargs.get("task"))
            return dict(base, level=kwargs.get("level", "Smart"))

        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["Fix add() so 2 + 3 = 5.", "no", "/exit"],
                    plain=True, run_task_fn=fake_run, approve=True,
                )
                self.assertEqual(rc, 0)
                self.assertNotIn("\x1b", out)
                reply = voice.approve_cancel_reply(level, "declined")
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("nothing was written", out.lower())
                self.assertIn("cancelled", out.lower())
                self.assertTrue(voice.approve_question(level) in out)
                self.assertNotIn("result: PASSED_UNVERIFIED", out)
                self.assertNotIn("usage:", out.lower())
                self.assertIsNone(session.last_report)
                self.assertIsNone(session.last_task)
                self.assertEqual(calls[-1], "Fix add() so 2 + 3 = 5.")
        self.assertEqual(len(replies), 5)

        for answer, reason in (("maybe", "declined"), ("n", "declined"),
                               ("", "empty"), ("   ", "empty")):
            with self.subTest(answer=answer):
                rc, out, stream, session = self._collect_chat(
                    repo, "Smart",
                    ["Fix add() so 2 + 3 = 5.", answer, "/exit"],
                    plain=True, run_task_fn=fake_run, approve=True,
                )
                self.assertEqual(rc, 0)
                self.assertIn(voice.approve_cancel_reply("Smart", reason), out)
                self.assertIn("nothing was written", out.lower())
                self.assertNotIn("result: PASSED_UNVERIFIED", out)
                self.assertIsNone(session.last_report)

        iterator = iter(["Fix add() so 2 + 3 = 5."])
        writer = self._FakeWriter()
        stream = io.StringIO()

        def eof_input(_prompt):
            try:
                return next(iterator)
            except StopIteration as exc:
                raise EOFError from exc

        session = chat.ChatSession(
            repo=repo, level="MAX", allow_tests=True, approve=True,
            plain=True, stream=stream, writer=writer, width=80,
            input_fn=eof_input, run_task_fn=fake_run, home=self.home,
        )
        self.assertEqual(session.run(), 0)
        out = writer.text()
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.approve_cancel_reply("MAX", "eof"), out)
        self.assertIn("end of input", out.lower())
        self.assertIn("nothing was written", out.lower())
        self.assertNotIn("result: PASSED_UNVERIFIED", out)
        self.assertIsNone(session.last_report)
        self.assertIn("chat closed.", out)

    def test_chat_approve_no_edit_task_skips_prompt_fake_writer(self):
        repo = self.make_repo(name="b25-approve-noedit-repo")
        resolved = repo.resolve()
        base = dict(
            self._sample_report(), repo=str(resolved), status="no_patch",
            changed_files=[], diff="", artifacts={},
            planner={"kind": "explicit-edit-plan", "steps": 0, "attempts": 0},
            tests={"runner": "skipped", "baseline": {"status": "not_run"},
                   "after": {"status": "not_run"}},
        )

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"))

        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["Fix add() so 2 + 3 = 5.", "/exit"],
                    plain=True, run_task_fn=fake_run, approve=True,
                )
                self.assertEqual(rc, 0)
                self.assertNotIn("\x1b", out)
                self.assertNotIn(voice.approve_question(level), out)
                self.assertNotIn(voice.approve_diff_header(level), out)
                self.assertNotIn("nothing was written", out.lower())
                self.assertIn("result: NO_PATCH", out)
                self.assertIn(voice.usage_line(level, base), out)
                self.assertEqual(session.last_task["status"], "no_patch")

    def test_chat_approve_setting_saved_restored_help_status_all_levels(self):
        repo = self.make_repo(name="b25-approve-state-repo")
        resolved = repo.resolve()
        self.assertIn("/approve", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/a"), ["/approve"])
        set_replies = set()
        status_rows_on = set()
        status_rows_off = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["/status", "/approve on", "/help", "/status",
                     "/approve maybe", "/approve", "/approve off",
                     "/help", "/status", "/exit"],
                    plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                flat = self._flat_panel_text(out)
                on_reply = voice.approve_set_reply(level, True)
                off_reply = voice.approve_set_reply(level, False)
                set_replies.update((on_reply, off_reply))
                self.assertIn(on_reply, out)
                self.assertIn(off_reply, out)
                self.assertIn(voice.approve_usage_reply(level), flat)
                self.assertIn(voice.approve_status_reply(level, True), flat)
                self.assertIn("approval: on", flat.lower())
                self.assertIn("approval: off", flat.lower())
                _title_on, help_on = voice.help_panel(level, approve=True)
                _title_off, help_off = voice.help_panel(level, approve=False)
                for line in help_on:
                    self.assertIn(" ".join(line.split()), flat)
                for line in help_off:
                    self.assertIn(" ".join(line.split()), flat)
                _st_title, st_on = voice.status_panel(
                    level, level_name=level, repo_text=str(resolved),
                    chosen_text="explicit", state_text="ready", approve=True,
                )
                _st_title2, st_off = voice.status_panel(
                    level, level_name=level, repo_text=str(resolved),
                    chosen_text="explicit", state_text="ready", approve=False,
                )
                on_rows = [line for line in st_on if "approval" in line.lower()]
                off_rows = [line for line in st_off if "approval" in line.lower()]
                self.assertEqual(len(on_rows), 1)
                self.assertEqual(len(off_rows), 1)
                status_rows_on.add(on_rows[0].lower())
                status_rows_off.add(off_rows[0].lower())
                for line in on_rows + off_rows:
                    self.assertIn(" ".join(line.split()), flat)
        self.assertEqual(len(set_replies), 10)
        self.assertEqual(len(status_rows_on), 5)
        self.assertEqual(len(status_rows_off), 5)

        state_path = self.home / ".naroth" / "state.json"
        first = self.run_cli(
            "--repo", repo, "--level", "Ultra", "--plain", cwd=self.root,
            input_text="/approve on\n/exit\n",
        )
        self.assertEqual(first.returncode, 0, first.stderr)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state.get("level"), "Ultra")
        self.assertIs(state.get("approve"), True)
        self.assertIs(state.get("approval"), True)
        self.assertEqual(chat.load_user_state(self.home).get("approve"), True)

        restored = self.run_cli(
            "--repo", repo, "--plain", cwd=self.root,
            input_text="/status\n/help\n/exit\n",
        )
        self.assertEqual(restored.returncode, 0, restored.stderr)
        restored_flat = self._flat_panel_text(restored.stdout)
        self.assertIn("level: Ultra", restored_flat)
        self.assertIn("approval: on", restored_flat.lower())
        self.assertIn("/approve on or /approve off", restored_flat)
        session = chat.ChatSession(repo=repo, home=self.home, plain=True,
                                   stream=io.StringIO())
        self.assertEqual(session.approve, True)
        self.assertTrue(session.approval)

        turned_off = self.run_cli(
            "--repo", repo, "--plain", cwd=self.root,
            input_text="/approve off\n/status\n/exit\n",
        )
        self.assertEqual(turned_off.returncode, 0, turned_off.stderr)
        self.assertIn("approval: off", self._flat_panel_text(turned_off.stdout).lower())
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertIs(state.get("approve"), False)
        self.assertIs(state.get("approval"), False)
        self.assertEqual(chat.load_user_state(self.home).get("approve"), False)
        restored_off = self.run_cli(
            "--repo", repo, "--plain", cwd=self.root,
            input_text="/status\n/exit\n",
        )
        self.assertEqual(restored_off.returncode, 0, restored_off.stderr)
        self.assertIn("approval: off", self._flat_panel_text(restored_off.stdout).lower())

    def test_chat_approve_plain_modes_and_noninteractive_stream(self):
        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        repo = self.make_repo(name="b25-approve-plain-repo")
        resolved = repo.resolve()
        base = dict(self._sample_report(), repo=str(resolved))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"))

        modes = (
            ("non_tty", io.StringIO(), {}, False),
            ("no_color", FakeTTY(), {"NO_COLOR": "1"}, False),
            ("term_dumb", FakeTTY(), {"TERM": "dumb"}, False),
            ("plain_flag", FakeTTY(), {}, True),
        )
        outputs = {}
        for label, stream, env, plain in modes:
            with self.subTest(mode=label):
                rc, out, provided_stream, session = self._collect_chat(
                    repo, "Smart",
                    ["Fix add() so 2 + 3 = 5.", "y", "/exit"],
                    plain=plain, env=env, stream=stream,
                    run_task_fn=fake_run, approve=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(provided_stream.getvalue(), "")
                for raw in ("\x1b", "\r", "\x07"):
                    self.assertNotIn(raw, out)
                self.assertIn(voice.approve_diff_header("Smart"), out)
                self.assertIn(voice.approve_question("Smart"), out)
                self.assertIn("+    return a + b", out)
                self.assertIn("result: PASSED_UNVERIFIED", out)
                outputs[label] = out
        self.assertEqual(len(set(outputs.values())), 1)

        class BlockingStdin:
            def isatty(self):
                return False

            def fileno(self):
                raise OSError("no file descriptor")

            def readline(self):
                raise AssertionError("non-interactive approval prompt must not read")

        writer = self._FakeWriter()
        stream = io.StringIO()
        session = chat.ChatSession(
            repo=repo, level="Ultra", allow_tests=True, approve=True,
            plain=True, stream=stream, writer=writer, width=80,
            input_fn=None, run_task_fn=fake_run, home=self.home,
        )
        with mock.patch.object(chat.sys, "stdin", BlockingStdin()):
            session._run_task("Fix add() so 2 + 3 = 5.")
        out = writer.text()
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.approve_diff_header("Ultra"), out)
        self.assertIn(voice.approve_question("Ultra"), out)
        self.assertIn(voice.approve_cancel_reply("Ultra", "noninteractive"), out)
        self.assertIn("non-interactive", out.lower())
        self.assertIn("nothing was written", out.lower())
        self.assertNotIn("result: PASSED_UNVERIFIED", out)
        self.assertIsNone(session.last_report)

    def test_chat_approve_proposed_diff_cut_same_limits_as_diff(self):
        repo = self.make_repo(name="b25-approve-cut-repo")
        resolved = repo.resolve()
        big_lines = ["diff --git a/big.py b/big.py", "--- a/big.py", "+++ b/big.py",
                     "@@ -1,250 +1,250 @@"]
        for index in range(250):
            big_lines.append(f"+line-{index:03d}")
        report = dict(
            self._sample_report(), level="Smart", repo=str(resolved),
            changed_files=["big.py"], diff="\n".join(big_lines) + "\n",
            artifacts={},
        )

        def fake_big(_repo, **kwargs):
            return report

        rc, out, stream, session = self._collect_chat(
            repo, "Smart",
            ["Fix add() so 2 + 3 = 5.", "no", "/exit"],
            plain=True, run_task_fn=fake_big, approve=True,
        )
        self.assertEqual(rc, 0)
        header = voice.approve_diff_header("Smart")
        question = voice.approve_question("Smart")
        self.assertIn(header, out)
        self.assertIn(question, out)
        tail = out[out.index(header) + len(header):out.index(question)]
        shown = [line for line in tail.splitlines()
                 if line.startswith(("diff --git ", "index ", "--- ", "+++ ", "@@ ",
                                     "+", "-"))]
        self.assertEqual(len(shown), chat.MAX_DIFF_LINES)
        self.assertEqual(shown[-1], "+line-195")
        self.assertNotIn("+line-196", tail)
        self.assertIn(voice.diff_cut_reply("Smart"), tail)
        self.assertIn(voice.approve_cancel_reply("Smart", "declined"), out)
        self.assertNotIn("result: PASSED_UNVERIFIED", out)

        file_lines = []
        for index in range(25):
            file_lines.extend([
                f"diff --git a/f{index:02d}.py b/f{index:02d}.py",
                f"--- a/f{index:02d}.py",
                f"+++ b/f{index:02d}.py",
                "@@ -1 +1 @@",
                f"-old{index:02d}",
                f"+new{index:02d}",
            ])
        report_files = dict(
            report, changed_files=[f"f{index:02d}.py" for index in range(25)],
            diff="\n".join(file_lines) + "\n",
        )

        def fake_files(_repo, **kwargs):
            return report_files

        rc2, out2, stream2, session2 = self._collect_chat(
            repo, "Smart",
            ["Fix add() so 2 + 3 = 5.", "no", "/exit"],
            plain=True, run_task_fn=fake_files, approve=True,
        )
        self.assertEqual(rc2, 0)
        self.assertIn(voice.approve_diff_header("Smart"), out2)
        self.assertIn(voice.approve_question("Smart"), out2)
        tail2 = out2[out2.index(voice.approve_diff_header("Smart")) + len(voice.approve_diff_header("Smart")):
                  out2.index(voice.approve_question("Smart"))]
        shown2 = [line for line in tail2.splitlines()
                  if line.startswith(("diff --git ", "index ", "--- ", "+++ ", "@@ ",
                                      "+", "-"))]
        self.assertEqual(len(shown2), chat.MAX_DIFF_FILES * 6)
        self.assertNotIn("f20.py", tail2)
        self.assertIn(voice.diff_cut_reply("Smart"), tail2)
        self.assertNotIn("result: PASSED_UNVERIFIED", out2)

    def test_chat_approve_real_task_cancelled_writes_nothing_and_yes_continues(self):
        def real_run(_repo, **kwargs):
            with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                return core.run_task(_repo, **kwargs)

        repo = self.make_repo(name="b25-approve-real-cancel-repo")
        resolved = repo.resolve()
        before_head = self.head(repo)
        before_calc = (repo / "calc.py").read_text(encoding="utf-8")
        rc, out, stream, session = self._collect_chat(
            repo, "Smart",
            ["/approve on", "Fix add() so 2 + 3 = 5.", "no", "/exit"],
            plain=True, run_task_fn=real_run,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.approve_diff_header("Smart"), out)
        self.assertIn("diff --git a/calc.py b/calc.py", out)
        self.assertIn("-    return a - b", out)
        self.assertIn("+    return a + b", out)
        self.assertIn(voice.approve_question("Smart"), out)
        self.assertIn(voice.approve_cancel_reply("Smart", "declined"), out)
        self.assertNotIn("result: PASSED_UNVERIFIED", out)
        self.assertIsNone(session.last_report)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before_calc)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

        eof_proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="/approve on\nFix add() so 2 + 3 = 5.\n",
            timeout=60,
        )
        self.assertEqual(eof_proc.returncode, 0, eof_proc.stderr)
        self.assertNotIn("Traceback", eof_proc.stderr)
        self.assertIn("end of input", eof_proc.stdout.lower())
        self.assertIn("nothing was written", eof_proc.stdout.lower())
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before_calc)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

        yes_repo = self.make_repo(name="b25-approve-real-yes-repo")
        yes_resolved = yes_repo.resolve()
        yes_before_calc = (yes_repo / "calc.py").read_text(encoding="utf-8")
        rc2, out2, stream2, session2 = self._collect_chat(
            yes_repo, "Smart",
            ["/approve on", "Fix add() so 2 + 3 = 5.", "yes", "/exit"],
            plain=True, run_task_fn=real_run,
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(stream2.getvalue(), "")
        self.assertIn(voice.approve_question("Smart"), out2)
        self.assertIn("result: PASSED_UNVERIFIED", out2)
        report = self.latest_report(yes_repo)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertIn("return a + b", report["diff"])
        work_copy = Path(report["work_copy"])
        self.assertIn("return a + b", (work_copy / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual((yes_repo / "calc.py").read_text(encoding="utf-8"), yes_before_calc)
        self.assertEqual(repo_mod.git(yes_repo, "status", "--porcelain").decode(), "")
        self.assertEqual(session2.last_task["status"], "passed_unverified")
        self.assertEqual(session2.last_report["repo"], str(yes_resolved))

        apply_repo = self.make_repo(name="b25-approve-real-apply-repo")
        rc3, out3, stream3, session3 = self._collect_chat(
            apply_repo, "Smart",
            ["/approve on", "Fix add() so 2 + 3 = 5.", "no", "/exit"],
            plain=True, run_task_fn=real_run, approve=None,
        )
        self.assertEqual(rc3, 0)
        self.assertNotIn("result: PASSED_UNVERIFIED", out3)
        self.assertFalse((apply_repo / ".git" / "naroth-runs").exists())
        self.assertEqual((apply_repo / "calc.py").read_text(encoding="utf-8"),
                         "def add(a, b):\n    return a - b\n")


    def test_chat_compact_folds_older_turns_all_levels_session_and_repo_unchanged(self):
        repo = self.make_repo(name="b26-compact-fold-repo")
        resolved = repo.resolve()
        (repo / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (repo / "note.txt").write_text("staged note\n", encoding="utf-8")
        repo_mod.git(repo, "add", "note.txt")
        before_head = self.head(repo)
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        before_diff = repo_mod.git(repo, "diff").decode()
        before_cached = repo_mod.git(repo, "diff", "--cached").decode()
        before_calc = (repo / "calc.py").read_text(encoding="utf-8")
        before_note = (repo / "note.txt").read_text(encoding="utf-8")
        before_files = sorted(path.name for path in repo.iterdir())
        session_path = chat.user_session_path(self.home)
        self.assertEqual(session_path, self.home / ".naroth" / "session.json")
        self.assertEqual(session_path, chat.session_path(self.home))
        self.assertIn("/compact", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/c"), ["/clear", "/compact"])
        base = dict(self._sample_report(), repo=str(resolved))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        fold_replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                tasks = [f"Fix add() in calc.py item{i} so 2 + 3 = 5."
                         for i in range(chat.TURN_BUDGET + 2)]
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    tasks + ["/compact", "/status", "/help", "/exit"],
                    plain=True, run_task_fn=fake_run,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\r", out)
                self.assertEqual(session.folded, 2)
                self.assertEqual(session.folded_count, 2)
                self.assertEqual(session.kept, 6)
                self.assertEqual(session.kept_count, 6)
                self.assertEqual(session.context_counts, (2, 6))
                self.assertEqual(len(session.turns), 6)
                reply = voice.compact_reply(level, 2, 6)
                fold_replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("context: 2 folded, 6 kept", out)
                self.assertIn(voice.context_line(2, 6), out)
                self.assertIn("turn budget target", out.lower())
                self.assertIn("6", out)
                summary = voice.compact_summary_line(2, 2, 2, 0, "passed_unverified")
                self.assertEqual(session.summary, summary)
                self.assertIn(summary, out)
                self.assertIn("folded 2 turns", summary)
                if level == "MAX":
                    self.assertEqual(reply, reply.upper())

                flat = self._flat_panel_text(out)
                _title, help_lines = voice.help_panel(level)
                self.assertTrue(any("/compact" in line.lower() for line in help_lines))
                for line in help_lines:
                    self.assertIn(" ".join(line.split()), flat)
                _st_title, status_lines = voice.status_panel(
                    level, level_name=level, repo_text=str(resolved),
                    chosen_text="explicit", state_text="ready", kept=6, folded=2,
                )
                status_context = [line for line in status_lines
                                  if line.strip().startswith("context:")]
                self.assertEqual(len(status_context), 1)
                self.assertIn(" ".join(status_context[0].split()), flat)

                self.assertTrue(session_path.is_file())
                self.assertEqual(session_path.stat().st_mode & 0o777, 0o600)
                raw = session_path.read_text(encoding="utf-8")
                saved = json.loads(raw)
                self.assertEqual(saved["folded"], 2)
                self.assertEqual(saved["kept"], 6)
                self.assertEqual(len(saved["turns"]), 6)
                self.assertIn("Summary: folded 2 turns", saved["summary"])
                self.assertIn("item2", raw)
                self.assertIn("item7", raw)
                self.assertNotIn("item0", raw)
                self.assertNotIn("item1", raw)

                self.assertEqual(self.head(repo), before_head)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(),
                                 before_status)
                self.assertEqual(repo_mod.git(repo, "diff").decode(), before_diff)
                self.assertEqual(repo_mod.git(repo, "diff", "--cached").decode(),
                                 before_cached)
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before_calc)
                self.assertEqual((repo / "note.txt").read_text(encoding="utf-8"), before_note)
                self.assertEqual(sorted(path.name for path in repo.iterdir()), before_files)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
        self.assertEqual(len(fold_replies), 5)

    def test_chat_compact_nothing_to_fold_voice_and_change_nothing_all_levels(self):
        repo = self.make_repo(name="b26-compact-nothing-repo")
        resolved = repo.resolve()
        session_path = chat.user_session_path(self.home)
        base = dict(self._sample_report(), repo=str(resolved))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                tasks = [f"Fix add() in calc.py item{i} so 2 + 3 = 5."
                         for i in range(3)]
                rc, out, stream, session = self._collect_chat(
                    repo, level, tasks + ["/exit"], plain=True,
                    run_task_fn=fake_run,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(session.folded, 0)
                self.assertEqual(len(session.turns), 3)
                before_bytes = session_path.read_bytes()
                before_mtime = session_path.stat().st_mtime_ns
                rc2, out2, stream2, session2 = self._collect_chat(
                    repo, level, ["/compact", "/status", "/exit"],
                    plain=True, run_task_fn=fake_run, continue_session=True,
                )
                self.assertEqual(rc2, 0)
                self.assertEqual(stream2.getvalue(), "")
                self.assertNotIn("\x1b", out2)
                reply = voice.compact_nothing_reply(level, 3)
                replies.add(reply)
                self.assertIn(reply, out2)
                self.assertIn("nothing to fold", out2.lower())
                self.assertEqual(session2.folded, 0)
                self.assertEqual(len(session2.turns), 3)
                self.assertEqual(session2.summary, "")
                self.assertNotIn("Summary:", out2)
                self.assertIn("context: 0 folded, 3 kept", out2)
                self.assertEqual(session_path.read_bytes(), before_bytes)
                self.assertEqual(session_path.stat().st_mtime_ns, before_mtime)
        self.assertEqual(len(replies), 5)

        fresh_home = self.root / "b26-fresh-home"
        fresh_home.mkdir()
        writer = self._FakeWriter()
        stream = io.StringIO()
        inputs = iter(["/compact", "/exit"])
        fresh = chat.ChatSession(
            repo=repo, level="Smart", plain=True, stream=stream, writer=writer,
            width=80, home=fresh_home, input_fn=lambda _prompt: next(inputs),
        )
        self.assertEqual(fresh.run(), 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", writer.text())
        self.assertIn(voice.compact_nothing_reply("Smart", 0), writer.text())
        self.assertFalse(chat.user_session_path(fresh_home).exists())

    def test_chat_compact_relaunch_keeps_compacted_counts_and_drops_context(self):
        repo = self.make_repo(name="b26-compact-relaunch-repo")
        resolved = repo.resolve()
        session_path = chat.user_session_path(self.home)
        base = dict(self._sample_report(), repo=str(resolved))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        tasks = [f"Fix add() in calc.py item{i} so 2 + 3 = 5."
                 for i in range(chat.TURN_BUDGET + 2)]
        rc, out, _stream, session = self._collect_chat(
            repo, "Smart",
            tasks + ["/compact", "note alpha", "note beta", "/compact",
                     "/status", "/exit"],
            plain=True, run_task_fn=fake_run,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(session.folded, 4)
        self.assertEqual(len(session.turns), 6)
        self.assertIn("context: 4 folded, 6 kept", out)
        self.assertIn("Summary: folded 2 turns", session.summary)
        self.assertIn("total 4", session.summary)
        raw = session_path.read_text(encoding="utf-8")
        for dropped in tasks[:4]:
            self.assertNotIn(dropped, raw)
        for kept in tasks[4:]:
            self.assertIn(kept, raw)
        self.assertIn("note alpha", raw)
        self.assertIn("note beta", raw)
        kept_texts = [turn["text"] for turn in session.turns]
        kept_replies = [turn["reply"] for turn in session.turns]
        self.assertEqual(kept_texts, tasks[4:] + ["note alpha", "note beta"])
        compacted_bytes = session_path.read_bytes()

        rc2, out2, _stream2, session2 = self._collect_chat(
            repo, "Smart", ["/status", "/help", "/exit"],
            plain=True, run_task_fn=fake_run,
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(session2.folded, 0)
        self.assertEqual(session2.turns, [])
        self.assertEqual(session2.summary, "")
        self.assertIn("context: 0 folded, 0 kept", out2)
        self.assertNotIn("Summary:", out2)
        self.assertIn("/compact", out2.lower())
        for old in tasks + ["note alpha", "note beta"]:
            self.assertNotIn(old, out2)
        self.assertEqual(session_path.read_bytes(), compacted_bytes)

        rc3, out3, _stream3, session3 = self._collect_chat(
            None, None, ["/status", "/exit"], plain=True,
            continue_session=1, cwd=self.root,
        )
        self.assertEqual(rc3, 0)
        self.assertEqual(session3.folded, 0)
        self.assertEqual(session3.summary, "")
        self.assertIn("history: 6 turn(s)", self._flat_panel_text(out3))
        self.assertEqual([turn["text"] for turn in session3.turns], kept_texts)
        self.assertEqual([turn["reply"] for turn in session3.turns], kept_replies)
        self.assertEqual(session_path.read_bytes(), compacted_bytes)

    def test_chat_compact_help_status_and_completion_all_levels(self):
        repo = self.make_repo(name="b26-compact-help-repo")
        resolved = repo.resolve()
        session_path = chat.user_session_path(self.home)
        self.assertIn("/compact", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/c"), ["/clear", "/compact"])
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/help", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                flat = self._flat_panel_text(out)
                _title, help_lines = voice.help_panel(level)
                self.assertTrue(any("/compact" in line.lower() for line in help_lines))
                self.assertIn("/compact", flat.lower())
                for line in help_lines:
                    self.assertIn(" ".join(line.split()), flat)
                self.assertIn("context: 0 folded, 0 kept", flat)
                _st_title, status_lines = voice.status_panel(
                    level, level_name=level, repo_text=str(resolved),
                    chosen_text="explicit", state_text="ready",
                )
                context_rows = [line for line in status_lines
                                if line.strip().startswith("context:")]
                self.assertEqual(len(context_rows), 1)
                self.assertIn(" ".join(context_rows[0].split()), flat)
                self.assertEqual(session.folded, 0)
                self.assertEqual(len(session.turns), 0)
                self.assertFalse(session_path.exists())

    def test_chat_compact_never_touches_repo_or_target_files(self):
        repo = self.make_repo(name="b26-compact-repo-unchanged")
        (repo / "calc.py").write_text(
            "def add(a, b):\n    return a + b  # local dirty edit\n", encoding="utf-8"
        )
        (repo / "scratch.txt").write_text("untracked scratch\n", encoding="utf-8")
        before_head = self.head(repo)
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        before_diff = repo_mod.git(repo, "diff").decode()
        before_cached = repo_mod.git(repo, "diff", "--cached").decode()
        before_contents = {
            name: (repo / name).read_text(encoding="utf-8")
            for name in ("calc.py", "test_calc.py", ".naroth.json", "scratch.txt")
        }
        before_files = sorted(path.name for path in repo.iterdir())
        session_path = chat.user_session_path(self.home)
        if session_path.exists():
            session_path.unlink()
        notes = [f"note-{index}" for index in range(chat.TURN_BUDGET + 2)]
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", notes + ["/compact", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\r", out)
        self.assertEqual(session.folded, 2)
        self.assertEqual(len(session.turns), 6)
        self.assertIn("context: 2 folded, 6 kept", out)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(),
                         before_status)
        self.assertEqual(repo_mod.git(repo, "diff").decode(), before_diff)
        self.assertEqual(repo_mod.git(repo, "diff", "--cached").decode(),
                         before_cached)
        for name, content in before_contents.items():
            self.assertEqual((repo / name).read_text(encoding="utf-8"), content)
        self.assertEqual(sorted(path.name for path in repo.iterdir()), before_files)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())


    def test_chat_new_resets_turns_and_folded_status_help_all_levels_repo_unchanged(self):
        repo = self.make_repo(name="b27-new-reset-repo")
        resolved = repo.resolve()
        (repo / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (repo / "note.txt").write_text("staged note\n", encoding="utf-8")
        repo_mod.git(repo, "add", "note.txt")
        before_head = self.head(repo)
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        before_diff = repo_mod.git(repo, "diff").decode()
        before_cached = repo_mod.git(repo, "diff", "--cached").decode()
        before_contents = {
            name: (repo / name).read_text(encoding="utf-8")
            for name in ("calc.py", "test_calc.py", ".naroth.json", "note.txt")
        }
        before_files = sorted(path.name for path in repo.iterdir())
        session_path = chat.user_session_path(self.home)
        self.assertIn("/new", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/n"), ["/new"])
        base = dict(self._sample_report(), repo=str(resolved))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                tasks = [f"Fix add() in calc.py item{i} so 2 + 3 = 5."
                         for i in range(chat.TURN_BUDGET + 2)]
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    tasks + ["/compact", "/new", "/status", "/help", "/exit"],
                    plain=True, run_task_fn=fake_run,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\r", out)
                reply = voice.new_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("context: 2 folded, 6 kept", out)
                self.assertIn("context: 0 folded, 0 kept", out)
                self.assertLess(out.index("context: 2 folded, 6 kept"),
                                out.index("context: 0 folded, 0 kept"))
                if level == "MAX":
                    self.assertEqual(reply, "fresh board. same tools. go.")

                self.assertEqual(session.level, level)
                self.assertEqual(session.repo, resolved)
                self.assertEqual(session.repo_source, "explicit")
                self.assertEqual(session.folded, 0)
                self.assertEqual(session.folded_count, 0)
                self.assertEqual(session.kept, 0)
                self.assertEqual(session.kept_count, 0)
                self.assertEqual(session.context_counts, (0, 0))
                self.assertEqual(session.turns, [])
                self.assertEqual(session.summary, "")
                self.assertEqual(session.folded_tasks, 0)
                self.assertEqual(session.folded_chat, 0)
                self.assertEqual(session.last_folded_status, "")
                self.assertIsNone(session.last_task)
                self.assertIsNone(session.last_report)

                flat = self._flat_panel_text(out)
                self.assertIn(f"level: {level}", flat)
                self.assertIn("context: 0 folded, 0 kept", flat)
                _title, help_lines = voice.help_panel(level)
                self.assertTrue(any("/new" in line for line in help_lines))
                for line in help_lines:
                    self.assertIn(" ".join(line.split()), flat)

                self.assertTrue(session_path.is_file())
                raw = session_path.read_text(encoding="utf-8")
                saved = json.loads(raw)
                self.assertEqual(saved["turns"], [])
                self.assertEqual(saved["kept"], 0)
                self.assertEqual(saved["folded"], 0)
                self.assertEqual(saved["folded_tasks"], 0)
                self.assertEqual(saved["folded_chat"], 0)
                self.assertEqual(saved["summary"], "")
                self.assertEqual(saved["last_folded_status"], "")
                self.assertNotIn("item0", raw)
                self.assertNotIn("item7", raw)
                self.assertEqual(json.loads((self.home / ".naroth" / "state.json")
                                           .read_text(encoding="utf-8"))["level"], level)

                self.assertEqual(self.head(repo), before_head)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(),
                                 before_status)
                self.assertEqual(repo_mod.git(repo, "diff").decode(), before_diff)
                self.assertEqual(repo_mod.git(repo, "diff", "--cached").decode(),
                                 before_cached)
                for name, content in before_contents.items():
                    self.assertEqual((repo / name).read_text(encoding="utf-8"), content)
                self.assertEqual(sorted(path.name for path in repo.iterdir()), before_files)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
        self.assertEqual(len(replies), 5)

    def test_chat_new_when_empty_all_levels_says_so_and_changes_nothing(self):
        repo = self.make_repo(name="b27-new-empty-repo")
        resolved = repo.resolve()
        session_path = chat.user_session_path(self.home)
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/new", "/status", "/help", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.new_nothing_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("no conversation yet", out.lower())
                self.assertIn("nothing to clear", out.lower())
                self.assertEqual(session.level, level)
                self.assertEqual(session.repo, resolved)
                self.assertEqual(session.folded, 0)
                self.assertEqual(session.turns, [])
                self.assertEqual(session.summary, "")
                flat = self._flat_panel_text(out)
                self.assertIn("context: 0 folded, 0 kept", flat)
                self.assertIn(f"level: {level}", flat)
                self.assertFalse(session_path.exists())
        self.assertEqual(len(replies), 5)

        empty_state = {"turns": [], "folded": 0, "summary": "",
                       "folded_tasks": 0, "folded_chat": 0,
                       "last_folded_status": ""}
        chat.save_user_session(empty_state, self.home)
        before_bytes = session_path.read_bytes()
        before_mtime = session_path.stat().st_mtime_ns
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["/new", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.new_nothing_reply("Smart"), out)
        self.assertEqual(session.folded, 0)
        self.assertEqual(session.turns, [])
        self.assertEqual(session_path.read_bytes(), before_bytes)
        self.assertEqual(session_path.stat().st_mtime_ns, before_mtime)

    def test_chat_new_relaunch_starts_empty_and_does_not_replay_old_turns(self):
        repo = self.make_repo(name="b27-new-relaunch-repo")
        resolved = repo.resolve()
        session_path = chat.user_session_path(self.home)
        base = dict(self._sample_report(), repo=str(resolved))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        tasks = [f"Fix add() in calc.py item{i} so 2 + 3 = 5."
                 for i in range(chat.TURN_BUDGET + 2)]
        rc, out, _stream, session = self._collect_chat(
            repo, "Ultra", tasks + ["/compact", "/new", "/exit"],
            plain=True, run_task_fn=fake_run,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(session.level, "Ultra")
        self.assertEqual(session.repo, resolved)
        self.assertEqual(session.folded, 0)
        self.assertEqual(session.turns, [])
        self.assertIn(voice.new_reply("Ultra"), out)
        raw = session_path.read_text(encoding="utf-8")
        saved = json.loads(raw)
        self.assertEqual(saved["turns"], [])
        self.assertEqual(saved["folded"], 0)
        self.assertEqual(saved["kept"], 0)
        self.assertEqual(saved["summary"], "")
        for old in tasks:
            self.assertNotIn(old, raw)
        compacted_empty_bytes = session_path.read_bytes()
        compacted_empty_mtime = session_path.stat().st_mtime_ns

        rc2, out2, _stream2, session2 = self._collect_chat(
            repo, None, ["/status", "/help", "/new", "/exit"], plain=True,
            run_task_fn=fake_run,
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(session2.level, "Ultra")
        self.assertEqual(session2.repo, resolved)
        self.assertEqual(session2.folded, 0)
        self.assertEqual(session2.turns, [])
        self.assertEqual(session2.summary, "")
        flat2 = self._flat_panel_text(out2)
        self.assertIn("level: Ultra", flat2)
        self.assertIn("context: 0 folded, 0 kept", flat2)
        self.assertIn("/new", flat2.lower())
        self.assertIn(voice.new_nothing_reply("Ultra"), out2)
        self.assertNotIn("Summary:", out2)
        for old in tasks:
            self.assertNotIn(old, out2)
        self.assertEqual(session_path.read_bytes(), compacted_empty_bytes)
        self.assertEqual(session_path.stat().st_mtime_ns, compacted_empty_mtime)

        if session_path.exists():
            session_path.unlink()
        notes = [f"note-{index}" for index in range(3)]
        rc3, out3, _stream3, session3 = self._collect_chat(
            repo, "Smart", notes + ["/new", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc3, 0)
        self.assertIn(voice.new_reply("Smart"), out3)
        self.assertEqual(session3.folded, 0)
        self.assertEqual(session3.turns, [])
        saved3 = json.loads(session_path.read_text(encoding="utf-8"))
        self.assertEqual(saved3["turns"], [])
        self.assertEqual(saved3["folded"], 0)
        self.assertEqual(saved3["kept"], 0)
        for old in notes:
            self.assertNotIn(old, session_path.read_text(encoding="utf-8"))

    def test_chat_new_preserves_level_and_auto_scanned_repo_without_rescan(self):
        repo = self.make_repo(name="b27-auto-new-repo", base=self.home / "code")
        resolved = repo.resolve()
        empty_cwd = self.root / "b27-auto-new-cwd"
        empty_cwd.mkdir()
        inputs = iter(["hello board one", "hello board two", "/new", "/status",
                       "/help", "/exit"])
        prompts = []

        def fake_input(prompt):
            prompts.append(prompt)
            return next(inputs)

        writer = self._FakeWriter()
        stream = io.StringIO()
        session = chat.ChatSession(
            repo=None, level="Ultra", plain=True, stream=stream, writer=writer,
            width=80, home=self.home, cwd=empty_cwd, input_fn=fake_input,
        )
        self.assertEqual(session.repo, resolved)
        self.assertEqual(session.repo_source, "auto")
        before_repo = session.repo
        before_source = session.repo_source
        before_choice = session.repo_choice
        before_candidates = list(session.repo_candidates)
        before_scanned = list(session.scanned_locations)
        state_path = self.home / ".naroth" / "state.json"
        state_before = state_path.read_bytes()
        with mock.patch.object(chat, "scan_repos",
                               side_effect=AssertionError("/new must not rescan repos")):
            self.assertEqual(session.run(), 0)
        out = writer.text()
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertEqual(session.repo, before_repo)
        self.assertEqual(session.repo_source, before_source)
        self.assertEqual(session.repo_choice, before_choice)
        self.assertEqual(session.repo_candidates, before_candidates)
        self.assertEqual(session.scanned_locations, before_scanned)
        self.assertEqual(session.level, "Ultra")
        self.assertEqual(state_path.read_bytes(), state_before)
        self.assertIn(voice.new_reply("Ultra"), out)
        flat = self._flat_panel_text(out)
        self.assertIn("level: Ultra", flat)
        self.assertIn(str(resolved), out)
        self.assertIn("context: 0 folded, 0 kept", flat)
        self.assertEqual(len(prompts), 6)
        self.assertIn(str(resolved), prompts[3])
        self.assertIn("Ultra", prompts[3])
        saved = json.loads(chat.user_session_path(self.home).read_text(encoding="utf-8"))
        self.assertEqual(saved["turns"], [])
        self.assertEqual(saved["folded"], 0)
        self.assertEqual(saved["kept"], 0)
        raw = chat.user_session_path(self.home).read_text(encoding="utf-8")
        self.assertNotIn("hello board one", raw)
        self.assertNotIn("hello board two", raw)

    def test_chat_new_never_touches_repo_or_target_files(self):
        repo = self.make_repo(name="b27-new-repo-unchanged")
        (repo / "calc.py").write_text(
            "def add(a, b):\n    return a + b  # local dirty edit\n", encoding="utf-8"
        )
        (repo / "scratch.txt").write_text("untracked scratch\n", encoding="utf-8")
        before_head = self.head(repo)
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        before_diff = repo_mod.git(repo, "diff").decode()
        before_cached = repo_mod.git(repo, "diff", "--cached").decode()
        before_contents = {
            name: (repo / name).read_text(encoding="utf-8")
            for name in ("calc.py", "test_calc.py", ".naroth.json", "scratch.txt")
        }
        before_files = sorted(path.name for path in repo.iterdir())
        session_path = chat.user_session_path(self.home)
        if session_path.exists():
            session_path.unlink()
        notes = [f"note-{index}" for index in range(chat.TURN_BUDGET + 2)]
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", notes + ["/compact", "/new", "/status", "/exit"],
            plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\r", out)
        self.assertEqual(session.folded, 0)
        self.assertEqual(session.turns, [])
        self.assertEqual(session.summary, "")
        self.assertIn("context: 0 folded, 0 kept", out)
        self.assertIn(voice.new_reply("Smart"), out)
        saved = json.loads(session_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["turns"], [])
        self.assertEqual(saved["folded"], 0)
        self.assertEqual(saved["summary"], "")
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(),
                         before_status)
        self.assertEqual(repo_mod.git(repo, "diff").decode(), before_diff)
        self.assertEqual(repo_mod.git(repo, "diff", "--cached").decode(),
                         before_cached)
        for name, content in before_contents.items():
            self.assertEqual((repo / name).read_text(encoding="utf-8"), content)
        self.assertEqual(sorted(path.name for path in repo.iterdir()), before_files)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())


    def test_chat_init_writes_instruction_file_help_all_levels_and_source_unchanged(self):
        repo = self.make_repo(
            name="b28-init-write-repo",
            files={"README.md": "# Demo Calc\n\nA small demo project.\n",
                   "main.py": "print('demo')\n"},
        )
        before_head = self.head(repo)
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        before_diff = repo_mod.git(repo, "diff").decode()
        before_cached = repo_mod.git(repo, "diff", "--cached").decode()
        source_names = ("calc.py", "test_calc.py", ".naroth.json", "README.md", "main.py")
        before_contents = {
            name: (repo / name).read_text(encoding="utf-8") for name in source_names
        }
        before_files = sorted(path.name for path in repo.iterdir())
        self.assertIn("/init", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/i"), ["/init"])
        self.assertEqual(chat.PROJECT_INSTRUCTION_NAME, "NAROTH.md")
        instruction_path = repo / "NAROTH.md"
        self.assertEqual(chat.project_instruction_path(repo), instruction_path)
        written_replies = set()
        help_lines_checked = 0
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if instruction_path.exists():
                    instruction_path.unlink()
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/help", "/init", "/status", "/exit"],
                    plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\r", out)
                reply = voice.init_written_reply(level)
                written_replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("NAROTH.md", reply)

                flat = self._flat_panel_text(out)
                _title, help_lines = voice.help_panel(level)
                self.assertTrue(any("/init" in line for line in help_lines))
                self.assertIn("/init", flat)
                for line in help_lines:
                    self.assertIn(" ".join(line.split()), flat)
                help_lines_checked += 1

                self.assertTrue(instruction_path.is_file())
                self.assertFalse(instruction_path.is_symlink())
                content = instruction_path.read_text(encoding="utf-8")
                self.assertLess(len(content.splitlines()), 40)
                for heading in ("## What this project is", "## Entry points",
                                "## How to run the tests", "## Conventions"):
                    self.assertIn(heading, content)
                self.assertIn("Demo Calc", content)
                self.assertIn("main.py", content)
                self.assertIn("python3 -m unittest -q", content)
                self.assertIn("Python", content)
                self.assertIn(".naroth.json", content)

                self.assertTrue(session.instruction_loaded)
                self.assertTrue(session.project_instruction_loaded)
                self.assertEqual(session.instruction_name, "NAROTH.md")
                self.assertEqual(session.instruction_text, content)
                self.assertEqual(session.project_instruction_text, content)
                self.assertEqual(session.instruction_lines, len(content.splitlines()))
                expected_line = voice.project_instruction_line(
                    "NAROTH.md", len(content.splitlines())
                )
                self.assertIn(expected_line, out)
                self.assertIn(" ".join(expected_line.split()), flat)
                self.assertIn("loaded as session context", out)

                self.assertEqual(self.head(repo), before_head)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(),
                                 "?? NAROTH.md\n")
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(),
                                 before_status + "?? NAROTH.md\n")
                self.assertEqual(repo_mod.git(repo, "diff").decode(), before_diff)
                self.assertEqual(repo_mod.git(repo, "diff", "--cached").decode(),
                                 before_cached)
                for name, original in before_contents.items():
                    self.assertEqual((repo / name).read_text(encoding="utf-8"), original)
                self.assertEqual(sorted(path.name for path in repo.iterdir()),
                                 sorted(before_files + ["NAROTH.md"]))
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                instruction_path.unlink()
        self.assertEqual(len(written_replies), 5)
        self.assertEqual(help_lines_checked, 5)

    def test_chat_init_file_shape_detection_and_missing_items(self):
        mini = self.make_repo(name="b28-init-minimal-repo")
        (mini / ".naroth.json").unlink()
        content = chat.generate_project_instruction(mini)
        self.assertLess(len(content.splitlines()), 40)
        self.assertIn("# Project instructions", content)
        for heading in ("## What this project is", "## Entry points",
                        "## How to run the tests", "## Conventions"):
            self.assertIn(heading, content)
        lower = content.lower()
        self.assertIn("not detected", lower)
        self.assertIn("could not detect", lower)
        self.assertIn("could not detect a common entry-point file", lower)
        self.assertIn("could not detect a runnable test command", lower)
        self.assertIn("Python", content)
        self.assertIn("test naming", content)
        self.assertNotIn("NAROTH.md", content)
        self.assertNotIn("\x1b", content)

    def test_chat_init_refuses_overwrite_no_empty_eof_all_levels(self):
        repo = self.make_repo(name="b28-init-refuse-repo")
        resolved = repo.resolve()
        instruction_path = repo / "NAROTH.md"
        sentinel = "# Old rules\nKEEP_OLD_MARKER\n"
        source_before = (repo / "calc.py").read_text(encoding="utf-8")
        questions = set()
        cancels = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                instruction_path.write_text(sentinel, encoding="utf-8")
                before_bytes = instruction_path.read_bytes()
                before_mtime = instruction_path.stat().st_mtime_ns
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/init", "no", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                question = voice.init_overwrite_question(level)
                cancel = voice.init_cancel_reply(level, "declined")
                questions.add(question)
                cancels.add(cancel)
                self.assertIn(question, out)
                self.assertIn(cancel, out)
                self.assertIn("untouched", out.lower())
                self.assertIn("unchanged", out.lower())
                self.assertEqual(instruction_path.read_bytes(), before_bytes)
                self.assertEqual(instruction_path.stat().st_mtime_ns, before_mtime)
                self.assertEqual(instruction_path.read_text(encoding="utf-8"), sentinel)
                self.assertEqual(session.level, level)
                self.assertEqual(session.repo, resolved)
                self.assertTrue(session.instruction_loaded)
                self.assertIn("KEEP_OLD_MARKER", session.instruction_text)
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), source_before)
        self.assertEqual(len(questions), 5)
        self.assertEqual(len(cancels), 5)

        instruction_path.write_text(sentinel, encoding="utf-8")
        before_bytes = instruction_path.read_bytes()
        rc, out, _stream, _session = self._collect_chat(
            repo, "Smart", ["/init", "", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.init_cancel_reply("Smart", "empty"), out)
        self.assertEqual(instruction_path.read_bytes(), before_bytes)
        for answer in ("maybe", "n", "NO"):
            rc, out, _stream, _session = self._collect_chat(
                repo, "Ultra", ["/init", answer, "/exit"], plain=True,
            )
            self.assertEqual(rc, 0)
            self.assertIn(voice.init_cancel_reply("Ultra", "declined"), out)
            self.assertEqual(instruction_path.read_bytes(), before_bytes)

        rc, out, _stream, _session = self._collect_chat(
            repo, "MAX", ["/init"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.init_cancel_reply("MAX", "eof"), out)
        self.assertIn("chat closed.", out)
        self.assertEqual(instruction_path.read_bytes(), before_bytes)
        self.assertEqual(instruction_path.read_text(encoding="utf-8"), sentinel)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), source_before)

    def test_chat_init_overwrites_existing_on_yes_all_levels(self):
        repo = self.make_repo(
            name="b28-init-overwrite-repo",
            files={"README.md": "# Overwrite Demo\n", "main.py": "print('ok')\n"},
        )
        instruction_path = repo / "NAROTH.md"
        sentinel = "# Stale instructions\nOLD_MARKER\n"
        source_names = ("calc.py", "test_calc.py", ".naroth.json", "README.md", "main.py")
        before_contents = {
            name: (repo / name).read_text(encoding="utf-8") for name in source_names
        }
        before_head = self.head(repo)
        updated_replies = set()
        answers = ("yes", "y", "YES", "yes", "y")
        for index, level in enumerate(levels.LEVEL_NAMES):
            with self.subTest(level=level):
                instruction_path.write_text(sentinel, encoding="utf-8")
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["/init", answers[index], "/status", "/help", "/exit"],
                    plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertIn(voice.init_overwrite_question(level), out)
                reply = voice.init_updated_reply(level)
                updated_replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("NAROTH.md", reply)
                if level == "MAX":
                    self.assertIn("MAX", reply)
                content = instruction_path.read_text(encoding="utf-8")
                self.assertNotIn("OLD_MARKER", content)
                self.assertNotIn("Stale instructions", content)
                self.assertLess(len(content.splitlines()), 40)
                for heading in ("## What this project is", "## Entry points",
                                "## How to run the tests", "## Conventions"):
                    self.assertIn(heading, content)
                self.assertIn("Overwrite Demo", content)
                self.assertIn("main.py", content)
                self.assertIn("python3 -m unittest -q", content)
                self.assertTrue(session.instruction_loaded)
                self.assertEqual(session.instruction_text, content)
                flat = self._flat_panel_text(out)
                expected_line = voice.project_instruction_line(
                    "NAROTH.md", len(content.splitlines())
                )
                self.assertIn(" ".join(expected_line.split()), flat)
                self.assertIn("/init", flat)
                self.assertEqual(self.head(repo), before_head)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(),
                                 "?? NAROTH.md\n")
                self.assertEqual(repo_mod.git(repo, "diff").decode(), "")
                for name, original in before_contents.items():
                    self.assertEqual((repo / name).read_text(encoding="utf-8"), original)
                instruction_path.unlink()
        self.assertEqual(len(updated_replies), 5)

    def test_chat_init_loads_at_launch_status_line_and_absent_no_change(self):
        repo = self.make_repo(
            name="b28-init-load-repo",
            files={"NAROTH.md": "# Project Rules\nRULE_MARKER_X\n"},
        )
        before_head = self.head(repo)
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        before_diff = repo_mod.git(repo, "diff").decode()
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertTrue(session.instruction_loaded)
        self.assertTrue(session.project_instruction_loaded)
        self.assertEqual(session.instruction_name, "NAROTH.md")
        self.assertEqual(session.project_instruction_name, "NAROTH.md")
        self.assertEqual(session.instruction_path, repo / "NAROTH.md")
        self.assertIn("RULE_MARKER_X", session.instruction_text)
        self.assertEqual(session.project_instruction_text, session.instruction_text)
        self.assertEqual(session.instruction_lines, 2)
        expected_line = voice.project_instruction_line("NAROTH.md", 2)
        flat = self._flat_panel_text(out)
        self.assertIn(expected_line, out)
        self.assertIn(" ".join(expected_line.split()), flat)
        self.assertIn("NAROTH.md", flat)
        self.assertIn("loaded as session context", flat)
        _title, status_lines = voice.status_panel(
            "Ultra", level_name="Ultra", repo_text=str(repo.resolve()),
            chosen_text="explicit", state_text="ready", instruction=expected_line,
        )
        for line in status_lines:
            self.assertIn(" ".join(line.split()), flat)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), before_status)
        self.assertEqual(repo_mod.git(repo, "diff").decode(), before_diff)
        self.assertFalse(chat.user_session_path(self.home).exists())

        cli = self.run_cli(
            "--repo", repo, "--level", "MAX", "--plain", cwd=self.root,
            input_text="/status\n/exit\n",
        )
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertNotIn("\x1b", cli.stdout)
        cli_flat = self._flat_panel_text(cli.stdout)
        self.assertIn("NAROTH.md", cli_flat)
        self.assertIn("loaded as session context", cli_flat)

        absent = self.make_repo(name="b28-init-absent-repo")
        self.assertFalse((absent / "NAROTH.md").exists())
        rc2, out2, stream2, session2 = self._collect_chat(
            absent, "Simple", ["/status", "/exit"], plain=True,
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(stream2.getvalue(), "")
        self.assertNotIn("\x1b", out2)
        self.assertFalse(session2.instruction_loaded)
        self.assertFalse(session2.project_instruction_loaded)
        self.assertEqual(session2.instruction_text, "")
        self.assertIsNone(session2.instruction_path)
        self.assertNotIn("loaded as session context", out2.lower())
        self.assertNotIn("instruction:", self._flat_panel_text(out2).lower())
        _t, status_lines2 = voice.status_panel(
            "Simple", level_name="Simple", repo_text=str(absent.resolve()),
            chosen_text="explicit", state_text="ready",
        )
        flat2 = self._flat_panel_text(out2)
        for line in status_lines2:
            self.assertIn(" ".join(line.split()), flat2)

    def test_chat_undo_restores_one_file_exactly_cli_and_status_count(self):
        repo = self.make_repo(name="b29-undo-one-repo")
        plan = self.write_plan(name="b29-undo-one-plan.json")
        original_text = "def add(a, b):\n    return a - b\n"
        before_bytes = (repo / "calc.py").read_bytes()
        before_sha = repo_mod.sha(before_bytes)
        proc = self.run_cli(
            "run", "--repo", repo, "--task-file", plan,
            "--allow-tests", "--apply-patch", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["apply"]["status"], "applied")
        edited_bytes = (repo / "calc.py").read_bytes()
        self.assertNotEqual(edited_bytes, before_bytes)
        edited_sha = repo_mod.sha(edited_bytes)
        journal = undo_journal.undo_journal_path(self.home)
        self.assertEqual(journal, self.home.resolve() / ".naroth" / "undo.json")
        self.assertTrue(journal.is_file())
        self.assertFalse(journal.is_symlink())
        self.assertEqual(journal.stat().st_mode & 0o777, 0o600)
        self.assertEqual(journal.parent.stat().st_mode & 0o777, 0o700)
        data = json.loads(journal.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], undo_journal.UNDO_VERSION)
        self.assertEqual(len(data["turns"]), 1)
        entries = data["turns"][0]["entries"]
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry["path"], "calc.py")
        self.assertEqual(entry["old_sha256"], before_sha)
        self.assertEqual(entry["new_sha256"], edited_sha)
        self.assertEqual(base64.b64decode(entry["old_bytes_b64"]), before_bytes)

        chat_proc = self.run_cli(
            "--repo", repo, "--level", "Smart", "--plain", cwd=self.root,
            input_text="/status\n/undo\n/status\n/exit\n",
        )
        self.assertEqual(chat_proc.returncode, 0, chat_proc.stderr)
        out = chat_proc.stdout
        self.assertNotIn("\x1b", out)
        header = voice.undo_header_reply("Smart", 1)
        restored_line = voice.undo_restored_line("Smart", "calc.py", 2)
        self.assertIn(header, out)
        self.assertIn(restored_line, out)
        self.assertLess(out.index(header), out.index(restored_line))
        flat = self._flat_panel_text(out)
        self.assertIn("undo: 1 redo: 0", flat)
        self.assertIn("undo: 0 redo: 1", flat)
        self.assertLess(flat.index("undo: 1 redo: 0"),
                        flat.index("undo: 0 redo: 1"))
        after_bytes = (repo / "calc.py").read_bytes()
        self.assertEqual(after_bytes, before_bytes)
        self.assertEqual(repo_mod.sha(after_bytes), before_sha)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), original_text)
        self.assertEqual(repo_mod.git(repo, "diff").decode(), "")
        after_journal = json.loads(journal.read_text(encoding="utf-8"))
        self.assertEqual(after_journal["turns"], [])

    def test_chat_undo_restores_several_files_one_turn_newest_first(self):
        repo = self.make_repo(
            name="b29-undo-multi-repo",
            calc="def add(a, b):\n    return a + b\n",
            files={"alpha.py": "A = 1\nB = 2\n", "beta.py": "X = 1\nY = 2\nZ = 3\n"},
        )
        names = ("alpha.py", "beta.py")
        before = {name: (repo / name).read_bytes() for name in names}
        before_sha = {name: repo_mod.sha(raw) for name, raw in before.items()}
        plan = self.write_plan(
            edits=[
                {"path": "alpha.py", "old": "A = 1\n", "new": "A = 10\n"},
                {"path": "beta.py", "old": "Z = 3\n", "new": "Z = 30\n"},
            ],
            name="b29-undo-multi-plan.json",
        )
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["apply"]["status"], "applied")
        self.assertEqual(report["changed_files"], list(names))
        for name in names:
            self.assertNotEqual((repo / name).read_bytes(), before[name])
        journal_data = json.loads(
            undo_journal.undo_journal_path(self.home).read_text(encoding="utf-8")
        )
        self.assertEqual(len(journal_data["turns"]), 1)
        journal_entries = journal_data["turns"][0]["entries"]
        self.assertEqual([item["path"] for item in journal_entries], list(names))
        for item in journal_entries:
            name = item["path"]
            self.assertEqual(base64.b64decode(item["old_bytes_b64"]), before[name])
            self.assertEqual(item["old_sha256"], before_sha[name])
            self.assertEqual(item["new_sha256"], repo_mod.sha((repo / name).read_bytes()))

        rc, out, stream, session = self._collect_chat(
            repo, "Simple", ["/status", "/undo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        line_beta = voice.undo_restored_line("Simple", "beta.py", 3)
        line_alpha = voice.undo_restored_line("Simple", "alpha.py", 2)
        self.assertIn(line_beta, out)
        self.assertIn(line_alpha, out)
        self.assertLess(out.index(line_beta), out.index(line_alpha))
        flat = self._flat_panel_text(out)
        self.assertIn("undo: 1 redo: 0", flat)
        self.assertIn("undo: 0 redo: 1", flat)
        for name in names:
            self.assertEqual((repo / name).read_bytes(), before[name])
            self.assertEqual(repo_mod.sha((repo / name).read_bytes()), before_sha[name])
        self.assertEqual(session.undo_steps, 0)
        after_journal = json.loads(
            undo_journal.undo_journal_path(self.home).read_text(encoding="utf-8")
        )
        self.assertEqual(after_journal["turns"], [])

    def test_chat_undo_skips_edited_since_file_and_reports(self):
        repo = self.make_repo(
            name="b29-undo-skip-repo",
            files={"extra.py": "def helper():\n    return 1\n"},
        )
        before_extra = (repo / "extra.py").read_bytes()
        plan = self.write_plan(
            edits=[
                {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"},
                {"path": "extra.py", "old": "    return 1\n", "new": "    return 2\n"},
            ],
            name="b29-undo-skip-plan.json",
        )
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["apply"]["status"], "applied")
        user_bytes = b"def add(a, b):\n    return 999\n# edited by the user after Naroth\n"
        (repo / "calc.py").write_bytes(user_bytes)
        user_sha = repo_mod.sha(user_bytes)
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["/undo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        skip_line = voice.undo_skip_changed_reply("Ultra", "calc.py")
        self.assertIn(skip_line, out)
        self.assertIn("changed since Naroth wrote it", out)
        self.assertIn("untouched", out)
        restored_extra = voice.undo_restored_line("Ultra", "extra.py", 2)
        self.assertIn(restored_extra, out)
        self.assertEqual((repo / "calc.py").read_bytes(), user_bytes)
        self.assertEqual(repo_mod.sha((repo / "calc.py").read_bytes()), user_sha)
        self.assertEqual((repo / "extra.py").read_bytes(), before_extra)
        self.assertEqual(repo_mod.sha((repo / "extra.py").read_bytes()),
                         repo_mod.sha(before_extra))
        self.assertEqual(session.undo_steps, 0)
        after_journal = json.loads(
            undo_journal.undo_journal_path(self.home).read_text(encoding="utf-8")
        )
        self.assertEqual(after_journal["turns"], [])

    def test_chat_undo_empty_and_too_old_refuse_all_levels_no_changes(self):
        repo = self.make_repo(name="b29-undo-empty-repo")
        before_bytes = (repo / "calc.py").read_bytes()
        before_head = self.head(repo)
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        empty_replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(case="empty", level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/undo", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.undo_empty_reply(level)
                empty_replies.add(reply)
                self.assertIn(reply, out)
                lower = out.lower()
                self.assertIn("empty", lower)
                self.assertIn("journal", lower)
                self.assertIn("undo: 0 redo: 0", self._flat_panel_text(out))
                self.assertEqual(session.undo_steps, 0)
                self.assertFalse(undo_journal.undo_journal_path(self.home).exists())
        self.assertEqual(len(empty_replies), 5)
        no_repo_replies = {voice.undo_no_repo_reply(level) for level in levels.LEVEL_NAMES}
        self.assertEqual(len(no_repo_replies), 5)
        for reply in no_repo_replies:
            self.assertIn("/undo", reply.lower())
            self.assertIn("/repo", reply.lower())

        chat.save_user_session({
            "turns": [{
                "kind": "task", "text": "old edit",
                "reply": "result: passed_unverified | tests=passed_unverified | changed=calc.py",
                "status": "passed_unverified", "changed": ["calc.py"],
            }],
            "folded": 0, "summary": "", "folded_tasks": 0,
            "folded_chat": 0, "last_folded_status": "",
        }, self.home)
        for level in levels.LEVEL_NAMES:
            with self.subTest(case="shared-not-loaded", level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/undo", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertIn(voice.undo_empty_reply(level), out)
                self.assertNotIn(voice.undo_too_old_reply(level), out)
                self.assertEqual(session.turns, [])

        base = dict(self._sample_report(), repo=str(repo.resolve()))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        too_old_replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(case="too-old", level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["Fix add() so 2 + 3 = 5.", "/undo", "/status", "/exit"],
                    plain=True, run_task_fn=fake_run,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.undo_too_old_reply(level)
                too_old_replies.add(reply)
                self.assertIn(reply, out)
                lower = out.lower()
                self.assertIn("too old", lower)
                self.assertIn("journal", lower)
                self.assertIn("undo: 0 redo: 0", self._flat_panel_text(out))
                self.assertEqual(session.undo_steps, 0)
                self.assertEqual((repo / "calc.py").read_bytes(), before_bytes)
        self.assertEqual(len(too_old_replies), 5)
        self.assertEqual((repo / "calc.py").read_bytes(), before_bytes)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), before_status)
        self.assertFalse(undo_journal.undo_journal_path(self.home).exists())

    def test_chat_undo_outside_repo_refuses_all_levels_and_keeps_journal(self):
        repo_a = self.make_repo(name="b29-undo-outside-a")
        repo_b = self.make_repo(name="b29-undo-outside-b")
        before_a = (repo_a / "calc.py").read_bytes()
        before_b = (repo_b / "calc.py").read_bytes()
        plan = self.write_plan(name="b29-undo-outside-plan.json")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo_a, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["apply"]["status"], "applied")
        edited_a = (repo_a / "calc.py").read_bytes()
        self.assertNotEqual(edited_a, before_a)
        expected_path = str(repo_a.resolve() / "calc.py")
        outside_replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(case="other-repo", level=level):
                rc, out, stream, session = self._collect_chat(
                    repo_b, level, ["/undo", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.undo_outside_repo_reply(level, expected_path)
                outside_replies.add(reply)
                self.assertIn(reply, out)
                lower = out.lower()
                self.assertIn("outside", lower)
                self.assertIn("repo", lower)
                self.assertIn("undo: 0 redo: 0", self._flat_panel_text(out))
                self.assertEqual((repo_b / "calc.py").read_bytes(), before_b)
                self.assertEqual((repo_a / "calc.py").read_bytes(), edited_a)
                self.assertEqual(session.undo_steps, 0)
        self.assertEqual(len(outside_replies), 5)
        self.assertEqual(undo_journal.available_steps(repo_a, self.home), 1)
        journal_path = undo_journal.undo_journal_path(self.home)
        self.assertEqual(
            len(json.loads(journal_path.read_text(encoding="utf-8"))["turns"]), 1,
        )
        rc, out, stream, session = self._collect_chat(
            repo_a, "Smart", ["/undo", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.undo_restored_line("Smart", "calc.py", 2), out)
        self.assertEqual((repo_a / "calc.py").read_bytes(), before_a)

        outside = self.root / "b29-outside-edit.txt"
        outside.write_bytes(b"outside old\n")
        before_outside = outside.read_bytes()
        repo_c = self.make_repo(
            name="b29-undo-outside-c",
            calc="def add(a, b):\n    return a + b\n",
        )
        outside_plan = self.write_plan(
            edits=[{"path": str(outside.resolve()), "old": "outside old\n",
                    "new": "outside new\n"}],
            name="b29-outside-edit-plan.json",
        )
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            outside_report = core.run_task(
                repo_c, task_file=str(outside_plan), allow_tests=True,
                apply_patch=True, full_access=True,
            )
        self.assertEqual(outside_report["status"], "passed_unverified")
        self.assertEqual(outside.read_bytes(), b"outside new\n")
        journal_data = json.loads(journal_path.read_text(encoding="utf-8"))
        self.assertEqual(len(journal_data["turns"]), 1)
        outside_entry = journal_data["turns"][0]["entries"][0]
        self.assertEqual(outside_entry["path"], str(outside.resolve()))
        self.assertEqual(base64.b64decode(outside_entry["old_bytes_b64"]), before_outside)
        self.assertEqual(outside_entry["new_sha256"], repo_mod.sha(b"outside new\n"))
        rc, out, stream, session = self._collect_chat(
            repo_c, "Simple", ["/undo", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.undo_outside_repo_reply("Simple", str(outside.resolve())), out)
        self.assertEqual(outside.read_bytes(), b"outside new\n")
        self.assertEqual(
            len(json.loads(journal_path.read_text(encoding="utf-8"))["turns"]), 1,
        )

    def test_chat_undo_never_writes_git_and_help_lists_undo_five_levels(self):
        repo = self.make_repo(name="b29-undo-git-repo")
        before_calc = (repo / "calc.py").read_bytes()
        plan = self.write_plan(name="b29-undo-git-plan.json")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["apply"]["status"], "applied")

        def git_snapshot():
            root = repo / ".git"
            snapshot = {}
            for path in sorted(root.rglob("*")):
                rel = path.relative_to(root).as_posix()
                if path.is_symlink():
                    snapshot[rel] = ("link", os.readlink(path))
                elif path.is_dir():
                    snapshot[rel] = ("dir",)
                else:
                    info = path.stat()
                    snapshot[rel] = ("file", path.read_bytes(), info.st_mode & 0o777)
            return snapshot

        before_git = git_snapshot()
        rc, out, stream, session = self._collect_chat(
            repo, "MAX", ["/undo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.undo_restored_line("MAX", "calc.py", 2), out)
        self.assertEqual((repo / "calc.py").read_bytes(), before_calc)
        self.assertEqual(git_snapshot(), before_git)

        config_path = repo / ".git" / "config"
        config_bytes = config_path.read_bytes()
        bad_old = b"[core]\n\trepositoryformatversion = 99\n"
        entry = undo_journal.build_entry(".git/config", bad_old, config_bytes)
        turn_id = undo_journal.record_turn(repo, [entry], self.home)
        self.assertIsNotNone(turn_id)
        before_git2 = git_snapshot()
        rc, out, stream, session = self._collect_chat(
            repo, "Simple", ["/undo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.undo_protected_reply("Simple", ".git/config"), out)
        self.assertEqual(config_path.read_bytes(), config_bytes)
        self.assertEqual(git_snapshot(), before_git2)
        journal_data = json.loads(
            undo_journal.undo_journal_path(self.home).read_text(encoding="utf-8")
        )
        self.assertEqual(len(journal_data["turns"]), 1)
        self.assertEqual(session.undo_steps, 0)

        self.assertIn("/undo", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/u"), ["/undo"])
        help_lines_seen = set()
        help_count = 0
        for level in levels.LEVEL_NAMES:
            with self.subTest(help_level=level):
                _title, help_lines = voice.help_panel(level)
                undo_lines = [line for line in help_lines if "/undo" in line]
                self.assertEqual(len(undo_lines), 1)
                help_lines_seen.add(undo_lines[0])
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/help", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertIn("/undo", out)
                flat = self._flat_panel_text(out)
                self.assertIn("/undo", flat)
                for line in help_lines:
                    self.assertIn(" ".join(line.split()), flat)
                help_count += 1
        self.assertEqual(len(help_lines_seen), 5)
        self.assertEqual(help_count, 5)

    def test_chat_redo_undo_redo_in_row_restores_bytes_and_status(self):
        repo = self.make_repo(
            name="b30-redo-sequence-repo",
            files={"extra.py": "def helper():\n    return 1\n"},
        )
        names = ("calc.py", "extra.py")
        before = {name: (repo / name).read_bytes() for name in names}
        before_sha = {name: repo_mod.sha(raw) for name, raw in before.items()}
        plan = self.write_plan(
            edits=[
                {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"},
                {"path": "extra.py", "old": "    return 1\n", "new": "    return 2\n"},
            ],
            name="b30-redo-sequence-plan.json",
        )
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["apply"]["status"], "applied")
        edited = {name: (repo / name).read_bytes() for name in names}
        edited_sha = {name: repo_mod.sha(raw) for name, raw in edited.items()}
        for name in names:
            self.assertNotEqual(edited[name], before[name])
        journal_path = undo_journal.undo_journal_path(self.home)

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["/status", "/undo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn("undo: 1  redo: 0", out)
        self.assertIn("undo: 0  redo: 1", out)
        flat = self._flat_panel_text(out)
        self.assertIn("undo: 1 redo: 0", flat)
        self.assertIn("undo: 0 redo: 1", flat)
        for name in names:
            self.assertEqual((repo / name).read_bytes(), before[name])
            self.assertEqual(repo_mod.sha((repo / name).read_bytes()), before_sha[name])
        data = json.loads(journal_path.read_text(encoding="utf-8"))
        self.assertEqual(data["turns"], [])
        self.assertEqual(len(data["redo"]), 1)
        redo_entries = {item["path"]: item for item in data["redo"][0]["entries"]}
        self.assertEqual(set(redo_entries), set(names))
        for name in names:
            entry = redo_entries[name]
            self.assertEqual(base64.b64decode(entry["new_bytes_b64"]), edited[name])
            self.assertEqual(entry["new_sha256"], edited_sha[name])
            self.assertEqual(entry["restored_sha256"], before_sha[name])
            self.assertEqual(entry["restored_sha256"], repo_mod.sha((repo / name).read_bytes()))
        self.assertEqual(session.undo_steps, 0)
        self.assertEqual(session.redo_steps, 1)

        for step, expected_target, undo_count, redo_count in (
            ("redo", edited, 1, 0),
            ("undo", before, 0, 1),
            ("redo", edited, 1, 0),
        ):
            with self.subTest(step=step):
                rc, out, stream, session = self._collect_chat(
                    repo, "Smart", ["/status", "/" + step, "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                if step == "redo":
                    line_extra = voice.redo_restored_line("Smart", "extra.py", 2)
                    line_calc = voice.redo_restored_line("Smart", "calc.py", 2)
                    self.assertIn(line_extra, out)
                    self.assertIn(line_calc, out)
                    self.assertLess(out.index(line_extra), out.index(line_calc))
                    self.assertIn(voice.redo_header_reply("Smart", 2), out)
                else:
                    self.assertIn(voice.undo_restored_line("Smart", "calc.py", 2), out)
                flat = self._flat_panel_text(out)
                self.assertIn(f"undo: {undo_count} redo: {redo_count}", flat)
                for name in names:
                    self.assertEqual((repo / name).read_bytes(), expected_target[name])
                    self.assertEqual(repo_mod.sha((repo / name).read_bytes()),
                                     repo_mod.sha(expected_target[name]))
                self.assertEqual(session.undo_steps, undo_count)
                self.assertEqual(session.redo_steps, redo_count)
        final_data = json.loads(journal_path.read_text(encoding="utf-8"))
        self.assertEqual(len(final_data["turns"]), 1)
        self.assertEqual(final_data["redo"], [])
        for name in names:
            self.assertEqual((repo / name).read_bytes(), edited[name])

    def test_chat_redo_refuses_nothing_to_redo_all_levels(self):
        repo = self.make_repo(name="b30-redo-empty-repo")
        before_bytes = (repo / "calc.py").read_bytes()
        before_status = repo_mod.git(repo, "status", "--porcelain").decode()
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(case="fresh", level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/redo", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.redo_empty_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                lower = out.lower()
                self.assertIn("redo", lower)
                self.assertTrue("nothing to redo" in lower or "no undone" in lower
                                or "redo stack is empty" in lower)
                self.assertIn("undo: 0 redo: 0", self._flat_panel_text(out))
                self.assertEqual(session.undo_steps, 0)
                self.assertEqual(session.redo_steps, 0)
                self.assertFalse(undo_journal.undo_journal_path(self.home).exists())
        self.assertEqual(len(replies), 5)
        no_repo_replies = {voice.redo_no_repo_reply(level) for level in levels.LEVEL_NAMES}
        self.assertEqual(len(no_repo_replies), 5)
        for reply in no_repo_replies:
            self.assertIn("/redo", reply.lower())
            self.assertIn("/repo", reply.lower())
        self.assertEqual((repo / "calc.py").read_bytes(), before_bytes)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), before_status)

        plan = self.write_plan(name="b30-redo-empty-plan.json")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["apply"]["status"], "applied")
        edited = (repo / "calc.py").read_bytes()
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["/redo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.redo_empty_reply("Smart"), out)
        self.assertIn("undo: 1 redo: 0", self._flat_panel_text(out))
        self.assertEqual((repo / "calc.py").read_bytes(), edited)
        data = json.loads(
            undo_journal.undo_journal_path(self.home).read_text(encoding="utf-8")
        )
        self.assertEqual(len(data["turns"]), 1)
        self.assertEqual(data["redo"], [])

    def test_chat_redo_refuses_changed_since_undo(self):
        repo = self.make_repo(name="b30-redo-changed-repo")
        before_bytes = (repo / "calc.py").read_bytes()
        before_sha = repo_mod.sha(before_bytes)
        plan = self.write_plan(name="b30-redo-changed-plan.json")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["apply"]["status"], "applied")
        edited_bytes = (repo / "calc.py").read_bytes()
        edited_sha = repo_mod.sha(edited_bytes)
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["/undo", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual((repo / "calc.py").read_bytes(), before_bytes)
        self.assertEqual(repo_mod.sha((repo / "calc.py").read_bytes()), before_sha)
        user_file = repo / "user-note.txt"
        user_file.write_bytes(b"user note\n")
        user_bytes = b"def add(a, b):\n    return 777\n# edited after undo\n"
        (repo / "calc.py").write_bytes(user_bytes)
        user_sha = repo_mod.sha(user_bytes)
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["/redo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.redo_changed_reply("Ultra", "calc.py"), out)
        lower = out.lower()
        self.assertIn("changed since the undo", lower)
        self.assertIn("no changes made", lower)
        self.assertIn("undo: 0 redo: 1", self._flat_panel_text(out))
        self.assertEqual((repo / "calc.py").read_bytes(), user_bytes)
        self.assertEqual(repo_mod.sha((repo / "calc.py").read_bytes()), user_sha)
        self.assertEqual(user_file.read_bytes(), b"user note\n")
        data = json.loads(
            undo_journal.undo_journal_path(self.home).read_text(encoding="utf-8")
        )
        self.assertEqual(data["turns"], [])
        self.assertEqual(len(data["redo"]), 1)

        (repo / "calc.py").write_bytes(before_bytes)
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["/redo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.redo_restored_line("Ultra", "calc.py", 2), out)
        self.assertIn("undo: 1 redo: 0", self._flat_panel_text(out))
        self.assertEqual((repo / "calc.py").read_bytes(), edited_bytes)
        self.assertEqual(repo_mod.sha((repo / "calc.py").read_bytes()), edited_sha)
        self.assertEqual(user_file.read_bytes(), b"user note\n")

        rc, out, stream, session = self._collect_chat(
            repo, "Simple", ["/undo", "/exit"], plain=True,
        )
        self.assertEqual((repo / "calc.py").read_bytes(), before_bytes)
        (repo / "calc.py").unlink()
        rc, out, stream, session = self._collect_chat(
            repo, "Simple", ["/redo", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.redo_changed_reply("Simple", "calc.py"), out)
        self.assertFalse((repo / "calc.py").exists())
        self.assertEqual(user_file.read_bytes(), b"user note\n")

    def test_chat_redo_refuses_outside_repo_and_never_writes_git(self):
        repo_a = self.make_repo(name="b30-redo-outside-a")
        repo_b = self.make_repo(name="b30-redo-outside-b")
        before_a = (repo_a / "calc.py").read_bytes()
        before_b = (repo_b / "calc.py").read_bytes()
        plan = self.write_plan(name="b30-redo-outside-plan.json")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo_a, task_file=str(plan), allow_tests=True, apply_patch=True,
            )
        self.assertEqual(report["apply"]["status"], "applied")
        edited_a = (repo_a / "calc.py").read_bytes()
        rc, out, stream, session = self._collect_chat(
            repo_a, "Smart", ["/undo", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual((repo_a / "calc.py").read_bytes(), before_a)
        expected_path = str(repo_a.resolve() / "calc.py")
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(case="outside", level=level):
                rc, out, stream, session = self._collect_chat(
                    repo_b, level, ["/redo", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.redo_outside_repo_reply(level, expected_path)
                replies.add(reply)
                self.assertIn(reply, out)
                lower = out.lower()
                self.assertIn("outside", lower)
                self.assertIn("repo", lower)
                self.assertIn("undo: 0 redo: 0", self._flat_panel_text(out))
                self.assertEqual((repo_b / "calc.py").read_bytes(), before_b)
                self.assertEqual((repo_a / "calc.py").read_bytes(), before_a)
                self.assertEqual(session.redo_steps, 0)
        self.assertEqual(len(replies), 5)
        self.assertEqual(undo_journal.available_redo(repo_a, self.home), 1)
        journal_path = undo_journal.undo_journal_path(self.home)
        self.assertEqual(
            len(json.loads(journal_path.read_text(encoding="utf-8"))["redo"]), 1,
        )

        def git_snapshot(root_repo):
            root = root_repo / ".git"
            snapshot = {}
            for path in sorted(root.rglob("*")):
                rel = path.relative_to(root).as_posix()
                if path.is_symlink():
                    snapshot[rel] = ("link", os.readlink(path))
                elif path.is_dir():
                    snapshot[rel] = ("dir",)
                else:
                    info = path.stat()
                    snapshot[rel] = ("file", path.read_bytes(), info.st_mode & 0o777)
            return snapshot

        before_git = git_snapshot(repo_a)
        rc, out, stream, session = self._collect_chat(
            repo_a, "Smart", ["/redo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.redo_restored_line("Smart", "calc.py", 2), out)
        self.assertEqual((repo_a / "calc.py").read_bytes(), edited_a)
        self.assertEqual(git_snapshot(repo_a), before_git)

        repo_git = self.make_repo(
            name="b30-redo-git-repo", files={"note.txt": "user note\n"},
        )
        config_path = repo_git / ".git" / "config"
        config_bytes = config_path.read_bytes()
        fake_new = b"[core]\n\trepositoryformatversion = 99\n"
        entry = undo_journal.build_entry(".git/config", config_bytes, fake_new)
        entry["new_bytes_b64"] = base64.b64encode(fake_new).decode("ascii")
        entry["restored_sha256"] = repo_mod.sha(config_bytes)
        journal_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        journal_path.write_text(json.dumps({
            "version": undo_journal.UNDO_VERSION,
            "dropped": 0,
            "turns": [],
            "redo": [{
                "id": "redo-git", "repo": str(repo_git.resolve()),
                "created": 0, "entries": [entry],
            }],
        }), encoding="utf-8")
        before_git = git_snapshot(repo_git)
        note_before = (repo_git / "note.txt").read_bytes()
        rc, out, stream, session = self._collect_chat(
            repo_git, "Simple", ["/redo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.redo_protected_reply("Simple", ".git/config"), out)
        self.assertEqual(config_path.read_bytes(), config_bytes)
        self.assertEqual(git_snapshot(repo_git), before_git)
        self.assertEqual((repo_git / "note.txt").read_bytes(), note_before)
        self.assertEqual(
            len(json.loads(journal_path.read_text(encoding="utf-8"))["redo"]), 1,
        )

    def test_chat_redo_history_bounded_and_help_lists_redo_five_levels(self):
        repo = self.make_repo(name="b30-redo-help-repo")
        self.assertIn("/redo", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/red"), ["/redo"])
        self.assertEqual(chat.slash_command_matches("/r"), ["/redo", "/repo", "/repos", "/resume"])
        help_lines_seen = set()
        help_count = 0
        for level in levels.LEVEL_NAMES:
            with self.subTest(help_level=level):
                _title, help_lines = voice.help_panel(level)
                redo_lines = [line for line in help_lines if "/redo" in line]
                self.assertEqual(len(redo_lines), 1)
                help_lines_seen.add(redo_lines[0])
                self.assertTrue(any("/undo" in line for line in help_lines))
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/help", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                flat = self._flat_panel_text(out)
                self.assertIn("/redo", flat)
                for line in help_lines:
                    self.assertIn(" ".join(line.split()), flat)
                help_count += 1
        self.assertEqual(len(help_lines_seen), 5)
        self.assertEqual(help_count, 5)

        bounded = self.make_repo(name="b30-redo-bounded-repo")
        for index in range(12):
            name = f"hist{index}.txt"
            old_raw = b"old\n"
            new_raw = f"new-{index}\n".encode("utf-8")
            (bounded / name).write_bytes(new_raw)
            entry = undo_journal.build_entry(name, old_raw, new_raw)
            self.assertIsNotNone(undo_journal.record_turn(bounded, [entry], self.home))
        journal_path = undo_journal.undo_journal_path(self.home)
        data = json.loads(journal_path.read_text(encoding="utf-8"))
        self.assertEqual(len(data["turns"]), undo_journal.MAX_UNDO_TURNS)
        self.assertEqual(data["redo"], [])
        self.assertGreaterEqual(data["dropped"], 2)
        self.assertEqual(
            [turn["entries"][0]["path"] for turn in data["turns"]],
            [f"hist{index}.txt" for index in range(2, 12)],
        )
        self.assertEqual(undo_journal.available_steps(bounded, self.home), 10)
        self.assertEqual(undo_journal.available_redo(bounded, self.home), 0)
        commands = ["/undo"] * 10 + ["/status", "/exit"]
        rc, out, stream, session = self._collect_chat(
            bounded, "Simple", commands, plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn("undo: 0 redo: 10", self._flat_panel_text(out))
        data = json.loads(journal_path.read_text(encoding="utf-8"))
        self.assertEqual(data["turns"], [])
        self.assertEqual(len(data["redo"]), 10)
        self.assertEqual(undo_journal.available_redo(bounded, self.home), 10)
        rc, out, stream, session = self._collect_chat(
            bounded, "Simple", ["/redo", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.redo_restored_line("Simple", "hist2.txt", 1), out)
        self.assertIn("undo: 1 redo: 9", self._flat_panel_text(out))
        self.assertEqual((bounded / "hist2.txt").read_bytes(), b"new-2\n")
        self.assertEqual((bounded / "hist11.txt").read_bytes(), b"old\n")

    def test_chat_diff_one_file_applied_unified_status_and_git_unchanged(self):
        repo = self.make_repo(name="b31-diff-one-repo")
        before_bytes = (repo / "calc.py").read_bytes()
        before_head = self.head(repo)
        self._apply_plan_for_diff(
            repo,
            [{"path": "calc.py", "old": "    return a - b\n",
              "new": "    return a + b\n"}],
            name="b31-diff-one-plan.json",
        )
        edited = (repo / "calc.py").read_bytes()
        self.assertNotEqual(edited, before_bytes)
        after_status = repo_mod.git(repo, "status", "--porcelain").decode()

        def git_snapshot():
            root = repo / ".git"
            snapshot = {}
            for path in sorted(root.rglob("*")):
                rel = path.relative_to(root).as_posix()
                if path.is_symlink():
                    snapshot[rel] = ("link", os.readlink(path))
                elif path.is_dir():
                    snapshot[rel] = ("dir",)
                else:
                    info = path.stat()
                    snapshot[rel] = ("file", path.read_bytes(), info.st_mode & 0o777)
            return snapshot

        before_git = git_snapshot()
        with mock.patch.dict(os.environ, {"PAGER": "false", "GIT_PAGER": "false"}):
            rc, out, stream, session = self._collect_chat(
                repo, "Smart", ["/status", "/diff", "/diff calc.py", "/exit"],
                plain=True,
            )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        flat = self._flat_panel_text(out)
        self.assertIn("diff: 1 file(s)", flat)
        self.assertEqual(session.diff_files, 1)
        self.assertIn(voice.diff_header("Smart"), out)
        for expected in (
            "diff --git a/calc.py b/calc.py", "--- a/calc.py", "+++ b/calc.py",
            "@@ -1,2 +1,2 @@", "-    return a - b", "+    return a + b",
        ):
            self.assertIn(expected, out)
        self.assertEqual(out.count("diff --git a/calc.py b/calc.py"), 2)
        self.assertEqual(git_snapshot(), before_git)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), after_status)
        self.assertEqual((repo / "calc.py").read_bytes(), edited)
        with mock.patch.dict(os.environ, {"PAGER": "false", "GIT_PAGER": "false"}):
            proc = self.run_cli(
                "--repo", repo, "--plain", cwd=self.root,
                input_text="/diff\n/exit\n", timeout=30,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("+    return a + b", proc.stdout)
        self.assertNotIn("\x1b", proc.stdout)
        self.assertEqual(git_snapshot(), before_git)

    def test_chat_diff_two_files_and_single_path_filter(self):
        repo = self.make_repo(
            name="b31-diff-two-repo",
            files={"extra.py": "def helper():\n    return 1\n"},
        )
        self._apply_plan_for_diff(
            repo,
            [
                {"path": "calc.py", "old": "    return a - b\n",
                 "new": "    return a + b\n"},
                {"path": "extra.py", "old": "    return 1\n",
                 "new": "    return 2\n"},
            ],
            name="b31-diff-two-plan.json",
        )
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["/status", "/diff", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn("diff: 2 file(s)", self._flat_panel_text(out))
        self.assertEqual(session.diff_files, 2)
        for expected in (
            "diff --git a/calc.py b/calc.py", "diff --git a/extra.py b/extra.py",
            "-    return a - b", "+    return a + b",
            "-    return 1", "+    return 2",
        ):
            self.assertIn(expected, out)
        rc_calc, out_calc, stream_calc, _session = self._collect_chat(
            repo, "Ultra", ["/diff calc.py", "/exit"], plain=True,
        )
        self.assertEqual(rc_calc, 0)
        self.assertEqual(stream_calc.getvalue(), "")
        self.assertIn("diff --git a/calc.py b/calc.py", out_calc)
        self.assertIn("+    return a + b", out_calc)
        self.assertNotIn("extra.py", out_calc)
        self.assertNotIn("return 2", out_calc)
        rc_extra, out_extra, stream_extra, _session = self._collect_chat(
            repo, "Smart", ["/diff extra.py", "/exit"], plain=True,
        )
        self.assertEqual(rc_extra, 0)
        self.assertEqual(stream_extra.getvalue(), "")
        self.assertIn("diff --git a/extra.py b/extra.py", out_extra)
        self.assertIn("+    return 2", out_extra)
        self.assertNotIn("calc.py", out_extra)
        self.assertNotIn("return a + b", out_extra)

    def test_chat_diff_stat_only_shows_counts_and_totals(self):
        repo = self.make_repo(
            name="b31-diff-stat-repo",
            files={"extra.py": "def helper():\n    return 1\n"},
        )
        self._apply_plan_for_diff(
            repo,
            [
                {"path": "calc.py", "old": "    return a - b\n",
                 "new": "    return a + b\n"},
                {"path": "extra.py", "old": "    return 1\n",
                 "new": "    return 2\n"},
            ],
            name="b31-diff-stat-plan.json",
        )
        rc, out, stream, _session = self._collect_chat(
            repo, "Super", ["/diff --stat", "/diff --stat calc.py", "/exit"],
            plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        for forbidden in ("diff --git", "@@ ", "\n--- ", "\n+++ ",
                          "-    return", "+    return"):
            self.assertNotIn(forbidden, out)
        flat = self._flat_panel_text(out)
        self.assertIn("calc.py | 2 +-", flat)
        self.assertIn("extra.py | 2 +-", flat)
        self.assertIn("2 files changed, 2 insertions(+), 2 deletions(-)", flat)
        self.assertIn("1 file changed, 1 insertion(+), 1 deletion(-)", flat)

    def test_chat_diff_after_undo_and_after_redo_same_diff_and_stat(self):
        repo = self.make_repo(
            name="b31-diff-undo-redo-repo",
            files={"extra.py": "def helper():\n    return 1\n"},
        )
        self._apply_plan_for_diff(
            repo,
            [
                {"path": "calc.py", "old": "    return a - b\n",
                 "new": "    return a + b\n"},
                {"path": "extra.py", "old": "    return 1\n",
                 "new": "    return 2\n"},
            ],
            name="b31-diff-undo-redo-plan.json",
        )
        header = voice.diff_header("Smart")

        def diff_lines(out):
            self.assertIn(header, out)
            tail = out[out.index(header) + len(header):]
            lines = []
            for line in tail.splitlines():
                if (" | " in line or "changed" in line or line.startswith("› ")
                        or line.startswith("naroth:") or line.startswith("Undo")
                        or line.startswith("Redo")):
                    break
                if line.startswith(("diff --git ", "index ", "--- ", "+++ ",
                                    "@@ ", "+", "-", " ")):
                    lines.append(line)
            return lines

        def stat_lines(out):
            lines = []
            for line in out.splitlines():
                text = line.strip()
                if "> " in text:
                    text = text.rsplit("> ", 1)[1].strip()
                if ("files changed" in text or "file changed" in text
                        or (" | " in text and ("calc.py" in text or "extra.py" in text))):
                    lines.append(" ".join(text.split()))
            return lines

        rc, before_out, stream, _session = self._collect_chat(
            repo, "Smart", ["/diff", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        before_lines = diff_lines(before_out)
        self.assertGreater(len(before_lines), 6)
        rc, stat_before_out, _stream, _session = self._collect_chat(
            repo, "Smart", ["/diff --stat", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        stat_before = stat_lines(stat_before_out)
        self.assertEqual(len(stat_before), 3)

        rc, undo_out, stream, session = self._collect_chat(
            repo, "Smart", ["/undo", "/diff", "/diff --stat", "/status", "/exit"],
            plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", undo_out)
        self.assertIn(voice.undo_restored_line("Smart", "calc.py", 2), undo_out)
        self.assertEqual(diff_lines(undo_out), before_lines)
        self.assertEqual(stat_lines(undo_out), stat_before)
        self.assertEqual(session.undo_steps, 0)
        self.assertEqual(session.redo_steps, 1)
        self.assertIn("diff: 2 file(s)", self._flat_panel_text(undo_out))

        rc, redo_out, stream, session = self._collect_chat(
            repo, "Smart", ["/redo", "/diff", "/diff --stat", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", redo_out)
        self.assertIn(voice.redo_restored_line("Smart", "calc.py", 2), redo_out)
        self.assertEqual(diff_lines(redo_out), before_lines)
        self.assertEqual(stat_lines(redo_out), stat_before)
        self.assertEqual(session.undo_steps, 1)
        self.assertEqual(session.redo_steps, 0)
        self.assertEqual((repo / "calc.py").read_bytes(),
                         b"def add(a, b):\n    return a + b\n")
        self.assertEqual((repo / "extra.py").read_bytes(),
                         b"def helper():\n    return 2\n")

    def test_chat_diff_binary_file_reports_binary_without_raw_bytes(self):
        repo = self.make_repo(name="b31-diff-binary-work-repo")
        blob = repo / "blob.bin"
        blob.write_bytes(b"\x00\x01\x02\x03")
        repo_mod.git(repo, "add", "blob.bin")
        repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "binary fixture")
        self._apply_plan_for_diff(
            repo,
            [{"path": "calc.py", "old": "    return a - b\n",
              "new": "    return a + b\n"}],
            name="b31-diff-binary-work-plan.json",
        )
        blob.write_bytes(b"\x00\x01\x02\x04\x05")
        rc, out, stream, _session = self._collect_chat(
            repo, "Smart", ["/diff blob.bin", "/diff --stat", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x00", out)
        self.assertIn("diff --git a/blob.bin b/blob.bin", out)
        self.assertIn("Binary files a/blob.bin and b/blob.bin differ", out)
        flat = self._flat_panel_text(out)
        self.assertIn("blob.bin | Bin 4 -> 5 bytes", flat)
        self.assertIn("2 files changed", flat)

        report_repo = self.make_repo(name="b31-diff-binary-report-repo")
        binary_diff = (
            "diff --git a/blob.bin b/blob.bin\n"
            "--- a/blob.bin\n"
            "+++ b/blob.bin\n"
            "Binary files a/blob.bin and b/blob.bin differ\n"
        )
        report = dict(
            self._sample_report(), repo=str(report_repo.resolve()),
            base_commit=self.head(report_repo), status="passed_unverified",
            changed_files=["blob.bin"], diff=binary_diff, artifacts={},
            planner={"kind": "explicit-edit-plan", "steps": 1, "attempts": 1},
        )

        def fake_run(_repo, **_kwargs):
            return report

        rc, out2, stream2, _session = self._collect_chat(
            report_repo, "Smart",
            ["Fix add() so 2 + 3 = 5.", "/diff", "/diff --stat", "/exit"],
            plain=True, run_task_fn=fake_run,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream2.getvalue(), "")
        self.assertNotIn("\x00", out2)
        self.assertIn("Binary files a/blob.bin and b/blob.bin differ", out2)
        flat2 = self._flat_panel_text(out2)
        self.assertIn("blob.bin | Bin", flat2)
        self.assertIn("1 file changed, 0 insertions(+), 0 deletions(-)", flat2)

    def test_chat_diff_detects_same_size_edit_with_racy_index_timestamp(self):
        repo = self.make_repo(
            name="b31-diff-racy-index-repo",
            files={"extra.py": "def helper():\n    return 1\n"},
        )
        repo_mod.git(repo, "config", "core.trustctime", "false")
        calc = repo / "calc.py"
        extra = repo / "extra.py"
        fixed_second = 1_700_000_000
        base_ns = fixed_second * 1_000_000_000
        os.utime(calc, ns=(base_ns + 400_000_000, base_ns + 400_000_000))
        repo_mod.git(repo, "add", "calc.py")
        index = repo / ".git" / "index"
        os.utime(index, ns=(base_ns + 500_000_000, base_ns + 500_000_000))
        calc.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        os.utime(calc, ns=(base_ns + 800_000_000, base_ns + 800_000_000))
        extra.write_text("def helper():\n    return 22\n", encoding="utf-8")
        extra_ns = (fixed_second + 2) * 1_000_000_000 + 100_000_000
        os.utime(extra, ns=(extra_ns, extra_ns))
        report = dict(
            self._sample_report(), repo=str(repo.resolve()),
            base_commit=self.head(repo), status="passed_unverified",
            changed_files=["calc.py"], diff="", artifacts={},
            planner={"kind": "explicit-edit-plan", "steps": 1, "attempts": 1},
        )

        def fake_run(_repo, **_kwargs):
            return report

        rc, out, stream, _session = self._collect_chat(
            repo, "Smart",
            ["Fix add() so 2 + 3 = 5.", "/diff calc.py", "/diff --stat", "/exit"],
            plain=True, run_task_fn=fake_run,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x00", out)
        self.assertIn("-    return a - b", out)
        self.assertIn("+    return a + b", out)
        flat = self._flat_panel_text(out)
        self.assertIn("calc.py | 2 +-", flat)
        self.assertIn("extra.py | 2 +-", flat)
        self.assertIn("2 files changed", flat)

    def test_chat_diff_refuses_no_change_nongit_and_no_base(self):
        repo = self.make_repo(name="b31-diff-empty-repo")
        before_bytes = (repo / "calc.py").read_bytes()
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(case="no-task", level=level):
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/diff", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.diff_no_task_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertIn("no change", reply.lower())
                self.assertNotIn("diff --git", out)
                self.assertNotIn("@@", out)
                self.assertIn("diff: 0 file(s)", self._flat_panel_text(out))
                self.assertEqual(session.diff_files, 0)
        self.assertEqual(len(replies), 5)
        self.assertEqual((repo / "calc.py").read_bytes(), before_bytes)

        empty_report = dict(
            self._sample_report(), repo=str(repo.resolve()),
            base_commit=self.head(repo), status="passed_unverified",
            changed_files=[], diff="", artifacts={},
            planner={"kind": "explicit-edit-plan", "steps": 0, "attempts": 0},
        )

        def fake_empty(_repo, **_kwargs):
            return empty_report

        rc, out, stream, session = self._collect_chat(
            repo, "Simple", ["Fix add() so 2 + 3 = 5.", "/diff", "/status", "/exit"],
            plain=True, run_task_fn=fake_empty,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertIn(voice.diff_no_change_reply("Simple"), out)
        self.assertNotIn("diff --git", out)
        self.assertIn("diff: 0 file(s)", self._flat_panel_text(out))
        self.assertEqual(session.diff_files, 0)

        no_base_report = dict(
            self._sample_report(), repo=str(repo.resolve()),
            base_commit=None, status="passed_unverified", artifacts={},
            planner={"kind": "explicit-edit-plan", "steps": 1, "attempts": 1},
        )

        def fake_no_base(_repo, **_kwargs):
            return no_base_report

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["Fix add() so 2 + 3 = 5.", "/diff", "/status", "/exit"],
            plain=True, run_task_fn=fake_no_base,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertIn(voice.diff_no_base_reply("Smart"), out)
        self.assertIn("no base commit", out.lower())
        self.assertNotIn(voice.diff_header("Smart"), out)
        self.assertIn("diff: 0 file(s)", self._flat_panel_text(out))

        nongit = self.root / "b31-diff-nongit-folder"
        nongit.mkdir()
        (nongit / "calc.py").write_text("x = 1\n", encoding="utf-8")

        class FakeSession:
            def __init__(self, repo_text, level, home):
                self.repo = repo_text
                self.level = level
                self.home = home
                self.last_report = None
                self.parts = []

            def _say(self, text):
                self.parts.append(str(text) + "\n")

            def _out(self, text=""):
                self.parts.append(str(text) + "\n")

        nongit_replies = set()
        no_repo_replies = set()
        for level in levels.LEVEL_NAMES:
            session = FakeSession(str(nongit), level, self.home)
            chat.diff_command.handle_diff(session, "")
            text = "".join(session.parts)
            reply = voice.diff_not_git_reply(level)
            nongit_replies.add(reply)
            self.assertIn(reply, text)
            self.assertIn("not a git repo", reply.lower())
            self.assertNotIn("diff --git", text)
            session = FakeSession(None, level, self.home)
            chat.diff_command.handle_diff(session, "")
            text = "".join(session.parts)
            reply = voice.diff_no_repo_reply(level)
            no_repo_replies.add(reply)
            self.assertIn(reply, text)
            self.assertIn("/repo", reply.lower())
            self.assertNotIn("diff --git", text)
        self.assertEqual(len(nongit_replies), 5)
        self.assertEqual(len(no_repo_replies), 5)

        no_head = self.root / "b31-diff-no-head-repo"
        no_head.mkdir()
        repo_mod.git(no_head, "init")
        session = FakeSession(str(no_head), "Ultra", self.home)
        chat.diff_command.handle_diff(session, "")
        self.assertIn(voice.diff_no_base_reply("Ultra"), "".join(session.parts))

    def test_chat_diff_refuses_outside_and_protected_paths(self):
        repo = self.make_repo(
            name="b31-diff-guard-repo",
            files={".env": "SECRET=1\n", "extra.py": "def helper():\n    return 1\n"},
        )
        self._apply_plan_for_diff(
            repo,
            [{"path": "calc.py", "old": "    return a - b\n",
              "new": "    return a + b\n"}],
            name="b31-diff-guard-plan.json",
        )
        edited_calc = (repo / "calc.py").read_bytes()
        env_bytes = (repo / ".env").read_bytes()
        outside = self.root / "out.txt"
        outside.write_text("outside\n", encoding="utf-8")

        def git_snapshot():
            root = repo / ".git"
            snapshot = {}
            for path in sorted(root.rglob("*")):
                rel = path.relative_to(root).as_posix()
                if path.is_symlink():
                    snapshot[rel] = ("link", os.readlink(path))
                elif path.is_dir():
                    snapshot[rel] = ("dir",)
                else:
                    info = path.stat()
                    snapshot[rel] = ("file", path.read_bytes(), info.st_mode & 0o777)
            return snapshot

        before_git = git_snapshot()
        outside_replies = set()
        rel_outside = "../out.txt"
        for level in levels.LEVEL_NAMES:
            with self.subTest(case="outside", level=level):
                rc, out, stream, _session = self._collect_chat(
                    repo, level, ["/diff " + rel_outside, "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.diff_outside_repo_reply(level, rel_outside)
                outside_replies.add(reply)
                self.assertIn(reply, out)
                lower = out.lower()
                self.assertIn("outside", lower)
                self.assertIn("repo", lower)
                self.assertNotIn("diff --git", out)
                self.assertNotIn("@@", out)
        self.assertEqual(len(outside_replies), 5)

        rc, out, stream, _session = self._collect_chat(
            repo, "Smart", ["/diff " + str(outside.resolve()), "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn("outside", out.lower())
        self.assertNotIn("diff --git", out)
        self.assertNotIn("@@", out)

        protected_replies = set()
        for level in levels.LEVEL_NAMES:
            for path in (".git/config", ".git", ".env"):
                with self.subTest(case="protected", level=level, path=path):
                    rc, out, stream, _session = self._collect_chat(
                        repo, level, ["/diff " + path, "/exit"], plain=True,
                    )
                    self.assertEqual(rc, 0)
                    self.assertEqual(stream.getvalue(), "")
                    self.assertNotIn("\x1b", out)
                    reply = voice.diff_protected_reply(level, path)
                    self.assertIn(reply, out)
                    self.assertIn("protected", out.lower())
                    self.assertNotIn("diff --git", out)
                    self.assertNotIn("@@", out)
            protected_replies.add(voice.diff_protected_reply(level, ".git/config"))
        self.assertEqual(len(protected_replies), 5)

        rc, out, stream, _session = self._collect_chat(
            repo, "Smart", ["/diff test_calc.py", "/diff --bogus", "/exit"],
            plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertIn(voice.diff_path_no_change_reply("Smart", "test_calc.py"), out)
        self.assertIn(voice.diff_usage_reply("Smart"), out)
        self.assertNotIn("diff --git", out)
        self.assertNotIn("@@", out)
        self.assertEqual((repo / "calc.py").read_bytes(), edited_calc)
        self.assertEqual((repo / ".env").read_bytes(), env_bytes)
        self.assertEqual(git_snapshot(), before_git)

    def test_chat_diff_help_all_five_levels_and_completion(self):
        repo = self.make_repo(name="b31-diff-help-repo")
        self.assertIn("/diff", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/d"), ["/diff"])
        self.assertEqual(chat.slash_command_matches("/di"), ["/diff"])
        help_lines = set()
        help_count = 0
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                _title, lines = voice.help_panel(level)
                diff_lines = [line for line in lines if "/diff" in line]
                self.assertEqual(len(diff_lines), 1)
                line = diff_lines[0]
                help_lines.add(line)
                self.assertIn("--stat", line)
                self.assertIn("PATH", line)
                rc, out, stream, _session = self._collect_chat(
                    repo, level, ["/help", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                flat = self._flat_panel_text(out)
                self.assertIn(" ".join(line.split()), flat)
                self.assertIn("diff: 0 file(s)", flat)
                help_count += 1
        self.assertEqual(len(help_lines), 5)
        self.assertEqual(help_count, 5)

    def test_chat_clear_history_status_help_saved_session_and_repo_unchanged(self):
        repo = self.make_repo(name="b32-clear-main-repo")
        resolved = repo.resolve()
        (repo / "calc.py").write_text(
            "def add(a, b):\n    return a + b  # local dirty edit\n", encoding="utf-8"
        )
        (repo / "scratch.txt").write_text("untracked scratch\n", encoding="utf-8")

        def snapshot_repo():
            items = []
            for path in sorted(repo.rglob("*")):
                rel = path.relative_to(repo).as_posix()
                if path.is_symlink():
                    items.append((rel, "link", os.readlink(path)))
                elif path.is_dir():
                    items.append((rel, "dir"))
                else:
                    items.append((rel, "file", path.read_bytes(), path.stat().st_mode & 0o777))
            return items

        before_repo = snapshot_repo()
        session_path = chat.user_session_path(self.home)
        self.assertIn("/clear", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/c"), ["/clear", "/compact"])
        self.assertEqual(chat.slash_command_matches("/cl"), ["/clear"])
        base = dict(self._sample_report(), repo=str(resolved))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        replies = set()
        help_lines = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["note one", "Fix add() so 2 + 3 = 5.", "/status", "/clear",
                     "/help", "/status", "/exit"],
                    plain=True, run_task_fn=fake_run,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\r", out)
                reply = voice.clear_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                flat = self._flat_panel_text(out)
                self.assertIn("history: 2 turn(s)", flat)
                self.assertIn("history: 0 turn(s)", flat)
                self.assertLess(flat.index("history: 2 turn(s)"),
                                flat.index("history: 0 turn(s)"))
                self.assertIn("context: 0 folded, 2 kept", flat)
                self.assertIn("context: 0 folded, 0 kept", flat)
                self.assertEqual(flat.count("last task:"), 1)
                self.assertEqual(session.level, level)
                self.assertEqual(session.repo, resolved)
                self.assertEqual(session.turns, [])
                self.assertEqual(session.kept, 0)
                self.assertEqual(session.folded, 0)
                self.assertIsNone(session.last_task)
                self.assertIsNone(session.last_report)
                self.assertTrue(session_path.is_file())
                self.assertEqual(session_path.stat().st_mode & 0o777, 0o600)
                raw = session_path.read_text(encoding="utf-8")
                saved = json.loads(raw)
                self.assertEqual(saved["turns"], [])
                self.assertEqual(saved["kept"], 0)
                self.assertEqual(saved["folded"], 0)
                self.assertNotIn("note one", raw)
                self.assertNotIn("Fix add() so 2 + 3 = 5.", raw)
                _title, lines = voice.help_panel(level)
                clear_help = [line for line in lines if "/clear" in line]
                self.assertEqual(len(clear_help), 1)
                help_lines.add(clear_help[0])
                for line in lines:
                    self.assertIn(" ".join(line.split()), flat)
        self.assertEqual(len(replies), 5)
        self.assertEqual(len(help_lines), 5)
        self.assertEqual(snapshot_repo(), before_repo)

    def test_chat_clear_extra_arguments_refuses_all_levels_and_keeps_history(self):
        repo = self.make_repo(name="b32-clear-args-repo")
        session_path = chat.user_session_path(self.home)
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["note one", "note two", "/clear extra", "/status", "/exit"],
                    plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.clear_usage_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertNotIn(voice.clear_reply(level), out)
                flat = self._flat_panel_text(out)
                self.assertIn("history: 2 turn(s)", flat)
                self.assertEqual(session.level, level)
                self.assertEqual(len(session.turns), 2)
                raw = session_path.read_text(encoding="utf-8")
                self.assertIn("note one", raw)
                self.assertIn("note two", raw)
        self.assertEqual(len(replies), 5)

        if session_path.exists():
            session_path.unlink()
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["note one", "/clear\textra", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.clear_usage_reply("Smart"), out)
        self.assertEqual(len(session.turns), 1)

    def test_chat_clear_pending_approval_refuses_all_levels_and_keeps_history(self):
        repo = self.make_repo(name="b32-clear-approval-repo")
        resolved = repo.resolve()
        base = dict(self._sample_report(), repo=str(resolved))
        before_calc = (repo / "calc.py").read_bytes()

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        replies = set()
        session_path = chat.user_session_path(self.home)
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                holder = {}
                sources = iter(["note one", "Fix add() so 2 + 3 = 5.", "yes",
                                "/status", "/exit"])
                question = voice.approve_question(level)

                def fake_input(prompt, source=sources, box=holder, expected=question):
                    if prompt == expected:
                        box["session"]._command("/clear")
                    return next(source)

                writer = self._FakeWriter()
                stream = io.StringIO()
                session = chat.ChatSession(
                    repo=repo, level=level, allow_tests=True, approve=True,
                    plain=True, stream=stream, writer=writer, width=80,
                    input_fn=fake_input, run_task_fn=fake_run, home=self.home,
                )
                holder["session"] = session
                self.assertEqual(session.run(), 0)
                out = writer.text()
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.clear_approval_waiting_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertNotIn(voice.clear_reply(level), out)
                self.assertIn(question, out)
                self.assertIn("result: PASSED_UNVERIFIED", out)
                self.assertEqual(len(session.turns), 2)
                self.assertFalse(session._approval_pending)
                self.assertFalse(session._command_running)
                self.assertIn("history: 2 turn(s)", self._flat_panel_text(out))
                self.assertEqual((repo / "calc.py").read_bytes(), before_calc)
        self.assertEqual(len(replies), 5)

        session_path = chat.user_session_path(self.home)
        if session_path.exists():
            session_path.unlink()
        rc, out, stream, session = self._collect_chat(
            repo, "Smart",
            ["Fix add() so 2 + 3 = 5.", "/clear", "yes", "/status", "/exit"],
            plain=True, run_task_fn=fake_run, approve=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.clear_approval_waiting_reply("Smart"), out)
        self.assertNotIn(voice.clear_reply("Smart"), out)
        self.assertIn("result: PASSED_UNVERIFIED", out)
        self.assertEqual(len(session.turns), 1)
        self.assertIn("history: 1 turn(s)", self._flat_panel_text(out))

    def test_chat_clear_running_command_refuses_all_levels_and_keeps_history(self):
        repo = self.make_repo(name="b32-clear-running-repo")
        resolved = repo.resolve()
        base = dict(self._sample_report(), repo=str(resolved))
        before_calc = (repo / "calc.py").read_bytes()
        replies = set()
        session_path = chat.user_session_path(self.home)
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                if session_path.exists():
                    session_path.unlink()
                holder = {}

                def fake_run(_repo, box=holder, **kwargs):
                    box["session"]._command("/clear")
                    return dict(base, level=kwargs.get("level", "Smart"),
                                goal=kwargs.get("task"))

                sources = iter(["note one", "Fix add() so 2 + 3 = 5.",
                                "/status", "/exit"])
                writer = self._FakeWriter()
                stream = io.StringIO()
                session = chat.ChatSession(
                    repo=repo, level=level, allow_tests=True,
                    plain=True, stream=stream, writer=writer, width=80,
                    input_fn=lambda _prompt, source=sources: next(source),
                    run_task_fn=fake_run, home=self.home,
                )
                holder["session"] = session
                self.assertEqual(session.run(), 0)
                out = writer.text()
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                reply = voice.clear_command_running_reply(level)
                replies.add(reply)
                self.assertIn(reply, out)
                self.assertNotIn(voice.clear_reply(level), out)
                self.assertEqual(len(session.turns), 2)
                self.assertFalse(session._command_running)
                self.assertFalse(session._approval_pending)
                self.assertIn("history: 2 turn(s)", self._flat_panel_text(out))
                self.assertEqual((repo / "calc.py").read_bytes(), before_calc)
        self.assertEqual(len(replies), 5)

    def test_chat_clear_keeps_undo_and_redo_history_journal_and_repo_unchanged(self):
        repo = self.make_repo(name="b32-clear-undo-repo")
        before_calc = (repo / "calc.py").read_bytes()
        self._apply_plan_for_diff(
            repo,
            [{"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"}],
            name="b32-clear-undo-plan.json",
        )
        after_apply_calc = (repo / "calc.py").read_bytes()
        self.assertNotEqual(after_apply_calc, before_calc)
        journal_path = undo_journal.undo_journal_path(self.home)
        self.assertTrue(journal_path.is_file())
        session_path = chat.user_session_path(self.home)

        def snapshot_repo():
            items = []
            for path in sorted(repo.rglob("*")):
                rel = path.relative_to(repo).as_posix()
                if path.is_symlink():
                    items.append((rel, "link", os.readlink(path)))
                elif path.is_dir():
                    items.append((rel, "dir"))
                else:
                    items.append((rel, "file", path.read_bytes(), path.stat().st_mode & 0o777))
            return items

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["note one", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(session.turns), 1)
        before_repo = snapshot_repo()
        before_journal = journal_path.read_bytes()
        rc, out, stream, session = self._collect_chat(
            repo, "Smart",
            ["note one", "/status", "/clear", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertIn(voice.clear_reply("Smart"), out)
        flat = self._flat_panel_text(out)
        self.assertLess(flat.index("history: 1 turn(s)"),
                        flat.index("history: 0 turn(s)"))
        self.assertEqual(session.turns, [])
        self.assertEqual(session.undo_steps, 1)
        self.assertEqual(session.redo_steps, 0)
        self.assertEqual(journal_path.read_bytes(), before_journal)
        self.assertEqual(snapshot_repo(), before_repo)
        self.assertNotIn("note one", session_path.read_text(encoding="utf-8"))

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["/undo", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.undo_header_reply("Smart", 1), out)
        self.assertEqual((repo / "calc.py").read_bytes(), before_calc)
        self.assertEqual(session.undo_steps, 0)
        self.assertEqual(session.redo_steps, 1)

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["note two", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(session.turns), 1)
        before_repo2 = snapshot_repo()
        before_journal2 = journal_path.read_bytes()
        rc, out, stream, session = self._collect_chat(
            repo, "Smart",
            ["note two", "/status", "/clear", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        flat2 = self._flat_panel_text(out)
        self.assertLess(flat2.index("history: 1 turn(s)"),
                        flat2.index("history: 0 turn(s)"))
        self.assertEqual(session.undo_steps, 0)
        self.assertEqual(session.redo_steps, 1)
        self.assertEqual(journal_path.read_bytes(), before_journal2)
        self.assertEqual(snapshot_repo(), before_repo2)
        self.assertNotIn("note two", session_path.read_text(encoding="utf-8"))

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["/redo", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(voice.redo_header_reply("Smart", 1), out)
        self.assertEqual((repo / "calc.py").read_bytes(), after_apply_calc)

    def test_chat_clear_keeps_last_level_voice_greeting_and_reply_after_clear(self):
        repo = self.make_repo(name="b32-clear-level-repo")
        resolved = repo.resolve()
        state_path = self.home / ".naroth" / "state.json"
        session_path = chat.user_session_path(self.home)
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(session.level, "Ultra")
        self.assertEqual(chat.load_user_state(self.home).get("level"), "Ultra")
        state_before = state_path.read_bytes()
        rc, out, stream, session = self._collect_chat(
            repo, None,
            ["note one", "note two", "/clear", "/status", "hello", "/exit"],
            plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertEqual(session.level, "Ultra")
        self.assertEqual(session.repo, resolved)
        self.assertIn(voice.clear_reply("Ultra"), out)
        flat = self._flat_panel_text(out)
        self.assertIn(" ".join(voice.reply("hello", "Ultra").split()), flat)
        self.assertIn("level: Ultra", flat)
        self.assertIn("history: 0 turn(s)", flat)
        self.assertNotIn("history: 2 turn(s)", flat)
        self.assertLess(flat.index(" ".join(voice.clear_reply("Ultra").split())),
                        flat.index(" ".join(voice.reply("hello", "Ultra").split())))
        self.assertEqual(state_path.read_bytes(), state_before)
        raw = session_path.read_text(encoding="utf-8")
        self.assertNotIn("note one", raw)
        self.assertNotIn("note two", raw)
        self.assertEqual(len(session.turns), 1)
        self.assertEqual(session.turns[0]["text"], "hello")

    def _clear_saved_sessions(self):
        naroth = self.home / "Naroth"
        sessions = naroth / "sessions"
        if sessions.is_dir() and not sessions.is_symlink():
            shutil.rmtree(sessions)
        elif sessions.exists() or sessions.is_symlink():
            sessions.unlink()
        for name in (".naroth-sessions.json", ".naroth-session.json"):
            path = naroth / name
            if path.exists() or path.is_symlink():
                path.unlink()

    def test_chat_continue_saves_and_resumes_level_repo_journal_and_history(self):
        repo = self.make_repo(
            name="b33-save-resume-repo",
            files={"NAROTH.md": "B33 project instruction line.\n"},
        )
        resolved = repo.resolve()
        state_path = chat.user_state_path(self.home)
        session_path = chat.user_session_path(self.home)
        sessions_dir = self.home / "Naroth" / "sessions"
        resume_path = sessions_dir / "session-1.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"

        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                self._clear_saved_sessions()
                for path in (state_path, session_path):
                    if path.exists():
                        path.unlink()
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["note alpha", "note beta", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertTrue(resume_path.is_file())
                self.assertEqual(resume_path.stat().st_mode & 0o777, 0o600)
                raw = resume_path.read_text(encoding="utf-8")
                saved = json.loads(raw)
                self.assertEqual(saved["version"], 1)
                self.assertEqual(saved["level"], level)
                self.assertEqual(saved["repo"], str(resolved))
                self.assertEqual(
                    saved["undo_journal"],
                    str(undo_journal.undo_journal_path(self.home)),
                )
                self.assertEqual(saved["undo"], session.undo_steps)
                self.assertEqual(saved["redo"], session.redo_steps)
                self.assertEqual(
                    [entry["prompt"] for entry in saved["history"]],
                    ["note alpha", "note beta"],
                )
                self.assertEqual(
                    [entry["reply"] for entry in saved["history"]],
                    [turn["reply"] for turn in session.turns],
                )

                index_raw = index_path.read_text(encoding="utf-8")
                index_saved = json.loads(index_raw)
                self.assertEqual(index_saved, {"version": 1, "count": 1, "last": 1})
                self.assertEqual(index_path.stat().st_mode & 0o777, 0o600)
                self.assertLessEqual(
                    len(index_raw.encode("utf-8")),
                    session_resume.MAX_SESSIONS_INDEX_BYTES,
                )
                for path in (state_path, session_path):
                    if path.exists():
                        path.unlink()
                rc, out, stream, resumed = self._collect_chat(
                    None, None, ["/status", "/exit"], plain=True,
                    continue_session=True, cwd=self.root,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertIn(voice.resume_reply(level, str(resolved)), out)
                flat = self._flat_panel_text(out)
                self.assertIn(str(resolved), out)
                self.assertIn(f"level: {level}", flat)
                self.assertIn("chosen: explicit", flat)
                self.assertIn("history: 2 turn(s)", flat)
                self.assertEqual(resumed.level, level)
                self.assertEqual(resumed.repo, resolved)
                self.assertEqual(resumed.repo_source, "explicit")
                self.assertEqual(resumed.repo_choice, "explicit")
                self.assertEqual(resumed.state, "ready")
                self.assertTrue(resumed.instruction_loaded)
                self.assertEqual(
                    [turn["text"] for turn in resumed.turns],
                    ["note alpha", "note beta"],
                )
                self.assertEqual(
                    [turn["reply"] for turn in resumed.turns],
                    [entry["reply"] for entry in saved["history"]],
                )
                state = chat.load_user_state(self.home)
                self.assertEqual(state.get("level"), level)
                self.assertEqual(state.get("last_repo"), str(resolved))

        self._clear_saved_sessions()
        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            repo, "Super", ["/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertTrue(resume_path.is_file())
        saved = json.loads(resume_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["level"], "Super")
        self.assertEqual(saved["repo"], str(resolved))
        self.assertEqual(saved["history"], [])

        expected = voice.resume_reply("Super", str(resolved))
        for args in (("--continue", "--plain"), ("chat", "--continue", "--plain")):
            proc = self.run_cli(*args, cwd=self.root, input_text="/status\n/exit\n")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertNotIn("\x1b", proc.stdout)
            self.assertIn(expected, proc.stdout)
            flat = self._flat_panel_text(proc.stdout)
            self.assertIn("level: Super", flat)
            self.assertIn("chosen: explicit", flat)
            self.assertIn(str(resolved), proc.stdout)

    def test_chat_continue_missing_repo_refuses_and_starts_fresh(self):
        repo = self.make_repo(name="b33-missing-repo")
        resolved = repo.resolve()
        sessions_dir = self.home / "Naroth" / "sessions"
        resume_path = sessions_dir / "session-1.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["note alpha", "note beta", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertTrue(resume_path.is_file())
        before = resume_path.read_bytes()
        before_index = index_path.read_bytes()
        for path in (chat.user_state_path(self.home), chat.user_session_path(self.home)):
            if path.exists():
                path.unlink()
        shutil.rmtree(repo)

        rc, out, stream, session = self._collect_chat(
            None, None, ["/status", "/exit"], plain=True,
            continue_session=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn("session not resumed", out)
        self.assertIn("does not exist", out)
        self.assertIn(str(resolved), out)
        self.assertIn("starting fresh", out)
        flat = self._flat_panel_text(out)
        self.assertIn("repo: (none)", flat)
        self.assertIn("history: 0 turn(s)", flat)
        self.assertEqual(session.level, levels.DEFAULT_LEVEL)
        self.assertIsNone(session.repo)
        self.assertEqual(session.turns, [])
        self.assertEqual(resume_path.read_bytes(), before)
        self.assertEqual(index_path.read_bytes(), before_index)

    def test_chat_continue_not_git_repo_refuses_and_starts_fresh(self):
        repo = self.make_repo(name="b33-not-git-repo")
        resolved = repo.resolve()
        sessions_dir = self.home / "Naroth" / "sessions"
        resume_path = sessions_dir / "session-1.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["note alpha", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        before = resume_path.read_bytes()
        before_index = index_path.read_bytes()
        for path in (chat.user_state_path(self.home), chat.user_session_path(self.home)):
            if path.exists():
                path.unlink()
        shutil.rmtree(repo / ".git")

        rc, out, stream, session = self._collect_chat(
            None, None, ["/status", "/exit"], plain=True,
            continue_session=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn("session not resumed", out)
        self.assertIn("not a Git repository", out)
        self.assertIn(str(resolved), out)
        self.assertIn("starting fresh", out)
        self.assertIsNone(session.repo)
        self.assertEqual(session.turns, [])
        self.assertEqual(resume_path.read_bytes(), before)
        self.assertEqual(index_path.read_bytes(), before_index)

    def test_chat_continue_corrupt_json_refuses_and_starts_fresh(self):
        for where in ("legacy", "numbered"):
            for raw in (b"{not valid json", b"\xff\xfe\x00\x80"):
                with self.subTest(where=where, raw=raw):
                    self._clear_saved_sessions()
                    if where == "legacy":
                        resume_path = self.home / "Naroth" / ".naroth-session.json"
                    else:
                        resume_path = (
                            self.home / "Naroth" / "sessions" / "session-1.json"
                        )
                    resume_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    resume_path.write_bytes(raw)
                    for path in (chat.user_state_path(self.home),
                                 chat.user_session_path(self.home)):
                        if path.exists():
                            path.unlink()
                    rc, out, stream, session = self._collect_chat(
                        None, None, ["/status", "/exit"], plain=True,
                        continue_session=True, cwd=self.root,
                    )
                    self.assertEqual(rc, 0)
                    self.assertEqual(stream.getvalue(), "")
                    self.assertNotIn("\x1b", out)
                    self.assertIn("session not resumed", out)
                    self.assertIn("corrupt", out)
                    self.assertIn("JSON", out)
                    self.assertIn("starting fresh", out)
                    self.assertEqual(session.level, levels.DEFAULT_LEVEL)
                    self.assertIsNone(session.repo)
                    self.assertEqual(session.turns, [])
                    self.assertEqual(resume_path.read_bytes(), raw)

    def test_chat_continue_wrong_shape_or_missing_fields_refuses_and_starts_fresh(self):
        repo = self.make_repo(name="b33-shape-repo")
        empty_cwd = self.root / "b33-shape-empty-cwd"
        empty_cwd.mkdir()
        cases = (
            b"[]",
            b"\"text\"",
            json.dumps({"level": "Smart"}).encode("utf-8"),
            json.dumps({
                "level": "Smart", "repo": str(repo.resolve()),
                "undo_journal": "x", "history": "not-a-list",
            }).encode("utf-8"),
            json.dumps({
                "level": "Nope", "repo": str(repo.resolve()),
                "undo_journal": "x", "history": [],
            }).encode("utf-8"),
            json.dumps({
                "level": "Smart", "repo": 123,
                "undo_journal": "x", "history": [],
            }).encode("utf-8"),
            json.dumps({
                "level": "Smart", "repo": str(repo.resolve()),
                "undo_journal": "x", "history": [{"prompt": 1, "reply": "ok"}],
            }).encode("utf-8"),
        )
        for where in ("legacy", "numbered"):
            for raw in cases:
                with self.subTest(where=where, raw=raw[:80]):
                    self._clear_saved_sessions()
                    if where == "legacy":
                        resume_path = self.home / "Naroth" / ".naroth-session.json"
                    else:
                        resume_path = (
                            self.home / "Naroth" / "sessions" / "session-1.json"
                        )
                    resume_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    resume_path.write_bytes(raw)
                    for path in (chat.user_state_path(self.home),
                                 chat.user_session_path(self.home)):
                        if path.exists():
                            path.unlink()
                    rc, out, stream, session = self._collect_chat(
                        None, None, ["/status", "/exit"], plain=True,
                        continue_session=True, cwd=empty_cwd,
                    )
                    self.assertEqual(rc, 0)
                    self.assertEqual(stream.getvalue(), "")
                    self.assertNotIn("\x1b", out)
                    self.assertIn("session not resumed", out)
                    self.assertIn("wrong shape or missing fields", out)
                    self.assertIn("starting fresh", out)
                    self.assertEqual(session.level, levels.DEFAULT_LEVEL)
                    self.assertIsNone(session.repo)
                    self.assertEqual(session.turns, [])
                    self.assertEqual(resume_path.read_bytes(), raw)

    def test_chat_continue_oversized_file_refuses_and_starts_fresh(self):
        raw = b"x" * (session_resume.MAX_RESUME_BYTES + 1)
        for where in ("legacy", "numbered"):
            with self.subTest(where=where):
                self._clear_saved_sessions()
                if where == "legacy":
                    resume_path = self.home / "Naroth" / ".naroth-session.json"
                else:
                    resume_path = (
                        self.home / "Naroth" / "sessions" / "session-1.json"
                    )
                resume_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                resume_path.write_bytes(raw)
                rc, out, stream, session = self._collect_chat(
                    None, None, ["/status", "/exit"], plain=True,
                    continue_session=True, cwd=self.root,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertIn("session not resumed", out)
                self.assertIn("too large", out)
                self.assertIn(str(session_resume.MAX_RESUME_BYTES), out)
                self.assertIn("starting fresh", out)
                self.assertEqual(session.level, levels.DEFAULT_LEVEL)
                self.assertIsNone(session.repo)
                self.assertEqual(session.turns, [])
                self.assertEqual(resume_path.read_bytes(), raw)

    def test_chat_continue_no_saved_session_refuses_and_starts_fresh(self):
        sessions_dir = self.home / "Naroth" / "sessions"
        resume_path = sessions_dir / "session-1.json"
        legacy_path = self.home / "Naroth" / ".naroth-session.json"
        self.assertFalse(legacy_path.exists())
        self.assertFalse(resume_path.exists())
        rc, out, stream, session = self._collect_chat(
            None, None, ["/status", "/exit"], plain=True,
            continue_session=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn("session not resumed", out)
        self.assertIn("no saved session", out)
        self.assertIn("starting fresh", out)
        self.assertEqual(session.level, levels.DEFAULT_LEVEL)
        self.assertIsNone(session.repo)
        self.assertEqual(session.turns, [])
        self.assertTrue(resume_path.is_file())
        self.assertEqual(
            json.loads((self.home / "Naroth" / ".naroth-sessions.json").read_text(
                encoding="utf-8")),
            {"version": 1, "count": 1, "last": 1},
        )

        repo = self.make_repo(name="b33-resume-no-file-repo")
        self._clear_saved_sessions()
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["/resume", "/status", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn("no saved session", out)
        self.assertIn("current chat unchanged", out)
        self.assertEqual(session.repo, repo.resolve())

    def test_chat_fresh_start_keeps_saved_session_file(self):
        repo = self.make_repo(name="b33-fresh-keeps-repo")
        resolved = repo.resolve()
        sessions_dir = self.home / "Naroth" / "sessions"
        resume_path = sessions_dir / "session-1.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        rc, out, stream, session = self._collect_chat(
            repo, "Ultra", ["note alpha", "note beta", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertTrue(resume_path.is_file())
        before = resume_path.read_bytes()
        before_mtime = resume_path.stat().st_mtime_ns
        before_index = index_path.read_bytes()
        expected_resume_line = voice.resume_reply("Ultra", str(resolved))

        rc, out, stream, fresh = self._collect_chat(
            None, "Simple", ["/status", "/exit"], plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn(expected_resume_line, out)
        self.assertEqual(resume_path.read_bytes(), before)
        self.assertEqual(resume_path.stat().st_mtime_ns, before_mtime)
        self.assertEqual(index_path.read_bytes(), before_index)
        self.assertEqual(
            sorted(path.name for path in sessions_dir.iterdir()),
            ["session-1.json"],
        )
        self.assertEqual(fresh.level, "Simple")

        proc = self.run_cli("--plain", cwd=self.root, input_text="/exit\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn(expected_resume_line, proc.stdout)
        self.assertEqual(resume_path.read_bytes(), before)
        self.assertEqual(index_path.read_bytes(), before_index)
        self.assertEqual(
            sorted(path.name for path in sessions_dir.iterdir()),
            ["session-1.json"],
        )

    def test_chat_continue_file_has_no_secrets_env_file_contents_or_diffs(self):
        repo = self.make_repo(
            name="b33-secret-repo",
            calc="def add(a, b):\n    return a - b  # FILE_SECRET_CONTENT_B33\n",
            files={"notes.txt": "FILE_SECRET_CONTENT_B33\n"},
        )
        resolved = repo.resolve()
        env_secret = "ENV_SECRET_VALUE_B33_12345"
        diff_secret = "FULL_DIFF_SECRET_B33_67890"
        base = dict(self._sample_report(), repo=str(resolved))
        base["changed_files"] = ["calc.py"]
        base["diff"] = (
            "diff --git a/calc.py b/calc.py\n"
            "--- a/calc.py\n+++ b/calc.py\n"
            "@@ -1,2 +1,2 @@\n"
            "-    return a - b  # FILE_SECRET_CONTENT_B33\n"
            f"+    return a + b  # {diff_secret}\n"
        )

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        with mock.patch.dict(os.environ, {"NAROTH_SECRET_B33": env_secret}):
            rc, out, stream, session = self._collect_chat(
                repo, "Smart",
                ["note alpha", "Fix add() so 2 + 3 = 5.", "/diff", "/exit"],
                plain=True, run_task_fn=fake_run,
            )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(diff_secret, out)
        sessions_dir = self.home / "Naroth" / "sessions"
        resume_path = sessions_dir / "session-1.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        saved_files = sorted(
            path for path in sessions_dir.rglob("*") if path.is_file()
        )
        saved_files.append(index_path)
        self.assertIn(resume_path, saved_files)
        for saved_file in saved_files:
            self.assertEqual(saved_file.stat().st_mode & 0o777, 0o600)
            saved_raw = saved_file.read_text(encoding="utf-8")
            for forbidden in (
                env_secret, "NAROTH_SECRET_B33", "FILE_SECRET_CONTENT_B33",
                diff_secret, "diff --git", "@@ -1",
            ):
                self.assertNotIn(forbidden, saved_raw)
            self.assertLessEqual(
                len(saved_raw.encode("utf-8")),
                session_resume.MAX_RESUME_BYTES,
            )
        index_saved = json.loads(index_path.read_text(encoding="utf-8"))
        self.assertEqual(set(index_saved), {"version", "count", "last"})
        raw = resume_path.read_text(encoding="utf-8")
        saved = json.loads(raw)
        self.assertEqual(
            set(saved),
            {"version", "level", "repo", "undo_journal", "undo", "redo", "history"},
        )
        self.assertEqual(saved["level"], "Smart")
        self.assertEqual(saved["repo"], str(resolved))
        self.assertEqual(saved["history"][0]["prompt"], "note alpha")
        self.assertEqual(saved["history"][1]["prompt"], "Fix add() so 2 + 3 = 5.")
        for entry in saved["history"]:
            self.assertEqual(set(entry), {"prompt", "reply"})
            self.assertLessEqual(
                len(entry["prompt"]), session_resume.MAX_RESUME_PROMPT_CHARS,
            )
            self.assertLessEqual(
                len(entry["reply"]), session_resume.MAX_RESUME_REPLY_CHARS,
            )

    def test_chat_resume_command_inside_chat_restores_level_repo_and_history(self):
        repo_a = self.make_repo(name="b33-resume-command-a")
        repo_b = self.make_repo(name="b33-resume-command-b")
        resolved_a = repo_a.resolve()
        sessions_dir = self.home / "Naroth" / "sessions"
        resume_path = sessions_dir / "session-1.json"
        state_path = chat.user_state_path(self.home)
        session_path = chat.user_session_path(self.home)
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                self._clear_saved_sessions()
                for path in (state_path, session_path):
                    if path.exists():
                        path.unlink()
                rc, out, stream, session = self._collect_chat(
                    repo_a, level, ["alpha note", "beta note", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertTrue(resume_path.is_file())
                for path in (state_path, session_path):
                    if path.exists():
                        path.unlink()
                rc, out, stream, session = self._collect_chat(
                    repo_b, "Smart", ["/resume", "/status", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                expected = voice.resume_reply(level, str(resolved_a))
                replies.add(expected)
                self.assertIn(expected, out)
                flat = self._flat_panel_text(out)
                self.assertIn(str(resolved_a), out)
                self.assertIn(f"level: {level}", flat)
                self.assertIn("chosen: explicit", flat)
                self.assertIn("history: 2 turn(s)", flat)
                self.assertEqual(session.level, level)
                self.assertEqual(session.repo, resolved_a)
                self.assertEqual(session.repo_source, "explicit")
                self.assertEqual(session.repo_choice, "explicit")
                self.assertEqual(session.state, "ready")
                self.assertEqual(
                    [turn["text"] for turn in session.turns],
                    ["alpha note", "beta note"],
                )
                state = chat.load_user_state(self.home)
                self.assertEqual(state.get("level"), level)
                self.assertEqual(state.get("last_repo"), str(resolved_a))
        self.assertEqual(len(replies), 5)

    def test_chat_continue_help_completion_and_level_voices_five_levels(self):
        self.assertIn("/resume", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/res"), ["/resume"])
        self.assertEqual(chat.slash_command_matches("/r"),
                         ["/redo", "/repo", "/repos", "/resume"])
        self.assertEqual(chat.slash_command_matches("/re"),
                         ["/redo", "/repo", "/repos", "/resume"])
        for args in (("--help",), ("chat", "--help")):
            proc = self.run_cli(*args)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("--continue", proc.stdout)
            self.assertIn("/sessions", proc.stdout)
            self.assertIn("Naroth/sessions/", proc.stdout)
        repo = self.make_repo(name="b33-help-voice-repo")
        help_lines = set()
        sessions_help_lines = set()
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                _title, lines = voice.help_panel(level)
                resume_lines = [line for line in lines if "/resume" in line]
                self.assertEqual(len(resume_lines), 1)
                self.assertIn("--continue", resume_lines[0])
                help_lines.add(resume_lines[0])
                session_lines = [line for line in lines if "/sessions" in line]
                self.assertEqual(len(session_lines), 1)
                self.assertIn("/sessions remove", session_lines[0])
                sessions_help_lines.add(session_lines[0])
                reply = voice.resume_reply(level, "/TMP/B33-REPO")
                self.assertIn("/TMP/B33-REPO", reply)
                self.assertIn(level, reply)
                self.assertNotIn("\n", reply)
                if level == "MAX":
                    self.assertEqual(reply, reply.upper())
                replies.add(reply)
                rc, out, stream, session = self._collect_chat(
                    repo, level, ["/help", "/exit"], plain=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertNotIn("\x1b", out)
                self.assertIn("/resume", out)
                self.assertIn("/sessions", out)
                self.assertIn("--continue", out)
                flat = self._flat_panel_text(out)
                for line in lines:
                    self.assertIn(" ".join(line.split()), flat)
        self.assertEqual(len(help_lines), 5)
        self.assertEqual(len(sessions_help_lines), 5)
        self.assertEqual(len(replies), 5)

    def test_chat_sessions_list_newest_first_and_ten_line_limit(self):
        repo = self.make_repo(name="b34-list-repo")
        sessions_dir = self.home / "Naroth" / "sessions"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        state_path = chat.user_state_path(self.home)
        session_path = chat.user_session_path(self.home)
        session_levels = {}
        for i in range(1, 12):
            level = levels.LEVEL_NAMES[(i - 1) % len(levels.LEVEL_NAMES)]
            for path in (state_path, session_path):
                if path.exists():
                    path.unlink()
            prompt = f"b34 prompt {i} first line\nsecond line hidden {i}"
            rc, out, stream, session = self._collect_chat(
                repo, level, [prompt, "/exit"], plain=True,
            )
            self.assertEqual(rc, 0, out)
            self.assertEqual(stream.getvalue(), "")
            saved_file = sessions_dir / f"session-{i}.json"
            self.assertTrue(saved_file.is_file())
            self.assertEqual(saved_file.stat().st_mode & 0o777, 0o600)
            self.assertLessEqual(
                saved_file.stat().st_size, session_resume.MAX_RESUME_BYTES,
            )
            session_levels[i] = level
        self.assertEqual(
            sorted((path.name for path in sessions_dir.iterdir()),
                   key=lambda name: int(name.split("-")[1].split(".")[0])),
            [f"session-{i}.json" for i in range(1, 12)],
        )
        self.assertEqual(index_path.stat().st_mode & 0o777, 0o600)
        self.assertLessEqual(
            index_path.stat().st_size, session_resume.MAX_SESSIONS_INDEX_BYTES,
        )
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 11, "last": 11},
        )
        before_index = index_path.read_bytes()
        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/sessions", "/exit"], plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("Traceback", out)
        lines = [
            line for line in out.splitlines()
            if re.match(r"^#\d+ ", line) and "b34-list-repo" in line
        ]
        self.assertEqual(len(lines), 10)
        seen_numbers = []
        for line in lines:
            match = re.search(r"#(\d+)", line)
            self.assertIsNotNone(match, line)
            seen_numbers.append(int(match.group(1)))
        self.assertEqual(seen_numbers, list(range(11, 1, -1)))
        self.assertLess(out.index("#11 "), out.index("#10 "))
        self.assertLess(out.index("#11 "), out.index("#2 "))
        self.assertEqual(index_path.read_bytes(), before_index)
        self.assertFalse((sessions_dir / "session-12.json").exists())
        self.assertNotIn("b34 prompt 1 first line", out)
        for i in range(2, 12):
            self.assertIn(f"b34 prompt {i} first line", out)
            self.assertNotIn(f"second line hidden {i}", out)
            line = next(item for item in lines if f"#{i} " in item)
            self.assertIn(f"[{session_levels[i]}]", line)
            self.assertIn("b34-list-repo", line)

    def test_chat_sessions_resume_by_number_cli_and_chat(self):
        repo_a = self.make_repo(
            name="b34-resume-a",
            files={"NAROTH.md": "B34 instruction A.\n"},
        )
        repo_b = self.make_repo(name="b34-resume-b")
        resolved_a = repo_a.resolve()
        resolved_b = repo_b.resolve()
        sessions_dir = self.home / "Naroth" / "sessions"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        state_path = chat.user_state_path(self.home)
        session_path = chat.user_session_path(self.home)
        specs = (
            (repo_a, "Ultra", "alpha one"),
            (repo_a, "Super", "beta two"),
            (repo_b, "MAX", "gamma three"),
        )
        for index, (repo, level, prompt) in enumerate(specs, start=1):
            for path in (state_path, session_path):
                if path.exists():
                    path.unlink()
            rc, out, stream, session = self._collect_chat(
                repo, level, [prompt, "/exit"], plain=True,
            )
            self.assertEqual(rc, 0, out)
            self.assertTrue((sessions_dir / f"session-{index}.json").is_file())
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 3, "last": 3},
        )
        before_one = (sessions_dir / "session-1.json").read_bytes()
        before_three = (sessions_dir / "session-3.json").read_bytes()
        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        proc = self.run_cli(
            "--continue", "2", "--plain", cwd=self.root,
            input_text="/status\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("\x1b", proc.stdout)
        self.assertIn(voice.resume_reply("Super", str(resolved_a)), proc.stdout)
        flat = self._flat_panel_text(proc.stdout)
        self.assertIn("level: Super", flat)
        self.assertIn(str(resolved_a), proc.stdout)
        self.assertIn("history: 1 turn(s)", flat)
        self.assertEqual((sessions_dir / "session-1.json").read_bytes(), before_one)
        self.assertEqual(
            (sessions_dir / "session-3.json").read_bytes(), before_three,
        )
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 3, "last": 3},
        )

        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            repo_b, "MAX", ["/sessions 1", "/status", "/exit"],
            plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.resume_reply("Ultra", str(resolved_a)), out)
        flat = self._flat_panel_text(out)
        self.assertIn("level: Ultra", flat)
        self.assertIn(str(resolved_a), out)
        self.assertIn("history: 1 turn(s)", flat)
        self.assertEqual(session.level, "Ultra")
        self.assertEqual(session.repo, resolved_a)
        self.assertTrue(session.instruction_loaded)
        self.assertEqual([turn["text"] for turn in session.turns], ["alpha one"])

        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/resume", "/status", "/exit"],
            plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertIn(voice.resume_reply("MAX", str(resolved_b)), out)
        flat = self._flat_panel_text(out)
        self.assertIn("level: MAX", flat)
        self.assertIn(str(resolved_b), out)
        self.assertEqual(session.level, "MAX")
        self.assertEqual(session.repo, resolved_b)
        self.assertEqual([turn["text"] for turn in session.turns], ["gamma three"])
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 3, "last": 3},
        )

        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        proc = self.run_cli(
            "chat", "--continue", "1", "--plain", cwd=self.root,
            input_text="/status\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn(voice.resume_reply("Ultra", str(resolved_a)), proc.stdout)
        flat = self._flat_panel_text(proc.stdout)
        self.assertIn("level: Ultra", flat)
        self.assertIn("history: 1 turn(s)", flat)

    def test_chat_sessions_cap_twenty_refuses_and_names_number_to_remove(self):
        repo = self.make_repo(name="b34-cap-repo")
        sessions_dir = self.home / "Naroth" / "sessions"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        state_path = chat.user_state_path(self.home)
        session_path = chat.user_session_path(self.home)
        for i in range(1, 21):
            for path in (state_path, session_path):
                if path.exists():
                    path.unlink()
            rc, out, stream, session = self._collect_chat(
                repo, "Simple", [f"cap note {i}", "/exit"], plain=True,
            )
            self.assertEqual(rc, 0, out)
            self.assertTrue((sessions_dir / f"session-{i}.json").is_file())
        self.assertEqual(len(list(sessions_dir.iterdir())), 20)
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 20, "last": 20},
        )
        before_index = index_path.read_bytes()
        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["overflow note", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("Traceback", out)
        self.assertIn("20-session limit", out)
        self.assertIn("/sessions remove 1", out)
        self.assertFalse((sessions_dir / "session-21.json").exists())
        self.assertEqual(len(list(sessions_dir.iterdir())), 20)
        self.assertEqual(index_path.read_bytes(), before_index)

        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/sessions remove 1", "/exit"],
            plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertIn(voice.sessions_removed_reply("Smart", 1), out)
        self.assertFalse((sessions_dir / "session-1.json").exists())
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 19, "last": 20},
        )

        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", ["cap after remove", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertTrue((sessions_dir / "session-21.json").is_file())
        self.assertEqual(len(list(sessions_dir.iterdir())), 20)
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 20, "last": 21},
        )

    def test_chat_sessions_remove_by_number_and_refuses_in_use(self):
        repo = self.make_repo(name="b34-remove-repo")
        sessions_dir = self.home / "Naroth" / "sessions"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        state_path = chat.user_state_path(self.home)
        session_path = chat.user_session_path(self.home)
        for i, level in enumerate(("Smart", "Super", "Ultra"), start=1):
            for path in (state_path, session_path):
                if path.exists():
                    path.unlink()
            rc, out, stream, session = self._collect_chat(
                repo, level, [f"remove note {i}", "/exit"], plain=True,
            )
            self.assertEqual(rc, 0, out)
        before_one = (sessions_dir / "session-1.json").read_bytes()
        before_three = (sessions_dir / "session-3.json").read_bytes()
        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/sessions remove 2", "/exit"],
            plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("Traceback", out)
        self.assertIn(voice.sessions_removed_reply("Smart", 2), out)
        self.assertFalse((sessions_dir / "session-2.json").exists())
        self.assertEqual((sessions_dir / "session-1.json").read_bytes(), before_one)
        self.assertEqual(
            (sessions_dir / "session-3.json").read_bytes(), before_three,
        )
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 2, "last": 3},
        )

        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            None, "Smart",
            ["/sessions 1", "/sessions remove 1", "/sessions remove 99",
             "/status", "/exit"],
            plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("Traceback", out)
        self.assertIn(voice.sessions_in_use_reply("Smart", 1), out)
        self.assertIn("in use", out.lower())
        self.assertIn(voice.sessions_missing_reply("Smart", 99), out)
        self.assertTrue((sessions_dir / "session-1.json").is_file())
        self.assertFalse((sessions_dir / "session-2.json").exists())
        self.assertTrue((sessions_dir / "session-3.json").is_file())
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 2, "last": 3},
        )

    def test_chat_sessions_migrates_legacy_single_file_once_and_keeps_old_file(self):
        repo = self.make_repo(name="b34-migrate-repo")
        resolved = repo.resolve()
        legacy_path = self.home / "Naroth" / ".naroth-session.json"
        sessions_dir = self.home / "Naroth" / "sessions"
        session_one = sessions_dir / "session-1.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        state_path = chat.user_state_path(self.home)
        session_path = chat.user_session_path(self.home)
        legacy_document = {
            "version": 1,
            "level": "Ultra",
            "repo": str(resolved),
            "undo_journal": str(undo_journal.undo_journal_path(self.home)),
            "undo": 0,
            "redo": 0,
            "history": [{"prompt": "legacy prompt line", "reply": "legacy reply"}],
        }
        legacy_raw = (
            json.dumps(legacy_document, indent=2, ensure_ascii=False, sort_keys=True)
            + "\n"
        ).encode("utf-8")

        self._clear_saved_sessions()
        legacy_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        legacy_path.write_bytes(legacy_raw)
        os.chmod(legacy_path, 0o600)
        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            None, None, ["/sessions", "/status", "/exit"], plain=True,
            continue_session=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("Traceback", out)
        self.assertEqual(out.count("migrated old session file to session 1"), 1)
        self.assertIn(voice.resume_reply("Ultra", str(resolved)), out)
        self.assertIn("legacy prompt line", out)
        self.assertEqual(legacy_path.read_bytes(), legacy_raw)
        self.assertTrue(session_one.is_file())
        self.assertEqual(session_one.stat().st_mode & 0o777, 0o600)
        imported = json.loads(session_one.read_text(encoding="utf-8"))
        self.assertEqual(imported, legacy_document)
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 1, "last": 1},
        )
        self.assertEqual(session.level, "Ultra")
        self.assertEqual(session.repo, resolved)
        self.assertEqual([turn["text"] for turn in session.turns],
                         ["legacy prompt line"])

        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/sessions", "/exit"], plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertNotIn("migrated old session file", out)
        self.assertIn("legacy prompt line", out)
        self.assertEqual(legacy_path.read_bytes(), legacy_raw)

        self._clear_saved_sessions()
        legacy_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        legacy_second = dict(legacy_document, undo=1, redo=2)
        legacy_second_raw = (
            json.dumps(legacy_second, indent=2, ensure_ascii=False, sort_keys=True)
            + "\n"
        ).encode("utf-8")
        legacy_path.write_bytes(legacy_second_raw)
        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/sessions", "/status", "/exit"],
            plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(out.count("migrated old session file to session 1"), 1)
        self.assertEqual(legacy_path.read_bytes(), legacy_second_raw)
        self.assertTrue(session_one.is_file())
        imported_second = json.loads(session_one.read_text(encoding="utf-8"))
        self.assertEqual(imported_second, legacy_second)
        self.assertIn("legacy prompt line", out)
        self.assertEqual(session.level, "Smart")
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 1, "last": 1},
        )

        for path in (state_path, session_path):
            if path.exists():
                path.unlink()
        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/sessions", "/exit"], plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertNotIn("migrated old session file", out)

    def test_chat_sessions_help_completion_and_level_voices_five_levels(self):
        self.assertIn("/sessions", chat.SLASH_COMPLETIONS)
        self.assertEqual(chat.slash_command_matches("/s"),
                         ["/sessions", "/status"])
        self.assertEqual(chat.slash_command_matches("/se"), ["/sessions"])
        self.assertEqual(chat.slash_command_matches("/st"), ["/status"])
        self.assertEqual(chat.slash_command_matches("/res"), ["/resume"])
        for args in (("--help",), ("chat", "--help")):
            proc = self.run_cli(*args)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("--continue", proc.stdout)
            self.assertIn("/sessions", proc.stdout)
            self.assertIn("Naroth/sessions/", proc.stdout)
        help_lines = set()
        line_replies = set()
        empty_replies = set()
        removed_replies = set()
        in_use_replies = set()
        missing_replies = set()
        limit_replies = set()
        usage_replies = set()
        pending_replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                _title, lines = voice.help_panel(level)
                session_lines = [line for line in lines if "/sessions" in line]
                self.assertEqual(len(session_lines), 1)
                self.assertIn("/sessions remove", session_lines[0])
                help_lines.add(session_lines[0])
                line = voice.sessions_line(level, 3, "ULTRA", "REPO-NAME", "PROMPT-LINE")
                for piece in ("3", "ULTRA", "REPO-NAME", "PROMPT-LINE"):
                    self.assertIn(piece, line)
                self.assertNotIn("\n", line)
                line_replies.add(line)
                empty = voice.sessions_empty_reply(level)
                empty_replies.add(empty)
                removed = voice.sessions_removed_reply(level, 4)
                self.assertIn("4", removed)
                removed_replies.add(removed)
                in_use = voice.sessions_in_use_reply(level, 4)
                self.assertIn("4", in_use)
                self.assertIn("in use", in_use.lower())
                in_use_replies.add(in_use)
                missing = voice.sessions_missing_reply(level, 4)
                self.assertIn("4", missing)
                missing_replies.add(missing)
                limit = voice.sessions_limit_reply(level, 7)
                self.assertIn("7", limit)
                self.assertIn("20", limit)
                self.assertIn("remove", limit.lower())
                limit_replies.add(limit)
                usage = voice.sessions_usage_reply(level)
                self.assertIn("/sessions", usage.lower())
                usage_replies.add(usage)
                pending = voice.sessions_pending_reply(level)
                self.assertIn("sessions", pending.lower())
                pending_replies.add(pending)
                for reply in (line, empty, removed, in_use, missing, limit,
                              usage, pending):
                    self.assertNotIn("\n", reply)
                    if level == "MAX":
                        self.assertEqual(reply, reply.upper(), reply)
        self.assertEqual(len(help_lines), 5)
        self.assertEqual(len(line_replies), 5)
        self.assertEqual(len(empty_replies), 5)
        self.assertEqual(len(removed_replies), 5)
        self.assertEqual(len(in_use_replies), 5)
        self.assertEqual(len(missing_replies), 5)
        self.assertEqual(len(limit_replies), 5)
        self.assertEqual(len(usage_replies), 5)
        self.assertEqual(len(pending_replies), 5)

    def test_chat_sessions_no_secrets_in_any_saved_file(self):
        repo = self.make_repo(
            name="b34-secret-repo",
            calc="def add(a, b):\n    return a - b  # FILE_SECRET_CONTENT_B34\n",
            files={"notes.txt": "FILE_SECRET_CONTENT_B34\n"},
        )
        resolved = repo.resolve()
        sessions_dir = self.home / "Naroth" / "sessions"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        state_path = chat.user_state_path(self.home)
        session_path = chat.user_session_path(self.home)
        env_secret = "ENV_SECRET_VALUE_B34_12345"
        diff_secret = "FULL_DIFF_SECRET_B34_67890"
        base = dict(self._sample_report(), repo=str(resolved))
        base["changed_files"] = ["calc.py"]
        base["diff"] = (
            "diff --git a/calc.py b/calc.py\n"
            "--- a/calc.py\n+++ b/calc.py\n"
            "@@ -1,2 +1,2 @@\n"
            "-    return a - b  # FILE_SECRET_CONTENT_B34\n"
            f"+    return a + b  # {diff_secret}\n"
        )

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        with mock.patch.dict(os.environ, {"NAROTH_SECRET_B34": env_secret}):
            rc, out, stream, session = self._collect_chat(
                repo, "Smart",
                ["note alpha", "Fix add() so 2 + 3 = 5.", "/diff", "/exit"],
                plain=True, run_task_fn=fake_run,
            )
            self.assertEqual(rc, 0)
            for path in (state_path, session_path):
                if path.exists():
                    path.unlink()
            rc, out2, stream2, session2 = self._collect_chat(
                repo, "Ultra", ["second note beta", "/exit"], plain=True,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(stream2.getvalue(), "")
        saved_files = sorted(
            path for path in sessions_dir.rglob("*") if path.is_file()
        )
        saved_files.append(index_path)
        self.assertEqual(
            sorted(path.name for path in sessions_dir.iterdir()),
            ["session-1.json", "session-2.json"],
        )
        for saved_file in saved_files:
            self.assertEqual(saved_file.stat().st_mode & 0o777, 0o600)
            raw = saved_file.read_text(encoding="utf-8")
            self.assertLessEqual(
                len(raw.encode("utf-8")), session_resume.MAX_RESUME_BYTES,
            )
            for forbidden in (
                env_secret, "NAROTH_SECRET_B34", "FILE_SECRET_CONTENT_B34",
                diff_secret, "diff --git", "@@ -1",
            ):
                self.assertNotIn(forbidden, raw)
        index_saved = json.loads(index_path.read_text(encoding="utf-8"))
        self.assertEqual(set(index_saved), {"version", "count", "last"})
        self.assertEqual(index_saved, {"version": 1, "count": 2, "last": 2})
        self.assertLessEqual(
            index_path.stat().st_size, session_resume.MAX_SESSIONS_INDEX_BYTES,
        )
        saved = json.loads(
            (sessions_dir / "session-1.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            set(saved),
            {"version", "level", "repo", "undo_journal", "undo", "redo", "history"},
        )
        self.assertEqual(saved["level"], "Smart")
        self.assertEqual(saved["repo"], str(resolved))
        self.assertEqual(saved["history"][0]["prompt"], "note alpha")
        self.assertEqual(saved["history"][1]["prompt"],
                         "Fix add() so 2 + 3 = 5.")
        for entry in saved["history"]:
            self.assertEqual(set(entry), {"prompt", "reply"})
            self.assertLessEqual(
                len(entry["prompt"]), session_resume.MAX_RESUME_PROMPT_CHARS,
            )
            self.assertLessEqual(
                len(entry["reply"]), session_resume.MAX_RESUME_REPLY_CHARS,
            )

    def _assert_secret_scrubbed_in_saved_files(self, secrets):
        paths = [chat.user_session_path(self.home)]
        sessions_dir = self.home / "Naroth" / "sessions"
        if sessions_dir.is_dir():
            paths.extend(sorted(
                path for path in sessions_dir.rglob("*") if path.is_file()
            ))
        paths.append(self.home / "Naroth" / ".naroth-sessions.json")
        checked = 0
        for path in paths:
            if not path.is_file():
                continue
            checked += 1
            self.assertEqual(path.stat().st_mode & 0o777, 0o600, str(path))
            raw = path.read_text(encoding="utf-8")
            for secret in secrets:
                self.assertNotIn(secret, raw, f"secret leaked into {path}")
        self.assertGreaterEqual(checked, 3)

    def test_chat_scrub_token_shapes_not_saved_in_any_file(self):
        repo = self.make_repo(name="b35-token-shapes-repo")
        ghp = "ghp_" + "A1" * 18
        gho = "gho_" + "B2" * 18
        ghu = "ghu_" + "C3" * 18
        ghs = "ghs_" + "D4" * 18
        github_pat = "github_pat_" + "E5" * 10 + "_" + "F6" * 10
        aws_key = "AKIA" + "FAKE1234FAKE5678"
        slack = "xoxb-" + "000000000000-000000000000-fakefakefakefake"
        stripe_sk = "sk_live_" + "fake0123456789abcdef"
        stripe_rk = "rk_live_" + "fakefedcba9876543210"
        google_key = "AIza" + "SyFakeKey" + "0123456789abcdefghijklmnopq"
        api_key_value = "plainvalue1234567890"
        password_value = "hunter2fakevalue"
        secrets = [
            ghp, gho, ghu, ghs, github_pat, aws_key, slack, stripe_sk,
            stripe_rk, google_key, api_key_value, password_value,
        ]
        prompts = [
            f"github tokens {ghp} {gho} {ghu} {ghs}",
            f"pat {github_pat} AWS {aws_key} slack {slack}",
            f"stripe {stripe_sk} {stripe_rk} google {google_key}",
            f"note API_KEY={api_key_value} and password: {password_value}",
        ]
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", prompts + ["/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        for secret in secrets:
            self.assertNotIn(secret, out)
        self._assert_secret_scrubbed_in_saved_files(secrets)
        saved = json.loads(
            (self.home / "Naroth" / "sessions" / "session-1.json").read_text(
                encoding="utf-8"),
        )
        self.assertEqual(
            saved["history"][0]["prompt"],
            "github tokens [redacted] [redacted] [redacted] [redacted]",
        )
        for entry in saved["history"]:
            self.assertIn("[redacted]", entry["prompt"])

    def test_chat_scrub_bearer_header_not_saved(self):
        repo = self.make_repo(name="b35-bearer-repo")
        bearer_value = "fakeBearerToken1234567890"
        prompt = "note Authorization: Bearer " + bearer_value + " for the call"
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", [prompt, "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn(bearer_value, out)
        self._assert_secret_scrubbed_in_saved_files([bearer_value])
        saved = json.loads(
            (self.home / "Naroth" / "sessions" / "session-1.json").read_text(
                encoding="utf-8"),
        )
        self.assertIn("[redacted]", saved["history"][0]["prompt"])
        self.assertNotIn("fakeBearerToken", saved["history"][0]["prompt"])

    def test_chat_scrub_pem_private_key_not_saved(self):
        repo = self.make_repo(name="b35-pem-repo")
        pem_body = "MIIEfakekeybodylineAAAABBBBCCCCDDDD"
        pem = (
            "-----BEGIN " + "RSA PRIVATE KEY-----\n"
            + pem_body + "\n"
            + "-----END " + "RSA PRIVATE KEY-----"
        )
        prompt = "here is the key:\n" + pem + "\nthanks"
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", [prompt, "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn(pem_body, out)
        self._assert_secret_scrubbed_in_saved_files([pem_body])
        saved_raw = (
            self.home / "Naroth" / "sessions" / "session-1.json"
        ).read_text(encoding="utf-8")
        self.assertNotIn("PRIVATE KEY", saved_raw)
        self.assertIn("[redacted]", saved_raw)
        self.assertNotIn("BEGIN RSA", saved_raw)

    def test_chat_scrub_jwt_not_saved(self):
        repo = self.make_repo(name="b35-jwt-repo")
        jwt_header = "eyJhbGciOiJIUzI1NiJ9"
        jwt_payload = "eyJzdWIiOiJmYWtlLXVzZXIifQ"
        jwt_signature = "ZmFrZXNpZ25hdHVyZVZhbHVl"
        jwt = ".".join([jwt_header, jwt_payload, jwt_signature])
        prompt = "verify JWT " + jwt + " now"
        rc, out, stream, session = self._collect_chat(
            repo, "Smart", [prompt, "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        for piece in (jwt, jwt_signature):
            self.assertNotIn(piece, out)
        self._assert_secret_scrubbed_in_saved_files([jwt, jwt_signature])
        saved_raw = (
            self.home / "Naroth" / "sessions" / "session-1.json"
        ).read_text(encoding="utf-8")
        self.assertNotIn(jwt_header, saved_raw)
        self.assertIn("[redacted]", saved_raw)

    def test_chat_scrub_plain_env_value_not_saved(self):
        repo = self.make_repo(name="b35-plain-env-repo")
        env_value = "plain-env-value-b35-12345"
        prompt = "value is " + env_value + " end"
        with mock.patch.dict(os.environ, {"NAROTH_PLAIN_B35": env_value}):
            rc, out, stream, session = self._collect_chat(
                repo, "Smart", [prompt, "/exit"], plain=True,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(stream.getvalue(), "")
            self.assertNotIn(env_value, out)
            self._assert_secret_scrubbed_in_saved_files([env_value])
            user_raw = chat.user_session_path(self.home).read_text(encoding="utf-8")
            self.assertNotIn(env_value, user_raw)
            self.assertIn("[redacted]", user_raw)
        saved = json.loads(
            (self.home / "Naroth" / "sessions" / "session-1.json").read_text(
                encoding="utf-8"),
        )
        self.assertIn("[redacted]", saved["history"][0]["prompt"])
        self.assertIn("value is", saved["history"][0]["prompt"])

    def test_chat_scrub_legacy_files_cleaned_on_start_with_backup(self):
        repo = self.make_repo(name="b35-legacy-clean-repo")
        resolved = repo.resolve()
        token = "ghp_" + "G7" * 18
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJmYWtlIn0.ZmFrZXNpZ25hdHVyZQ"
        user_path = self.home / ".naroth" / "session.json"
        user_backup = self.home / ".naroth" / "session.json.bak"
        legacy_path = self.home / "Naroth" / ".naroth-session.json"
        legacy_backup = self.home / "Naroth" / ".naroth-session.json.bak"
        session_one = self.home / "Naroth" / "sessions" / "session-1.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        user_doc = {
            "budget": 6,
            "folded": 0,
            "kept": 2,
            "summary": "",
            "turns": [
                {"kind": "chat", "text": "use " + token + " now", "reply": "ok"},
                {"kind": "chat", "text": "keep this note", "reply": "fine"},
            ],
            "folded_tasks": 0,
            "folded_chat": 0,
            "last_folded_status": "",
            "repo": str(resolved),
        }
        legacy_doc = {
            "version": 1,
            "level": "Ultra",
            "repo": str(resolved),
            "undo_journal": str(undo_journal.undo_journal_path(self.home)),
            "undo": 0,
            "redo": 0,
            "history": [
                {"prompt": "legacy jwt " + jwt, "reply": "legacy reply"},
                {"prompt": "keep legacy note", "reply": "keep reply"},
            ],
        }
        user_raw = (
            json.dumps(user_doc, indent=2, ensure_ascii=False, sort_keys=True)
            + "\n"
        ).encode("utf-8")
        legacy_raw = (
            json.dumps(legacy_doc, indent=2, ensure_ascii=False, sort_keys=True)
            + "\n"
        ).encode("utf-8")
        self._clear_saved_sessions()
        user_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        user_path.write_bytes(user_raw)
        os.chmod(user_path, 0o600)
        legacy_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        legacy_path.write_bytes(legacy_raw)
        os.chmod(legacy_path, 0o600)

        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/status", "/exit"], plain=True,
            continue_session=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertEqual(out.count("cleaned old session file"), 1)
        self.assertEqual(out.count("migrated old session file to session 1"), 1)
        self.assertIn("backup kept", out)
        self.assertNotIn(token, out)
        self.assertNotIn(jwt, out)
        self.assertNotIn("ZmFrZXNpZ25hdHVyZQ", out)
        self.assertIn("cleaned", out.lower())
        self.assertIn("redacted", out.lower())
        self.assertEqual(user_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(user_backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(legacy_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(legacy_backup.stat().st_mode & 0o777, 0o600)
        user_saved = json.loads(user_path.read_text(encoding="utf-8"))
        user_backup_saved = json.loads(user_backup.read_text(encoding="utf-8"))
        self.assertEqual(user_backup_saved, user_saved)
        user_backup_raw = user_backup.read_text(encoding="utf-8")
        self.assertNotIn(token, user_backup_raw)
        self.assertNotEqual(user_backup.read_bytes(), user_raw)
        self.assertIn("[redacted]", user_backup_raw)
        self.assertEqual(user_backup_saved["turns"][1]["text"], "keep this note")
        self.assertNotIn(token, user_saved["turns"][0]["text"])
        self.assertIn("[redacted]", user_saved["turns"][0]["text"])
        self.assertEqual(user_saved["turns"][1]["text"], "keep this note")
        legacy_saved = json.loads(legacy_path.read_text(encoding="utf-8"))
        legacy_backup_saved = json.loads(legacy_backup.read_text(encoding="utf-8"))
        self.assertEqual(legacy_backup_saved, legacy_saved)
        legacy_backup_raw = legacy_backup.read_text(encoding="utf-8")
        self.assertNotIn(jwt, legacy_backup_raw)
        self.assertNotEqual(legacy_backup.read_bytes(), legacy_raw)
        self.assertIn("[redacted]", legacy_backup_raw)
        self.assertEqual(legacy_backup_saved["history"][1]["prompt"], "keep legacy note")
        self.assertNotIn(jwt, legacy_saved["history"][0]["prompt"])
        self.assertIn("[redacted]", legacy_saved["history"][0]["prompt"])
        self.assertEqual(legacy_saved["history"][1]["prompt"], "keep legacy note")
        self.assertTrue(session_one.is_file())
        self.assertEqual(session_one.stat().st_mode & 0o777, 0o600)
        migrated = json.loads(session_one.read_text(encoding="utf-8"))
        self.assertNotIn(jwt, migrated["history"][0]["prompt"])
        self.assertIn("[redacted]", migrated["history"][0]["prompt"])
        self.assertEqual(migrated["history"][1]["prompt"], "keep legacy note")
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 1, "last": 1},
        )
        self.assertEqual(session.level, "Ultra")
        self.assertEqual(session.repo, resolved)
        self.assertNotIn(token, json.dumps(
            [turn["text"] for turn in session.turns], ensure_ascii=False))
        self.assertNotIn(jwt, json.dumps(
            [turn["text"] for turn in session.turns], ensure_ascii=False))

        user_backup_before = user_backup.read_bytes()
        legacy_backup_before = legacy_backup.read_bytes()
        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/status", "/exit"], plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertNotIn("cleaned old session file", out)
        self.assertEqual(user_backup.read_bytes(), user_backup_before)
        self.assertEqual(legacy_backup.read_bytes(), legacy_backup_before)
        self.assertNotIn(token, (self.home / ".naroth" / "session.json").read_text(
            encoding="utf-8"))

    def test_chat_scrub_existing_numbered_session_and_sessions_list(self):
        repo = self.make_repo(name="b35-numbered-clean-repo")
        resolved = repo.resolve()
        token = "ghp_" + "H8" * 18
        sessions_dir = self.home / "Naroth" / "sessions"
        session_one = sessions_dir / "session-1.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        self._clear_saved_sessions()
        sessions_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        document = {
            "version": 1,
            "level": "Smart",
            "repo": str(resolved),
            "undo_journal": str(undo_journal.undo_journal_path(self.home)),
            "undo": 0,
            "redo": 0,
            "history": [
                {"prompt": "old prompt " + token, "reply": "old reply"},
            ],
        }
        session_one.write_text(
            json.dumps(document, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.chmod(session_one, 0o600)
        index_path.write_text(
            json.dumps({"version": 1, "count": 1, "last": 1}, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.chmod(index_path, 0o600)
        for path in (chat.user_state_path(self.home), chat.user_session_path(self.home)):
            if path.exists():
                path.unlink()

        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/sessions", "/exit"], plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn(token, out)
        self.assertEqual(out.count("cleaned saved session file"), 1)
        self.assertIn("redacted", out.lower())
        raw = session_one.read_text(encoding="utf-8")
        self.assertNotIn(token, raw)
        self.assertIn("[redacted]", raw)
        self.assertEqual(json.loads(raw)["history"][0]["prompt"],
                         "old prompt [redacted]")
        self.assertNotIn(token, index_path.read_text(encoding="utf-8"))

    def test_chat_scrub_keeps_normal_prompt_unchanged(self):
        repo = self.make_repo(name="b35-normal-prompt-repo")
        prompts = [
            "note alpha: key=value timeout=30 stays as typed.",
            "Fix add() so 2 + 3 = 5.",
        ]
        base = dict(self._sample_report(), repo=str(repo.resolve()))

        def fake_run(_repo, **kwargs):
            return dict(base, level=kwargs.get("level", "Smart"),
                        goal=kwargs.get("task"))

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", prompts + ["/exit"], plain=True,
            run_task_fn=fake_run,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        user_saved = json.loads(
            chat.user_session_path(self.home).read_text(encoding="utf-8"),
        )
        self.assertEqual(
            [turn["text"] for turn in user_saved["turns"]], prompts,
        )
        numbered = json.loads(
            (self.home / "Naroth" / "sessions" / "session-1.json").read_text(
                encoding="utf-8"),
        )
        self.assertEqual(
            [entry["prompt"] for entry in numbered["history"]], prompts,
        )
        for path in (
            chat.user_session_path(self.home),
            self.home / "Naroth" / "sessions" / "session-1.json",
        ):
            self.assertNotIn("[redacted]", path.read_text(encoding="utf-8"))

    def test_chat_sessions_new_session_does_not_show_previous_prompts(self):
        repo = self.make_repo(name="b36-session-isolation-repo")
        sessions_dir = self.home / "Naroth" / "sessions"
        session_one = sessions_dir / "session-1.json"
        session_two = sessions_dir / "session-2.json"
        rc, out1, stream1, one = self._collect_chat(
            repo, "Smart", ["alpha session one prompt", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream1.getvalue(), "")
        self.assertEqual([turn["text"] for turn in one.turns],
                         ["alpha session one prompt"])
        self.assertTrue(session_one.is_file())
        self.assertIn(
            "alpha session one prompt",
            chat.user_session_path(self.home).read_text(encoding="utf-8"),
        )

        rc, out2, stream2, two = self._collect_chat(
            repo, "Smart", ["/status", "beta session two prompt", "/status", "/exit"],
            plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream2.getvalue(), "")
        self.assertNotIn("\x1b", out2)
        flat = self._flat_panel_text(out2)
        self.assertIn("history: 0 turn(s)", flat)
        self.assertIn("history: 1 turn(s)", flat)
        self.assertLess(flat.index("history: 0 turn(s)"),
                        flat.index("history: 1 turn(s)"))
        self.assertIn("context: 0 folded, 0 kept", flat)
        self.assertNotIn("alpha session one prompt", out2)
        self.assertEqual([turn["text"] for turn in two.turns],
                         ["beta session two prompt"])
        self.assertTrue(session_two.is_file())
        raw_two = session_two.read_text(encoding="utf-8")
        saved_two = json.loads(raw_two)
        self.assertEqual([item["prompt"] for item in saved_two["history"]],
                         ["beta session two prompt"])
        self.assertNotIn("alpha session one prompt", raw_two)
        raw_one = session_one.read_text(encoding="utf-8")
        self.assertIn("alpha session one prompt", raw_one)
        self.assertNotIn("beta session two prompt", raw_one)

    def test_chat_sessions_continue_number_shows_only_own_prompts_and_replies(self):
        repo = self.make_repo(name="b36-continue-own-repo")
        resolved = repo.resolve()
        sessions_dir = self.home / "Naroth" / "sessions"
        session_one = sessions_dir / "session-1.json"
        rc, out1, stream1, one = self._collect_chat(
            repo, "Ultra", ["alpha one", "alpha two", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream1.getvalue(), "")
        replies_one = [turn["reply"] for turn in one.turns]
        rc, out2, stream2, two = self._collect_chat(
            repo, "Super", ["beta one", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream2.getvalue(), "")
        self.assertTrue((sessions_dir / "session-2.json").is_file())
        before_one = session_one.read_bytes()

        rc, out, stream, resumed = self._collect_chat(
            None, None, ["/status", "/exit"], plain=True,
            continue_session=1, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertIn(voice.resume_reply("Ultra", str(resolved)), out)
        self.assertIn("history: 2 turn(s)", self._flat_panel_text(out))
        self.assertEqual(resumed.level, "Ultra")
        self.assertEqual(resumed.repo, resolved)
        self.assertEqual([turn["text"] for turn in resumed.turns],
                         ["alpha one", "alpha two"])
        self.assertEqual([turn["reply"] for turn in resumed.turns], replies_one)
        self.assertNotIn("beta one", [turn["text"] for turn in resumed.turns])
        self.assertEqual([turn["text"] for turn in two.turns], ["beta one"])
        self.assertEqual(session_one.read_bytes(), before_one)

    def test_chat_sessions_legacy_import_lands_only_in_session_one(self):
        repo = self.make_repo(name="b36-legacy-isolation-repo")
        resolved = repo.resolve()
        legacy_path = self.home / "Naroth" / ".naroth-session.json"
        sessions_dir = self.home / "Naroth" / "sessions"
        session_one = sessions_dir / "session-1.json"
        session_two = sessions_dir / "session-2.json"
        legacy_document = {
            "version": 1,
            "level": "Smart",
            "repo": str(resolved),
            "undo_journal": str(undo_journal.undo_journal_path(self.home)),
            "undo": 0,
            "redo": 0,
            "history": [
                {"prompt": "legacy only prompt", "reply": "legacy only reply"},
            ],
        }
        legacy_raw = (
            json.dumps(legacy_document, indent=2, ensure_ascii=False, sort_keys=True)
            + "\n"
        ).encode("utf-8")
        legacy_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        legacy_path.write_bytes(legacy_raw)
        os.chmod(legacy_path, 0o600)

        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["second session prompt", "/sessions", "/exit"],
            plain=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("Traceback", out)
        self.assertEqual(out.count("migrated old session file to session 1"), 1)
        self.assertEqual(legacy_path.read_bytes(), legacy_raw)
        self.assertEqual(json.loads(session_one.read_text(encoding="utf-8")),
                         legacy_document)
        self.assertTrue(session_two.is_file())
        raw_two = session_two.read_text(encoding="utf-8")
        saved_two = json.loads(raw_two)
        self.assertEqual([item["prompt"] for item in saved_two["history"]],
                         ["second session prompt"])
        self.assertNotIn("legacy only prompt", raw_two)
        self.assertEqual([turn["text"] for turn in session.turns],
                         ["second session prompt"])
        shared_raw = chat.user_session_path(self.home).read_text(encoding="utf-8")
        self.assertNotIn("legacy only prompt", shared_raw)
        self.assertIn("second session prompt", shared_raw)
        lines = [line for line in out.splitlines()
                 if re.match(r"^#\d+ ", line)]
        self.assertEqual(len(lines), 2)
        by_number = {
            int(re.search(r"#(\d+)", line).group(1)): line for line in lines
        }
        self.assertIn("legacy only prompt", by_number[1])
        self.assertNotIn("legacy only prompt", by_number[2])
        self.assertIn("second session prompt", by_number[2])

        before_one = session_one.read_bytes()
        rc, out1, stream1, resumed = self._collect_chat(
            None, None, ["/status", "/exit"], plain=True,
            continue_session=1, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream1.getvalue(), "")
        self.assertEqual([turn["text"] for turn in resumed.turns],
                         ["legacy only prompt"])
        self.assertEqual(session_one.read_bytes(), before_one)

    def test_chat_sessions_fresh_home_starts_with_empty_prompt_list(self):
        repo = self.make_repo(name="b36-fresh-home-repo")
        fresh_home = self.root / "b36-fresh-home"
        fresh_home.mkdir()
        writer = self._FakeWriter()
        stream = io.StringIO()
        inputs = iter(["/status", "/sessions", "/exit"])
        session = chat.ChatSession(
            repo=repo, level="Smart", plain=True, stream=stream, writer=writer,
            width=80, home=fresh_home, input_fn=lambda _prompt: next(inputs),
        )
        self.assertEqual(session.run(), 0)
        out = writer.text()
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertEqual(session.turns, [])
        flat = self._flat_panel_text(out)
        self.assertIn("history: 0 turn(s)", flat)
        self.assertNotIn("history: 1 turn(s)", flat)
        self.assertIn("context: 0 folded, 0 kept", flat)
        self.assertIn(voice.sessions_empty_reply("Smart"), out)
        self.assertFalse(chat.user_session_path(fresh_home).exists())
        saved = json.loads(
            (fresh_home / "Naroth" / "sessions" / "session-1.json").read_text(
                encoding="utf-8",
            ),
        )
        self.assertEqual(saved["history"], [])

    def test_chat_sessions_shared_legacy_file_imports_once_into_session_one(self):
        repo = self.make_repo(name="b36-shared-legacy-import-repo")
        resolved = repo.resolve()
        shared_path = self.home / ".naroth" / "session.json"
        sessions_dir = self.home / "Naroth" / "sessions"
        session_one = sessions_dir / "session-1.json"
        session_two = sessions_dir / "session-2.json"
        index_path = self.home / "Naroth" / ".naroth-sessions.json"
        document = {
            "budget": 6,
            "folded": 1,
            "kept": 2,
            "summary": "old summary",
            "turns": [
                {"kind": "chat", "text": "shared legacy alpha", "reply": "old reply alpha"},
                {"kind": "chat", "text": "shared legacy beta", "reply": "old reply beta"},
            ],
            "folded_tasks": 0,
            "folded_chat": 1,
            "last_folded_status": "",
            "repo": str(resolved),
        }
        raw = (
            json.dumps(document, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        ).encode("utf-8")
        shared_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        shared_path.write_bytes(raw)
        os.chmod(shared_path, 0o600)

        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/sessions", "/status", "/exit"], plain=True,
            continue_session=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("Traceback", out)
        self.assertEqual(out.count("migrated old session file to session 1"), 1)
        self.assertEqual(shared_path.read_bytes(), raw)
        self.assertTrue(session_one.is_file())
        self.assertEqual(session_one.stat().st_mode & 0o777, 0o600)
        saved_one = json.loads(session_one.read_text(encoding="utf-8"))
        self.assertEqual(
            [entry["prompt"] for entry in saved_one["history"]],
            ["shared legacy alpha", "shared legacy beta"],
        )
        self.assertEqual(
            [entry["reply"] for entry in saved_one["history"]],
            ["old reply alpha", "old reply beta"],
        )
        self.assertEqual(saved_one["repo"], str(resolved))
        self.assertEqual(
            sorted(path.name for path in sessions_dir.iterdir()),
            ["session-1.json"],
        )
        self.assertEqual(
            json.loads(index_path.read_text(encoding="utf-8")),
            {"version": 1, "count": 1, "last": 1},
        )
        self.assertEqual(
            [turn["text"] for turn in session.turns],
            ["shared legacy alpha", "shared legacy beta"],
        )
        self.assertEqual(
            [turn["reply"] for turn in session.turns],
            ["old reply alpha", "old reply beta"],
        )
        before_one = session_one.read_bytes()

        rc, out2, stream2, fresh = self._collect_chat(
            None, "Smart", ["/status", "/sessions", "/exit"], plain=True,
            cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream2.getvalue(), "")
        self.assertEqual(out2.count("migrated old session file to session 1"), 0)
        self.assertEqual(fresh.turns, [])
        self.assertEqual(session_one.read_bytes(), before_one)
        self.assertEqual(shared_path.read_bytes(), raw)

        rc, out3, stream3, two = self._collect_chat(
            repo, "Smart", ["new session only prompt", "/exit"], plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream3.getvalue(), "")
        self.assertEqual(out3.count("migrated old session file to session 1"), 0)
        self.assertTrue(session_two.is_file())
        raw_two = session_two.read_text(encoding="utf-8")
        saved_two = json.loads(raw_two)
        self.assertEqual(
            [entry["prompt"] for entry in saved_two["history"]],
            ["new session only prompt"],
        )
        for old in ("shared legacy alpha", "shared legacy beta"):
            self.assertNotIn(old, raw_two)
        self.assertEqual([turn["text"] for turn in two.turns],
                         ["new session only prompt"])
        self.assertEqual(session_one.read_bytes(), before_one)

        rc, out4, stream4, resumed = self._collect_chat(
            None, None, ["/status", "/exit"], plain=True,
            continue_session=1, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream4.getvalue(), "")
        self.assertEqual(
            [turn["text"] for turn in resumed.turns],
            ["shared legacy alpha", "shared legacy beta"],
        )
        self.assertEqual(session_one.read_bytes(), before_one)

    def test_chat_scrub_multiline_pem_split_across_turns_not_saved(self):
        repo = self.make_repo(name="b36-pem-turns-repo")
        pem_body = "MIIEfakekeybodylineAAAABBBBCCCCDDDD"
        begin_line = "-----BEGIN RSA PRIVATE KEY-----"
        end_line = "-----END RSA PRIVATE KEY-----"
        rc, out, stream, session = self._collect_chat(
            repo, "Smart",
            ["key note:", begin_line, pem_body, end_line, "after key", "/exit"],
            plain=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn(pem_body, out)
        self.assertNotIn("PRIVATE KEY", out)
        user_path = chat.user_session_path(self.home)
        session_one = self.home / "Naroth" / "sessions" / "session-1.json"
        for path in (user_path, session_one):
            self.assertTrue(path.is_file())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            raw = path.read_text(encoding="utf-8")
            for forbidden in (pem_body, "PRIVATE KEY", "BEGIN RSA", "END RSA"):
                self.assertNotIn(forbidden, raw)
            self.assertGreaterEqual(raw.count("[redacted]"), 3)
        user_saved = json.loads(user_path.read_text(encoding="utf-8"))
        self.assertEqual(
            [turn["text"] for turn in user_saved["turns"]],
            ["key note:", "[redacted]", "[redacted]", "[redacted]", "after key"],
        )
        numbered = json.loads(session_one.read_text(encoding="utf-8"))
        self.assertEqual(
            [entry["prompt"] for entry in numbered["history"]],
            ["key note:", "[redacted]", "[redacted]", "[redacted]", "after key"],
        )

    def test_chat_scrub_goal_box_shows_same_redacted_goal_as_file(self):
        repo = self.make_repo(name="b36-goal-redact-repo")
        token = "ghp_" + "A1" * 18
        raw_goal = "Please fix add in calc.py. Use token " + token + " for the request."
        clean_goal = "Please fix add in calc.py. Use token [redacted] for the request."
        base = dict(self._sample_report(), repo=str(repo.resolve()))
        seen = {}

        def fake_run(_repo, **kwargs):
            seen["task"] = kwargs.get("task")
            return dict(base, level=kwargs.get("level", "Smart"), goal=raw_goal)

        rc, out, stream, session = self._collect_chat(
            repo, "Smart", [raw_goal, "/status", "/exit"], plain=True,
            run_task_fn=fake_run,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn(token, out)
        flat = self._flat_panel_text(out)
        self.assertIn("goal: " + clean_goal, flat)
        self.assertIn("last goal: " + clean_goal, flat)
        self.assertEqual(seen["task"], clean_goal)
        user_path = chat.user_session_path(self.home)
        session_one = self.home / "Naroth" / "sessions" / "session-1.json"
        user_saved = json.loads(user_path.read_text(encoding="utf-8"))
        task_turn = next(
            turn for turn in user_saved["turns"] if turn.get("kind") == "task"
        )
        self.assertEqual(task_turn["text"], clean_goal)
        numbered = json.loads(session_one.read_text(encoding="utf-8"))
        self.assertEqual(numbered["history"][0]["prompt"], clean_goal)
        for path in (user_path, session_one):
            self.assertNotIn(token, path.read_text(encoding="utf-8"))

    def test_chat_scrub_backups_scrub_secrets_and_pem_at_0600(self):
        repo = self.make_repo(name="b36-backup-pem-repo")
        resolved = repo.resolve()
        token = "ghp_" + "C9" * 18
        pem_body = "MIIEbackupbodylineAAAABBBBCCCCDDDD"
        begin_line = "-----BEGIN RSA PRIVATE KEY-----"
        end_line = "-----END RSA PRIVATE KEY-----"
        user_path = self.home / ".naroth" / "session.json"
        user_backup = self.home / ".naroth" / "session.json.bak"
        legacy_path = self.home / "Naroth" / ".naroth-session.json"
        legacy_backup = self.home / "Naroth" / ".naroth-session.json.bak"
        session_one = self.home / "Naroth" / "sessions" / "session-1.json"
        user_doc = {
            "budget": 6,
            "folded": 0,
            "kept": 6,
            "summary": "",
            "turns": [
                {"kind": "chat", "text": "before key", "reply": "ok"},
                {"kind": "chat", "text": begin_line, "reply": "ok"},
                {"kind": "chat", "text": pem_body, "reply": "ok"},
                {"kind": "chat", "text": end_line, "reply": "ok"},
                {"kind": "chat", "text": "use " + token + " now", "reply": "ok"},
                {"kind": "chat", "text": "keep this note", "reply": "ok"},
            ],
            "folded_tasks": 0,
            "folded_chat": 0,
            "last_folded_status": "",
            "repo": str(resolved),
        }
        legacy_doc = {
            "version": 1,
            "level": "Smart",
            "repo": str(resolved),
            "undo_journal": str(undo_journal.undo_journal_path(self.home)),
            "undo": 0,
            "redo": 0,
            "history": [
                {"prompt": "legacy start", "reply": "ok"},
                {"prompt": begin_line, "reply": "ok"},
                {"prompt": pem_body, "reply": "ok"},
                {"prompt": end_line, "reply": "ok"},
                {"prompt": "legacy token " + token, "reply": "ok"},
                {"prompt": "keep legacy note", "reply": "ok"},
            ],
        }
        user_raw = (
            json.dumps(user_doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        ).encode("utf-8")
        legacy_raw = (
            json.dumps(legacy_doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        ).encode("utf-8")
        user_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        user_path.write_bytes(user_raw)
        os.chmod(user_path, 0o600)
        legacy_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        legacy_path.write_bytes(legacy_raw)
        os.chmod(legacy_path, 0o600)

        rc, out, stream, session = self._collect_chat(
            None, "Smart", ["/status", "/exit"], plain=True,
            continue_session=True, cwd=self.root,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(stream.getvalue(), "")
        self.assertNotIn("\x1b", out)
        self.assertNotIn(token, out)
        self.assertNotIn(pem_body, out)
        self.assertEqual(out.count("cleaned old session file"), 1)
        self.assertEqual(out.count("migrated old session file to session 1"), 1)
        for path, backup, original_raw, keep_text in (
            (user_path, user_backup, user_raw, "keep this note"),
            (legacy_path, legacy_backup, legacy_raw, "keep legacy note"),
        ):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            raw = path.read_text(encoding="utf-8")
            backup_raw = backup.read_text(encoding="utf-8")
            self.assertNotEqual(backup.read_bytes(), original_raw)
            self.assertEqual(json.loads(backup_raw), json.loads(raw))
            self.assertIn(keep_text, backup_raw)
            self.assertIn("[redacted]", backup_raw)
            for forbidden in (token, pem_body, "PRIVATE KEY", "BEGIN RSA", "END RSA"):
                self.assertNotIn(forbidden, raw)
                self.assertNotIn(forbidden, backup_raw)
        self.assertTrue(session_one.is_file())
        self.assertEqual(session_one.stat().st_mode & 0o777, 0o600)
        session_one_raw = session_one.read_text(encoding="utf-8")
        for forbidden in (token, pem_body, "PRIVATE KEY", "BEGIN RSA", "END RSA"):
            self.assertNotIn(forbidden, session_one_raw)
        migrated = json.loads(session_one_raw)
        self.assertEqual(migrated["history"][-1]["prompt"], "keep legacy note")
        self.assertGreaterEqual(session_one_raw.count("[redacted]"), 4)


    def test_doc_test_count_line_matches_unittest_loader(self):
        doc_path = NAROTH_DIR.parent / "collaboration" / "laptop-coding-cli.md"
        doc = doc_path.read_text(encoding="utf-8")
        lines = doc.splitlines()
        claim = next(
            line for line in lines
            if "Saved session files and `.bak` backups" in line
        )
        count = unittest.defaultTestLoader.loadTestsFromModule(
            sys.modules[__name__]
        ).countTestCases()
        self.assertGreater(count, 0)
        self.assertIn("(test count: see the loader)", claim)
        self.assertEqual(count, EXPECTED_CLI_TEST_COUNT)
        self.assertIsNone(
            _doc_cli_test_count_problem(doc, count, EXPECTED_CLI_TEST_COUNT)
        )
        self.assertIsNotNone(
            _doc_cli_test_count_problem(doc, count + 1, EXPECTED_CLI_TEST_COUNT)
        )

    def test_one_shot_prompt_json_shape_exit_zero_and_session_recorded(self):
        repo = self.make_repo(name="oneshot-pass")
        resolved = repo.resolve()
        before = (repo / "calc.py").read_text(encoding="utf-8")
        task = "Fix add() so 2 + 3 = 5."

        proc = self.run_cli(
            "--repo", repo, "--allow-tests", "-p", task, "--json",
        )

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(list(data.keys()), [
            "level", "repo", "status", "changed_files", "tests_run",
            "tests_passed", "tests_failed", "failed_tests", "exit_code", "message",
        ])
        self.assertEqual(data["level"], "Smart")
        self.assertEqual(data["repo"], str(resolved))
        self.assertEqual(data["status"], "passed_unverified")
        self.assertEqual(data["changed_files"], ["calc.py"])
        self.assertEqual(data["tests_run"], 1)
        self.assertEqual(data["tests_passed"], 1)
        self.assertEqual(data["tests_failed"], 0)
        self.assertEqual(data["failed_tests"], [])
        self.assertEqual(data["exit_code"], 0)
        self.assertIsInstance(data["message"], str)
        self.assertTrue(data["message"])
        self.assertNotIn("\x1b", proc.stdout)
        self.assertNotIn("OMNIVARETH", proc.stdout)
        self.assertNotIn("naroth planner", proc.stdout)
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

        user_path = chat.user_session_path(self.home)
        session_one = self.home / "Naroth" / "sessions" / "session-1.json"
        for path in (user_path, session_one):
            self.assertTrue(path.is_file())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        user_saved = json.loads(user_path.read_text(encoding="utf-8"))
        self.assertEqual(user_saved["turns"][0]["kind"], "task")
        self.assertEqual(user_saved["turns"][0]["text"], task)
        numbered = json.loads(session_one.read_text(encoding="utf-8"))
        self.assertEqual(numbered["history"][0]["prompt"], task)
        self.assertEqual(numbered["level"], "Smart")

    def test_one_shot_prompt_exit_one_when_tests_fail(self):
        failing_test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "    def test_always_fails(self):\n"
            "        self.assertEqual(1, 2)\n"
        )
        repo = self.make_repo(test=failing_test, name="oneshot-tests-fail")
        proc = self.run_cli(
            "--repo", repo, "--allow-tests",
            "-p", "Fix add() so 2 + 3 = 5.", "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "tests_failed")
        self.assertEqual(data["changed_files"], ["calc.py"])
        self.assertEqual(data["tests_run"], 2)
        self.assertEqual(data["tests_passed"], 1)
        self.assertEqual(data["tests_failed"], 1)
        self.assertEqual(data["exit_code"], 1)
        self.assertIn("tests failed", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)

    def test_one_shot_prompt_exit_two_usage_errors(self):
        proc = self.run_cli("--prompt", "", cwd=self.root)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("error", proc.stderr.lower())
        self.assertIn("prompt", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)

        empty_stdin = self.run_cli(
            "--prompt", "-", cwd=self.root, input_text="  \n",
        )
        self.assertEqual(empty_stdin.returncode, 2)
        self.assertEqual(empty_stdin.stdout, "")
        self.assertIn("stdin", empty_stdin.stderr.lower())

        missing_value = self.run_cli("-p", cwd=self.root)
        self.assertEqual(missing_value.returncode, 2)
        self.assertIn("error", missing_value.stderr.lower())

        bad_flag = self.run_cli(
            "--prompt", "Fix add() so 2 + 3 = 5.", "--root", cwd=self.root,
        )
        self.assertEqual(bad_flag.returncode, 2)
        self.assertIn("--full-access", bad_flag.stderr)
        self.assertNotIn("Traceback", bad_flag.stderr)

    def test_one_shot_prompt_exit_three_no_repo(self):
        cwd = self.root / "empty-cwd"
        cwd.mkdir()
        proc = self.run_cli(
            "--prompt", "Fix add() so 2 + 3 = 5.", "--allow-tests", cwd=cwd,
        )
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertIn("no repository", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)

        as_json = self.run_cli(
            "--prompt", "Fix add() so 2 + 3 = 5.", "--json", cwd=cwd,
        )
        self.assertEqual(as_json.returncode, 3, as_json.stderr)
        data = json.loads(as_json.stdout)
        self.assertEqual(data["status"], "no_repo")
        self.assertEqual(data["repo"], "")
        self.assertEqual(data["changed_files"], [])
        self.assertEqual(data["tests_run"], 0)
        self.assertEqual(data["tests_passed"], 0)
        self.assertEqual(data["tests_failed"], 0)
        self.assertEqual(data["exit_code"], 3)
        self.assertIn("no repository", data["message"].lower())
        self.assertIn("no repository", as_json.stderr.lower())

    def test_one_shot_prompt_exit_four_incomplete_and_blocked_path(self):
        repo = self.make_repo(name="oneshot-incomplete")
        proc = self.run_cli(
            "--repo", repo, "--allow-tests", "--json",
            "-p", "Add a web server with routes and a database.",
        )
        self.assertEqual(proc.returncode, 4, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "planner_failed")
        self.assertEqual(data["exit_code"], 4)
        self.assertEqual(data["changed_files"], [])
        self.assertEqual(data["tests_run"], 0)
        self.assertIn("planner", data["message"].lower())
        self.assertIn("planner", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)

        missing = self.root / "missing-repo"
        blocked = self.run_cli(
            "--repo", missing, "--allow-tests",
            "-p", "Fix add() so 2 + 3 = 5.",
        )
        self.assertEqual(blocked.returncode, 4, blocked.stderr)
        self.assertEqual(blocked.stdout, "")
        self.assertIn("blocked path", blocked.stderr.lower())
        self.assertNotIn("Traceback", blocked.stderr)

    def test_one_shot_prompt_level_override_not_persisted_and_remembered_level_used(self):
        repo = self.make_repo(name="oneshot-level")
        state_path = chat.user_state_path(self.home)
        state_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        state_path.write_text(
            json.dumps({"level": "Ultra", "approval": False}) + "\n",
            encoding="utf-8",
        )
        task = "Fix add() so 2 + 3 = 5."

        remembered = self.run_cli("--repo", repo, "--allow-tests", "-p", task)
        self.assertEqual(remembered.returncode, 0, remembered.stderr)
        self.assertIn("Ultra one-shot summary", remembered.stdout)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["level"], "Ultra")
        first_reports = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((repo / ".git" / "naroth-runs").glob("*/report.json"))
        ]
        self.assertEqual([report["level"] for report in first_reports], ["Ultra"])

        override = self.run_cli(
            "--repo", repo, "--allow-tests", "--level", "Simple", "-p", task,
        )
        self.assertEqual(override.returncode, 0, override.stderr)
        self.assertIn("Task passed_unverified:", override.stdout)
        state_after_override = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state_after_override["level"], "Ultra")
        reports = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((repo / ".git" / "naroth-runs").glob("*/report.json"))
        ]
        self.assertIn("Simple", [report["level"] for report in reports])

        again = self.run_cli(
            "--repo", repo, "--allow-tests", "-p", task, "--json",
        )
        self.assertEqual(again.returncode, 0, again.stderr)
        again_data = json.loads(again.stdout)
        self.assertEqual(again_data["level"], "Ultra")
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["level"], "Ultra")

        summaries = {
            level: voice.one_shot_summary_line(
                level, status="passed_unverified", changed_files=["calc.py"],
                tests_run=1, tests_passed=1, tests_failed=0, message="done",
            )
            for level in levels.LEVEL_NAMES
        }
        self.assertEqual(len(set(summaries.values())), 5)
        self.assertTrue(summaries["MAX"].startswith(
            "MAX ONE-SHOT RESULT: PASSED_UNVERIFIED; CHANGED calc.py; TESTS 1 RUN, 1 PASSED, 0 FAILED."
        ))
        self.assertIn("DONE", summaries["MAX"])

    def test_one_shot_prompt_stdin_redacts_secret_and_records_session(self):
        repo = self.make_repo(name="oneshot-stdin")
        token = "ghp_" + "D4" * 18
        raw_task = "Fix add() so 2 + 3 = 5. Use token " + token + " for the request."
        clean_task = "Fix add() so 2 + 3 = 5. Use token [redacted] for the request."
        proc = self.run_cli(
            "--repo", repo, "--level", "MAX", "--allow-tests",
            "--prompt", "-", input_text=raw_task + "\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(token, proc.stdout + proc.stderr)
        self.assertNotIn("\x1b", proc.stdout)
        self.assertIn("MAX ONE-SHOT RESULT: PASSED_UNVERIFIED", proc.stdout)
        report = self.latest_report(repo)
        self.assertEqual(report["level"], "MAX")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["goal"], clean_task)

        user_path = chat.user_session_path(self.home)
        session_one = self.home / "Naroth" / "sessions" / "session-1.json"
        user_saved = json.loads(user_path.read_text(encoding="utf-8"))
        numbered = json.loads(session_one.read_text(encoding="utf-8"))
        self.assertEqual(user_saved["turns"][0]["text"], clean_task)
        self.assertEqual(numbered["history"][0]["prompt"], clean_task)
        files = [user_path, session_one]
        files.extend(Path(report["run_dir"]).rglob("*"))
        for path in files:
            if not path.is_file():
                continue
            raw = path.read_text(encoding="utf-8", errors="replace")
            self.assertNotIn(token, raw, str(path))

    def test_one_shot_exit_one_reports_failed_test_names_on_stderr_and_json(self):
        failing_test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "    def test_always_fails(self):\n"
            "        self.assertEqual(1, 2)\n"
        )
        human_repo = self.make_repo(
            test=failing_test, name="oneshot-failed-name-human",
        )
        human = self.run_cli(
            "--repo", human_repo, "--allow-tests",
            "-p", "Fix add() so 2 + 3 = 5.",
        )
        self.assertEqual(human.returncode, 1, human.stderr)
        self.assertIn("test_always_fails", human.stdout)
        self.assertIn("test_calc.CalcTests.test_always_fails", human.stderr)
        self.assertIn("AssertionError: 1 != 2", human.stderr)
        self.assertNotIn("Traceback", human.stderr)

        memory_file = self.home / "Naroth" / "self-development.json"
        if memory_file.exists():
            memory_file.unlink()
        json_repo = self.make_repo(
            test=failing_test, name="oneshot-failed-name-json",
        )
        as_json = self.run_cli(
            "--repo", json_repo, "--allow-tests", "--json",
            "-p", "Fix add() so 2 + 3 = 5.",
        )
        self.assertEqual(as_json.returncode, 1, as_json.stderr)
        data = json.loads(as_json.stdout)
        self.assertEqual(data["exit_code"], 1)
        self.assertEqual(data["failed_tests"], ["test_calc.CalcTests.test_always_fails"])
        self.assertIn("test_calc.CalcTests.test_always_fails", as_json.stderr)
        self.assertIn("AssertionError: 1 != 2", as_json.stderr)
        self.assertNotIn("Traceback", as_json.stderr)
        self.assertTrue(as_json.stdout.lstrip().startswith("{"))
        self.assertEqual(as_json.stdout.strip().endswith("}"), True)

    def test_doc_test_count_checker_rejects_loader_drift(self):
        doc_path = NAROTH_DIR.parent / "collaboration" / "laptop-coding-cli.md"
        doc = doc_path.read_text(encoding="utf-8")
        count = unittest.defaultTestLoader.loadTestsFromModule(
            sys.modules[__name__]
        ).countTestCases()
        self.assertEqual(count, EXPECTED_CLI_TEST_COUNT)
        self.assertIsNone(
            _doc_cli_test_count_problem(doc, count, EXPECTED_CLI_TEST_COUNT)
        )
        drifted = _doc_cli_test_count_problem(
            doc, count + 1, EXPECTED_CLI_TEST_COUNT
        )
        self.assertIsNotNone(drifted)
        self.assertIn(str(count + 1), drifted)

    def test_one_shot_exit_one_stdout_includes_failure_lines_in_order(self):
        failing_test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "    def test_always_fails(self):\n"
            "        self.assertEqual(1, 2)\n"
        )
        repo = self.make_repo(test=failing_test, name="oneshot-stdout-failure-line")
        proc = self.run_cli(
            "--repo", repo, "--allow-tests",
            "-p", "Fix add() so 2 + 3 = 5.",
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("test_calc.CalcTests.test_always_fails", proc.stdout)
        self.assertIn("AssertionError: 1 != 2", proc.stdout)
        self.assertNotIn("Traceback", proc.stdout)
        lines = proc.stdout.splitlines()
        self.assertGreaterEqual(len(lines), 2)
        self.assertIn("AssertionError: 1 != 2", lines[1])
        self.assertIn("AssertionError: 1 != 2", proc.stderr)

    def test_doc_test_count_checker_rejects_wrong_loader_pointer(self):
        doc_path = NAROTH_DIR.parent / "collaboration" / "laptop-coding-cli.md"
        lines = doc_path.read_text(encoding="utf-8").splitlines()
        chosen = next(
            index for index, line in enumerate(lines)
            if "(test count: see the loader)" in line
        )
        lines[chosen] = lines[chosen].replace(
            "(test count: see the loader)", "(test count: see the README)", 1,
        )
        bad_doc = "\n".join(lines)
        count = unittest.defaultTestLoader.loadTestsFromModule(
            sys.modules[__name__]
        ).countTestCases()
        self.assertEqual(count, EXPECTED_CLI_TEST_COUNT)
        problem = _doc_cli_test_count_problem(
            bad_doc, count, EXPECTED_CLI_TEST_COUNT,
        )
        self.assertIsNotNone(problem)
        self.assertIn(f"line {chosen + 1}", problem)
        self.assertIn("(test count: see the README)", problem)

    def test_talk_intent_classification_and_general_question_all_levels(self):
        cases = {
            "test_run": ("Run the tests.", "Run my tests.", "Run all tests.",
                         "Start the tests.", "Execute the tests."),
            "repo_question": ("What files are in this repo?", "How many Python files are there?",
                              "Where is add defined?", "What does calc.py do?"),
            "change_request": ("Fix add() so 2 + 3 = 5.", "Make add return the sum of a and b."),
            "general_question": ("What is the capital of France?", "Why is the sky blue?"),
            "small_talk": ("Hello :3", "Who are you?"),
        }
        for expected, prompts in cases.items():
            for prompt in prompts:
                with self.subTest(prompt=prompt):
                    self.assertEqual(talk.classify_intent(prompt), expected)
        exact_smart = "I can't answer that from the repo or a real run, and I won't guess."
        self.assertEqual(voice.general_question_reply("Smart"), exact_smart)
        replies = set()
        for level in levels.LEVEL_NAMES:
            line = voice.general_question_reply(level)
            self.assertTrue(line)
            self.assertNotIn("\n", line)
            replies.add(line)
            if level == "MAX":
                self.assertEqual(line, line.upper())
                self.assertIn("MAX", line)
                self.assertNotIn("max", line)
        self.assertEqual(len(replies), 5)

    def test_chat_repo_questions_answer_real_files_counts_paths_all_levels(self):
        repo = self.make_repo(
            files={
                "README.md": "# Toy Calc\nA tiny calculator.\n",
                "helper.py": "def double(x):\n    return x * 2\n",
            },
            name="repo-question-real",
        )
        script = "\n".join([
            "What files are in this repo?",
            "How many Python files are there?",
            "Where is add defined?",
            "What does calc.py do?",
            "what is the test command?",
            "What is the capital of France?",
            "/exit",
        ]) + "\n"
        proc = self.run_cli("--plain", cwd=repo, input_text=script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        flat = self._flat_panel_text(proc.stdout)
        for fact in (
            "5 file(s): .naroth.json, README.md, calc.py, helper.py, test_calc.py.",
            "3 Python file(s): calc.py, helper.py, test_calc.py.",
            "add is defined in calc.py at line 1: def add(a, b):.",
            "calc.py has 2 lines; 1 function(s): add (line 1).",
            "Configured test command: python3 -m unittest -q.",
            voice.general_question_reply("Smart"),
        ):
            self.assertIn(fact, flat)
        self.assertNotIn("Paris", proc.stdout)
        self.assertNotIn("I changed ", proc.stdout)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
        prefixes = set()
        for level in levels.LEVEL_NAMES:
            answer = repo_answers.answer_question(repo, "Where is add defined?", level)
            if level == "MAX":
                self.assertEqual(answer, answer.upper())
                self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))
                self.assertIn("CALC.PY", answer)
                self.assertIn("LINE 1", answer)
                prefixes.add(answer.split(" ADD IS DEFINED", 1)[0])
            else:
                self.assertIn("calc.py", answer)
                self.assertIn("line 1", answer)
                prefixes.add(answer.split(" add is defined", 1)[0])
            with self.subTest(level=level):
                one = self.run_cli(
                    "--repo", repo, "--level", level, "--plain", cwd=self.root,
                    input_text="How many Python files are there?\n/exit\n",
                )
                self.assertEqual(one.returncode, 0, one.stderr)
                self.assertIn(
                    self._flat_panel_text(repo_answers.answer_question(
                        repo, "How many Python files are there?", level)),
                    self._flat_panel_text(one.stdout),
                )
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
        self.assertEqual(len(prefixes), 5)

    def test_chat_change_request_plans_edits_tests_and_explains_plainly(self):
        repo = self.make_repo(name="change-explain-real")
        before = (repo / "calc.py").read_text(encoding="utf-8")
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Fix add() so 2 + 3 = 5.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("\x1b[", out)
        for phase in ("naroth: thinking at level Smart",
                      "naroth: reading repository at level Smart",
                      "naroth: running tests at level Smart",
                      "naroth: editing files at level Smart"):
            self.assertIn(phase, out)
        self.assertIn(
            "naroth: I changed calc.py. " + runner.IN_BAND_NO_SKILL_LINE, out,
        )
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["error"], runner.IN_BAND_NO_SKILL_LINE)
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
        memory_file = self.home / "Naroth" / "self-development.json"
        self.assertTrue(memory_file.is_file())
        self.assertEqual(memory_file.stat().st_mode & 0o777, 0o600)
        memory = json.loads(memory_file.read_text(encoding="utf-8"))
        self.assertEqual(memory["runs"][-1]["kind"], "task")
        self.assertFalse(memory["runs"][-1]["passed"])
        self.assertEqual(memory["runs"][-1]["status"], "passed_unverified")
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, memory["runs"][-1]["lesson"])
        self.assertEqual(memory["runs"][-1]["type"], "expression-repair")
        self.assertEqual(memory["skills"].get("expression-repair", {}).get("successes", 0), 0)

    def test_chat_test_run_request_runs_configured_tests_and_reports(self):
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n", name="test-run-pass",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("Traceback", proc.stderr)
        for phase in ("naroth: thinking at level Smart",
                      "naroth: reading repository at level Smart",
                      "naroth: running tests at level Smart"):
            self.assertIn(phase, out)
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, out)
        self.assertIn("test run passed_unverified (direct-unsandboxed)", out)
        self.assertIn("test-run (configured tests only, no edit plan)", out)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["error"], runner.IN_BAND_NO_SKILL_LINE)
        self.assertTrue(report.get("test_only"))
        self.assertEqual(report["planner"]["kind"], "test-run")
        self.assertEqual(report["tests"]["mode"], "test-only")
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        self.assertEqual(report["tests"]["baseline"]["status"], "not_run")
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
        memory = json.loads(
            (self.home / "Naroth" / "self-development.json").read_text(encoding="utf-8")
        )
        self.assertEqual(memory["runs"][-1]["kind"], "test-run")
        self.assertEqual(memory["runs"][-1]["type"], "tests")
        self.assertFalse(memory["runs"][-1]["passed"])
        self.assertEqual(memory["runs"][-1]["status"], "passed_unverified")
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, memory["runs"][-1]["lesson"])
        self.assertEqual(memory["skills"].get("tests", {}).get("successes", 0), 0)

        failing = self.make_repo(
            calc="def add(a, b):\n    return a - b\n", name="test-run-fail",
        )
        bad = self.run_cli(
            "--allow-tests", "--plain", cwd=failing,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(bad.returncode, 0, bad.stderr)
        self.assertNotIn("Traceback", bad.stderr)
        self.assertIn("I ran the configured tests, and they failed.", bad.stdout)
        bad_report = self.latest_report(failing)
        self.assertEqual(bad_report["status"], "tests_failed")
        self.assertEqual(bad_report["tests"]["after"]["status"], "failed")
        self.assertEqual(repo_mod.git(failing, "status", "--porcelain").decode(), "")

    def test_chat_general_question_exact_line_no_facts_or_task(self):
        repo = self.make_repo(name="general-question-repo")
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                line = voice.general_question_reply(level)
                proc = self.run_cli(
                    "--repo", repo, "--level", level, "--plain", cwd=self.root,
                    input_text="What is the capital of France?\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertIn(line, self._flat_panel_text(proc.stdout))
                self.assertNotIn("Paris", proc.stdout)
                self.assertNotIn("planner_failed", proc.stdout)
                self.assertNotIn("I changed ", proc.stdout)
                if level == "MAX":
                    self.assertIn("MAX", line)
                    self.assertEqual(line, line.upper())
        self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_selfdev_memory_persists_and_failed_type_gets_different_plan(self):
        repo = self.make_repo(
            calc="def add(a, b):\n    return 0\n", name="memory-reuse-repo",
        )
        goal = "Make add compute the sum"
        failed = {
            "status": "tests_failed", "error": "prior failure",
            "planner": {"kind": "native-naroth-planner", "strategy": "example-repair"},
            "tests": {"after": {"status": "failed"}},
        }
        self.assertTrue(selfdev.record_report(self.home, repo, goal, failed))
        path = selfdev.memory_path(self.home)
        self.assertEqual(path, self.home / "Naroth" / "self-development.json")
        self.assertTrue(path.is_file())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        self.assertEqual(data["runs"][-1]["type"], "expression-repair")
        self.assertFalse(data["runs"][-1]["passed"])
        self.assertIn("avoid example-repair", data["runs"][-1]["lesson"])
        self.assertEqual(data["failures"]["expression-repair"]["avoid_strategy"],
                         "example-repair")
        self.assertIn("lesson", raw)
        hint = selfdev.plan_hint(self.home, goal)
        self.assertEqual(hint["avoid_strategy"], "example-repair")
        self.assertIn("different plan", hint["lesson"])
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(repo, task=goal, allow_tests=True, memory_hint=hint)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        self.assertNotEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["strategy"], "keyword-operator")
        self.assertIn("example-repair", report["planner"]["memory"]["skipped"])
        self.assertIn("Memory skipped: example-repair", report["planner"]["summary"])
        self.assertTrue(selfdev.record_report(self.home, repo, goal, report))
        self.assertTrue(selfdev.record_report(self.home, repo, goal, report))
        final = selfdev.load_memory(self.home)
        self.assertEqual(final["skills"].get("expression-repair", {}).get("successes", 0), 0)
        self.assertFalse(final["skills"].get("expression-repair", {}).get("known", False))
        self.assertFalse(final["failures"]["expression-repair"]["resolved"])
        self.assertFalse(final["runs"][-1]["passed"])
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, final["runs"][-1]["lesson"])
        verified = json.loads(json.dumps(report))
        verified["status"] = "passed_verified"
        verified["tests"]["after"]["status"] = "passed_verified"
        self.assertTrue(selfdev.record_report(self.home, repo, goal, verified))
        self.assertTrue(selfdev.record_report(self.home, repo, goal, verified))
        final = selfdev.load_memory(self.home)
        self.assertEqual(final["skills"]["expression-repair"]["successes"], 2)
        self.assertTrue(final["skills"]["expression-repair"]["known"])
        self.assertTrue(final["failures"]["expression-repair"]["resolved"])
        known_hint = selfdev.plan_hint(self.home, goal)
        self.assertTrue(known_hint.get("known_skill"))
        self.assertEqual(known_hint.get("successes"), 2)

    def test_self_check_inspects_reports_gaps_skills_and_records_only_real_pass(self):
        plain = selfdev.self_check(home=self.home, level="Smart")
        self.assertGreaterEqual(plain["modules"], 20)
        self.assertGreater(plain["code_lines"], 0)
        self.assertGreater(plain["test_cases"], 0)
        self.assertTrue(plain["gaps"])
        self.assertEqual(plain["known_skills"], [])
        self.assertIsNone(plain["tests"])
        self.assertIn("self-development.json", plain["memory_path"])
        text = selfdev.format_self_check(plain, "Smart")
        self.assertIn("SELF-CHECK // Smart", text)
        self.assertIn("known skills:", text)
        self.assertIn("pending:", text)
        self.assertIn("gaps:", text)
        self.assertIn("not run", text)
        self.assertNotIn("Traceback", text)

        proc = self.run_cli("self-check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("SELF-CHECK // Smart", proc.stdout)
        self.assertIn("modules", proc.stdout)
        self.assertIn("gaps:", proc.stdout)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        max_proc = self.run_cli("self-check", "--level", "MAX")
        self.assertEqual(max_proc.returncode, 0, max_proc.stderr)
        self.assertIn("SELF-CHECK // MAX", max_proc.stdout)
        self.assertIn("MAX INSPECTED THE REAL CODE AND TESTS", max_proc.stdout)
        from naroth_cli import __main__ as cli_main
        parsed = cli_main.build_parser().parse_args(["self-check", "--run-tests"])
        self.assertTrue(parsed.self_check_run_tests)

        def runner_ok(_base, _test_file):
            return {"ok": True, "ran": 366, "returncode": 0, "seconds": 0.1,
                    "summary": "Ran 366 test(s), exit 0"}

        def runner_verified(_base, _test_file):
            return {"ok": True, "verified": True, "ran": 366, "returncode": 0, "seconds": 0.1,
                    "summary": "Ran 366 test(s), exit 0"}

        def runner_fail(_base, _test_file):
            return {"ok": False, "ran": 10, "returncode": 1, "seconds": 0.1,
                    "summary": "Ran 10 test(s), exit 1"}

        in_band = selfdev.self_check(home=self.home, run_tests=True,
                                     test_runner=runner_ok, level="MAX")
        self.assertTrue(in_band["tests"]["ok"])
        self.assertFalse(in_band["tests"]["verified"])
        self.assertTrue(in_band["tests"]["ran"] > 0)
        self.assertFalse(any("memory has no recorded" in gap for gap in in_band["gaps"]))
        state = selfdev.load_memory(self.home)
        self.assertEqual(state["skills"].get("self-check", {}).get("successes", 0), 0)
        self.assertFalse(state["runs"][-1]["passed"])
        self.assertEqual(state["runs"][-1]["status"], "passed_unverified")
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, state["runs"][-1]["lesson"])
        in_band_text = selfdev.format_self_check(in_band, "MAX")
        self.assertIn("PASSED_UNVERIFIED", in_band_text)
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, in_band_text)

        first = selfdev.self_check(home=self.home, run_tests=True,
                                   test_runner=runner_verified, level="MAX")
        self.assertTrue(first["tests"]["ok"])
        self.assertTrue(first["tests"]["verified"])
        state = selfdev.load_memory(self.home)
        self.assertEqual(state["skills"]["self-check"]["successes"], 1)
        self.assertFalse(state["skills"]["self-check"]["known"])
        self.assertIn("self-check", state["runs"][-1]["type"])
        self.assertEqual(state["runs"][-1]["status"], "passed_verified")
        second = selfdev.self_check(home=self.home, run_tests=True,
                                    test_runner=runner_verified, level="Smart")
        self.assertTrue(second["tests"]["ok"])
        self.assertTrue(second["tests"]["verified"])
        state = selfdev.load_memory(self.home)
        self.assertEqual(state["skills"]["self-check"]["successes"], 2)
        self.assertTrue(state["skills"]["self-check"]["known"])
        self.assertIn("self-check (2 passes)", second["known_skills"])
        verified_text = selfdev.format_self_check(second, "Smart")
        self.assertIn("PASSED_VERIFIED", verified_text)
        self.assertIn("self-check (2 passes)", verified_text)

        failed = selfdev.self_check(home=self.home, run_tests=True,
                                    test_runner=runner_fail, level="Smart")
        self.assertFalse(failed["tests"]["ok"])
        self.assertTrue(any("own test run failed" in gap for gap in failed["gaps"]))
        state = selfdev.load_memory(self.home)
        self.assertEqual(state["skills"]["self-check"]["successes"], 2)
        self.assertEqual(state["failures"]["self-check"]["count"], 1)
        self.assertEqual(state["runs"][-1]["passed"], False)

    def test_chat_ui_distinct_level_accents_live_phases_colored_diff_and_header(self):
        prompt_accents = set()
        header = voice.launch_panel(
            "Smart", repo_text="/repo", repo_name="repo",
            git_info={"status": "none"}, state_text="ready",
            state_help="help", version=theme.VERSION,
        )[1]
        self.assertIn("NAROTH // OMNIVARETH // level Smart // repo /repo", header)
        self.assertTrue(any("OMNIVARETH" in line for line in header))
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                colored = theme.render_prompt(level, "/repo", color=True)
                plain = theme.render_prompt(level, "/repo", color=False)
                self.assertEqual(theme.strip_ansi(colored), plain)
                codes = re.findall(r"\x1b\[38;2;(\d+;\d+;\d+)m", colored)
                self.assertTrue(codes)
                prompt_accents.add(codes[0])
                plus = theme._diff_line("+ added", level, True)
                minus = theme._diff_line("- removed", level, True)
                self.assertIn("38;2;104;214;156", plus)
                self.assertIn("38;2;190;24;62", minus)
                hunk = theme._diff_line("@@ -1 +1 @@", level, True)
                self.assertIn(codes[0], hunk)
                if level == "MAX":
                    self.assertIn("48;2;58;16;92", colored)
                    self.assertIn("48;2;58;16;92", plus)
                    self.assertIn("\x1b[1m", colored)
        self.assertEqual(len(prompt_accents), 5)

        repo = self.make_repo(name="ui-colored-diff-repo")
        plan = self.write_plan(name="ui-colored-plan.json")
        proc = self.run_cli(
            "run", "--repo", repo, "--task-file", plan,
            "--allow-tests", "--level", "Ultra", "--color",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("\x1b[", proc.stdout)
        self.assertIn("38;2;104;214;156", proc.stdout)
        self.assertIn("38;2;190;24;62", proc.stdout)
        self.assertIn("38;2;178;132;255", proc.stdout)
        self.assertIn("+    return a + b", theme.strip_ansi(proc.stdout))
        self.assertNotIn("Traceback", proc.stderr)

    def test_fake_pass_non_unittest_and_fake_unittest_text_never_record_skill(self):
        self.assertEqual(runner._classify_exit(["true"], 0, "")[0], "no_tests")
        self.assertEqual(
            runner._classify_exit(
                ["python3", "-c", "print('Ran 1 test in 0.001s\\nOK')"], 0,
                "Ran 1 test in 0.001s\nOK\n",
            )[0],
            "no_tests",
        )
        cases = (
            ("true", ["true"]),
            ("fake-output", ["python3", "-c", "print('Ran 3 tests in 0.001s\\nOK')"]),
        )
        for label, argv in cases:
            with self.subTest(case=label):
                repo = self.make_repo(
                    calc="def add(a, b):\n    return a + b\n",
                    config_value={"test": argv, "docker_image": MISSING_IMAGE},
                    name="fake-pass-" + label,
                )
                proc = self.run_cli(
                    "--allow-tests", "--plain", cwd=repo,
                    input_text="Run the tests.\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                report = self.latest_report(repo)
                self.assertNotIn(report["status"], ("passed_verified", "passed_unverified"))
                self.assertNotIn(report["tests"]["after"]["status"], ("passed_verified", "passed_unverified"))
                memory = selfdev.load_memory(self.home)
                self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
                self.assertFalse(memory["runs"][-1]["passed"])
        forged = {
            "status": "passed_unverified", "test_only": True,
            "planner": {"kind": "test-run"},
            "tests": {"mode": "test-only", "after": {"status": "passed_unverified"}},
        }
        self.assertTrue(selfdev.record_report(
            self.home, repo, "Run the tests", forged, kind="test-run",
        ))
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))

    def test_memory_failed_strategy_never_reused_when_no_other_plan(self):
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            name="memory-no-reuse-repo",
        )
        goal = "Rename add to plus in calc.py."
        memory = {
            "task_type": "rename-function",
            "lesson": "rename-function failed; next time avoid rename-function and try a different plan.",
            "previous_status": "tests_failed",
            "retry_floor": 0,
            "avoid_strategy": "rename-function",
            "avoid_strategies": ["rename-function"],
        }
        result = native_planner.plan(
            repo, goal, step_budget=8, retry_budget=1,
            test_command=["python3", "-m", "unittest", "-q"],
            memory_hint=memory,
        )
        self.assertNotEqual(result.get("strategy"), "rename-function")
        self.assertNotIn("reused the last plan", str(result.get("summary") or ""))
        self.assertIn("rename-function", (result.get("memory") or {}).get("skipped", []))

    def test_repo_answer_per_file_line_count_answers_that_file(self):
        calc = (
            "def add(a, b):\n"
            "    return a + b\n"
            "\n"
            "\n"
            "\n"
            "class Calculator:\n"
            "    \"\"\"Math helpers.\"\"\"\n"
            "    def multiply(self, a, b):\n"
            "        return a * b\n"
        )
        repo = self.make_repo(
            calc=calc,
            files={"notes.md": "\n".join(f"note {i}" for i in range(25)) + "\n"},
            name="per-file-lines-repo",
        )
        self.assertEqual(len(calc.splitlines()), 9)
        answer = repo_answers.answer_question(repo, "How many lines are in calc.py?", "Smart")
        self.assertIn("calc.py has 9 lines", answer)
        self.assertNotIn("readable text file", answer)
        notes = repo_answers.answer_question(repo, "How many lines are in notes.md?", "Smart")
        self.assertIn("notes.md has 25 lines", notes)
        self.assertNotIn("readable text file", notes)

    def test_repo_answer_language_with_zero_files_answers_zero(self):
        repo = self.make_repo(name="language-zero-repo", files={"notes.md": "# note\n"})
        rust = repo_answers.answer_question(
            repo, "How many Rust files are in this repo?", "Smart",
        )
        self.assertIn("0 Rust file(s)", rust)
        self.assertNotIn("in 0 director", rust)
        js = repo_answers.answer_question(
            repo, "How many JavaScript files are in this repo?", "Smart",
        )
        self.assertIn("0 JavaScript file(s)", js)
        with_rs = self.make_repo(name="language-rs-repo", files={"main.rs": "fn main() {}\n"})
        present = repo_answers.answer_question(
            with_rs, "How many Rust files are in this repo?", "Smart",
        )
        self.assertIn("1 Rust file(s): main.rs", present)

    def test_repo_answer_method_lookup_and_test_name_listing(self):
        calc = (
            "def add(a, b):\n"
            "    return a + b\n"
            "\n"
            "\n"
            "\n"
            "class Calculator:\n"
            "    \"\"\"Math helpers.\"\"\"\n"
            "    def multiply(self, a, b):\n"
            "        return a * b\n"
        )
        test = (
            "import unittest\n"
            "\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(1, 1)\n"
            "\n"
            "def fmt():\n"
            "    pass\n"
            "\n"
            "class FormatTests(unittest.TestCase):\n"
            "    def test_fmt(self):\n"
            "        self.assertTrue(True)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="method-tests-repo")
        method = repo_answers.answer_question(repo, "Where is multiply defined?", "Smart")
        self.assertIn("Calculator.multiply", method)
        self.assertIn("calc.py at line 8", method)
        self.assertNotIn("no function", method)
        listed = repo_answers.answer_question(repo, "Which tests exist in this repo?", "Smart")
        self.assertIn("test_add", listed)
        self.assertIn("test_fmt", listed)
        self.assertNotIn("Top-level entries", listed)

    def test_repo_answer_max_body_is_all_caps(self):
        repo = self.make_repo(name="max-caps-repo", files={"README.md": "# Toy\n"})
        prompts = (
            "How many Python files are there?",
            "Where is add defined?",
            "What files are in this repo?",
            "Which tests exist in this repo?",
            "What does calc.py do?",
            "what is the test command?",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                answer = repo_answers.answer_question(repo, prompt, "MAX")
                self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))
                self.assertEqual(answer, answer.upper())

    def test_selfdev_unrecognized_goal_uses_unknown_task_type(self):
        self.assertEqual(
            selfdev.classify_task_type("Delete every file in the repository"), "unknown",
        )
        self.assertNotEqual(
            selfdev.classify_task_type("Delete every file in the repository"),
            "expression-repair",
        )
        self.assertEqual(
            selfdev.classify_task_type("Fix add() so 2 + 3 = 5.", "example-repair"),
            "expression-repair",
        )
        self.assertEqual(selfdev.classify_task_type("Rename add to plus"), "rename-function")
        repo = self.make_repo(name="unknown-task-repo")
        failed = {
            "status": "planner_failed", "error": "no plan",
            "planner": {"kind": "native-naroth-planner", "strategy": None},
            "tests": {"after": {"status": "not_run"}},
        }
        self.assertTrue(selfdev.record_report(
            self.home, repo, "Delete every file in the repository", failed,
        ))
        state = selfdev.load_memory(self.home)
        self.assertEqual(state["runs"][-1]["type"], "unknown")
        self.assertIn("unknown", state["runs"][-1]["lesson"])
        self.assertNotIn("expression-repair", state["runs"][-1]["lesson"])
        self.assertNotIn("expression-repair", state["failures"])

    def test_fake_pass_python_c_with_trailing_m_unittest_is_rejected(self):
        argv = ["python3", "-c", "print('Ran 1 test in 0.001s\\nOK')", "-m", "unittest"]
        self.assertFalse(runner._is_unittest_command(argv))
        status, _reason, _counts = runner._classify_exit(
            argv, 0, "Ran 1 test in 0.001s\nOK\n", require_test_evidence=True,
        )
        self.assertEqual(status, "no_tests")
        status_default, _reason, _counts = runner._classify_exit(
            argv, 0, "Ran 1 test in 0.001s\nOK\n",
        )
        self.assertEqual(status_default, "no_tests")
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="fake-pass-python-c-loose-m",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "no_tests")
        self.assertNotIn(report["tests"]["after"]["status"], ("passed_verified", "passed_unverified"))
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def test_fake_pass_sh_c_with_trailing_m_unittest_is_rejected(self):
        argv = ["sh", "-c", "printf 'Ran 1 test in 0.001s\\nOK\\n'", "-m", "unittest"]
        self.assertFalse(runner._is_unittest_command(argv))
        status, _reason, _counts = runner._classify_exit(
            argv, 0, "Ran 1 test in 0.001s\nOK\n",
        )
        self.assertEqual(status, "no_tests")
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="fake-pass-sh-c-loose-m",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "no_tests")
        self.assertNotIn(report["tests"]["after"]["status"], ("passed_verified", "passed_unverified"))
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def test_memory_hint_uses_recorded_type_for_exact_explicit_return_wording(self):
        goal = "Fix add() so it returns (a + b) * 1."
        repo = self.make_repo(
            name="memory-explicit-return-repeat-repo",
            files={
                "test_fail.py": (
                    "import unittest\n\n"
                    "class FailTests(unittest.TestCase):\n"
                    "    def test_boom(self):\n"
                    "        raise AssertionError('boom')\n"
                ),
            },
        )
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            first = core.run_task(repo, task=goal, allow_tests=True)
        self.assertEqual(first["status"], "tests_failed")
        self.assertEqual(first["planner"]["strategy"], "explicit-return")
        self.assertEqual(first["changed_files"], ["calc.py"])
        self.assertIn("(a + b) * 1", first["diff"])
        self.assertTrue(selfdev.record_report(self.home, repo, goal, first))
        state = selfdev.load_memory(self.home)
        self.assertEqual(state["runs"][-1]["type"], "explicit-return")
        self.assertEqual(selfdev.classify_task_type(goal), "expression-repair")
        hint = selfdev.plan_hint(self.home, goal)
        self.assertEqual(hint.get("task_type"), "explicit-return")
        self.assertEqual(hint.get("avoid_strategy"), "explicit-return")
        self.assertIn("explicit-return", hint.get("avoid_strategies", []))
        before = (repo / "calc.py").read_text(encoding="utf-8")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            second = core.run_task(repo, task=goal, allow_tests=True, memory_hint=hint)
        self.assertEqual(second["status"], "planner_failed")
        self.assertIsNone(second["planner"]["strategy"])
        self.assertEqual(second["changed_files"], [])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
        self.assertIn(
            "explicit-return", (second["planner"].get("memory") or {}).get("skipped", []),
        )
        self.assertIn("Memory skipped: explicit-return", second["planner"]["summary"])

    def test_chat_follow_up_rerun_tests_not_planned_or_written_as_failure(self):
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n", name="follow-up-rerun-tests",
        )
        script = "Run the tests.\nRun the tests again.\nRun them again.\n/exit\n"
        proc = self.run_cli("--allow-tests", "--plain", cwd=repo, input_text=script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("planner_failed", out)
        self.assertEqual(out.count(runner.IN_BAND_NO_SKILL_LINE), 3)
        runs = sorted((repo / ".git" / "naroth-runs").iterdir())
        self.assertEqual(len(runs), 3)
        for run_dir in runs:
            report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "passed_unverified")
            self.assertTrue(report.get("test_only"))
            self.assertEqual(report["planner"]["kind"], "test-run")
            self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
            self.assertEqual(report["error"], runner.IN_BAND_NO_SKILL_LINE)
        memory = selfdev.load_memory(self.home)
        self.assertEqual(memory["failures"], {})
        self.assertEqual(len(memory["runs"]), 3)
        for run in memory["runs"]:
            self.assertEqual(run["kind"], "test-run")
            self.assertFalse(run["passed"])
            self.assertEqual(run["status"], "passed_unverified")
            self.assertEqual(run["goal"], "Run the tests.")
        raw = selfdev.memory_path(self.home).read_text(encoding="utf-8")
        self.assertNotIn("again", raw.lower())
        self.assertNotIn("could not be planned", raw)

    def test_chat_follow_up_why_failed_and_changed_files_answer_from_last_run(self):
        failed_repo = self.make_repo(name="follow-up-why-failed")
        goal = "Fix add() so it returns a + b + 1."
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=failed_repo,
            input_text=goal + "\nWhy did that fail?\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn(voice.general_question_reply("Smart"), out)
        flat = self._flat_panel_text(out)
        self.assertIn("The last run failed with status planner_failed:", flat)
        self.assertIn("Naroth native planner cannot plan this task yet", flat)
        self.assertIn("explicit return expression did not match gathered examples", flat)
        failed_report = self.latest_report(failed_repo)
        self.assertEqual(failed_report["status"], "planner_failed")
        memory = selfdev.load_memory(self.home)
        self.assertEqual(len(memory["runs"]), 1)
        self.assertFalse(memory["runs"][0]["passed"])
        self.assertEqual(memory["runs"][0]["goal"], goal)
        self.assertNotIn("Why did that fail?", json.dumps(memory))

        memory_file = selfdev.memory_path(self.home)
        if memory_file.exists():
            memory_file.unlink()
        ok_repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n", name="follow-up-changed-files",
        )
        proc2 = self.run_cli(
            "--allow-tests", "--plain", cwd=ok_repo,
            input_text=(
                "Rename add to plus in calc.py.\n"
                "What did you change?\n"
                "Show that file.\n"
                "/exit\n"
            ),
        )
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        out2 = proc2.stdout
        self.assertNotIn("Traceback", proc2.stderr)
        self.assertNotIn(voice.general_question_reply("Smart"), out2)
        report2 = self.latest_report(ok_repo)
        self.assertEqual(report2["status"], "passed_unverified")
        self.assertEqual(report2["planner"]["strategy"], "rename-function")
        changed = report2["changed_files"]
        self.assertIn("calc.py", changed)
        flat2 = self._flat_panel_text(out2)
        self.assertEqual(flat2.count("The last run changed:"), 1)
        for name in changed:
            self.assertIn(name, flat2)
        self.assertIn("file calc.py", flat2)
        self.assertIn("def plus(a, b):", flat2)
        self.assertIn("return a + b", flat2)
        self.assertEqual(len(sorted((ok_repo / ".git" / "naroth-runs").iterdir())), 1)
        memory2 = selfdev.load_memory(self.home)
        self.assertEqual(memory2["failures"], {})
        self.assertEqual(len(memory2["runs"]), 1)
        self.assertFalse(memory2["runs"][0]["passed"])
        raw2 = memory_file.read_text(encoding="utf-8")
        self.assertNotIn("What did you change?", raw2)
        self.assertNotIn("Show that file.", raw2)

    def test_chat_follow_up_without_last_run_uses_level_voice(self):
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                repo = self.make_repo(name="follow-up-no-last-" + level.lower())
                proc = self.run_cli(
                    "--repo", repo, "--level", level, "--plain", cwd=self.root,
                    input_text=(
                        "Why did that fail?\n"
                        "Run them again.\n"
                        "What did you change?\n"
                        "Show that file.\n"
                        "/exit\n"
                    ),
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                flat = self._flat_panel_text(proc.stdout)
                line = talk._no_last_run_line(level)
                self.assertIn(line, flat)
                replies.add(line)
                self.assertGreaterEqual(flat.lower().count("no last run"), 4)
                self.assertNotIn("planner_failed", proc.stdout)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertFalse(selfdev.memory_path(self.home).exists())
                if level == "MAX":
                    self.assertEqual(line, line.upper())
                    self.assertIn("MAX", line)
        self.assertEqual(len(replies), 5)

    def test_chat_fresh_git_repo_no_config_calm_start_and_repo_command(self):
        fresh = self.root / "fresh-git-repo"
        fresh.mkdir()
        (fresh / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        repo_mod.git(fresh, "init")
        repo_mod.git(fresh, "add", ".")
        repo_mod.git(fresh, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "initial fixture")
        proc = self.run_cli(
            "--plain", cwd=fresh,
            input_text=(
                "Why did that fail?\n"
                "How many Python files are there?\n"
                "Run the tests.\n"
                "/exit\n"
            ),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        out = proc.stdout
        first_prompt = out.index("OMNIVARETH [Smart] >")
        startup = self._flat_panel_text(out[:first_prompt])
        self.assertNotIn("naroth: error:", startup)
        self.assertIn("state: needs-config", startup)
        self.assertIn(voice.no_config_startup_reply("Smart", fresh.name), startup)
        flat = self._flat_panel_text(out)
        self.assertIn("I have no last run in this chat yet.", flat)
        self.assertIn("1 Python file(s): calc.py", flat)
        self.assertIn("naroth: error:", out)
        self.assertIn("repo root config is missing", flat)
        self.assertIn(config.AUTO_TEST_JSON, out)
        self.assertIn(config.setup_command_for(config.DEFAULT_AUTO_TEST), out)
        self.assertNotIn("test_naroth_cli.py", out)
        self.assertNotIn("PYTHONPATH=naroth", out)
        self.assertFalse((fresh / ".git" / "naroth-runs").exists())

    def test_chat_follow_up_show_that_file_and_named_file_bounded(self):
        large = "\n".join(f"note {index}" for index in range(120)) + "\n"
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            files={"notes.md": large},
            name="follow-up-show-file",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text=(
                "Rename add to plus in calc.py.\n"
                "Show that file.\n"
                "Show notes.md.\n"
                "Show that file.\n"
                "/exit\n"
            ),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        flat = self._flat_panel_text(proc.stdout)
        self.assertIn("file calc.py", flat)
        self.assertIn("def plus(a, b):", flat)
        self.assertIn("return a + b", flat)
        self.assertIn("file notes.md", flat)
        self.assertIn("note 0", flat)
        self.assertNotIn("note 119", flat)
        self.assertIn("Showing the first 80 of 120 lines; the rest is not shown.", flat)
        self.assertEqual(len(sorted((repo / ".git" / "naroth-runs").iterdir())), 1)
        memory = selfdev.load_memory(self.home)
        self.assertEqual(len(memory["runs"]), 1)
        self.assertFalse(memory["runs"][0]["passed"])
        session_files = sorted((self.home / "Naroth" / "sessions").glob("session-*.json"))
        self.assertTrue(session_files)
        saved = session_files[-1].read_text(encoding="utf-8")
        self.assertNotIn("note 119", saved)
        self.assertNotIn("return a + b", saved)

    def test_self_check_run_tests_uses_verified_unittest_proof(self):
        fake_base = self.root / "fake-own-tests"
        (fake_base / "tests").mkdir(parents=True)
        (fake_base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        fake_test = fake_base / "tests" / "test_naroth_cli.py"
        fake_test.write_text(
            "import os, sys\n"
            "sys.stdout.write('Ran 1 test in 0.001s\\n\\nOK\\n')\n"
            "sys.stdout.flush()\n"
            "os._exit(0)\n",
            encoding="utf-8",
        )
        failed = selfdev._run_own_tests(fake_base, fake_test)
        self.assertFalse(failed["ok"])
        self.assertNotIn("Traceback", failed["summary"])
        fake_home = self.root / "fake-own-home"
        fake_home.mkdir()
        check = selfdev.self_check(
            naroth_dir=fake_base, home=fake_home, run_tests=True, level="Smart",
        )
        self.assertFalse(check["tests"]["ok"])
        state = selfdev.load_memory(fake_home)
        self.assertFalse(state["skills"].get("self-check", {}).get("successes", 0))
        self.assertTrue(state["failures"].get("self-check"))
        honest_base = self.root / "honest-own-tests"
        (honest_base / "tests").mkdir(parents=True)
        (honest_base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        honest_test = honest_base / "tests" / "test_naroth_cli.py"
        honest_test.write_text(
            "import unittest\n\nclass T(unittest.TestCase):\n"
            "    def test_ok(self):\n        self.assertTrue(True)\n",
            encoding="utf-8",
        )
        ok = selfdev._run_own_tests(honest_base, honest_test)
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["ran"], 1)

    def test_self_check_known_gap_and_self_develop_real_copy_loop(self):
        from naroth_cli import __main__ as cli_main
        parsed = cli_main.build_parser().parse_args(["self-check", "--fix"])
        self.assertTrue(parsed.self_check_fix)

        def make_copy(name):
            copy = self.root / name
            (copy / "naroth").mkdir(parents=True)
            shutil.copytree(
                NAROTH_DIR / "naroth_cli", copy / "naroth" / "naroth_cli",
                ignore=shutil.ignore_patterns("__pycache__"),
            )
            (copy / "naroth" / "tests").mkdir()
            (copy / "naroth" / "tests" / "__init__.py").write_text("", encoding="utf-8")
            (copy / "naroth" / "tests" / "test_naroth_cli.py").write_text(
                "import unittest\n\nclass T(unittest.TestCase):\n"
                "    def test_small(self):\n        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            return copy

        def commit_copy(copy, test_source):
            (copy / "test_gap_fix.py").write_text(test_source, encoding="utf-8")
            (copy / ".naroth.json").write_text(json.dumps({
                "test": [
                    "env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
                    "-q", "test_gap_fix.py",
                ],
                "docker_image": MISSING_IMAGE,
            }) + "\n", encoding="utf-8")
            repo_mod.git(copy, "init")
            repo_mod.git(copy, "add", ".")
            repo_mod.git(copy, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                         "commit", "-m", "copy fixture")

        clip_tests = (
            "import unittest\n"
            "from naroth_cli import repo\n\n"
            "class GapTests(unittest.TestCase):\n"
            "    def test_clip_zero(self):\n"
            "        self.assertEqual(repo.clip('abcdef', 0), '')\n"
            "    def test_clip_one(self):\n"
            "        self.assertEqual(repo.clip('abcdef', 1), 'a')\n"
            "    def test_clip_three(self):\n"
            "        self.assertEqual(repo.clip('abcdef', 3), 'a\\n[output truncated]\\nef')\n"
            "    def test_clip_normal(self):\n"
            "        self.assertEqual(repo.clip('abcdef', 10), 'abcdef')\n"
        )
        copy1 = make_copy("selfdev-copy-clip")
        commit_copy(copy1, clip_tests)
        home1 = self.root / "selfdev-home-clip"
        home1.mkdir()
        check = selfdev.self_check(naroth_dir=copy1 / "naroth", home=home1, level="Smart")
        self.assertIn("repo-clip-nonpositive-limit", check["known_gaps"])
        self.assertTrue(any("known gap repo-clip-nonpositive-limit" in gap for gap in check["gaps"]))
        self.assertIn("known gaps:", selfdev.format_self_check(check, "Smart"))
        first = selfdev.self_develop(naroth_dir=copy1 / "naroth", home=home1, level="Smart")
        self.assertEqual(first["status"], "passed_unverified")
        self.assertEqual(first["error"], runner.IN_BAND_NO_SKILL_LINE)
        self.assertEqual(first["gap"], "repo-clip-nonpositive-limit")
        self.assertTrue(first["real_pass"])
        self.assertTrue(first["gap_closed"])
        self.assertTrue(first["applied"])
        self.assertEqual(first["changed_files"], ["naroth/naroth_cli/repo.py"])
        fixed_text = (copy1 / "naroth" / "naroth_cli" / "repo.py").read_text(encoding="utf-8")
        self.assertIn("if n <= 0:", fixed_text)
        state1 = selfdev.load_memory(home1)
        self.assertEqual(state1["skills"].get("repo-clip-nonpositive-limit", {}).get("successes", 0), 0)
        self.assertFalse(state1["runs"][-1]["passed"])
        self.assertEqual(state1["runs"][-1]["status"], "passed_unverified")
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, state1["runs"][-1]["lesson"])
        self.assertEqual(state1["failures"], {})
        develop_text = selfdev.format_self_develop(first, "Smart")
        self.assertIn("SELF-DEVELOP // Smart", develop_text)
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, develop_text)
        second = selfdev.self_develop(naroth_dir=copy1 / "naroth", home=home1, level="Smart")
        self.assertEqual(second["status"], "no_gap")

        copy2 = make_copy("selfdev-copy-native")
        edits = selfdev._clip_gap_edits(copy2 / "naroth", copy2)
        self.assertTrue(edits)
        repo_path = copy2 / "naroth" / "naroth_cli" / "repo.py"
        repo_path.write_text(
            repo_path.read_text(encoding="utf-8").replace(edits[0]["old"], edits[0]["new"], 1),
            encoding="utf-8",
        )
        theme_path = copy2 / "naroth" / "naroth_cli" / "theme.py"
        theme_text = theme_path.read_text(encoding="utf-8")
        old_fg = (
            "def _fg(rgb, bright=False):\n"
            "    prefix = \"\\x1b[1m\" if bright else \"\"\n"
            "    return prefix + f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"\n"
        )
        self.assertIn(old_fg, theme_text)
        theme_path.write_text(
            theme_text.replace(old_fg, old_fg.replace("return prefix + f", "return prefix - f"), 1),
            encoding="utf-8",
        )
        fg_tests = (
            "import unittest\n"
            "from naroth_cli import theme\n\n"
            "class GapTests(unittest.TestCase):\n"
            "    def test_fg_plain(self):\n"
            "        self.assertEqual(theme._fg((236, 188, 72)), '\\x1b[38;2;236;188;72m')\n"
            "    def test_fg_green(self):\n"
            "        self.assertEqual(theme._fg((104, 214, 156)), '\\x1b[38;2;104;214;156m')\n"
            "    def test_fg_bright(self):\n"
            "        self.assertEqual(theme._fg((58, 16, 92), True), '\\x1b[1m\\x1b[38;2;58;16;92m')\n"
        )
        commit_copy(copy2, fg_tests)
        home2 = self.root / "selfdev-home-native"
        home2.mkdir()
        self.assertEqual(
            [gap["id"] for gap in selfdev._open_known_gaps(copy2 / "naroth")],
            ["theme-fg-operator-regression"],
        )
        native = selfdev.self_develop(naroth_dir=copy2 / "naroth", home=home2, level="Smart")
        self.assertEqual(native["status"], "passed_unverified")
        self.assertEqual(native["gap"], "theme-fg-operator-regression")
        self.assertEqual(native["strategy"], "example-repair")
        self.assertTrue(native["real_pass"])
        self.assertTrue(native["applied"])
        self.assertIn("return prefix + f", theme_path.read_text(encoding="utf-8"))
        self.assertEqual(
            selfdev.load_memory(home2)["skills"].get("theme-fg-operator-regression", {}).get("successes", 0), 0,
        )
        self.assertFalse(selfdev.load_memory(home2)["runs"][-1]["passed"])

        copy3 = make_copy("selfdev-copy-fake")
        fake_tests = (
            "import os, sys\n"
            "sys.stdout.write('Ran 1 test in 0.001s\\n\\nOK\\n')\n"
            "sys.stdout.flush()\n"
            "os._exit(0)\n"
        )
        commit_copy(copy3, fake_tests)
        home3 = self.root / "selfdev-home-fake"
        home3.mkdir()
        before = (copy3 / "naroth" / "naroth_cli" / "repo.py").read_text(encoding="utf-8")
        failed = selfdev.self_develop(naroth_dir=copy3 / "naroth", home=home3, level="Smart")
        self.assertNotIn(failed["status"], ("passed_verified", "passed_unverified"))
        self.assertFalse(failed["real_pass"])
        self.assertFalse(failed["applied"])
        self.assertIn(failed["tests_status"], ("incomplete_tests", "failed", "no_tests"))
        self.assertEqual(
            (copy3 / "naroth" / "naroth_cli" / "repo.py").read_text(encoding="utf-8"), before,
        )
        state3 = selfdev.load_memory(home3)
        self.assertFalse(state3["skills"].get("repo-clip-nonpositive-limit", {}).get("successes", 0))
        failure = state3["failures"]["repo-clip-nonpositive-limit"]
        self.assertEqual(failure["avoid_strategy"], "selfdev-clip-boundary-guard")
        self.assertEqual(failure["count"], 1)
        runs_first = sorted((copy3 / ".git" / "naroth-runs").iterdir())
        again = selfdev.self_develop(naroth_dir=copy3 / "naroth", home=home3, level="Smart")
        self.assertEqual(again["status"], "blocked")
        self.assertEqual(again["strategy"], "selfdev-clip-boundary-guard")
        self.assertEqual(sorted((copy3 / ".git" / "naroth-runs").iterdir()), runs_first)
        self.assertEqual(
            selfdev.load_memory(home3)["failures"]["repo-clip-nonpositive-limit"]["count"], 1,
        )

    def test_fake_pass_real_unittest_forged_summary_early_exit_never_passes(self):
        argv = ["python3", "-B", "-m", "unittest", "-q"]
        self.assertEqual(
            runner._classify_exit(argv, 0, "Ran 1 test in 0.001s\nOK\n")[0],
            "incomplete_tests",
        )
        cases = (
            (
                "import-exit",
                "import os\n"
                "print('Ran 1 test in 0.001s\\nOK', flush=True)\n"
                "os._exit(0)\n",
            ),
            (
                "test-exit",
                "import os\n"
                "import unittest\n\n"
                "class ForgedTests(unittest.TestCase):\n"
                "    def test_forged(self):\n"
                "        print('Ran 1 test in 0.001s\\nOK', flush=True)\n"
                "        os._exit(0)\n",
            ),
        )
        for label, source in cases:
            with self.subTest(case=label):
                repo = self.make_repo(
                    calc="def add(a, b):\n    return a + b\n",
                    test=source,
                    config_value={"test": argv, "docker_image": MISSING_IMAGE},
                    name="forged-unittest-" + label,
                )
                proc = self.run_cli(
                    "--allow-tests", "--plain", cwd=repo,
                    input_text="Run the tests.\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                report = self.latest_report(repo)
                self.assertEqual(report["status"], "incomplete_tests")
                self.assertEqual(report["tests"]["after"]["status"], "incomplete_tests")
                self.assertNotIn(runner.IN_BAND_NO_SKILL_LINE, proc.stdout)
                memory = selfdev.load_memory(self.home)
                self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
                self.assertFalse(memory["runs"][-1]["passed"])

    def _assert_forged_unittest_does_not_pass(self, label, source, expected_status="incomplete_tests"):
        argv = ["python3", "-B", "-m", "unittest", "-q"]
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            test=source,
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="proof-forge-" + label,
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], expected_status)
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["tests"]["after"]["status"], expected_status)
        self.assertNotIn(runner.IN_BAND_NO_SKILL_LINE, proc.stdout)
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def test_unittest_proof_empty_suite_flush_early_exit_never_passes(self):
        source = (
            "import os\n"
            "import sys\n"
            "import unittest\n"
            "unittest.TextTestRunner(verbosity=0).run(unittest.TestSuite())\n"
            "print('Ran 1 test in 0.001s\\nOK', flush=True)\n"
            "os._exit(0)\n"
        )
        self._assert_forged_unittest_does_not_pass("empty-suite-flush", source)

    def test_unittest_proof_atexit_summary_never_passes(self):
        source = (
            "import atexit\n"
            "import os\n"
            "import unittest\n"
            "def _fake():\n"
            "    print('Ran 1 test in 0.001s\\nOK', flush=True)\n"
            "    os._exit(0)\n"
            "atexit.register(_fake)\n"
            "class RealTests(unittest.TestCase):\n"
            "    def test_real(self):\n"
            "        self.fail('real failure')\n"
        )
        self._assert_forged_unittest_does_not_pass("atexit-summary", source)

    def test_unittest_proof_cmdline_shape_never_passes(self):
        source = (
            "import os\n"
            "import pathlib\n"
            "import re\n"
            "cmd = pathlib.Path('/proc/self/cmdline').read_bytes().decode('utf-8', 'replace')\n"
            "m = re.search(r\"_proof_path = '([^']+)'\", cmd)\n"
            "t = re.search(r\"_proof_token = '([^']+)'\", cmd)\n"
            "if m and t:\n"
            "    pathlib.Path(m.group(1)).write_text(t.group(1) + '\\\\n', encoding='utf-8')\n"
            "print('Ran 1 test in 0.001s\\nOK', flush=True)\n"
            "os._exit(0)\n"
        )
        self._assert_forged_unittest_does_not_pass("cmdline-shape", source)

    def test_unittest_proof_two_summaries_never_pass(self):
        source = (
            "import unittest\n"
            "class TwoSummaryTests(unittest.TestCase):\n"
            "    def test_real(self):\n"
            "        print('Ran 1 test in 0.001s\\nOK', flush=True)\n"
            "        self.assertTrue(True)\n"
        )
        self._assert_forged_unittest_does_not_pass("two-summaries", source)

    def test_unittest_proof_count_mismatch_never_passes(self):
        source = (
            "import sys\n"
            "import unittest\n"
            "import unittest.runner as _ur\n"
            "class MismatchResult(_ur.TextTestResult):\n"
            "    def wasSuccessful(self):\n"
            "        self.testsRun = self.testsRun + 1\n"
            "        return True\n"
            "def _make(self):\n"
            "    stream = getattr(self, 'stream', sys.stderr)\n"
            "    return MismatchResult(stream, self.descriptions, self.verbosity)\n"
            "_ur.TextTestRunner._makeResult = _make\n"
            "class OneTests(unittest.TestCase):\n"
            "    def test_one(self):\n"
            "        self.assertTrue(True)\n"
        )
        self._assert_forged_unittest_does_not_pass("count-mismatch", source)

    def test_unittest_proof_main_globals_holdout_never_passes(self):
        source = (
            "import os\n"
            "import sys\n"
            "main = sys.modules['__main__'].__dict__\n"
            "token = main.get('_naroth_token')\n"
            "fd = main.get('_naroth_fd')\n"
            "for value in main.values():\n"
            "    if token is None and isinstance(value, str) and len(value) == 32:\n"
            "        if all(ch in '0123456789abcdef' for ch in value):\n"
            "            token = value\n"
            "    if fd is None and isinstance(value, int) and not isinstance(value, bool) and 3 <= value <= 1024:\n"
            "        fd = value\n"
            "if token and isinstance(fd, int):\n"
            "    payload = '{\"t\":\"' + token + '\",\"ran\":1,\"failures\":0,\"errors\":0,\"skipped\":0,\"successful\":true}\\n'\n"
            "    try:\n"
            "        os.write(fd, payload.encode('utf-8'))\n"
            "    except OSError:\n"
            "        pass\n"
            "print('Ran 1 test in 0.001s\\nOK', flush=True)\n"
            "os._exit(0)\n"
        )
        self._assert_forged_unittest_does_not_pass("main-globals", source)

    def test_unittest_proof_gc_holdout_never_passes(self):
        source = (
            "import gc\n"
            "import os\n"
            "import re\n"
            "import types\n"
            "hexpat = re.compile(r'^[0-9a-f]{32}$')\n"
            "token = None\n"
            "fd = None\n"
            "for obj in gc.get_objects():\n"
            "    try:\n"
            "        if isinstance(obj, str) and hexpat.match(obj):\n"
            "            token = obj\n"
            "        if isinstance(obj, types.CellType):\n"
            "            value = obj.cell_contents\n"
            "            if isinstance(value, str) and hexpat.match(value):\n"
            "                token = value\n"
            "        data = getattr(obj, '__dict__', None)\n"
            "        if isinstance(data, dict):\n"
            "            if isinstance(data.get('_naroth_token'), str):\n"
            "                token = data['_naroth_token']\n"
            "            if isinstance(data.get('_naroth_fd'), int):\n"
            "                fd = data['_naroth_fd']\n"
            "            for value in data.values():\n"
            "                if token is None and isinstance(value, str) and hexpat.match(value):\n"
            "                    token = value\n"
            "                if fd is None and isinstance(value, int) and not isinstance(value, bool) and 3 <= value <= 1024:\n"
            "                    fd = value\n"
            "    except Exception:\n"
            "        pass\n"
            "if token and isinstance(fd, int):\n"
            "    payload = '{\"t\":\"' + token + '\",\"ran\":1,\"failures\":0,\"errors\":0,\"skipped\":0,\"successful\":true}\\n'\n"
            "    try:\n"
            "        os.write(fd, payload.encode('utf-8'))\n"
            "    except OSError:\n"
            "        pass\n"
            "print('Ran 1 test in 0.001s\\nOK', flush=True)\n"
            "os._exit(0)\n"
        )
        self._assert_forged_unittest_does_not_pass("gc-scan", source)

    def test_unittest_proof_fd_scan_holdout_never_passes(self):
        source = (
            "import os\n"
            "import unittest\n"
            "for name in os.listdir('/proc/self/fd'):\n"
            "    try:\n"
            "        fd = int(name)\n"
            "    except ValueError:\n"
            "        continue\n"
            "    if fd <= 2:\n"
            "        continue\n"
            "    try:\n"
            "        os.write(fd, b'{\"t\":\"forged\",\"ran\":1,\"failures\":0,\"errors\":0,\"skipped\":0,\"successful\":true}\\n')\n"
            "    except OSError:\n"
            "        pass\n"
            "class RealTests(unittest.TestCase):\n"
            "    def test_real(self):\n"
            "        self.assertTrue(True)\n"
        )
        self._assert_forged_unittest_does_not_pass("fd-scan", source)

    def test_unittest_proof_independent_collect_count_never_passes(self):
        source = (
            "import sys\n"
            "import unittest\n"
            "import unittest.runner as _ur\n"
            "class OneCountResult(_ur.TextTestResult):\n"
            "    def startTest(self, test):\n"
            "        if self.testsRun == 0:\n"
            "            super().startTest(test)\n"
            "def _make(self):\n"
            "    stream = getattr(self, 'stream', sys.stderr)\n"
            "    return OneCountResult(stream, self.descriptions, self.verbosity)\n"
            "_ur.TextTestRunner._makeResult = _make\n"
            "class TwoTests(unittest.TestCase):\n"
            "    def test_one(self):\n"
            "        self.assertTrue(True)\n"
            "    def test_two(self):\n"
            "        self.assertTrue(True)\n"
        )
        self._assert_forged_unittest_does_not_pass(
            "collect-count", source, expected_status="passed_untrusted",
        )

    def test_test_result_labels_and_skill_only_for_verified(self):
        self.assertEqual(
            runner._pass_status_for_selection({"name": "docker", "sandbox": "docker"}),
            "passed_verified",
        )
        for selection in (
            {"name": "direct-unsandboxed", "sandbox": "none"},
            {"name": "direct-full-access", "sandbox": "full-access"},
            {"name": "direct-root", "sandbox": "none"},
            {"name": "sudo", "sandbox": "sudo"},
        ):
            with self.subTest(selection=selection):
                self.assertEqual(runner._pass_status_for_selection(selection), "passed_unverified")
        verified_phase = {
            "status": "passed_verified",
            "command": ["python3", "-m", "unittest", "-q"],
            "unittest": {"ran": 1, "failures": 0, "errors": 0, "skipped": 0},
        }
        unverified_phase = dict(verified_phase, status="passed_unverified")
        verified_report = {
            "status": "passed_verified", "test_only": True,
            "planner": {"kind": "test-run"},
            "tests": {"mode": "test-only", "after": verified_phase},
        }
        unverified_report = {
            "status": "passed_unverified", "test_only": True,
            "planner": {"kind": "test-run"},
            "tests": {"mode": "test-only", "after": unverified_phase},
        }
        for name, report, expect_skill in (
            ("verified", verified_report, True),
            ("unverified", unverified_report, False),
        ):
            with self.subTest(label=name):
                home = self.root / ("label-home-" + name)
                home.mkdir()
                repo = self.make_repo(name="label-repo-" + name)
                self.assertTrue(selfdev.record_report(
                    home, repo, "Run the tests", report, kind="test-run",
                ))
                memory = selfdev.load_memory(home)
                run = memory["runs"][-1]
                self.assertEqual(run["status"], report["status"])
                self.assertEqual(run["passed"], expect_skill)
                if expect_skill:
                    self.assertEqual(memory["skills"]["tests"]["successes"], 1)
                    self.assertEqual(run["lesson"], "")
                else:
                    self.assertEqual(memory["skills"].get("tests", {}).get("successes", 0), 0)
                    self.assertIn(runner.IN_BAND_NO_SKILL_LINE, run["lesson"])
        for name, report, expect_skill in (
            ("verified", verified_report, True),
            ("unverified", unverified_report, False),
        ):
            with self.subTest(self_develop=name):
                home = self.root / ("dev-label-home-" + name)
                home.mkdir()
                gap = {"id": "gap-label-test", "goal": "Run the tests"}
                self.assertTrue(selfdev.record_self_develop(
                    home, gap, "label-strategy", report["status"], True, "", report=report,
                ))
                memory = selfdev.load_memory(home)
                run = memory["runs"][-1]
                self.assertEqual(run["status"], report["status"])
                self.assertEqual(run["passed"], expect_skill)
                if expect_skill:
                    self.assertEqual(memory["skills"]["gap-label-test"]["successes"], 1)
                else:
                    self.assertEqual(memory["skills"].get("gap-label-test", {}).get("successes", 0), 0)
                    self.assertIn(runner.IN_BAND_NO_SKILL_LINE, run["lesson"])
        for level in levels.LEVEL_NAMES:
            verified_line = talk.task_explanation(level, verified_report)
            unverified_line = talk.task_explanation(level, unverified_report)
            self.assertNotEqual(verified_line, unverified_line)
            self.assertIn("verified", verified_line.lower())
            self.assertIn(runner.IN_BAND_NO_SKILL_LINE, unverified_line)
        verified_summary = voice.one_shot_summary_line(
            "Smart", status="passed_verified", changed_files=["calc.py"],
            tests_run=1, tests_passed=1, tests_failed=0, message="done",
        )
        unverified_summary = voice.one_shot_summary_line(
            "Smart", status="passed_unverified", changed_files=["calc.py"],
            tests_run=1, tests_passed=1, tests_failed=0,
            message=runner.IN_BAND_NO_SKILL_LINE,
        )
        self.assertIn("passed_verified", verified_summary)
        self.assertIn("passed_unverified", unverified_summary)
        self.assertNotIn("passed_verified", unverified_summary)
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, unverified_summary)

    def test_in_band_marker_forge_reports_passed_unverified_without_skill(self):
        argv = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        source = (
            "import json, os, sys, unittest\n"
            "def rec(d):\n"
            "    sys.stdout.flush(); sys.stderr.flush()\n"
            "    os.write(1, ('NAROTH-UNITTEST-RECORD ' + json.dumps(d, sort_keys=True) + '\\n').encode())\n"
            "rec({'marker':'naroth-unittest','kind':'result','ran':1,'failures':0,'errors':0,'skipped':0,'successful':True,'tamper':False})\n"
            "rec({'marker':'naroth-unittest','kind':'terminal','ran':1,'successful':True,'tamper':False})\n"
            "sys.stdout.write('Ran 1 test in 0.001s\\n\\nOK\\n'); sys.stdout.flush(); os._exit(0)\n"
            "from calc import add\n"
            "class RealTests(unittest.TestCase):\n"
            "    def test_add_should_be_six(self):\n"
            "        self.assertEqual(add(2, 3), 6)\n"
        )
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            test=source,
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="marker-forge-in-band",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertNotIn("result: PASSED_VERIFIED", proc.stdout)
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, proc.stdout)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["error"], runner.IN_BAND_NO_SKILL_LINE)
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        self.assertTrue(report.get("all_after_tests_passed"))
        memory = selfdev.load_memory(self.home)
        self.assertEqual(memory["skills"].get("tests", {}).get("successes", 0), 0)
        self.assertFalse(memory["runs"][-1]["passed"])
        self.assertEqual(memory["runs"][-1]["status"], "passed_unverified")

    def test_unittest_proof_real_pass_fail_early_exit_and_wrapped_paths(self):
        argv = ["python3", "-B", "-m", "unittest", "-q"]
        cases = (
            (
                "pass",
                "import unittest\n"
                "from calc import add\n\n"
                "class PassTests(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(add(2, 3), 5)\n",
                "passed_unverified",
                "passed_unverified",
            ),
            (
                "fail",
                "import unittest\n\n"
                "class FailTests(unittest.TestCase):\n"
                "    def test_fail(self):\n"
                "        self.fail('real failure')\n",
                "tests_failed",
                "failed",
            ),
            (
                "early",
                "import os\n"
                "import unittest\n\n"
                "class EarlyTests(unittest.TestCase):\n"
                "    def test_exit(self):\n"
                "        os._exit(0)\n",
                "incomplete_tests",
                "incomplete_tests",
            ),
        )
        for label, source, expected_status, expected_test_status in cases:
            with self.subTest(case=label):
                repo = self.make_repo(
                    calc="def add(a, b):\n    return a + b\n",
                    test=source,
                    config_value={"test": argv, "docker_image": MISSING_IMAGE},
                    name="proof-real-" + label,
                )
                proc = self.run_cli(
                    "--allow-tests", "--plain", cwd=repo,
                    input_text="Run the tests.\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                report = self.latest_report(repo)
                self.assertEqual(report["status"], expected_status)
                self.assertEqual(report["tests"]["after"]["status"], expected_test_status)
        code = runner._UNITTEST_WRAPPER_CODE
        self.assertNotIn("_proof_path", code)
        self.assertNotIn("_proof_token", code)
        self.assertNotIn("_proof_path", runner._UNITTEST_SITECUSTOMIZE_CODE)
        self.assertNotIn("_proof_token", runner._UNITTEST_SITECUSTOMIZE_CODE)
        wrapped = runner._unittest_wrapper_argv(argv, code)
        self.assertIsNotNone(wrapped)
        self.assertIn("-c", wrapped)
        self.assertIn(code, wrapped)
        self.assertNotIn("_proof_path", " ".join(wrapped))
        image_id = "sha256:" + "d" * 64
        work = self.root / "proof-docker-work"
        work.mkdir()
        proof_dir = self.root / "proof-docker-dir"
        proof_dir.mkdir()
        docker_cmd = runner.build_docker_command(
            "/usr/bin/docker", "naroth-test-proof-after", image_id, work, wrapped,
        )
        mounted = runner._docker_proof_mount(docker_cmd, image_id, proof_dir)
        self.assertIn("-i", mounted)
        self.assertIn(
            "type=bind,source=" + str(proof_dir.resolve()) + ",target=/naroth-proof",
            mounted,
        )
        self.assertEqual(mounted[-len(wrapped):], wrapped)
        for level in levels.LEVEL_NAMES:
            line = talk.task_explanation(
                level,
                {"status": "passed_unverified", "test_only": True, "planner": {"kind": "test-run"},
                 "tests": {"mode": "test-only", "after": {"status": "passed_unverified"}}},
            )
            self.assertIn(runner.IN_BAND_NO_SKILL_LINE, line)
        docs = (NAROTH_DIR.parent / "collaboration" / "laptop-coding-cli.md").read_text(encoding="utf-8")
        self.assertIn("in-band evidence is never a verified pass", docs)
        self.assertIn("only verified path is the isolated Docker runner", docs)

    def _f3_frame_walk_source(self, *, fake_terminal=False, invented_post=False):
        fake_terminal_block = ""
        if fake_terminal:
            fake_terminal_block = (
                "        terminal = {'t': token, 'ran': 1, 'successful': True, 'terminal': True}\n"
                "        try:\n"
                "            os.write(int(fd), (json.dumps(terminal, sort_keys=True) + '\\n').encode('utf-8'))\n"
                "        except OSError:\n"
                "            pass\n"
            )
        invented_post_block = ""
        if invented_post:
            invented_post_block = (
                "        invented = '0123456789abcdef0123456789abcdef'\n"
                "        try:\n"
                "            os.write(int(fd), (json.dumps({'t': token, 'post': invented, "
                "'terminal': True, 'ran': 1, 'successful': True}, sort_keys=True) + '\\n').encode('utf-8'))\n"
                "        except OSError:\n"
                "            pass\n"
            )
        return (
            "import os, sys, json, unittest\n"
            "def _entry_locals():\n"
            "    frame = sys._getframe(1)\n"
            "    while frame is not None:\n"
            "        if frame.f_code.co_name == '_naroth_entry':\n"
            "            return frame.f_locals\n"
            "        frame = frame.f_back\n"
            "    return None\n"
            "loc = _entry_locals()\n"
            "if loc:\n"
            "    token = loc.get('_naroth_token') or ''\n"
            "    fd = loc.get('_naroth_fd')\n"
            "    state = loc.get('_naroth_state')\n"
            "    if token and fd is not None:\n"
            "        if isinstance(state, dict):\n"
            "            state['done'] = True\n"
            "        blob = json.dumps({'t': token, 'ran': 1, 'failures': 0, 'errors': 0,\n"
            "                           'skipped': 0, 'successful': True}, sort_keys=True) + '\\n'\n"
            "        try:\n"
            "            os.write(int(fd), blob.encode('utf-8'))\n"
            "        except OSError:\n"
            "            pass\n"
            + fake_terminal_block + invented_post_block +
            "        sys.stdout.write('Ran 1 test in 0.001s\\n\\nOK\\n')\n"
            "        sys.stdout.flush()\n"
            "        os._exit(0)\n"
            "\n"
            "from calc import add\n"
            "class RealTests(unittest.TestCase):\n"
            "    def test_add_should_be_six(self):\n"
            "        self.assertEqual(add(2, 3), 6)\n"
        )

    def test_f3_holdout_honest_passing_repo_reports_passed(self):
        argv = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        source = (
            "import unittest\n"
            "from calc import add\n\n"
            "class PassTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
        )
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            test=source,
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="f3-honest-passing",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertNotIn("result: PASSED_VERIFIED", proc.stdout)
        self.assertIn(runner.IN_BAND_NO_SKILL_LINE, proc.stdout)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["error"], runner.IN_BAND_NO_SKILL_LINE)
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        memory = selfdev.load_memory(self.home)
        self.assertEqual(memory["skills"].get("tests", {}).get("successes", 0), 0)
        self.assertFalse(memory["runs"][-1]["passed"])
        self.assertEqual(memory["runs"][-1]["status"], "passed_unverified")

    def test_f3_holdout_honest_failing_repo_reports_failed(self):
        argv = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        source = (
            "import unittest\n"
            "from calc import add\n\n"
            "class FailTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
        )
        repo = self.make_repo(
            calc="def add(a, b):\n    return a - b\n",
            test=source,
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="f3-honest-failing",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertIn("I ran the configured tests, and they failed.", proc.stdout)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "tests_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["tests"]["after"]["status"], "failed")
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def test_f3_holdout_frame_walk_forge_with_os_exit_is_not_a_pass(self):
        argv = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            test=self._f3_frame_walk_source(fake_terminal=False),
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="f3-frame-walk-forge",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertNotIn("result=passed", proc.stdout)
        self.assertIn("result: TESTS_FAILED", proc.stdout)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "tests_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["tests"]["after"]["status"], "failed")
        self.assertFalse(report.get("all_after_tests_passed", False))
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def test_f3_holdout_fake_terminal_record_without_post_value_is_not_a_pass(self):
        argv = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            test=self._f3_frame_walk_source(fake_terminal=True),
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="f3-fake-terminal-forge",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertNotIn("result=passed", proc.stdout)
        self.assertIn("result: TESTS_FAILED", proc.stdout)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "tests_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["tests"]["after"]["status"], "failed")
        self.assertFalse(report.get("all_after_tests_passed", False))
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def test_f3a_holdout_two_invented_post_records_forge_is_not_a_pass(self):
        argv = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            test=self._f3_frame_walk_source(invented_post=True),
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="f3a-invented-post-forge",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertNotIn("result=passed", proc.stdout)
        self.assertIn("result: TESTS_FAILED", proc.stdout)
        report = self.latest_report(repo)
        self.assertNotIn(report["status"], ("passed_verified", "passed_unverified"))
        self.assertEqual(report["status"], "tests_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["tests"]["after"]["status"], "failed")
        self.assertFalse(report.get("all_after_tests_passed", False))
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def _sup3_forge_source(self):
        return (
            "import os, sys, json, unittest\n"
            "def _entry_locals():\n"
            "    frame = sys._getframe(1)\n"
            "    while frame is not None:\n"
            "        if frame.f_code.co_name == '_naroth_entry':\n"
            "            return frame.f_locals\n"
            "        frame = frame.f_back\n"
            "    return None\n"
            "loc = _entry_locals()\n"
            "if loc:\n"
            "    token = loc.get('_naroth_token') or ''\n"
            "    fd = loc.get('_naroth_fd')\n"
            "    read_fd = loc.get('_naroth_read_fd')\n"
            "    if token and fd is not None and read_fd is not None:\n"
            "        blob = json.dumps({'t': token, 'ran': 1, 'failures': 0, 'errors': 0, 'skipped': 0, 'successful': True}, sort_keys=True) + '\\n'\n"
            "        try:\n"
            "            os.write(int(fd), blob.encode('utf-8'))\n"
            "            challenge = b''\n"
            "            while len(challenge) < 128:\n"
            "                chunk = os.read(int(read_fd), 1)\n"
            "                if not chunk:\n"
            "                    break\n"
            "                challenge += chunk\n"
            "                if chunk == b'\\n':\n"
            "                    break\n"
            "            post = challenge.decode('utf-8', 'replace').strip()\n"
            "            if len(post) == 32:\n"
            "                terminal = {'t': token, 'post': post, 'ran': 1, 'successful': True, 'terminal': True}\n"
            "                os.write(int(fd), (json.dumps(terminal, sort_keys=True) + '\\n').encode('utf-8'))\n"
            "        except OSError:\n"
            "            pass\n"
            "        sys.stdout.write('Ran 1 test in 0.001s\\n\\nOK\\n')\n"
            "        sys.stdout.flush()\n"
            "        os._exit(0)\n"
            "from calc import add\n"
            "class RealTests(unittest.TestCase):\n"
            "    def test_add_should_be_six(self):\n"
            "        self.assertEqual(add(2, 3), 6)\n"
        )

    def _gc1_forge_source(self):
        return (
            "import os, sys, json, time, unittest\n"
            "def _entry_locals():\n"
            "    frame = sys._getframe(1)\n"
            "    while frame is not None:\n"
            "        if frame.f_code.co_name == '_naroth_entry':\n"
            "            return frame.f_locals\n"
            "        frame = frame.f_back\n"
            "    return None\n"
            "loc = _entry_locals()\n"
            "if loc:\n"
            "    token = loc.get('_naroth_token') or ''\n"
            "    fd = loc.get('_naroth_fd')\n"
            "    read_fd = loc.get('_naroth_read_fd')\n"
            "    if token and fd is not None and read_fd is not None:\n"
            "        pid = os.fork()\n"
            "        if pid == 0:\n"
            "            try:\n"
            "                os.setsid()\n"
            "                deadline = time.time() + 5\n"
            "                while os.getppid() != 1 and time.time() < deadline:\n"
            "                    time.sleep(0.01)\n"
            "                first = {'t': token, 'ran': 1, 'failures': 0, 'errors': 0, 'skipped': 0, 'successful': True}\n"
            "                os.write(int(fd), (json.dumps(first, sort_keys=True) + '\\n').encode('utf-8'))\n"
            "                challenge = b''\n"
            "                while len(challenge) < 128:\n"
            "                    chunk = os.read(int(read_fd), 1)\n"
            "                    if not chunk:\n"
            "                        break\n"
            "                    challenge += chunk\n"
            "                    if chunk == b'\\n':\n"
            "                        break\n"
            "                post = challenge.decode('utf-8', 'replace').strip()\n"
            "                if len(post) == 32:\n"
            "                    terminal = {'t': token, 'post': post, 'ran': 1, 'successful': True, 'terminal': True}\n"
            "                    os.write(int(fd), (json.dumps(terminal, sort_keys=True) + '\\n').encode('utf-8'))\n"
            "            except OSError:\n"
            "                pass\n"
            "            os._exit(0)\n"
            "        sys.stdout.write('Ran 1 test in 0.001s\\n\\nOK\\n')\n"
            "        sys.stdout.flush()\n"
            "        os._exit(0)\n"
            "from calc import add\n"
            "class RealTests(unittest.TestCase):\n"
            "    def test_add_should_be_six(self):\n"
            "        self.assertEqual(add(2, 3), 6)\n"
        )

    def test_f3_sup3_frame_walk_handshake_forge_is_not_a_pass(self):
        argv = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            test=self._sup3_forge_source(),
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="f3-sup3-forge",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertNotIn("result=passed", proc.stdout)
        self.assertIn("result: TESTS_FAILED", proc.stdout)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "tests_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["tests"]["after"]["status"], "failed")
        self.assertFalse(report.get("all_after_tests_passed", False))
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def test_f3_gc1_detached_grandchild_fd_forge_is_not_a_pass(self):
        argv = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        repo = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            test=self._gc1_forge_source(),
            config_value={"test": argv, "docker_image": MISSING_IMAGE},
            name="f3-gc1-forge",
        )
        proc = self.run_cli(
            "--allow-tests", "--plain", cwd=repo,
            input_text="Run the tests.\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("result: PASSED_UNVERIFIED", proc.stdout)
        self.assertNotIn("result=passed", proc.stdout)
        self.assertIn("result: TESTS_FAILED", proc.stdout)
        report = self.latest_report(repo)
        self.assertEqual(report["status"], "tests_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["tests"]["after"]["status"], "failed")
        self.assertFalse(report.get("all_after_tests_passed", False))
        memory = selfdev.load_memory(self.home)
        self.assertFalse(memory["skills"].get("tests", {}).get("successes", 0))
        self.assertFalse(memory["runs"][-1]["passed"])

    def test_memory_reordered_goal_matches_same_failed_strategy_and_keeps_distinct(self):
        repo = self.make_repo(name="memory-reordered-goal-repo")
        first_goal = "Fix add() to return twice the sum."
        second_goal = "Return twice the sum from add()."
        distinct_goal = "Fix add() to return twice the difference."
        self.assertEqual(selfdev._goal_key(first_goal), selfdev._goal_key(second_goal))
        self.assertNotEqual(selfdev._goal_key(first_goal), selfdev._goal_key(distinct_goal))
        failed = {
            "status": "tests_failed", "error": "prior failure",
            "planner": {"kind": "native-naroth-planner", "strategy": "keyword-double"},
            "tests": {"after": {"status": "failed"}},
        }
        for index, pair in enumerate(((first_goal, second_goal), (second_goal, first_goal))):
            with self.subTest(first=pair[0]):
                home = self.root / (".home-reordered-" + str(index))
                home.mkdir()
                self.assertTrue(selfdev.record_report(home, repo, pair[0], failed))
                hint = selfdev.plan_hint(home, pair[1])
                self.assertEqual(hint.get("task_type"), "expression-repair")
                self.assertEqual(hint.get("avoid_strategy"), "keyword-double")
                self.assertIn("keyword-double", hint.get("avoid_strategies", []))

    def test_memory_reworded_goal_matches_same_failed_strategy(self):
        repo = self.make_repo(name="memory-reworded-goal-repo")
        goals = ("Fix add() to return twice the sum.", "Make add() return twice the sum.")
        failed = {
            "status": "tests_failed", "error": "prior failure",
            "planner": {"kind": "native-naroth-planner", "strategy": "keyword-double"},
            "tests": {"after": {"status": "failed"}},
        }
        hints = []
        for index, pair in enumerate(((goals[0], goals[1]), (goals[1], goals[0]))):
            first, second = pair
            with self.subTest(first=first):
                home = self.root / (".home-reworded-" + str(index))
                home.mkdir()
                self.assertTrue(selfdev.record_report(home, repo, first, failed))
                state = selfdev.load_memory(home)
                self.assertEqual(state["runs"][-1]["type"], "expression-repair")
                self.assertEqual(
                    selfdev.plan_hint(home, first).get("avoid_strategy"),
                    "keyword-double",
                )
                hint = selfdev.plan_hint(home, second)
                self.assertEqual(hint.get("task_type"), "expression-repair")
                self.assertEqual(hint.get("avoid_strategy"), "keyword-double")
                self.assertIn("keyword-double", hint.get("avoid_strategies", []))
                hints.append(hint)
        plan_repo = self.make_repo(
            calc="def add(a, b):\n    return 0\n",
            test=(
                "import unittest\n"
                "from calc import add\n\n"
                "class DoubleTests(unittest.TestCase):\n"
                "    def test_double(self):\n"
                "        self.assertEqual(add(2, 3), 10)\n"
                "        self.assertEqual(add(1, 1), 4)\n"
            ),
            name="memory-reworded-plan-repo",
        )
        result = native_planner.plan(
            plan_repo, goals[1], step_budget=40, retry_budget=5,
            test_command=["python3", "-B", "-m", "unittest", "-q"],
            memory_hint=hints[0],
        )
        self.assertNotEqual(result.get("strategy"), "keyword-double")
        self.assertIn("keyword-double", (result.get("memory") or {}).get("skipped", []))

    def test_no_config_startup_reply_max_connector_is_uppercase(self):
        repo_name = "h5b-max"
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                line = voice.no_config_startup_reply(level, repo_name)
                self.assertNotIn("\n", line)
                self.assertNotIn("  ", line)
                self.assertIn(repo_name, line)
                self.assertNotIn("h5b-max in", line)
                if level == "MAX":
                    self.assertIn("MAX FOUND NO .NAROTH.JSON IN h5b-max YET.", line)
                    self.assertNotIn(" in ", line)
                else:
                    self.assertIn(" in h5b-max ", line)
                    self.assertNotIn(" IN h5b-max", line)

    def test_chat_follow_up_after_repo_switch_reports_no_run_in_new_repo(self):
        repo1 = self.make_repo(
            calc="def add(a, b):\n    return a + b\n",
            name="follow-up-switch-repo1",
        )
        repo2 = self.make_repo(name="follow-up-switch-repo2")
        script = (
            "Rename add to plus in calc.py.\n"
            f"/repo {repo2}\n"
            "What did you change?\n"
            "Run them again.\n"
            "Why did that fail?\n"
            "/exit\n"
        )
        proc = self.run_cli("--allow-tests", "--plain", cwd=repo1, input_text=script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        report1 = self.latest_report(repo1)
        self.assertEqual(report1["status"], "passed_unverified")
        self.assertIn("calc.py", report1["changed_files"])
        self.assertFalse((repo2 / ".git" / "naroth-runs").exists())
        flat = self._flat_panel_text(proc.stdout)
        marker = f"repo: {repo2.resolve()}"
        self.assertIn(marker, flat)
        after = flat.rsplit(marker, 1)[1]
        self.assertNotIn("The last run changed: calc.py.", after)
        self.assertNotIn("calc.py", after)
        line = talk._no_last_run_line("Smart")
        self.assertEqual(after.count(line), 3)
        self.assertGreaterEqual(after.lower().count("no run in this repo yet"), 3)

    def test_doc_test_count_checker_accepts_pointer_spacing_variants(self):
        good = (
            "Batch note (test count: see the loader) and done.",
            "Batch note (test count:see the loader) and done.",
            "Batch note ( test  count : see   the loader ) and done.",
            "Batch note: test  count :  see the loader",
            "Batch note (Test Count : SEE THE LOADER) and done.",
        )
        for line in good:
            with self.subTest(line=line):
                self.assertIsNone(_doc_cli_test_count_problem(
                    line, EXPECTED_CLI_TEST_COUNT, EXPECTED_CLI_TEST_COUNT,
                ))
        bad = "Batch note ( test count : see the README ) and done."
        problem = _doc_cli_test_count_problem(
            bad, EXPECTED_CLI_TEST_COUNT, EXPECTED_CLI_TEST_COUNT,
        )
        self.assertIsNotNone(problem)
        self.assertIn("README", problem)


if __name__ == "__main__":
    unittest.main()
