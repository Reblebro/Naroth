"""Round 100 tests: narrow pronoun-memory and routing fixes."""
from __future__ import annotations

from unittest import mock

from naroth_cli import repo_answers, symbol_graph, talk, voice
from tests.cli_phase2_round99_tests import R99Mixin

_R100_CALC = "def calc_helper():\n    return 0\n"
_R100_TEST = (
    "import unittest\n"
    "\n"
    "\n"
    "class PlaceholderTests(unittest.TestCase):\n"
    "    def test_ok(self):\n"
    "        self.assertTrue(True)\n"
)
_EMBER_HELPERS = (
    "def ember():\n"
    "    return 2\n"
    "\n"
    "def first_user():\n"
    "    return ember()\n"
)
_LEVEL_ONE = (
    "def ember():\n"
    "    return 1\n"
    "\n"
    "def use_one():\n"
    "    return ember()\n"
)
_LEVEL_TWO = (
    "def ember():\n"
    "    return 2\n"
    "\n"
    "def use_two():\n"
    "    return ember()\n"
)
_REPO_CALC = (
    "def ember():\n"
    "    return 'calc'\n"
    "\n"
    "def use_calc():\n"
    "    return ember()\n"
)
_REPO_OTHER = (
    "def ember():\n"
    "    return 'other'\n"
    "\n"
    "def use_other():\n"
    "    return ember()\n"
)
_NAMES = (
    "def load():\n"
    "    return \"alice\"\n"
    "\n"
    "\n"
    "def reload_data():\n"
    "    return [1, 2]\n"
)
_USE_NAMES = (
    "from names import load\n"
    "\n"
    "\n"
    "def show():\n"
    "    return load()\n"
)
_SCOPES = (
    "class Alpha:\n"
    "    def label(self):\n"
    "        return \"alpha\"\n"
    "\n"
    "\n"
    "class Beta:\n"
    "    def label(self):\n"
    "        return \"beta\"\n"
)
_ZEPHYR_NAMES = (
    "def zephyr():\n"
    "    return 1\n"
    "\n"
    "def use_zephyr():\n"
    "    return zephyr()\n"
)


