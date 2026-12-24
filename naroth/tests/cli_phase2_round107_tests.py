"""Round 107 tests: speed/fast symbols answer and is-there stopwords fall back."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round106_tests import R106Mixin
from tests.cli_phase2_round105_tests import _R105_FILES

_R107_SPEEDBOX = (
    '"""Speed helpers."""\n'
    "\n"
    "\n"
    "def speed(x):\n"
    "    return x\n"
    "\n"
    "\n"
    "def fast(x):\n"
    "    return x\n"
)
_R107_FILES = {**_R105_FILES, "speedbox.py": _R107_SPEEDBOX}
_REFUSAL = (
    "Repo check: I cannot tell runtime speed or memory use without running "
    "or profiling the code."
)
_SPEED_ANSWER = "Repo check: speed is defined in speedbox.py at line 4: def speed(x):."
_FAST_ANSWER = "Repo check: fast is defined in speedbox.py at line 8: def fast(x):."
_TOOLS_LISTING = (
    "Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), "
    "benchmark (line 8), runtime (line 12)."
)


def _at_level(answer: str, level: str) -> str:
    if level != "MAX":
        return answer
    body = answer[len("Repo check: "):] if answer.startswith("Repo check: ") else answer
    return "MAX INSPECTED THE REPO: " + body.upper()


class R107Mixin(R106Mixin):
    def _r107_repo(self, name: str):
        return self.make_repo(name=name, files=_R107_FILES)

    def test_round107_speed_and_fast_symbols_answer_in_api_and_cli(self):
        repo = self._r107_repo("r107-speed-fast")
        expected = {
            "Where is speed defined?": _SPEED_ANSWER,
            "What does speed do?": _SPEED_ANSWER,
            "Is there a speed function?": _SPEED_ANSWER,
            "What does speed mean?": _SPEED_ANSWER,
            "Which file defines speed?": _SPEED_ANSWER,
            "Describe speed.": _SPEED_ANSWER,
            "Define speed.": _SPEED_ANSWER,
            "Is there a function named speed?": _SPEED_ANSWER,
            "What does fast do?": _FAST_ANSWER,
            "Which file defines fast?": _FAST_ANSWER,
            "Is there a fast function?": _FAST_ANSWER,
            "Where is fast defined?": _FAST_ANSWER,
        }
        for prompt, answer in expected.items():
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
        for prompt in (
            "What is the speed of speed?",
            "Which function is fastest at runtime?",
        ):
            for level in ("Simple", "MAX"):
                with self.subTest(prompt=prompt, level=level, mode="api"):
                    actual = repo_answers.answer_question(repo, prompt, level)
                    self.assertEqual(actual, _at_level(_REFUSAL, level))
            with self.subTest(prompt=prompt, mode="cli"):
                self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
                proc = self.run_cli(
                    "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(), _REFUSAL)

    def test_round107_is_there_stopwords_fall_back_in_api_and_cli(self):
        repo = self._r107_repo("r107-is-there-stopwords")
        for prompt in (
            "Is there a function in tools.py?",
            "Is there any function/method/class in tools.py?",
        ):
            for level in ("Simple", "MAX"):
                with self.subTest(prompt=prompt, level=level, mode="api"):
                    actual = repo_answers.answer_question(repo, prompt, level)
                    self.assertEqual(actual, _at_level(_TOOLS_LISTING, level))
            with self.subTest(prompt=prompt, mode="cli"):
                self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
                proc = self.run_cli(
                    "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(), _TOOLS_LISTING)
        prompt = "Is there a function for pricing?"
        simple = repo_answers.answer_question(repo, prompt, "Simple")
        self.assertTrue(
            simple.startswith(f"Repo check: {repo.name} at {repo} has "), simple
        )
        self.assertIn("file(s) and 0 director(y/ies). Top-level entries: ", simple)
        self.assertNotIn("named 'for'", simple)
        self.assertNotIn("cannot tell", simple.lower())
        maximum = repo_answers.answer_question(repo, prompt, "MAX")
        self.assertEqual(maximum, _at_level(simple, "MAX"))
        with self.subTest(prompt=prompt, mode="cli"):
            self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
            proc = self.run_cli(
                "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), simple)

    def test_round107_reverse_probes_clean_api_and_cli(self):
        repo = self._r107_repo("r107-reverse")
        runtime_answer = (
            "Repo check: runtime is defined in tools.py at line 12: def runtime(x):."
        )
        expected = {
            "What does runtime mean?": runtime_answer,
            "What does runtime.py do?": (
                "Repo check: runtime.py has 5 lines; 1 function(s): "
                "run_once (line 4)."
            ),
            "Which file defines runtime?": runtime_answer,
            "Where is memory.py?": (
                "Repo check: memory.py has 5 lines; 1 function(s): "
                "keep_alive (line 4)."
            ),
            "Is there a speed function?": _SPEED_ANSWER,
        }
        for prompt, answer in expected.items():
            with self.subTest(prompt=prompt, mode="api"):
                self.assertEqual(repo_answers.answer_question(repo, prompt, "Simple"), answer)
            with self.subTest(prompt=prompt, mode="cli"):
                self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
                proc = self.run_cli(
                    "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(), answer)
        prompt = "What does run_time do?"
        answer = repo_answers.answer_question(repo, prompt, "Simple")
        self.assertTrue(answer.startswith(f"Repo check: {repo.name} at {repo} has "), answer)
        self.assertIn("Top-level entries: ", answer)
        self.assertNotIn("runtime is defined", answer)
        self.assertNotIn("cannot tell", answer.lower())
        with self.subTest(prompt=prompt, mode="cli"):
            proc = self.run_cli(
                "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.strip(),
                "I don't know that from the repo or a real run, and I won't guess.",
            )
