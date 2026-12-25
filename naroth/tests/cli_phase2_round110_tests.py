"""Round 110 tests: explicit asked symbols, one-letter names, pronoun order."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round109_tests import R109Mixin
from tests.cli_phase2_round108_tests import _R108_FILES, _at_level
from tests.cli_phase2_round107_tests import _R107_FILES

_R110_WORDS = (
    '"""Words helpers."""\n\n\n'
    'def any(x):\n    return x\n\n\n'
    'def called(x):\n    return x\n\n\n'
    'def named(x):\n    return x\n\n\n'
    'def function(x):\n    return x\n\n\n'
    'def method(x):\n    return x\n\n\n'
    'def defined(x):\n    return x\n'
)
_R110_LETTERS = (
    '"""Letters."""\n\n\n'
    'def a(x):\n    return x\n\n\n'
    'def f(x):\n    return x\n\n\n'
    'def z(x):\n    return x\n'
)
_R110_B3 = (
    '"""Class helpers."""\n\n\n'
    'class any:\n'
    '    def method(self):\n'
    '        return self\n\n'
    '    def run(self):\n'
    '        return self\n'
)
_R110_B1_FILES = {**_R107_FILES, "words.py": _R110_WORDS}
_R110_B2_FILES = {**_R107_FILES, "letters.py": _R110_LETTERS}
_R110_B3_FILES = {"b3.py": _R110_B3}


def _r110_sym(name: str, rel: str, line: int) -> str:
    return f"Repo check: {name} is defined in {rel} at line {line}: def {name}(x):."


_R110_NX = (
    "Repo check: no function, method, or class named '{name}' was found in the "
    "repository Python files."
)
_R110_H1_ANY = _r110_sym("any", "extra.py", 8)
_R110_H1_CALLED = _r110_sym("called", "extra.py", 12)
_R110_H1_SPEED = _r110_sym("speed", "speedbox.py", 4)
_R110_H1_RUNTIME = _r110_sym("runtime", "tools.py", 12)
_R110_WORDS_SYM = {
    name: _r110_sym(name, "words.py", line)
    for name, line in (
        ("any", 4), ("called", 8), ("named", 12),
        ("function", 16), ("method", 20), ("defined", 24),
    )
}
_R110_LETTERS_SYM = {
    name: _r110_sym(name, "letters.py", line)
    for name, line in (("a", 4), ("f", 8), ("z", 12))
}
_R110_ANY_CLASS = (
    "Repo check: any is defined in b3.py at line 4: class any:."
)
_R110_METHOD = (
    "Repo check: any.method is defined in b3.py at line 5: def method(self):."
)
_R110_RUN = (
    "Repo check: any.run is defined in b3.py at line 8: def run(self):."
)


class R110Mixin(R109Mixin):
    def _r110_check_api_cli(self, repo, prompt: str, answer: str):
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

    def _r110_check_summary_api_cli(self, repo, prompt: str):
        simple = repo_answers.answer_question(repo, prompt, "Simple")
        self.assertTrue(
            simple.startswith(f"Repo check: {repo.name} at {repo} has "), simple
        )
        self.assertIn("file(s) and 0 director(y/ies). Top-level entries: ", simple)
        self.assertNotIn(" is defined in ", simple)
        maximum = repo_answers.answer_question(repo, prompt, "MAX")
        self.assertEqual(maximum, _at_level(simple, "MAX"))
        with self.subTest(prompt=prompt, mode="cli"):
            self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
            proc = self.run_cli(
                "--plain", "--level", "Simple", "-p", prompt, cwd=repo,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), simple)

    def test_round110_direct_symbol_asks_bypass_syntax_words_api_and_cli(self):
        repo = self.make_repo(name="r110-direct-syntax", files=_R108_FILES)
        expected = {
            "Define any.": _R110_H1_ANY,
            "Describe any.": _R110_H1_ANY,
            "Explain any.": _R110_H1_ANY,
            "What does any do?": _R110_H1_ANY,
            "What does any mean?": _R110_H1_ANY,
            "Which file defines any?": _R110_H1_ANY,
            "Is any defined?": _R110_H1_ANY,
            "Where is any defined?": _R110_H1_ANY,
            "Where is called defined?": _R110_H1_CALLED,
            "Which function is called speed?": _R110_H1_SPEED,
            "Define runtime.": _R110_H1_RUNTIME,
        }
        for prompt, answer in expected.items():
            self._r110_check_api_cli(repo, prompt, answer)

    def test_round110_b1_direct_syntax_symbols_answer_api_and_cli(self):
        repo = self.make_repo(name="r110-b1-direct", files=_R110_B1_FILES)
        expected = {
            "Define any.": _R110_WORDS_SYM["any"],
            "Define called.": _R110_WORDS_SYM["called"],
            "Define named.": _R110_WORDS_SYM["named"],
            "Define function.": _R110_WORDS_SYM["function"],
            "Describe function.": _R110_WORDS_SYM["function"],
            "Explain function.": _R110_WORDS_SYM["function"],
            "What does function do?": _R110_WORDS_SYM["function"],
            "What does function mean?": _R110_WORDS_SYM["function"],
            "Define method.": _R110_WORDS_SYM["method"],
            "Describe method.": _R110_WORDS_SYM["method"],
            "Explain method.": _R110_WORDS_SYM["method"],
            "What does method do?": _R110_WORDS_SYM["method"],
            "What does method mean?": _R110_WORDS_SYM["method"],
            "Define defined.": _R110_WORDS_SYM["defined"],
            "Describe defined.": _R110_WORDS_SYM["defined"],
            "Explain defined.": _R110_WORDS_SYM["defined"],
            "Is defined defined?": _R110_WORDS_SYM["defined"],
            "What does defined do?": _R110_WORDS_SYM["defined"],
            "What does defined mean?": _R110_WORDS_SYM["defined"],
            "Where is defined defined?": _R110_WORDS_SYM["defined"],
            "Which file defines function?": _R110_WORDS_SYM["function"],
            "Which file defines method?": _R110_WORDS_SYM["method"],
            "Which file defines defined?": _R110_WORDS_SYM["defined"],
            "Where is called defined?": _R110_WORDS_SYM["called"],
            "Is called defined?": _R110_WORDS_SYM["called"],
            "Where is named defined?": _R110_WORDS_SYM["named"],
            "Is named defined?": _R110_WORDS_SYM["named"],
        }
        for prompt, answer in expected.items():
            self._r110_check_api_cli(repo, prompt, answer)

    def test_round110_b1_adjective_names_stay_generic_api_and_cli(self):
        repo = self.make_repo(name="r110-b1-adjectives", files=_R110_B1_FILES)
        for prompt in (
            "Is there any defined function?",
            "Is there a defined behavior?",
            "Is there any named function?",
            "Is there any called function?",
            "Is there a called function?",
            "Is there a named function?",
            "Is there any function?",
        ):
            self._r110_check_summary_api_cli(repo, prompt)

    def test_round110_one_letter_explicit_names_api_and_cli(self):
        repo = self.make_repo(name="r110-b2-letters", files=_R110_B2_FILES)
        expected = {
            "Is there a function named a?": _R110_LETTERS_SYM["a"],
            "Is there a function called f?": _R110_LETTERS_SYM["f"],
            "Where is a defined?": _R110_LETTERS_SYM["a"],
            "Define a.": _R110_LETTERS_SYM["a"],
            "What does z do?": _R110_LETTERS_SYM["z"],
            "Describe z.": _R110_LETTERS_SYM["z"],
            "Define z.": _R110_LETTERS_SYM["z"],
            "Where is f defined?": _R110_LETTERS_SYM["f"],
            "What does a do?": _R110_LETTERS_SYM["a"],
            "What does a mean?": _R110_LETTERS_SYM["a"],
            "Describe a.": _R110_LETTERS_SYM["a"],
            "Explain a.": _R110_LETTERS_SYM["a"],
            "Which file defines a?": _R110_LETTERS_SYM["a"],
            "Which file defines f?": _R110_LETTERS_SYM["f"],
            "Which file defines z?": _R110_LETTERS_SYM["z"],
            "Is z defined?": _R110_LETTERS_SYM["z"],
            "Where is z defined?": _R110_LETTERS_SYM["z"],
            "Is there a function named z?": _R110_LETTERS_SYM["z"],
            "Is there a function named q?": _R110_NX.format(name="q"),
        }
        for prompt, answer in expected.items():
            self._r110_check_api_cli(repo, prompt, answer)

    def test_round110_method_class_symbol_beats_pronoun_api_and_cli(self):
        repo = self.make_repo(name="r110-b3-class", files=_R110_B3_FILES)
        expected = {
            "Define any.": _R110_ANY_CLASS,
            "Where is any defined?": _R110_ANY_CLASS,
            "Where is method defined?": _R110_METHOD,
            "Which file defines method?": _R110_METHOD,
            "Is method defined?": _R110_METHOD,
            "What does method do?": _R110_METHOD,
            "Describe method.": _R110_METHOD,
            "Where is run defined?": _R110_RUN,
            "What does run do?": _R110_RUN,
            "Which function is called method?": _R110_METHOD,
            "Which function is called run?": _R110_RUN,
            "Where is any.method defined?": _R110_METHOD,
            "What does any.method do?": _R110_METHOD,
            "Define method.": _R110_METHOD,
            "Explain method.": _R110_METHOD,
            "Is there a method function?": _R110_METHOD,
        }
        for prompt, answer in expected.items():
            self._r110_check_api_cli(repo, prompt, answer)
