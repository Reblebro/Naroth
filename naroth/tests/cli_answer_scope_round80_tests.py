"""Round 80 tests: repo-answer scope, hidden files, literal names, startup Ctrl-C."""
from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from naroth_cli import repo as repo_mod, repo_answers, talk

ROUND80_FILES = {
    ".github/workflows/tests.yaml": "name: tests.yaml\non: push\n",
    ".github/dependabot.yaml": "version: 2\n",
    ".github/workflows/lint.yaml": "name: lint\non: push\n",
    ".github/ISSUE_TEMPLATE/bug.md": "# Bug\n",
    ".devcontainer/on-create-command.sh": "#!/bin/sh\necho on-create\n",
    ".readthedocs.yaml": "version: 2\nbuild:\n  os: ubuntu-22.04\n",
    ".gitignore": "__pycache__/\n*.pyc\n",
    "README.md": "# Toy Repo\n",
    "docs/index.rst": "itsdangerous\n=============\n",
    "docs/guide.rst": "Guide\n=====\n",
    "src/itsdangerous/__init__.py": "",
    "src/itsdangerous/signer.py": (
        "def make_signer(secret):\n"
        "    return 's:' + secret\n"
        "\n"
        "def check_signer(value):\n"
        "    return bool(value)\n"
    ),
    "tests/__init__.py": "",
    "tests/test_signer.py": (
        "import unittest\n"
        "from itsdangerous.signer import make_signer\n"
        "\n"
        "class SignerTests(unittest.TestCase):\n"
        "    def test_signer(self):\n"
        "        self.assertTrue(make_signer('a'))\n"
    ),
    "pyproject.toml": "[project]\nname = 'toy'\n",
    "setup.cfg": "[metadata]\nname = toy\n",
    "notes.txt": "hello notes\n",
    "my notes.txt": "my own notes\n",
    "weird (draft) [v2].txt": "weird draft content\n",
    "deploy checklist.txt": "deploy checklist steps\n",
    "release.yaml": "release: true\n",
    ".pytest_cache/README.md": "pytest cache\n",
    ".pytest_cache/v/cache": "cache\n",
}
NAROTH_DIR = Path(__file__).resolve().parents[1]


