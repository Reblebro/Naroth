"""Non-code value, markdown heading, and long-line end answer tests."""
import json

from naroth_cli import levels, repo as repo_mod, repo_answers

CONFIG_DATA = {
    "mode": "fast",
    "retries": 3,
    "model": {"mode": "safe", "cache": True},
}
LONG_LINE = ("alpha " * 44) + "tailtoken9"
LONG_LINE_TAIL_OMITTED = len(LONG_LINE) - 137 - 80


class CliNonCodeAnswerAuditTestsMixin:
    def _make_noncode_fixture(self, name):
        repo = self.root / name
        repo.mkdir()
        files = {
            "maths.py": "def add(a, b):\n    return a + b\n",
            "names.py": (
                "def load():\n"
                "    return \"alice\"\n"
                "\n"
                "def reload_data():\n"
                "    return [1, 2]\n"
            ),
            "scopes.py": (
                "class Alpha:\n"
                "    def label(self):\n"
                "        return \"alpha\"\n"
                "\n"
                "class Beta:\n"
                "    def label(self):\n"
                "        return \"beta\"\n"
            ),
            "config.json": json.dumps(CONFIG_DATA, indent=2) + "\n",
            "README.md": (
                "# Fixture Heading\n"
                "Body line.\n"
                "\n"
                "## Install Section\n"
                "Run it.\n"
            ),
            "long_line.txt": LONG_LINE + "\n",
            "empty.txt": "",
        }
        for rel, content in files.items():
            (repo / rel).write_text(content, encoding="utf-8")
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(repo, "-c", "user.name=Test",
                     "-c", "user.email=test@example.invalid",
                     "commit", "-m", "initial fixture")
        return repo

    def test_repo_answer_json_values_and_markdown_headings_simple_max_chat_oneshot(self):
        repo = self._make_noncode_fixture("r77-noncode-fixture")
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                mode = repo_answers.answer_question(
                    repo, "What is the value of mode in config.json?", level)
                lower = mode.lower()
                self.assertIn("config.json", lower)
                self.assertIn("mode = \"fast\"", lower)
                self.assertIn("model.mode = \"safe\"", lower)
                self.assertNotIn("has 7 lines", lower)
                if level == "MAX":
                    self.assertEqual(mode, mode.upper())
                    self.assertTrue(mode.startswith("MAX INSPECTED THE REPO: "))

                retries = repo_answers.answer_question(
                    repo, "What is retries set to in config.json?", level)
                lower = retries.lower()
                self.assertIn("retries = 3", lower)
                self.assertNotIn("fixture", lower)
                self.assertNotIn("has 7 lines", lower)

                heading = repo_answers.answer_question(
                    repo, "What is the README heading?", level)
                lower = heading.lower()
                self.assertIn("readme.md line 1 heading: fixture heading", lower)
                self.assertIn("readme.md line 4 heading: install section", lower)
                self.assertNotIn("has 5 lines", lower)
                if level == "MAX":
                    self.assertEqual(heading, heading.upper())
                    self.assertTrue(heading.startswith("MAX INSPECTED THE REPO: "))

                specific = repo_answers.answer_question(
                    repo, "What is the heading of the Install section in README.md?", level)
                lower = specific.lower()
                self.assertIn("readme.md line 4 heading: install section", lower)
                self.assertNotIn("fixture heading", lower)

                for prompt, expected in (
                    ("What is the value of mode in config.json?",
                     "mode = \"fast\""),
                    ("What is the README heading?",
                     "readme.md line 1 heading: fixture heading"),
                ):
                    chat_proc = self.run_cli(
                        "--plain", "--level", level, cwd=repo,
                        input_text=prompt + "\n/exit\n", timeout=60,
                    )
                    self.assertEqual(chat_proc.returncode, 0, chat_proc.stderr)
                    flat = self._flat_panel_text(chat_proc.stdout).lower()
                    self.assertIn(expected.lower(), flat)
                    one = self.run_cli(
                        "--repo", repo, "--plain", "--level", level,
                        "-p", prompt, timeout=60,
                    )
                    self.assertEqual(one.returncode, 0, one.stderr)
                    self.assertIn(expected.lower(), one.stdout.lower())

    def test_repo_answer_long_line_end_token_shown_simple_max_chat_oneshot(self):
        repo = self._make_noncode_fixture("r77-longline-fixture")
        self.assertEqual(len(LONG_LINE), 274)
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                for prompt in (
                    "What is the token at the end of long_line.txt?",
                    "What is in long_line.txt?",
                ):
                    answer = repo_answers.answer_question(repo, prompt, level)
                    lower = answer.lower()
                    self.assertIn("long_line.txt has 1 lines", lower)
                    self.assertIn("tailtoken9", lower)
                    self.assertIn(
                        f"({LONG_LINE_TAIL_OMITTED} characters left out in the middle)",
                        lower,
                    )
                    if level == "MAX":
                        self.assertEqual(answer, answer.upper())
                        self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))

                prompt = "What is the token at the end of long_line.txt?"
                chat_proc = self.run_cli(
                    "--plain", "--level", level, cwd=repo,
                    input_text=prompt + "\n/exit\n", timeout=60,
                )
                self.assertEqual(chat_proc.returncode, 0, chat_proc.stderr)
                flat = self._flat_panel_text(chat_proc.stdout).lower()
                self.assertIn("tailtoken9", flat)
                self.assertIn("characters left out in the middle", flat)
                one = self.run_cli(
                    "--repo", repo, "--plain", "--level", level,
                    "-p", prompt, timeout=60,
                )
                self.assertEqual(one.returncode, 0, one.stderr)
                self.assertIn("tailtoken9", one.stdout.lower())

    def test_repo_answer_noncode_changes_keep_existing_answers_and_voices(self):
        repo = self._make_noncode_fixture("r77-keep-fixture")
        outside = self.root / "r77-outside.py"
        outside.write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        answers = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                returned = repo_answers.answer_question(
                    repo, "What does load return in names.py?", level)
                self.assertIn("returns 'alice'", returned.lower())
                self.assertIn("line 1", returned.lower())
                ambiguous = repo_answers.answer_question(
                    repo, "Where is label defined?", level)
                lower = ambiguous.lower()
                self.assertIn("alpha.label", lower)
                self.assertIn("beta.label", lower)
                self.assertIn("which one do you mean?", lower)
                counted = repo_answers.answer_question(
                    repo, "How many functions are in names.py?", level)
                self.assertIn("repo-wide:", counted.lower())
                empty = repo_answers.answer_question(
                    repo, "Which file in this repository is empty?", level)
                self.assertIn("empty.txt is empty", empty.lower())
                honest = repo_answers.answer_question(
                    repo, "What is the value of missing in config.json?", level)
                self.assertIn("config.json", honest.lower())
                if level == "MAX":
                    self.assertEqual(returned, returned.upper())
                    self.assertEqual(ambiguous, ambiguous.upper())
                    self.assertEqual(counted, counted.upper())
                    self.assertEqual(empty, empty.upper())
                    self.assertTrue(honest.startswith("MAX INSPECTED THE REPO: "))
                answers.add(empty)
                answers.add(honest)
        self.assertEqual(len({repo_answers.answer_question(
            repo, "Which file in this repository is empty?", level)
            for level in levels.LEVEL_NAMES}), 5)
        self.assertIn("outside.py", str(outside))
        self.assertEqual(outside.read_text(encoding="utf-8"),
                         "def add(a, b):\n    return a - b\n")
