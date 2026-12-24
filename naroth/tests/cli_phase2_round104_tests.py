"""Round 104 tests: runtime routing, dead-code change requests, missing symbols."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round103_tests import R103Mixin, _R103_FILES

_R104_FILES = {
    **_R103_FILES,
    "memory.py": '"""Memory helpers."""\n\n\ndef keep_alive(x):\n    return x\n',
    "profile.py": '"""Profile helpers."""\n\n\ndef profile_name(x):\n    return x\n',
    "runtime.py": '"""Runtime helpers."""\n\n\ndef run_once(x):\n    return x\n',
    "benchmark.py": '"""Benchmark helpers."""\n\n\ndef bench(x):\n    return x\n',
    "test_memory.py": (
        "import unittest\n"
        "from memory import keep_alive\n\n"
        "class MemoryTests(unittest.TestCase):\n"
        "    def test_keep_alive(self):\n"
        "        self.assertEqual(keep_alive(1), 1)\n"
    ),
}


class R104Mixin(R103Mixin):
    def _r104_repo(self, name: str):
        return self.make_repo(name=name, files=_R104_FILES)

    def test_round104_runtime_route_ignores_file_and_symbol_questions(self):
        repo = self._r104_repo("r104-runtime-routing")
        expected = {
            "What does memory.py contain?": [
                "memory.py has 5 lines", "keep_alive (line 4)",
            ],
            "Which functions in memory.py have tests?": [
                "functions in memory.py with tests", "keep_alive",
            ],
            "Which functions in profile.py have no tests?": [
                "functions in profile.py with no tests", "profile_name",
            ],
            "How many lines are in runtime.py?": ["runtime.py has 5 lines"],
            "What does benchmark.py contain?": [
                "benchmark.py has 5 lines", "bench (line 4)",
            ],
            "Where is profile defined?": ["no function, method, or class named 'profile'"],
            "How long is pricing.py?": ["pricing.py has 17 lines", "apply_discount"],
        }
        for prompt, facts in expected.items():
            for level in ("Simple", "MAX"):
                with self.subTest(prompt=prompt, level=level):
                    self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
                    answer = repo_answers.answer_question(repo, prompt, level)
                    lower = answer.lower()
                    for fact in facts:
                        self.assertIn(fact.lower(), lower, answer)
                    self.assertNotIn("cannot tell", lower, answer)
                    if level == "MAX":
                        self.assertEqual(answer, answer.upper(), answer)
        for prompt in (
            "Which function in pricing.py is the slowest at runtime?",
            "How long does line_total in pricing.py take?",
        ):
            with self.subTest(prompt=prompt):
                answer = repo_answers.answer_question(repo, prompt, "Simple").lower()
                self.assertIn("cannot tell", answer)
                self.assertIn("profiling", answer)

    def test_round104_dead_code_wording_keeps_change_requests(self):
        repo = self._r104_repo("r104-dead-code-tasks")
        for prompt in (
            "Remove dead code from utils.py",
            "Delete the unused function in utils.py",
            "Clean up dead code",
            "Refactor unused code in utils.py",
        ):
            with self.subTest(prompt=prompt):
                self.assertFalse(repo_answers.is_repo_question(prompt, repo=repo))
                self.assertEqual(talk.classify_intent(prompt, repo=repo), "change_request")
        prompt = "Is unused_helper dead code?"
        self.assertTrue(repo_answers.is_repo_question(prompt, repo=repo))
        self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
        answer = repo_answers.answer_question(repo, prompt, "Simple").lower()
        for fact in ("unused_helper", "utils.py", "zero callers", "never called"):
            self.assertIn(fact, answer)

    def test_round104_dead_code_reports_missing_symbol(self):
        repo = self._r104_repo("r104-dead-code-missing")
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                prompt = "Is missing_func dead code?"
                self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
                answer = repo_answers.answer_question(repo, prompt, level)
                lower = answer.lower()
                self.assertIn("missing_func", lower)
                self.assertIn("not defined", lower)
                self.assertNotIn("zero callers", lower)
                for unrelated in ("legacy_price", "slugify", "unused_helper", "test_a", "label"):
                    self.assertNotIn(unrelated, lower)
                if level == "MAX":
                    self.assertEqual(answer, answer.upper(), answer)
