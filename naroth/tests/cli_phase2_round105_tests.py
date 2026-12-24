"""Round 105 tests: runtime route resolves repo symbols before refusing."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round104_tests import R104Mixin, _R104_FILES

_R105_TOOLS = (
    '"""Tool helpers."""\n'
    "\n"
    "\n"
    "def profile(x):\n"
    "    return x\n"
    "\n"
    "\n"
    "def benchmark(x):\n"
    "    return x\n"
    "\n"
    "\n"
    "def runtime(x):\n"
    "    return x\n"
)
_R105_FILES = {**_R104_FILES, "tools.py": _R105_TOOLS}


class R105Mixin(R104Mixin):
    def _r105_repo(self, name: str):
        return self.make_repo(name=name, files=_R105_FILES)

    def test_round105_runtime_route_resolves_repo_symbols_before_refusal(self):
        repo = self._r105_repo("r105-symbol-route-api")
        expected = {
            "Which file defines profile?": [
                "profile is defined in tools.py at line 4", "def profile(x)",
            ],
            "What does profile do?": [
                "profile is defined in tools.py at line 4", "def profile(x)",
            ],
            "Is profile defined in this repo?": [
                "profile is defined in tools.py at line 4",
            ],
            "Which file defines benchmark?": [
                "benchmark is defined in tools.py at line 8", "def benchmark(x)",
            ],
            "What does benchmark do?": [
                "benchmark is defined in tools.py at line 8",
            ],
            "What does runtime do?": [
                "runtime is defined in tools.py at line 12", "def runtime(x)",
            ],
            "Which function is profile in?": [
                "tools.py", "profile (line 4)",
            ],
            "Is there a profile function?": ["tools.py"],
            "What does runtime mean?": [
                "runtime is defined in tools.py at line 12",
            ],
        }
        for prompt, facts in expected.items():
            for level in ("Simple", "MAX"):
                with self.subTest(prompt=prompt, level=level):
                    answer = repo_answers.answer_question(repo, prompt, level)
                    lower = answer.lower()
                    for fact in facts:
                        self.assertIn(fact.lower(), lower, answer)
                    self.assertNotIn("cannot tell", lower, answer)
                    if level == "MAX":
                        self.assertEqual(answer, answer.upper(), answer)
        for prompt in (
            "Which function in tools.py is the slowest at runtime?",
            "How long does profile take to run in tools.py?",
        ):
            with self.subTest(prompt=prompt):
                answer = repo_answers.answer_question(repo, prompt, "Simple").lower()
                self.assertIn("cannot tell", answer)
                self.assertIn("profiling", answer)

    def test_round105_cli_symbol_questions_answer_without_runtime_refusal(self):
        repo = self._r105_repo("r105-symbol-route-cli")
        expected = {
            "Which file defines profile?": [
                "profile is defined in tools.py at line 4",
            ],
            "Is profile defined in this repo?": [
                "profile is defined in tools.py at line 4",
            ],
            "Which file defines benchmark?": [
                "benchmark is defined in tools.py at line 8",
            ],
            "Which function is profile in?": ["tools.py", "profile"],
            "Is there a profile function?": ["tools.py"],
        }
        for prompt, facts in expected.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
                proc = self.run_cli(
                    "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                lower = proc.stdout.lower()
                for fact in facts:
                    self.assertIn(fact.lower(), lower, proc.stdout)
                self.assertNotIn("cannot tell", lower, proc.stdout)
        prompt = "Which function in tools.py is the slowest at runtime?"
        proc = self.run_cli(
            "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lower = proc.stdout.lower()
        self.assertIn("cannot tell", lower, proc.stdout)
        self.assertIn("profiling", lower, proc.stdout)
