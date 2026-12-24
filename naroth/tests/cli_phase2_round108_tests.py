"""Round 108 tests: stopword-named symbols, subject picking, perf lookups."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round107_tests import R107Mixin, _R107_FILES, _REFUSAL, _at_level

_R108_EXTRA = (
    '"""Extra helper symbols."""\n'
    '\n'
    '\n'
    'def helper(x):\n'
    '    return x\n'
    '\n'
    '\n'
    'def any(x):\n'
    '    return x\n'
    '\n'
    '\n'
    'def called(x):\n'
    '    return x\n'
)
_R108_FILES = {**_R107_FILES, "extra.py": _R108_EXTRA}
_ANY_ANSWER = "Repo check: any is defined in extra.py at line 8: def any(x):."
_CALLED_ANSWER = "Repo check: called is defined in extra.py at line 12: def called(x):."
_BENCHMARK_ANSWER = (
    "Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):."
)
_PROFILE_ANSWER = (
    "Repo check: profile is defined in tools.py at line 4: def profile(x):."
)
_RUNTIME_ANSWER = (
    "Repo check: runtime is defined in tools.py at line 12: def runtime(x):."
)
_LATENCY_ANSWER = (
    "Repo check: no function, method, or class named 'latency' was found in "
    "the repository Python files."
)
_PERFORMANCE_ANSWER = (
    "Repo check: no function, method, or class named 'performance' was found in "
    "the repository Python files."
)


class R108Mixin(R107Mixin):
    def _r108_repo(self, name: str):
        return self.make_repo(name=name, files=_R108_FILES)

    def _r108_check_api_cli(self, repo, prompt: str, answer: str):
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

    def test_round108_stopword_symbol_names_answer_in_api_and_cli(self):
        repo = self._r108_repo("r108-stopword-symbols")
        expected = {
            "Is there an any function?": _ANY_ANSWER,
            "Is there a function named any?": _ANY_ANSWER,
            "Is there an any?": _ANY_ANSWER,
            "Is there a function called called?": _CALLED_ANSWER,
        }
        for prompt, answer in expected.items():
            self._r108_check_api_cli(repo, prompt, answer)

    def test_round108_subject_wins_over_perf_modifier_in_api_and_cli(self):
        repo = self._r108_repo("r108-subject-modifier")
        expected = {
            "Is there a benchmark function for speed?": _BENCHMARK_ANSWER,
            "Is there a profile function for speed?": _PROFILE_ANSWER,
            "Is there a runtime function for speed?": _RUNTIME_ANSWER,
            "Is there a benchmark function for fast?": _BENCHMARK_ANSWER,
            "Is there a benchmark function for latency?": _BENCHMARK_ANSWER,
            "Is there a benchmark function for memory?": _BENCHMARK_ANSWER,
        }
        for prompt, answer in expected.items():
            self._r108_check_api_cli(repo, prompt, answer)

    def test_round108_perf_word_lookup_without_definition_never_summarizes(self):
        repo = self._r108_repo("r108-perf-lookups")
        expected = {
            "Where is latency defined?": _LATENCY_ANSWER,
            "Where is performance defined?": _PERFORMANCE_ANSWER,
            "Where is memory used?": _REFUSAL,
            "Where is latency used?": _REFUSAL,
        }
        for prompt, answer in expected.items():
            self._r108_check_api_cli(repo, prompt, answer)
        for prompt in (
            "What is the runtime of profile?",
            "How fast is benchmark?",
            "How much memory does speed use?",
        ):
            self._r108_check_api_cli(repo, prompt, _REFUSAL)
