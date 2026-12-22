"""Repo-answer accuracy tests on a fixed multi-file fixture."""
import json

from naroth_cli import levels, repo as repo_mod, repo_answers

FIXTURE_FILES = {
    "maths.py": (
        "def add(a, b):\n"
        "    return a + b\n"
        "\n"
        "def sub(a, b):\n"
        "    return a - b\n"
        "\n"
        "def answer():\n"
        "    return 42\n"
    ),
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
    "config.json": "{\"mode\": \"fast\"}\n",
    "README.md": "# Fixture Heading\n",
    "long_line.txt": ("word " * 30) + "finalword\n",
    "empty.txt": "",
    "unicode.txt": "caf\u00e9 na\u00efve\n",
}
LONG_LINE_LENGTH = len(FIXTURE_FILES["long_line.txt"].strip())


class CliRepoAnswerAuditTestsMixin:
    def _make_answer_fixture(self, name):
        repo = self.root / name
        repo.mkdir()
        for rel, content in FIXTURE_FILES.items():
            (repo / rel).write_text(content, encoding="utf-8")
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(repo, "-c", "user.name=Test",
                     "-c", "user.email=test@example.invalid",
                     "commit", "-m", "initial fixture")
        return repo

    def test_repo_answer_return_value_scoped_to_named_file_all_levels(self):
        repo = self._make_answer_fixture("answer-return-fixture")
        answers = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                answer = repo_answers.answer_question(
                    repo, "What does load return in names.py?", level)
                answers.add(answer)
                lower = answer.lower()
                self.assertIn("names.py", lower)
                self.assertIn("returns 'alice'", lower)
                self.assertIn("line 1", lower)
                self.assertNotIn("reload_data", lower)
                if level == "MAX":
                    self.assertEqual(answer, answer.upper())
                    self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))
        self.assertEqual(len(answers), 5)
        proc = self.run_cli(
            "--plain", "--level", "Simple", cwd=repo,
            input_text="What does load return in names.py?\n/exit\n",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        flat = self._flat_panel_text(proc.stdout)
        self.assertIn("load in names.py at line 1 returns 'alice'.", flat)

    def test_repo_answer_function_count_scoped_to_named_file_all_levels(self):
        repo = self._make_answer_fixture("answer-count-fixture")
        answers = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                answer = repo_answers.answer_question(
                    repo, "How many functions are in names.py?", level)
                answers.add(answer)
                lower = answer.lower()
                self.assertIn("names.py has 2 top-level python function(s)", lower)
                self.assertIn("load (line 1)", lower)
                self.assertIn("reload_data (line 4)", lower)
                self.assertIn("repo-wide:", lower)
                self.assertNotIn("5 top-level python function(s):", lower)
                self.assertNotIn("repo-wide: 5", lower.split("repo-wide:")[0])
                if level == "MAX":
                    self.assertEqual(answer, answer.upper())
                    self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))
        self.assertEqual(len(answers), 5)

    def test_repo_answer_ambiguous_method_names_all_matches_all_levels(self):
        repo = self._make_answer_fixture("answer-ambiguous-fixture")
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                for prompt in ("Where is label defined?", "What does label return?"):
                    answer = repo_answers.answer_question(repo, prompt, level)
                    replies.add((prompt, answer))
                    lower = answer.lower()
                    self.assertIn("alpha.label", lower)
                    self.assertIn("beta.label", lower)
                    self.assertIn("scopes.py", lower)
                    self.assertIn("which one do you mean?", lower)
                    self.assertNotIn("returns 'alpha'", lower)
                    self.assertNotIn("returns 'beta'", lower)
                    if level == "MAX":
                        self.assertEqual(answer, answer.upper())
                        self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))
        self.assertEqual(len(replies), 10)

    def test_repo_answer_long_line_reports_omitted_characters_all_levels(self):
        repo = self._make_answer_fixture("answer-long-line-fixture")
        answers = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                answer = repo_answers.answer_question(
                    repo, "What is in long_line.txt?", level)
                answers.add(answer)
                lower = answer.lower()
                self.assertIn("long_line.txt has 1 lines", lower)
                self.assertIn("first line: word word", lower)
                self.assertIn("characters left out in the middle", lower)
                self.assertIn("finalword", lower)
                if level == "MAX":
                    self.assertEqual(answer, answer.upper())
                    self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))
        self.assertEqual(len(answers), 5)

    def test_repo_answer_empty_file_question_names_empty_file_all_levels(self):
        repo = self._make_answer_fixture("answer-empty-fixture")
        answers = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                answer = repo_answers.answer_question(
                    repo, "Which file in this repository is empty?", level)
                answers.add(answer)
                lower = answer.lower()
                self.assertIn("empty.txt is empty", lower)
                self.assertNotIn("file(s):", lower)
                content = repo_answers.answer_question(
                    repo, "What is in empty.txt?", level)
                self.assertIn("empty.txt has 0 lines and is empty", content.lower())
                if level == "MAX":
                    self.assertEqual(answer, answer.upper())
                    self.assertEqual(content, content.upper())
                    self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))
        self.assertEqual(len(answers), 5)

    def test_repo_answer_fixture_correct_facts_stay_correct(self):
        repo = self._make_answer_fixture("answer-correct-facts-fixture")
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                content = repo_answers.answer_question(
                    repo, "What is in empty.txt?", level).lower()
                self.assertIn("empty.txt has 0 lines and is empty", content)
                unicode_answer = repo_answers.answer_question(
                    repo, "What is in unicode.txt?", level).lower()
                self.assertIn("caf\u00e9 na\u00efve", unicode_answer)
                config = repo_answers.answer_question(
                    repo, "What is the value in config.json?", level).lower()
                self.assertIn('{"mode": "fast"}', config)
                readme = repo_answers.answer_question(
                    repo, "What is the README heading?", level)
                self.assertIn("fixture heading", readme.lower())
        self.assertEqual(
            len({repo_answers.answer_question(
                repo, "Which file in this repository is empty?", level)
                for level in levels.LEVEL_NAMES}), 5)

    def test_repo_answer_fixture_questions_in_real_chat_one_shot(self):
        repo = self._make_answer_fixture("answer-real-fixture")
        prompts = (
            "What does load return in names.py?",
            "How many functions are in names.py?",
            "Where is label defined?",
            "What is in long_line.txt?",
            "Which file in this repository is empty?",
        )
        script = "\n".join(prompts) + "\n/exit\n"
        proc = self.run_cli("--plain", "--level", "MAX", cwd=repo,
                            input_text=script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        flat = self._flat_panel_text(proc.stdout).upper()
        for fact in ("'ALICE'", "NAMES.PY HAS 2 TOP-LEVEL PYTHON FUNCTION(S)",
                     "ALPHA.LABEL", "BETA.LABEL", "CHARACTERS LEFT OUT",
                     "EMPTY.TXT IS EMPTY"):
            self.assertIn(fact, flat)
        self.assertNotIn("Traceback", proc.stderr)
        one = self.run_cli(
            "--repo", repo, "--plain", "--level", "Simple", "--json",
            "-p", "What does load return in names.py?",
        )
        self.assertEqual(one.returncode, 0, one.stderr)
        data = json.loads(one.stdout)
        self.assertEqual(data["status"], "answered")
        self.assertIn("names.py at line 1 returns 'alice'", data["message"])
