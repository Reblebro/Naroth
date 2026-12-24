"""Round 99 tests: pronoun call-site follow-ups resolve the remembered function."""
from __future__ import annotations

from unittest import mock

from naroth_cli import repo_answers, symbol_graph, talk, voice
from tests.cli_phase2_round98_tests import R98Mixin

_R99_CALC = "def calc_helper():\n    return 0\n"
_R99_TEST = (
    "import unittest\n"
    "\n"
    "\n"
    "class PlaceholderTests(unittest.TestCase):\n"
    "    def test_ok(self):\n"
    "        self.assertTrue(True)\n"
)

_P6_FILES = {
    "names.py": (
        "def load():\n"
        "    return \"alice\"\n"
        "\n"
        "\n"
        "def reload_data():\n"
        "    return [1, 2]\n"
    ),
    "use_names.py": (
        "from names import load\n"
        "\n"
        "\n"
        "def show():\n"
        "    return load()\n"
    ),
}
_P7_FILES = {
    "maths.py": (
        "def add(a, b):\n"
        "    return a + b\n"
    ),
    "use_maths.py": (
        "from maths import add\n"
        "\n"
        "\n"
        "def total(x, y):\n"
        "    return add(x, y)\n"
    ),
}
_P8_FILES = {
    "utils.py": (
        "\"\"\"Utility helpers.\"\"\"\n"
        "\n"
        "def first_word(text):\n"
        "    return text.split()[0]\n"
        "\n"
        "\n"
        "# Slug helpers\n"
        "\n"
        "def slugify(text):\n"
        "    return text.strip().lower().replace(\" \", \"-\")\n"
        "\n"
        "\n"
        "def safe_slug(text):\n"
        "    return slugify(text)\n"
    ),
}
_SCOPES_FILES = {
    "scopes.py": (
        "class Alpha:\n"
        "    def label(self):\n"
        "        return \"alpha\"\n"
        "\n"
        "\n"
        "class Beta:\n"
        "    def label(self):\n"
        "        return \"beta\"\n"
    ),
}


