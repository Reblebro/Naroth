"""Round 109 tests: syntax words carry no symbol meaning unless explicitly asked."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round108_tests import (
    R108Mixin, _R108_FILES, _ANY_ANSWER, _BENCHMARK_ANSWER, _CALLED_ANSWER,
    _LATENCY_ANSWER, _REFUSAL, _RUNTIME_ANSWER, _at_level,
)

_SPEED_ANSWER = "Repo check: speed is defined in speedbox.py at line 4: def speed(x):."
_HELPER_ANSWER = "Repo check: helper is defined in extra.py at line 4: def helper(x):."
_EXTRA_LISTING = (
    "Repo check: extra.py has 13 lines; 3 function(s): helper (line 4), "
    "any (line 8), called (line 12)."
)
_ZZZZ_ANSWER = (
    "Repo check: no function, method, or class named 'zzzz' was found in the "
    "repository Python files."
)
_EMBER_ANSWER = (
    "Repo check: no function, method, or class named 'ember' was found in the "
    "repository Python files."
)


class R109Mixin(R108Mixin):
    def _r109_repo(self, name: str):
        return self.make_repo(name=name, files=_R108_FILES)

    def _r109_check_api_cli(self, repo, prompt: str, answer: str):
        for level in ("Simple", "MAX"):
            with self.subTest(prompt=prompt, level=level, mode="api"):
                actual = repo_answers.answer_question(repo, prompt, level)
                self.assertEqual(actual, _at_level(answer, level))
        with self.subTest(prompt=prompt, mode="cli"):
            self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
            proc = self.run_cli(
                "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), answer)

    def test_round109_syntax_words_strip_to_real_subject_api_and_cli(self):
        repo = self._r109_repo("r109-syntax-subject")
        expected = {
            "Is there any speed function?": _SPEED_ANSWER,
            "Is there a function called speed?": _SPEED_ANSWER,
            "What is the function called speed?": _SPEED_ANSWER,
            "Is there any function called speed?": _SPEED_ANSWER,
            "Is there any function in extra.py?": _EXTRA_LISTING,
            "Is there any zzzz method?": _ZZZZ_ANSWER,
            "Is there any benchmark function?": _BENCHMARK_ANSWER,
            "Is there any helper function?": _HELPER_ANSWER,
            "Is there any benchmark function for speed?": _BENCHMARK_ANSWER,
            "Is there a function called any?": _ANY_ANSWER,
            "Is there a function called called?": _CALLED_ANSWER,
            "Is there any function called called?": _CALLED_ANSWER,
        }
        for prompt, answer in expected.items():
            self._r109_check_api_cli(repo, prompt, answer)

    def test_round109_explicit_names_and_round108_wins_kept_api_and_cli(self):
        repo = self._r109_repo("r109-explicit-kept")
        expected = {
            "Is there an any function?": _ANY_ANSWER,
            "Is there a function named any?": _ANY_ANSWER,
            "Is there an any?": _ANY_ANSWER,
            "Is there a benchmark function for speed?": _BENCHMARK_ANSWER,
            "Where is latency defined?": _LATENCY_ANSWER,
            "Where is memory used?": _REFUSAL,
            "Define runtime.": _RUNTIME_ANSWER,
            "Is there an ember function?": _EMBER_ANSWER,
        }
        for prompt, answer in expected.items():
            self._r109_check_api_cli(repo, prompt, answer)
