"""Round 111 tests: definite article asks, missing names, noun pairs, CLI route."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round110_tests import (
    R110Mixin, _R110_B1_FILES, _R110_B2_FILES, _R110_B3_FILES,
    _R110_LETTERS_SYM, _R110_METHOD, _R110_NX, _R110_WORDS_SYM,
)
from tests.cli_phase2_round108_tests import _R108_FILES
from tests.cli_phase2_round107_tests import _REFUSAL, _SPEED_ANSWER


class R111Mixin(R110Mixin):
    def test_round111_definite_article_noun_resolves_one_symbol_api_and_cli(self):
        repo = self.make_repo(name="r111-article-b1", files=_R110_B1_FILES)
        expected = {}
        for noun in ("method", "function"):
            answer = _R110_WORDS_SYM[noun]
            for prompt in (
                f"Explain the {noun}.",
                f"Describe the {noun}.",
                f"Define the {noun}.",
                f"Where is the {noun} defined?",
                f"Is the {noun} defined?",
                f"What does the {noun} do?",
            ):
                expected[prompt] = answer
        for prompt, answer in expected.items():
            self._r110_check_api_cli(repo, prompt, answer)
        b3 = self.make_repo(name="r111-article-b3", files=_R110_B3_FILES)
        for prompt in (
            "Explain the method.",
            "Describe the method.",
            "Define the method.",
            "Where is the method defined?",
            "Is the method defined?",
            "What does the method do?",
        ):
            self._r110_check_api_cli(b3, prompt, _R110_METHOD)
        none_repo = self.make_repo(name="r111-article-none", files=_R108_FILES)
        for prompt in ("Explain the method.", "Describe the method.",
                       "Is the method defined?"):
            self._r110_check_summary_api_cli(none_repo, prompt)
        for prompt, answer in (
            ("Where is the method defined?", "Which function or class do you mean?"),
            ("What does the method do?", "Which file or function do you mean?"),
        ):
            with self.subTest(prompt=prompt, mode="api"):
                actual = repo_answers.answer_question(none_repo, prompt, "Simple")
                self.assertEqual(actual, answer)
            with self.subTest(prompt=prompt, mode="cli"):
                self.assertEqual(
                    talk.classify_intent(prompt, repo=none_repo), "repo_question"
                )
                proc = self.run_cli(
                    "--plain", "--level", "Simple", "-p", prompt, cwd=none_repo,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(), answer)
        ambiguous = self.make_repo(
            name="r111-article-two",
            files={
                "a.py": "def method(x):\n    return x\n",
                "b.py": "def method(x):\n    return x\n",
            },
        )
        answer = repo_answers.answer_question(ambiguous, "Explain the method.", "Simple")
        self.assertIn("matches 2 symbols", answer)
        self.assertIn("Which one do you mean?", answer)
        self.assertNotIn("is defined in", answer)
        proc = self.run_cli(
            "--plain", "--level", "Simple", "-p", "Explain the method.", cwd=ambiguous,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), answer)

    def test_round111_missing_explicit_name_refuses_not_listing_api_and_cli(self):
        repo = self.make_repo(name="r111-missing-h1", files=_R108_FILES)
        expected = {
            "Which function is called q?": _R110_NX.format(name="q"),
            "Which file defines q?": _R110_NX.format(name="q"),
            "Define q.": _R110_NX.format(name="q"),
            "Define zzzz.": _R110_NX.format(name="zzzz"),
            "What is a function called q?": _R110_NX.format(name="q"),
            "What is the function called q?": _R110_NX.format(name="q"),
            "Is there a function named q?": _R110_NX.format(name="q"),
            "Which function is called speed?": _SPEED_ANSWER,
        }
        for prompt, answer in expected.items():
            self._r110_check_api_cli(repo, prompt, answer)
        b3 = self.make_repo(name="r111-missing-b3", files=_R110_B3_FILES)
        self._r110_check_api_cli(
            b3, "Which function is called q?", _R110_NX.format(name="q")
        )
        b2 = self.make_repo(name="r111-missing-b2", files=_R110_B2_FILES)
        for prompt in (
            "Which function is called q?",
            "Is there a function named q?",
            "Define q.",
        ):
            self._r110_check_api_cli(b2, prompt, _R110_NX.format(name="q"))
        self._r110_check_api_cli(b2, "Define a.", _R110_LETTERS_SYM["a"])

    def test_round111_noun_after_noun_gives_summary_api_and_cli(self):
        repo = self.make_repo(name="r111-noun-pair-b1", files=_R110_B1_FILES)
        for prompt in (
            "Describe the function method.",
            "What does the function method do?",
        ):
            self._r110_check_summary_api_cli(repo, prompt)
        self._r110_check_api_cli(
            repo, "Explain the method.", _R110_WORDS_SYM["method"]
        )
        for prompt in ("Explain this method.", "Explain the code."):
            self._r110_check_summary_api_cli(repo, prompt)
        b3 = self.make_repo(name="r111-noun-pair-b3", files=_R110_B3_FILES)
        for prompt in (
            "Describe the function method.",
            "What does the function method do?",
        ):
            self._r110_check_summary_api_cli(b3, prompt)
        self._r110_check_api_cli(b3, "Explain the method.", _R110_METHOD)

    def test_round111_cli_answers_questions_instead_of_planner_failure(self):
        for name, files in (
            ("r111-cli-b1", _R110_B1_FILES),
            ("r111-cli-b3", _R110_B3_FILES),
            ("r111-cli-h1", _R108_FILES),
        ):
            repo = self.make_repo(name=name, files=files)
            for prompt in ("Define the.", "Define a class.", "Explain a class."):
                self._r110_check_summary_api_cli(repo, prompt)
        h1 = self.make_repo(name="r111-cli-speed-h1", files=_R108_FILES)
        self._r110_check_api_cli(h1, "Can you explain speed?", _SPEED_ANSWER)
        b3 = self.make_repo(name="r111-cli-speed-b3", files=_R110_B3_FILES)
        self._r110_check_api_cli(b3, "Can you explain speed?", _REFUSAL)