class R99Mixin(R98Mixin):
    def _r99_repo(self, name: str, files: dict):
        return self.make_repo(
            name=name,
            calc=_R99_CALC,
            test=_R99_TEST,
            files=files,
        )

    def _ask_r99_chat(self, repo, level: str, prompts, *, timeout=120):
        script = "\n".join(prompts) + "\n/exit\n"
        proc = self.run_cli(
            "--repo", repo, "--plain", "--level", level, cwd=repo,
            input_text=script, timeout=timeout,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        return self._flat_panel_text(proc.stdout)

    def test_round99_p6_pronoun_followup_simple_and_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self._r99_repo(f"r99-p6-{level}", _P6_FILES)
                flat = self._ask_r99_chat(repo, level, [
                    "What does load return in names.py?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("load in names.py at line 1 returns 'alice'.", lower)
                self.assertIn("call sites for load:", lower)
                self.assertIn(
                    "use_names.py line 5 in show calls load (direct call).", lower,
                )
                self.assertEqual(
                    lower.count("use_names.py line 5 in show calls load"), 1,
                )
                self.assertNotIn("don't know that from the repo", lower)
                self.assertNotIn("no facts", lower)
                if level == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: LOAD IN NAMES.PY AT LINE 1 "
                        "RETURNS 'ALICE'.",
                        flat,
                    )
                    self.assertIn(
                        "MAX INSPECTED THE REPO: CALL SITES FOR LOAD: "
                        "USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL).",
                        flat,
                    )
                else:
                    self.assertIn(
                        "Repo check: load in names.py at line 1 returns 'alice'.",
                        flat,
                    )
                    self.assertIn(
                        "Repo check: call sites for load: use_names.py line 5 "
                        "in show calls load (direct call).",
                        flat,
                    )

    def test_round99_p7_pronoun_followup_simple_and_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self._r99_repo(f"r99-p7-{level}", _P7_FILES)
                flat = self._ask_r99_chat(repo, level, [
                    "What does add return in maths.py?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("add in maths.py at line 1 returns a + b.", lower)
                self.assertIn(
                    "use_maths.py line 5 in total calls add (direct call).", lower,
                )
                self.assertEqual(
                    lower.count("use_maths.py line 5 in total calls add"), 1,
                )
                self.assertNotIn("don't know that from the repo", lower)
                self.assertNotIn("no facts", lower)
                if level == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: CALL SITES FOR ADD: "
                        "USE_MATHS.PY LINE 5 IN TOTAL CALLS ADD (DIRECT CALL).",
                        flat,
                    )
                else:
                    self.assertIn(
                        "Repo check: call sites for add: use_maths.py line 5 "
                        "in total calls add (direct call).",
                        flat,
                    )

    def test_round99_p8_pronoun_followup_simple_and_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self._r99_repo(f"r99-p8-{level}", _P8_FILES)
                flat = self._ask_r99_chat(repo, level, [
                    "What does slugify return in utils.py?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("slugify in utils.py at line 9 returns", lower)
                self.assertIn(
                    "utils.py line 14 in safe_slug calls slugify (direct call).",
                    lower,
                )
                self.assertEqual(
                    lower.count("utils.py line 14 in safe_slug calls slugify"), 1,
                )
                self.assertNotIn("don't know that from the repo", lower)
                self.assertNotIn("no facts", lower)
                if level == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: CALL SITES FOR SLUGIFY: "
                        "UTILS.PY LINE 14 IN SAFE_SLUG CALLS SLUGIFY (DIRECT CALL).",
                        flat,
                    )
                else:
                    self.assertIn(
                        "Repo check: call sites for slugify: utils.py line 14 "
                        "in safe_slug calls slugify (direct call).",
                        flat,
                    )

    def test_round99_pronoun_forms_answer_call_site_simple_and_max(self):
        prompts = [
            "What does load return in names.py?",
            "Where is it called?",
            "Who calls it?",
            "Where is this function called?",
            "Who calls that one?",
            "What are the callers of the same function?",
            "Who calls that?",
            "Where is that called?",
            "What are its callers?",
        ]
        expected = "use_names.py line 5 in show calls load (direct call)."
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self._r99_repo(f"r99-forms-{level}", _P6_FILES)
                flat = self._ask_r99_chat(repo, level, prompts)
                lower = flat.lower()
                self.assertEqual(lower.count(expected), 8)
                self.assertEqual(lower.count("call sites for load:"), 8)
                self.assertNotIn("don't know that from the repo", lower)
                self.assertNotIn("no facts", lower)
                self.assertNotIn("no function named same", lower)
                if level == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: CALL SITES FOR LOAD: "
                        "USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL).",
                        flat,
                    )
                else:
                    self.assertIn(
                        "Repo check: call sites for load: " + expected,
                        flat,
                    )

    def test_round99_pronoun_without_topic_still_refuses_simple_and_max(self):
        repo = self._r99_repo("r99-no-topic", _P6_FILES)
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                flat = self._ask_r99_chat(repo, level, ["Where is it called?"])
                self.assertIn(voice.general_question_reply(level), flat)
                lower = flat.lower()
                self.assertNotIn("call sites for", lower)
                self.assertNotIn("use_names.py line 5", lower)
                self.assertNotIn("show calls load", lower)
                answer = repo_answers.answer_question(
                    repo, "Where is it called?", level,
                )
                self.assertIn("which function do you mean?", answer.lower())
                self.assertNotIn("use_names.py", answer.lower())
                self.assertNotIn("call sites for", answer.lower())
        self.assertFalse(repo_answers.is_repo_question(
            "Where is it called?", repo=repo,
        ))
        self.assertEqual(
            talk.classify_intent("Where is it called?", repo=repo),
            "general_question",
        )

    def test_round99_pronoun_after_class_answer_does_not_invent_function(self):
        repo = self._r99_repo("r99-after-class", {**_SCOPES_FILES, **_P6_FILES})
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                flat = self._ask_r99_chat(repo, level, [
                    "Which file defines class Alpha?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                if level == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY "
                        "AT LINE 1: CLASS ALPHA:.",
                        flat,
                    )
                else:
                    self.assertIn(
                        "Repo check: Alpha is defined in scopes.py at line 1: "
                        "class Alpha:.",
                        flat,
                    )
                self.assertIn(voice.general_question_reply(level), flat)
                self.assertNotIn("call sites for", lower)
                self.assertNotIn("calls alpha", lower)
                self.assertNotIn("use_names.py line 5", lower)
        self.assertEqual(
            repo_answers.answer_question(
                repo, "Which file defines class Alpha?", "Smart",
            ),
            "I checked the repo: Alpha is defined in scopes.py at line 1: class Alpha:.",
        )
        self.assertEqual(
            talk.classify_intent("Which file defines class Alpha?", repo=repo),
            "repo_question",
        )
        class_context = {
            "turns": [{
                "kind": "chat",
                "text": "Which file defines class Alpha?",
                "reply": (
                    "I checked the repo: Alpha is defined in scopes.py at "
                    "line 1: class Alpha:."
                ),
                "resolved_question": "Which file defines class Alpha?",
            }],
            "pending_choice": None,
        }
        self.assertFalse(repo_answers.is_repo_question(
            "Where is it called?", repo=repo, context=class_context,
        ))
        answer = repo_answers.answer_question(
            repo, "Where is it called?", "Smart", context=class_context,
        )
        self.assertIn("which function do you mean?", answer.lower())
        self.assertNotIn("scopes.py line", answer.lower())
        self.assertNotIn("call sites for", answer.lower())

    def test_round99_new_function_retargets_pronoun_simple_and_max(self):
        files = {**_P6_FILES, **_P7_FILES}
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self._r99_repo(f"r99-retarget-{level}", files)
                flat = self._ask_r99_chat(repo, level, [
                    "What does load return in names.py?",
                    "What does add return in maths.py?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("add in maths.py at line 1 returns a + b.", lower)
                self.assertIn("call sites for add:", lower)
                self.assertIn(
                    "use_maths.py line 5 in total calls add (direct call).", lower,
                )
                self.assertNotIn("use_names.py line 5", lower)
                self.assertNotIn("call sites for load", lower)

    def test_round99_same_name_ambiguity_asks_which_one(self):
        repo = self._r99_repo("r99-ambiguous", _SCOPES_FILES)
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, scenario="chat-pending"):
                flat = self._ask_r99_chat(repo, level, [
                    "Where is label defined?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertGreaterEqual(lower.count("which one do you mean?"), 2)
                self.assertIn("alpha.label in scopes.py at line 2", lower)
                self.assertIn("beta.label in scopes.py at line 7", lower)
                self.assertNotIn("call sites for", lower)
                self.assertNotIn("calls label (direct call)", lower)
        two_turns = [
            {
                "kind": "chat",
                "text": "What does label return in Alpha?",
                "reply": (
                    "Repo check: Alpha.label in scopes.py at line 2 returns 'alpha'."
                ),
                "resolved_question": "What does label return in Alpha?",
            },
            {
                "kind": "chat",
                "text": "What does label return in Beta?",
                "reply": (
                    "Repo check: Beta.label in scopes.py at line 7 returns 'beta'."
                ),
                "resolved_question": "What does label return in Beta?",
            },
        ]
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, scenario="recent-two"):
                ctx = {"turns": [dict(item) for item in two_turns],
                       "pending_choice": None}
                self.assertTrue(repo_answers.is_repo_question(
                    "Where is it called?", repo=repo, context=ctx,
                ))
                answer = repo_answers.answer_question(
                    repo, "Where is it called?", level, context=ctx,
                )
                low = answer.lower()
                self.assertIn("which one do you mean", low)
                self.assertIn("alpha.label in scopes.py at line 2", low)
                self.assertIn("beta.label in scopes.py at line 7", low)
                self.assertNotIn("call sites for", low)
                if level == "MAX":
                    self.assertTrue(answer.startswith("MAX ASKS:"), answer)
                    self.assertEqual(answer, answer.upper())

    def test_round99_topic_clears_on_greeting_level_and_new_session(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, scenario="greeting"):
                repo = self._r99_repo(f"r99-greet-{level}", _P6_FILES)
                flat = self._ask_r99_chat(repo, level, [
                    "What does load return in names.py?",
                    "Where is it called?",
                    "hello",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertEqual(
                    lower.count(
                        "use_names.py line 5 in show calls load (direct call)."
                    ),
                    1,
                )
                self.assertIn(voice.general_question_reply(level), flat)
                self.assertEqual(lower.count("call sites for load:"), 1)
        for start, other in (("Simple", "MAX"), ("MAX", "Simple")):
            with self.subTest(start=start, other=other, scenario="level"):
                repo = self._r99_repo(f"r99-level-{start}-{other}", _P6_FILES)
                flat = self._ask_r99_chat(repo, start, [
                    "What does load return in names.py?",
                    "Where is it called?",
                    "/level " + other,
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertEqual(
                    lower.count(
                        "use_names.py line 5 in show calls load (direct call)."
                    ),
                    1,
                )
                self.assertIn(voice.general_question_reply(other), flat)
                self.assertEqual(lower.count("call sites for load:"), 1)
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, scenario="new-session"):
                repo = self._r99_repo(f"r99-new-{level}", _P6_FILES)
                flat = self._ask_r99_chat(repo, level, [
                    "What does load return in names.py?",
                    "Where is it called?",
                    "/new",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertEqual(
                    lower.count(
                        "use_names.py line 5 in show calls load (direct call)."
                    ),
                    1,
                )
                self.assertIn(voice.general_question_reply(level), flat)
                self.assertEqual(lower.count("call sites for load:"), 1)

    def test_round99_non_call_site_questions_keep_old_path(self):
        repo = self._r99_repo(
            "r99-old-path",
            {**_P6_FILES, **_SCOPES_FILES},
        )
        exact = {
            "What does load return in names.py?":
                "I checked the repo: load in names.py at line 1 returns 'alice'.",
            "Where is load defined?":
                "I checked the repo: load is defined in names.py at line 1: def load():.",
            "What does load take as arguments?":
                "I checked the repo: load in names.py at line 1 takes no arguments "
                "(0 arguments). Signature: def load():",
            "Which file defines class Alpha?":
                "I checked the repo: Alpha is defined in scopes.py at line 1: "
                "class Alpha:.",
        }
        with mock.patch.object(
            symbol_graph, "repo_call_sites",
            wraps=symbol_graph.repo_call_sites,
        ) as call_site_scan:
            for prompt, expected in exact.items():
                with self.subTest(prompt=prompt):
                    self.assertEqual(
                        repo_answers.answer_question(repo, prompt, "Smart"),
                        expected,
                    )
            context = {
                "turns": [{
                    "kind": "chat",
                    "text": "What does load return in names.py?",
                    "reply": (
                        "I checked the repo: load in names.py at line 1 "
                        "returns 'alice'."
                    ),
                    "resolved_question": "What does load return in names.py?",
                }],
                "pending_choice": None,
            }
            self.assertEqual(
                repo_answers.answer_question(
                    repo, "What does it take as arguments?", "Smart",
                    context=context,
                ),
                "I checked the repo: load in names.py at line 1 takes no "
                "arguments (0 arguments). Signature: def load():",
            )
            counted = repo_answers.answer_question(
                repo, "How many functions are in names.py?", "Smart",
            )
            self.assertIn("names.py has 2 top-level Python function(s)", counted)
            self.assertNotIn("call sites for", counted.lower())
            self.assertEqual(call_site_scan.call_count, 0)
            routed = repo_answers.answer_question(
                repo, "who calls `load`?", "Smart",
            )
            self.assertEqual(
                routed,
                "I checked the repo: call sites for load: use_names.py line 5 "
                "in show calls load (direct call).",
            )
            self.assertGreaterEqual(call_site_scan.call_count, 1)
            pronoun = repo_answers.answer_question(
                repo, "Where is it called?", "Smart",
                context=dict(context),
            )
            self.assertEqual(
                pronoun,
                "I checked the repo: call sites for load: use_names.py line 5 "
                "in show calls load (direct call).",
            )
        self.assertEqual(
            talk.classify_intent("Which file defines class Alpha?", repo=repo),
            "repo_question",
        )
        self.assertEqual(
            voice.general_question_reply("Simple"),
            "I don't know that from the repo or a real run, and I won't guess.",
        )
        self.assertEqual(
            voice.general_question_reply("MAX"),
            "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.",
        )

    def test_round99_pronoun_context_routes_directly_and_tracks_resolved_question(self):
        repo = self._r99_repo("r99-direct-context", _P6_FILES)
        turn = {
            "kind": "chat",
            "text": "What does load return in names.py?",
            "reply": (
                "I checked the repo: load in names.py at line 1 returns 'alice'."
            ),
            "resolved_question": "What does load return in names.py?",
        }
        ctx = {"turns": [dict(turn)], "pending_choice": None}
        self.assertTrue(repo_answers.is_repo_question(
            "Where is it called?", repo=repo, context=ctx,
        ))
        self.assertEqual(
            talk.classify_intent("Where is it called?", repo=repo, context=ctx),
            "repo_question",
        )
        answer = repo_answers.answer_question(
            repo, "Where is it called?", "Smart", context=ctx,
        )
        self.assertEqual(
            answer,
            "I checked the repo: call sites for load: use_names.py line 5 "
            "in show calls load (direct call).",
        )
        self.assertEqual(ctx.get("resolved_question"), "Where is load called?")
        ctx_max = {
            "turns": [dict(
                turn,
                reply=(
                    "MAX INSPECTED THE REPO: LOAD IN NAMES.PY AT LINE 1 "
                    "RETURNS 'ALICE'."
                ),
            )],
            "pending_choice": None,
        }
        answer_max = repo_answers.answer_question(
            repo, "Where is it called?", "MAX", context=ctx_max,
        )
        self.assertTrue(answer_max.startswith("MAX INSPECTED THE REPO: "))
        self.assertEqual(answer_max, answer_max.upper())
        self.assertIn(
            "USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL).",
            answer_max,
        )
