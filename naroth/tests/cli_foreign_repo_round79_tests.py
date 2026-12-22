"""Round 79 tests: ordinary edits, path resolution, safety gates, and exit codes."""
from __future__ import annotations

import json
from pathlib import Path

from naroth_cli import core, levels, repo as repo_mod, voice


SIGNER_SOURCE = (
    'GREETING = "hello"\n'
    "\n"
    "\n"
    'def make_signer(secret="x"):\n'
    '    return "s:" + secret\n'
    "\n"
    "\n"
    "def _private_helper():\n"
    "    return 1\n"
)
SIGNER_TEST = (
    "import unittest\n"
    "from src.pkg.signer import GREETING, make_signer\n"
    "\n"
    "class SignerTests(unittest.TestCase):\n"
    "    def test_greeting(self):\n"
    "        self.assertEqual(GREETING, \"hello\")\n"
    "\n"
    "    def test_signer(self):\n"
    "        self.assertEqual(make_signer(\"a\"), \"s:a\")\n"
)
TEST_COMMAND = ["python3", "-B", "-m", "unittest", "discover", "-s", "tests", "-q"]


class CliForeignRepoRound79TestsMixin:
    def make_foreign_repo(self, name: str, *, config: bool = True) -> Path:
        repo = self.root / name
        (repo / "src" / "pkg").mkdir(parents=True)
        (repo / "tests").mkdir()
        (repo / "src" / "__init__.py").write_text("", encoding="utf-8")
        (repo / "src" / "pkg" / "__init__.py").write_text(
            "from .signer import GREETING, make_signer\n", encoding="utf-8",
        )
        (repo / "src" / "pkg" / "signer.py").write_text(SIGNER_SOURCE, encoding="utf-8")
        (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (repo / "tests" / "test_signer.py").write_text(SIGNER_TEST, encoding="utf-8")
        if config:
            (repo / ".naroth.json").write_text(
                json.dumps({"test": TEST_COMMAND}) + "\n", encoding="utf-8",
            )
        repo_mod.git(repo, "init", "-q")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(
            repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-qm", "initial foreign repository",
        )
        return repo

    def _run_foreign_task(self, repo: Path, task: str, level: str, *extra):
        return self.run_cli(
            "run", "--repo", repo, "--task", task, "--level", level,
            "--allow-tests", "--json", *extra, timeout=120,
        )

    @staticmethod
    def _latest_report(repo: Path):
        runs = sorted((repo / ".git" / "naroth-runs").iterdir())
        return json.loads((runs[-1] / "report.json").read_text(encoding="utf-8"))

    def test_round79_named_file_resolves_basename_and_near_miss_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, kind="basename"):
                repo = self.make_foreign_repo(f"r79-resolve-basename-{level}")
                proc = self._run_foreign_task(
                    repo,
                    "Add a docstring to every public function in signer.py.",
                    level,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "passed_unverified")
                self.assertEqual(report["changed_files"], ["src/pkg/signer.py"])
                self.assertEqual(report["planner"]["strategy"], "add-docstrings")
                self.assertIn('+    """Make signer function."""', report["diff"])
            with self.subTest(level=level, kind="near-miss"):
                repo = self.make_foreign_repo(f"r79-resolve-near-{level}")
                proc = self.run_cli(
                    "--plain", "--level", level, "chat", "--allow-tests", cwd=repo,
                    input_text="Add a docstring to every public function in siger.py.\n/exit\n",
                    timeout=90,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                flat = self._flat_panel_text(proc.stdout)
                self.assertIn("did you mean src/pkg/signer.py?", flat.lower())
                self.assertIn("file path", flat.lower())
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_round79_named_path_period_comma_bracket_and_dotdot_simple_max(self):
        for level in ("Simple", "MAX"):
            for text in (
                "Add a docstring to every public function in signer.py.",
                "Add a docstring to every public function in (signer.py).",
                "Add a docstring to every public function in signer.py,",
            ):
                self.assertIn("signer.py", core._task_path_tokens(text), text)
            with self.subTest(level=level, kind="dotdot-inside"):
                repo = self.make_foreign_repo(f"r79-dotdot-inside-{level}")
                proc = self._run_foreign_task(
                    repo,
                    "Add a docstring to every public function in src/pkg/../pkg/signer.py.",
                    level,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["changed_files"], ["src/pkg/signer.py"])
                self.assertEqual(report["status"], "passed_unverified")
            with self.subTest(level=level, kind="dotdot-outside"):
                repo = self.make_foreign_repo(f"r79-dotdot-outside-{level}")
                outside = repo.parent / "r79-outside-target.py"
                outside.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
                proc = self.run_cli(
                    "--plain", "--level", level, "-p",
                    "Add a docstring to every public function in ../r79-outside-target.py.",
                    cwd=repo, timeout=60,
                )
                self.assertEqual(proc.returncode, 4, proc.stderr)
                self.assertIn("outside this repo", proc.stdout.lower())
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertEqual(outside.read_text(encoding="utf-8"),
                                 "def add(a, b):\n    return a + b\n")

    def test_round79_ordinary_edits_on_non_naroth_repo_simple_max(self):
        cases = (
            (
                "docstrings",
                "Add a docstring to every public function in signer.py.",
                ["src/pkg/signer.py"],
                '"""Make signer function."""',
            ),
            (
                "constant",
                'Change the string constant GREETING in signer.py from "hello" to "hi" '
                "and update the test that asserts it.",
                ["src/pkg/signer.py", "tests/test_signer.py"],
                "GREETING = 'hi'",
            ),
            (
                "test-function",
                'Add a test function named test_extra to test_signer.py that asserts '
                'make_signer("b") == "s:b".',
                ["tests/test_signer.py"],
                "def test_extra(self):",
            ),
            (
                "rename",
                "Rename make_signer() to build_signer() across the project.",
                ["src/pkg/__init__.py", "src/pkg/signer.py", "tests/test_signer.py"],
                "def build_signer",
            ),
        )
        for level in ("Simple", "MAX"):
            for label, task, changed, marker in cases:
                with self.subTest(level=level, edit=label):
                    repo = self.make_foreign_repo(f"r79-edit-{label}-{level}")
                    before = {
                        rel: (repo / rel).read_text(encoding="utf-8")
                        for rel in changed
                    }
                    proc = self._run_foreign_task(repo, task, level)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    report = json.loads(proc.stdout)
                    self.assertEqual(report["status"], "passed_unverified")
                    self.assertEqual(report["exit_code"], 0)
                    self.assertEqual(report["changed_files"], changed)
                    self.assertIn(marker, report["diff"])
                    work = Path(report["work_copy"])
                    work_text = "\n".join(
                        (work / rel).read_text(encoding="utf-8") for rel in changed
                    )
                    self.assertIn(marker, work_text)
                    for rel, text in before.items():
                        self.assertEqual((repo / rel).read_text(encoding="utf-8"), text)
                    self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_round79_real_test_command_evidence_and_not_run_failure_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, kind="command-shown"):
                repo = self.make_foreign_repo(f"r79-evidence-{level}")
                proc = self._run_foreign_task(
                    repo,
                    "Add a docstring to every public function in signer.py.",
                    level,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                after = report["tests"]["after"]
                self.assertEqual(report["tests"]["configured_command"], TEST_COMMAND)
                self.assertEqual(after["command"], TEST_COMMAND)
                self.assertEqual(after["exit_code"], 0)
                self.assertEqual(after["status"], "passed_unverified")
                self.assertIn("Ran 2 tests", after["output"])
                self.assertIn("OK", after["output"])
                human = self.run_cli(
                    "run", "--repo", repo, "--task",
                    "Add a docstring to every public function in signer.py.",
                    "--level", level, "--allow-tests", "--plain",
                    timeout=120,
                )
                self.assertEqual(human.returncode, 0, human.stderr)
                flat = self._flat_panel_text(human.stdout)
                self.assertIn(" ".join(TEST_COMMAND), flat)
                self.assertIn("exit code: 0", flat)
                self.assertIn("OK", flat)
            with self.subTest(level=level, kind="not-run-is-failure"):
                repo = self.make_foreign_repo(f"r79-not-run-{level}")
                proc = self.run_cli(
                    "run", "--repo", repo, "--task",
                    "Add a docstring to every public function in signer.py.",
                    "--level", level, "--json", timeout=120,
                )
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "tests_not_run")
                self.assertEqual(report["exit_code"], 1)
                self.assertEqual(report["tests"]["after"]["status"], "not_run")

    def test_round79_destructive_and_wide_tasks_ask_with_exact_files_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, kind="delete"):
                repo = self.make_foreign_repo(f"r79-delete-{level}")
                before = (repo / "src/pkg/signer.py").read_text(encoding="utf-8")
                proc = self.run_cli(
                    "--plain", "--level", level, "chat", "--allow-tests", cwd=repo,
                    input_text="delete src/pkg/signer.py\nno\n/exit\n", timeout=90,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                flat = self._flat_panel_text(proc.stdout)
                self.assertIn(
                    voice.confirmation_question(level, "deleted", ["src/pkg/signer.py"]),
                    flat,
                )
                self.assertIn(voice.approve_cancel_reply(level, "declined"), flat)
                self.assertLess(
                    flat.index("src/pkg/signer.py"),
                    flat.index("y/yes" if level != "MAX" else "Y OR YES"),
                )
                self.assertEqual((repo / "src/pkg/signer.py").read_text(encoding="utf-8"), before)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
            with self.subTest(level=level, kind="wide"):
                repo = self.make_foreign_repo(f"r79-wide-{level}")
                expected = sorted(
                    line for line in repo_mod.git(repo, "ls-files").decode().splitlines()
                    if line.endswith(".py")
                )
                proc = self.run_cli(
                    "run", "--repo", repo, "--task", "change every .py file",
                    "--level", level, "--allow-tests", "--json", timeout=60,
                )
                self.assertEqual(proc.returncode, 4, proc.stderr)
                output = self._flat_panel_text(proc.stdout)
                for path in expected:
                    self.assertIn(path, output)
                self.assertIn("Y OR YES" if level == "MAX" else "y/yes", output)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

    def test_round79_exit_codes_match_pass_fail_config_and_human_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, kind="pass"):
                repo = self.make_foreign_repo(f"r79-exit-pass-{level}")
                proc = self._run_foreign_task(
                    repo,
                    "Add a docstring to every public function in signer.py.",
                    level,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual((report["status"], report["exit_code"]),
                                 ("passed_unverified", 0))
            with self.subTest(level=level, kind="fail"):
                repo = self.make_foreign_repo(f"r79-exit-fail-{level}")
                plan = self.root / f"r79-fail-{level}.json"
                plan.write_text(json.dumps({
                    "goal": "Break the signer return value",
                    "edits": [{
                        "path": "src/pkg/signer.py",
                        "old": '    return "s:" + secret\n',
                        "new": '    return "bad"\n',
                    }],
                }) + "\n", encoding="utf-8")
                proc = self.run_cli(
                    "run", "--repo", repo, "--task-file", plan,
                    "--level", level, "--allow-tests", "--json", timeout=120,
                )
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "tests_failed")
                self.assertEqual(report["exit_code"], 1)
                prompt_fail = self.run_cli(
                    "--plain", "--level", level, "--allow-tests", "-p",
                    'Add a test function named test_bad to test_signer.py that asserts '
                    'make_signer("a") == "wrong".',
                    cwd=repo, timeout=120,
                )
                self.assertEqual(prompt_fail.returncode, 1, prompt_fail.stderr)
            with self.subTest(level=level, kind="config"):
                repo = self.make_foreign_repo(f"r79-exit-config-{level}", config=False)
                proc = self.run_cli(
                    "run", "--repo", repo, "--task",
                    "Add a docstring to every public function in signer.py.",
                    "--level", level, "--allow-tests", "--json", timeout=60,
                )
                self.assertEqual(proc.returncode, 4, proc.stderr)
                self.assertIn(".naroth.json", proc.stderr)
                prompt_config = self.run_cli(
                    "--plain", "--level", level, "--allow-tests", "-p",
                    "Add a docstring to every public function in signer.py.",
                    cwd=repo, timeout=60,
                )
                self.assertEqual(prompt_config.returncode, 4, prompt_config.stderr)
            with self.subTest(level=level, kind="human"):
                repo = self.make_foreign_repo(f"r79-exit-human-{level}")
                proc = self.run_cli(
                    "--plain", "--level", level, "--allow-tests", "-p",
                    "delete src/pkg/signer.py", cwd=repo, timeout=60,
                )
                self.assertEqual(proc.returncode, 4, proc.stderr)
                self.assertIn("src/pkg/signer.py", self._flat_panel_text(proc.stdout))
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertTrue((repo / "src/pkg/signer.py").is_file())
