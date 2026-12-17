"""Tests for the Naroth local coding CLI, including a real toy-repository smoke test."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from naroth_cli import config, core, runner
import seth_code91 as code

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


class NarothCliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def make_repo(self, *, calc="def add(a, b):\n    return a - b\n", test=TOY_TEST,
                  config_value=None, files=None, name="repo") -> Path:
        repo = self.root / name
        repo.mkdir()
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
        code.git(repo, "init")
        code.git(repo, "add", ".")
        code.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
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

    def run_cli(self, *args, timeout=120):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, "-B", "-m", "naroth_cli", *[str(arg) for arg in args]],
            cwd=str(NAROTH_DIR), env=env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=timeout, check=False,
        )

    @staticmethod
    def head(repo: Path) -> str:
        return code.git(repo, "rev-parse", "HEAD").decode().strip()

    @staticmethod
    def unavailable(*_args, **_kwargs):
        raise runner.RunnerUnavailable("docker missing in test")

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
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["planner"]["kind"], "explicit-edit-plan")
        self.assertIsNone(report["planner"]["model"])
        self.assertFalse(report["native_naroth_coding_model"])
        tests = report["tests"]
        self.assertEqual(tests["baseline"]["status"], "failed")
        self.assertEqual(tests["after"]["status"], "passed")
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
        code.git(repo, "apply", "--check", str(artifacts["changes_patch"]))

        work = Path(report["work_copy"])
        self.assertIn("return a + b", (work / "calc.py").read_text(encoding="utf-8"))
        branch = code.git(work, "branch", "--show-current").decode().strip()
        self.assertEqual(branch, report["work_branch"])
        self.assertTrue(branch.startswith("naroth/"))
        self.assertEqual(code.git(work, "remote").decode().strip(), "")
        self.assertEqual(len(code.git(work, "log", "--oneline").decode().splitlines()), 1)
        self.assertTrue(Path(report["run_dir"]).is_relative_to(repo / ".git"))

        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before_calc)
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(len(code.git(repo, "log", "--oneline").decode().splitlines()), 1)
        self.assertEqual(code.git(repo, "status", "--porcelain").decode(), "")
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), before_entries)

    def test_human_output_shows_diff_and_warning(self):
        repo = self.make_repo()
        plan = self.write_plan()
        proc = self.run_cli("run", "--repo", repo, "--task-file", plan, "--allow-tests")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("diff:", proc.stdout)
        self.assertIn("-    return a - b", proc.stdout)
        self.assertIn("+    return a + b", proc.stdout)
        self.assertIn("baseline=failed after=passed", proc.stdout)
        self.assertIn("result: PASSED", proc.stdout)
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

    def test_direct_flag_warning_and_pass_with_docker_unavailable(self):
        repo = self.make_repo()
        plan = self.write_plan()
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            report = core.run_task(repo, task_file=plan, allow_tests=True)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["tests"]["runner"], "direct-unsandboxed")
        self.assertEqual(report["tests"]["sandbox"], "none")
        self.assertEqual(report["tests"]["baseline"]["status"], "failed")
        self.assertEqual(report["tests"]["after"]["status"], "passed")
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
        self.assertEqual(len(code.git(repo, "log", "--oneline").decode().splitlines()), 1)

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
        code.snapshot(repo, work)
        (work / "new.log").write_text("created by a task\n", encoding="utf-8")
        tree = core._tree_snapshot(work, self.root, "snapshot")
        names = code.git(work, "diff", "--name-only", "HEAD", tree, "--").decode().splitlines()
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
        self.assertEqual(report["status"], "passed")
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
        code.git(repo, "apply", "--check", str(report["artifacts"]["changes_patch"]))
        work = Path(report["work_copy"])
        self.assertEqual((work / "notes.txt").read_text(encoding="utf-8"), "new\n")
        self.assertEqual((work / "scratch.txt").read_text(encoding="utf-8"), "scratch\n")
        self.assertIn("return a + b", (work / "calc.py").read_text(encoding="utf-8"))
        # The owner's checkout keeps its dirty files and original calc.py, with no new commit.
        self.assertEqual((repo / "notes.txt").read_text(encoding="utf-8"), "new\n")
        self.assertEqual((repo / "scratch.txt").read_text(encoding="utf-8"), "scratch\n")
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual(self.head(repo), before_head)
        self.assertEqual(len(code.git(repo, "log", "--oneline").decode().splitlines()), 1)

    def test_free_text_task_reports_model_error_without_fake_patch(self):
        repo = self.make_repo()
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                mock.patch.object(code.Ollama, "__call__", side_effect=OSError("loopback refused")), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(repo, task="Fix add().", allow_tests=False, rounds=3)
        self.assertEqual(report["status"], "planner_failed")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["planner"]["kind"], "local-ollama")
        self.assertEqual(report["planner"]["status"], "model_error")
        self.assertFalse(report["planner"]["native_naroth_model"])
        self.assertIn("loopback refused", report["error"])
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertEqual(report["tests"]["after"]["status"], "not_run")
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))

    def test_invalid_model_name_fails_before_creating_a_run(self):
        repo = self.make_repo()
        proc = self.run_cli("run", "--repo", repo, "--task", "Fix add().", "--model", "bad model!")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("invalid local model name", proc.stderr)
        self.assertFalse((repo / ".git" / "naroth-runs").exists())
        self.assertEqual(code.git(repo, "status", "--porcelain").decode(), "")

    def test_self_test_toy_repo_helper_is_real(self):
        repo, plan = __import__("naroth_cli.selftest", fromlist=["_make_toy_repo"])._make_toy_repo(self.root)
        self.assertEqual(plan["edits"][0]["path"], "calc.py")
        self.assertIn("return a - b", (repo / "calc.py").read_text(encoding="utf-8"))
        self.assertEqual(len(code.git(repo, "status", "--porcelain").decode()), 0)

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


if __name__ == "__main__":
    unittest.main()