class R100Mixin(R99Mixin):
    def _r100_repo(self, name: str, files: dict):
        return self.make_repo(
            name=name,
            calc=_R100_CALC,
            test=_R100_TEST,
            files=files,
        )

    def _ask_r100_chat(self, repo, level: str, prompts, *, timeout=120):
        script = "\n".join(prompts) + "\n/exit\n"
        proc = self.run_cli(
            "--repo", repo, "--plain", "--level", level, cwd=repo,
            input_text=script, timeout=timeout,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        return self._flat_panel_text(proc.stdout)

    def test_round100_same_name_across_level_change_resolves_newer_file(self):
        for start, final in (("Simple", "MAX"), ("MAX", "Simple")):
            with self.subTest(start=start, final=final):
                repo = self._r100_repo(
                    f"r100-level-{start}-{final}",
                    {"one.py": _LEVEL_ONE, "two.py": _LEVEL_TWO},
                )
                flat = self._ask_r100_chat(repo, start, [
                    "What does ember return in one.py?",
                    "/level " + final,
                    "What does ember return in two.py?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("ember in one.py at line 1 returns 1.", lower)
                self.assertIn("ember in two.py at line 1 returns 2.", lower)
                self.assertIn(
                    "call sites for ember: two.py line 5 in use_two "
                    "calls ember (direct call).",
                    lower,
                )
                self.assertEqual(lower.count("call sites for ember:"), 1)
                self.assertNotIn("use_one", lower)
                self.assertNotIn("one.py line 5", lower)
                self.assertNotIn("which one do you mean", lower)
                if final == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: CALL SITES FOR EMBER: "
                        "TWO.PY LINE 5 IN USE_TWO CALLS EMBER (DIRECT CALL).",
                        flat,
                    )
                else:
                    self.assertIn(
                        "Repo check: call sites for ember: two.py line 5 "
                        "in use_two calls ember (direct call).",
                        flat,
                    )

    def test_round100_same_name_across_repo_change_resolves_newer_file(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo_p = self.make_repo(
                    name=f"r100-repo-p-{level}",
                    calc=_REPO_CALC,
                    test=_R100_TEST,
                )
                repo_p3 = self.make_repo(
                    name=f"r100-repo-p3-{level}",
                    calc=_REPO_CALC,
                    test=_R100_TEST,
                    files={"other.py": _REPO_OTHER},
                )
                flat = self._ask_r100_chat(repo_p, level, [
                    "What does ember return in calc.py?",
                    "/repo " + str(repo_p3),
                    "What does ember return in other.py?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("ember in calc.py at line 1 returns 'calc'.", lower)
                self.assertIn("ember in other.py at line 1 returns 'other'.", lower)
                self.assertIn(
                    "call sites for ember: other.py line 5 in use_other "
                    "calls ember (direct call).",
                    lower,
                )
                self.assertEqual(lower.count("call sites for ember:"), 1)
                self.assertNotIn("use_calc", lower)
                self.assertNotIn("calc.py line 5", lower)
                self.assertNotIn("which one do you mean", lower)
                if level == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: CALL SITES FOR EMBER: "
                        "OTHER.PY LINE 5 IN USE_OTHER CALLS EMBER (DIRECT CALL).",
                        flat,
                    )
                else:
                    self.assertIn(
                        "Repo check: call sites for ember: other.py line 5 "
                        "in use_other calls ember (direct call).",
                        flat,
                    )

    def test_round100_file_answer_does_not_set_or_keep_function_topic(self):
        files = {
            "helpers.py": _EMBER_HELPERS,
            "notes.txt": "ember returns 2\n",
        }
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, scenario="fresh"):
                repo = self._r100_repo(f"r100-file-fresh-{level}", files)
                flat = self._ask_r100_chat(repo, level, [
                    "What is in notes.txt?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("first line: ember returns 2", lower)
                self.assertIn(voice.general_question_reply(level), flat)
                self.assertNotIn("call sites for ember", lower)
                self.assertNotIn("first_user", lower)
            with self.subTest(level=level, scenario="replaces-topic"):
                repo = self._r100_repo(f"r100-file-clear-{level}", files)
                flat = self._ask_r100_chat(repo, level, [
                    "What does ember return in helpers.py?",
                    "What is in notes.txt?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("ember in helpers.py at line 1 returns 2.", lower)
                self.assertIn("first line: ember returns 2", lower)
                self.assertIn(voice.general_question_reply(level), flat)
                self.assertNotIn("call sites for ember", lower)
                self.assertNotIn("first_user", lower)
        repo = self._r100_repo("r100-file-direct", files)
        notes_reply = repo_answers.answer_question(
            repo, "What is in notes.txt?", "Smart",
        )
        self.assertIn("First line: ember returns 2", notes_reply)
        ctx = {
            "turns": [{
                "kind": "chat",
                "text": "What is in notes.txt?",
                "reply": notes_reply,
                "resolved_question": "What is in notes.txt?",
            }],
            "pending_choice": None,
        }
        self.assertFalse(repo_answers.is_repo_question(
            "Where is it called?", repo=repo, context=ctx,
        ))
        direct = repo_answers.answer_question(
            repo, "Where is it called?", "Smart", context=dict(ctx),
        )
        self.assertIn("which function do you mean?", direct.lower())
        self.assertNotIn("first_user", direct.lower())
        self.assertNotIn("call sites for", direct.lower())

    def test_round100_readme_answer_does_not_set_or_keep_function_topic(self):
        files = {
            "helpers.py": _EMBER_HELPERS,
            "README.md": "# ember returns a value\n\nSome notes here.\n",
        }
        scenarios = (
            ("heading-fresh", [
                "What is the README heading?",
                "Where is it called?",
            ]),
            ("heading-replaces", [
                "What does ember return in helpers.py?",
                "What is the README heading?",
                "Where is it called?",
            ]),
            ("content-fresh", [
                "What is in README.md?",
                "Where is it called?",
            ]),
        )
        for level in ("Simple", "MAX"):
            for label, prompts in scenarios:
                with self.subTest(level=level, scenario=label):
                    repo = self._r100_repo(f"r100-readme-{level}-{label}", files)
                    flat = self._ask_r100_chat(repo, level, prompts)
                    lower = flat.lower()
                    if label.startswith("heading"):
                        self.assertIn(
                            "readme.md line 1 heading: ember returns a value.",
                            lower,
                        )
                    else:
                        self.assertIn(
                            "first line: # ember returns a value", lower,
                        )
                    self.assertIn(voice.general_question_reply(level), flat)
                    self.assertNotIn("call sites for ember", lower)
                    self.assertNotIn("first_user", lower)

    def test_round100_doctest_string_only_use_named(self):
        repo = self._r100_repo("r100-doctest", {
            "sky.py": "def eclipse():\n    return 1\n",
            "use_doc.py": (
                "from sky import eclipse\n"
                "\n"
                "\n"
                "def show_example():\n"
                "    \">>> eclipse()\"\n"
                "    return 1\n"
            ),
        })
        result = symbol_graph.repo_call_sites(repo, "eclipse")
        self.assertEqual(
            [(item["file"], item["line"], item["caller"], item["kind"])
             for item in result["callers"]],
            [("use_doc.py", 5, "show_example", "string-only use")],
        )
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                answer = repo_answers.answer_question(
                    repo, "who calls `eclipse`?", level,
                )
                lower = answer.lower()
                self.assertIn(
                    "use_doc.py line 5 in show_example uses eclipse "
                    "inside a string (string-only use).",
                    lower,
                )
                self.assertNotIn("zero callers", lower)
                self.assertNotIn("direct call", lower)
                if level == "MAX":
                    self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))
                    self.assertEqual(answer, answer.upper())
                else:
                    self.assertTrue(answer.startswith("Repo check: "))

    def test_round100_bare_callers_and_calls_to_routing(self):
        repo = self._r100_repo("r100-bare-callers", {"names.py": _ZEPHYR_NAMES})
        expected = (
            "names.py line 5 in use_zephyr calls zephyr (direct call)."
        )
        for level in ("Simple", "MAX"):
            for prompt in ("callers of zephyr", "calls to zephyr"):
                with self.subTest(level=level, prompt=prompt):
                    bare = repo_answers.answer_question(repo, prompt, level)
                    asked = repo_answers.answer_question(
                        repo, prompt + "?", level,
                    )
                    self.assertEqual(bare, asked)
                    lower = bare.lower()
                    self.assertIn("call sites for zephyr: " + expected, lower)
                    self.assertTrue(repo_answers.is_repo_question(
                        prompt, repo=repo,
                    ))
                    self.assertEqual(
                        talk.classify_intent(prompt, repo=repo),
                        "repo_question",
                    )
                    if level == "MAX":
                        self.assertTrue(bare.startswith(
                            "MAX INSPECTED THE REPO: ",
                        ))
                        self.assertEqual(bare, bare.upper())
                    else:
                        self.assertTrue(bare.startswith("Repo check: "))
            with self.subTest(level=level, scenario="chat"):
                flat = self._ask_r100_chat(repo, level, [
                    "callers of zephyr",
                    "calls to zephyr",
                ])
                lower = flat.lower()
                self.assertEqual(lower.count(expected), 2)
                self.assertEqual(lower.count("call sites for zephyr:"), 2)
                self.assertNotIn("don't know that from the repo", lower)
                self.assertNotIn("won't guess", lower)
                if level == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: CALL SITES FOR ZEPHYR: "
                        "NAMES.PY LINE 5 IN USE_ZEPHYR CALLS ZEPHYR "
                        "(DIRECT CALL).",
                        flat,
                    )
                else:
                    self.assertIn(
                        "Repo check: call sites for zephyr: " + expected,
                        flat,
                    )

    def test_round100_old_path_question_unchanged(self):
        repo = self._r100_repo("r100-old-path", {
            "names.py": _NAMES,
            "use_names.py": _USE_NAMES,
            "scopes.py": _SCOPES,
        })
        exact = {
            "What does load return in names.py?":
                "I checked the repo: load in names.py at line 1 returns 'alice'.",
            "Where is load defined?":
                "I checked the repo: load is defined in names.py at line 1: "
                "def load():.",
            "Which file defines class Alpha?":
                "I checked the repo: Alpha is defined in scopes.py at line 1: "
                "class Alpha:.",
        }
        with mock.patch.object(
            symbol_graph, "repo_call_sites",
            wraps=symbol_graph.repo_call_sites,
        ) as call_site_scan:
            for prompt, expected_answer in exact.items():
                with self.subTest(prompt=prompt):
                    self.assertEqual(
                        repo_answers.answer_question(repo, prompt, "Smart"),
                        expected_answer,
                    )
            self.assertEqual(call_site_scan.call_count, 0)
            self.assertEqual(
                repo_answers.answer_question(repo, "who calls `load`?", "Smart"),
                "I checked the repo: call sites for load: use_names.py line 5 "
                "in show calls load (direct call).",
            )
            self.assertGreaterEqual(call_site_scan.call_count, 1)
        self.assertEqual(
            talk.classify_intent("Which file defines class Alpha?", repo=repo),
            "repo_question",
        )
