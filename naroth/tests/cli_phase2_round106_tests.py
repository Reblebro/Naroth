"""Round 106 tests: performance refusal wins, symbol lookups route and resolve."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round105_tests import R105Mixin, _R105_FILES

_PERF_PROMPTS = (
    "What is the runtime of runtime?",
    "What is the speed of profile?",
    "What is the slowest function in tools.py?",
    "Which function is the slowest at runtime in tools.py?",
    "What does profile do at runtime?",
    "Describe the speed of profile.",
    "What is the runtime of profile?",
    "What is the performance of tools.py?",
    "Which method has the highest memory usage in tools.py?",
)
_DEFINITIONS = {
    "What does profile do?": (
        "profile is defined in tools.py at line 4", "def profile(x)",
    ),
    "What does benchmark do?": (
        "benchmark is defined in tools.py at line 8", "def benchmark(x)",
    ),
    "What does runtime do?": (
        "runtime is defined in tools.py at line 12", "def runtime(x)",
    ),
    "What does profile mean?": (
        "profile is defined in tools.py at line 4", "def profile(x)",
    ),
    "What does benchmark mean?": (
        "benchmark is defined in tools.py at line 8", "def benchmark(x)",
    ),
    "What does runtime mean?": (
        "runtime is defined in tools.py at line 12", "def runtime(x)",
    ),
}


class R106Mixin(R105Mixin):
    def _assert_refusal(self, answer: str, label: str):
        lower = answer.lower()
        self.assertIn("cannot tell runtime speed or memory use without running", lower, label)
        self.assertIn("profiling", lower, label)
        for bad in ("def profile", "def runtime", "top-level Python function",
                    "matches 2 symbols", "has 13 lines", "top-level entries"):
            self.assertNotIn(bad, lower, label)

    def test_round106_runtime_refusal_wins_and_symbol_lookups_name_symbols_api(self):
        repo = self.make_repo(name="r106-api", files=_R105_FILES)
        for prompt in _PERF_PROMPTS:
            for level in ("Simple", "MAX"):
                with self.subTest(prompt=prompt, level=level):
                    answer = repo_answers.answer_question(repo, prompt, level)
                    self._assert_refusal(answer, prompt)
                    if level == "MAX":
                        self.assertEqual(answer, answer.upper(), answer)
        for prompt, facts in _DEFINITIONS.items():
            with self.subTest(prompt=prompt):
                answer = repo_answers.answer_question(repo, prompt, "Simple")
                for fact in facts:
                    self.assertIn(fact, answer)
                self.assertNotIn("cannot tell", answer.lower())
        answer = repo_answers.answer_question(repo, "Is there a profile function?", "Simple")
        self.assertIn("profile is defined in tools.py at line 4", answer)
        self.assertIn("def profile(x)", answer)
        answer = repo_answers.answer_question(repo, "Is there a zzzz function?", "Simple")
        self.assertIn("no function, method, or class named 'zzzz' was found", answer)
        self.assertNotIn("top-level entries", answer.lower())

    def test_round106_real_cli_routes_symbol_questions_and_refuses_performance(self):
        repo = self.make_repo(name="r106-cli", files=_R105_FILES)
        for prompt, facts in _DEFINITIONS.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
                proc = self.run_cli("--plain", "--level", "Simple", "-p", prompt, cwd=repo)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("I don't know", proc.stdout)
                for fact in facts:
                    self.assertIn(fact, proc.stdout)
        for prompt in (
            "What is the slowest function in tools.py?",
            "Which function is the slowest at runtime in tools.py?",
            "Which method has the highest memory usage in tools.py?",
            "What is the performance of tools.py?",
        ):
            with self.subTest(prompt=prompt):
                proc = self.run_cli("--plain", "--level", "Simple", "-p", prompt, cwd=repo)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self._assert_refusal(proc.stdout, prompt)
        proc = self.run_cli(
            "--plain", "--level", "Simple", "-p", "Is there a profile function?", cwd=repo,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("profile is defined in tools.py at line 4", proc.stdout)
        self.assertNotIn("top-level entries", proc.stdout.lower())
        proc = self.run_cli(
            "--plain", "--level", "Simple", "-p", "Is there a zzzz function?", cwd=repo,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("no function, method, or class named 'zzzz' was found", proc.stdout)
        self.assertNotIn("top-level entries", proc.stdout.lower())