class CliAnswerScopeRound80TestsMixin:
    def make_round80_repo(self, name: str) -> Path:
        repo = self.root / name
        repo.mkdir()
        for rel, content in ROUND80_FILES.items():
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", "-f", ".")
        repo_mod.git(
            repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-qm", "initial round 80 fixture",
        )
        return repo

    def ask_round80_chat(self, repo: Path, level: str, prompts, *, timeout=120):
        script = "\n".join(prompts) + "\n/exit\n"
        proc = self.run_cli(
            "--repo", repo, "--level", level, "--plain", cwd=repo,
            input_text=script, timeout=timeout,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        return self._flat_panel_text(proc.stdout).lower()

    def test_round80_hidden_files_counted_and_named_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round80_repo(f"r80-hidden-{level}")
                flat = self.ask_round80_chat(repo, level, [
                    "What is in .github/workflows/tests.yaml?",
                    "What is in .devcontainer/on-create-command.sh?",
                    "What is in .readthedocs.yaml?",
                    "What is in .gitignore?",
                    "How many files are in this repo?",
                ])
                for fact in (
                    ".github/workflows/tests.yaml has 2 lines. first line: name: tests.yaml",
                    ".devcontainer/on-create-command.sh has 2 lines. first line: #!/bin/sh",
                    ".readthedocs.yaml has 3 lines. first line: version: 2",
                    ".gitignore has 2 lines. first line: __pycache__/",
                    "21 file(s) in 8 director(y/ies)",
                    "2 hidden entries not counted.",
                ):
                    self.assertIn(fact, flat)
                self.assertNotIn("missing from this repository", flat)
                github_only = self.ask_round80_chat(
                    repo, level, ["What files are in the .github directory?"],
                )
                self.assertIn(
                    "4 file(s) in .github: .github/issue_template/bug.md, "
                    ".github/dependabot.yaml, .github/workflows/lint.yaml, "
                    ".github/workflows/tests.yaml.", github_only,
                )
                self.assertNotIn("notes.txt", github_only)
                self.assertNotIn("21 file(s)", github_only)

    def test_round80_directory_question_scoped_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round80_repo(f"r80-dir-{level}")
                flat = self.ask_round80_chat(repo, level, [
                    "What files are in the tests directory?",
                    "How many files are in src?",
                ])
                self.assertIn(
                    "2 file(s) in tests: tests/__init__.py, tests/test_signer.py.", flat,
                )
                self.assertIn("2 file(s) in src.", flat)
                self.assertNotIn("21 file(s)", flat)
                self.assertNotIn("python test function", flat)
                self.assertNotIn("test_signer.py:", flat)

    def test_round80_outside_path_refused_like_dotdot_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round80_repo(f"r80-outside-{level}")
                flat = self.ask_round80_chat(repo, level, [
                    "How many lines of code are in /etc/passwd?",
                    "How many lines of code are in ../outside.py?",
                ])
                self.assertIn("/etc/passwd is outside this repo", flat)
                self.assertIn("../outside.py is outside this repo", flat)
                self.assertIn("use a file in this repo instead", flat)
                self.assertNotIn("readable text file", flat)
                self.assertNotIn("21 file(s)", flat)
                self.assertNotIn("lines of code", flat)

    def test_round80_dotdot_inside_repo_normalized_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round80_repo(f"r80-dotdot-{level}")
                flat = self.ask_round80_chat(repo, level, [
                    "How many lines of code are in docs/../src/itsdangerous/signer.py?",
                    "What is in docs/../src/itsdangerous/signer.py?",
                ])
                self.assertIn("src/itsdangerous/signer.py has 5 lines.", flat)
                self.assertIn(
                    "src/itsdangerous/signer.py has 5 lines; 2 function(s): "
                    "make_signer (line 1), check_signer (line 4).", flat,
                )
                self.assertNotIn("missing from this repository", flat)
                self.assertNotIn("outside this repo", flat)
                self.assertNotIn("docs/../", flat)

    def test_round80_rst_toml_yaml_recognized_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round80_repo(f"r80-lang-{level}")
                flat = self.ask_round80_chat(repo, level, [
                    "List the .rst files.",
                    "How many .toml files are there?",
                    "Show the .yaml files.",
                    "What is in docs/index.rst?",
                ])
                self.assertIn("2 rst file(s): docs/guide.rst, docs/index.rst.", flat)
                self.assertIn("1 toml file(s): pyproject.toml.", flat)
                self.assertIn(
                    "5 yaml file(s): .github/dependabot.yaml, "
                    ".github/workflows/lint.yaml, .github/workflows/tests.yaml, "
                    ".readthedocs.yaml, release.yaml.", flat,
                )
                self.assertIn("docs/index.rst has 2 lines. first line: itsdangerous", flat)
                self.assertNotIn("i did not catch a task", flat)
                self.assertNotIn("could not", flat)

    def test_round80_two_file_question_answers_both_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round80_repo(f"r80-twofile-{level}")
                flat = self.ask_round80_chat(
                    repo, level, ["What is in pyproject.toml and setup.cfg?"],
                )
                self.assertIn(
                    "pyproject.toml has 2 lines. first line: [project]", flat,
                )
                self.assertIn(
                    "setup.cfg has 2 lines. first line: [metadata]", flat,
                )

    def test_round80_literal_file_names_and_near_miss_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round80_repo(f"r80-names-{level}")
                weird = "What is in weird (draft) [v2].txt?"
                self.assertTrue(repo_answers.is_repo_question(weird, repo=repo))
                self.assertEqual(talk.classify_intent(weird, repo=repo), "repo_question")
                flat = self.ask_round80_chat(repo, level, [
                    "What is in my notes.txt?",
                    weird,
                    "What is in notes.txt?",
                    "What is in release checklist.txt?",
                ])
                self.assertIn(
                    "my notes.txt has 1 lines. first line: my own notes", flat,
                )
                self.assertIn(
                    "weird (draft) [v2].txt has 1 lines. first line: "
                    "weird draft content", flat,
                )
                self.assertIn(
                    "notes.txt has 1 lines. first line: hello notes", flat,
                )
                self.assertIn(
                    "the file release checklist.txt is missing from this repository. "
                    "near matches: deploy checklist.txt.", flat,
                )
                self.assertNotIn("deploy checklist steps", flat)

    def test_round80_ctrl_c_startup_clean_level_voice_simple_max(self):
        sitecustomize = NAROTH_DIR / "sitecustomize.py"
        self.assertTrue(sitecustomize.is_file())
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round80_repo(f"r80-ctrl-c-{level}")
                delay_dir = self.root / f"r80-delay-{level}"
                delay_dir.mkdir()
                marker = self.root / f"r80-ctrl-c-ready-{level}"
                (delay_dir / "sitecustomize.py").write_text(
                    "import pathlib, time\n"
                    f"exec(compile(open({str(sitecustomize)!r}, encoding='utf-8').read(), "
                    f"{str(sitecustomize)!r}, 'exec'))\n"
                    f"pathlib.Path({str(marker)!r}).write_text('ready', encoding='utf-8')\n"
                    "time.sleep(5)\n",
                    encoding="utf-8",
                )
                env = os.environ.copy()
                env["PYTHONDONTWRITEBYTECODE"] = "1"
                env["PYTHONPATH"] = str(delay_dir) + os.pathsep + str(NAROTH_DIR)
                proc = subprocess.Popen(
                    [sys.executable, "-B", "-m", "naroth_cli", "--repo", str(repo),
                     "--plain", "--level", level],
                    cwd=str(repo), env=env, stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                try:
                    deadline = time.monotonic() + 10
                    while not marker.exists() and time.monotonic() < deadline:
                        if proc.poll() is not None:
                            break
                        time.sleep(0.01)
                    self.assertTrue(marker.exists(), "startup delay marker not reached")
                    proc.send_signal(signal.SIGINT)
                    out, err = proc.communicate(timeout=10)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                combined = (out + err).lower()
                self.assertEqual(proc.returncode, 130, (out, err))
                self.assertNotIn("traceback", combined)
                self.assertNotIn("-2", str(proc.returncode))
                if level == "MAX":
                    self.assertIn("max stopped during startup", combined)
                else:
                    self.assertIn("stopped before the chat started", combined)
                self.assertIn("nothing was read or changed", combined)
