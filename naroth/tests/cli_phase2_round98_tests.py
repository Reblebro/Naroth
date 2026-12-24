"""Round 98 tests: repo call-site answers in the chat path."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

from naroth_cli import levels, repo_answers, symbol_graph, talk, voice
from tests.cli_phase2_round96_tests import R96Mixin

_NAMES_SHOW = (
    "def show(text):\n"
    "    return \"Hello, \" + text\n"
)


def _r98_tree(root, name, files):
    repo = Path(root) / name
    repo.mkdir(parents=True)
    for rel, text in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return repo


class R98Mixin(R96Mixin):
    def test_round98_call_site_answers_simple_and_max(self):
        repo = _r98_tree(self.root, "r98-call-site", {
            "use_names.py": (
                "def show(name):\n"
                "    return \"Hello, \" + name\n"
                "\n"
                "def greet():\n"
                "    return show(\"Ada\")\n"
            ),
            "use_maths.py": (
                "def total(a, b):\n"
                "    return a + b\n"
                "\n"
                "def main():\n"
                "    return total(1, 2)\n"
            ),
        })
        prefixes = {
            "Simple": "Repo check: ",
            "Smart": "I checked the repo: ",
            "Super": "Dug through the repo: ",
            "Ultra": "Repository inspection: ",
            "MAX": "MAX INSPECTED THE REPO: ",
        }
        show_answers = []
        total_answers = []
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                show_answer = repo_answers.answer_question(
                    repo, "who calls `show` in `use_names.py`?", level,
                )
                total_answer = repo_answers.answer_question(
                    repo, "which file calls `total` from `use_maths.py`?", level,
                )
                show_answers.append(show_answer)
                total_answers.append(total_answer)
                self.assertTrue(show_answer.startswith(prefixes[level]), show_answer)
                self.assertTrue(total_answer.startswith(prefixes[level]), total_answer)
                if level == "MAX":
                    self.assertEqual(show_answer, show_answer.upper())
                    self.assertEqual(total_answer, total_answer.upper())
                    self.assertIn("MAX", show_answer)
                    self.assertIn(
                        "USE_NAMES.PY LINE 5 IN GREET CALLS SHOW (DIRECT CALL)",
                        show_answer,
                    )
                    self.assertIn(
                        "USE_MATHS.PY LINE 5 IN MAIN CALLS TOTAL (DIRECT CALL)",
                        total_answer,
                    )
                show_low = show_answer.lower()
                self.assertIn("use_names.py line 5", show_low)
                self.assertIn("in greet", show_low)
                self.assertIn("direct call", show_low)
                self.assertNotIn("won't guess", show_low)
                self.assertNotIn("don't know", show_low)
                total_low = total_answer.lower()
                self.assertIn("use_maths.py line 5", total_low)
                self.assertIn("in main", total_low)
                self.assertIn("direct call", total_low)
        self.assertEqual(len(set(show_answers)), 5)
        self.assertEqual(len(set(total_answers)), 5)
        self.assertTrue(repo_answers.is_repo_question(
            "who calls `show` in `use_names.py`?", repo=repo,
        ))
        self.assertTrue(repo_answers.is_repo_question("who calls `show`?", repo=repo))
        self.assertEqual(
            talk.classify_intent("who calls `show` in `use_names.py`?", repo=repo),
            "repo_question",
        )
        self.assertEqual(
            talk.classify_intent("who calls show", repo=repo),
            "repo_question",
        )

    def test_round98_call_site_chat_answer_keeps_voice_and_exit(self):
        repo = self.make_repo(name="r98-chat-call-site", files={
            "use_names.py": (
                "def show(name):\n"
                "    return \"Hello, \" + name\n"
                "\n"
                "def greet():\n"
                "    return show(\"Ada\")\n"
            ),
            "use_maths.py": (
                "def total(a, b):\n"
                "    return a + b\n"
                "\n"
                "def main():\n"
                "    return total(1, 2)\n"
            ),
        })
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                proc = self.run_cli(
                    "--plain", "--level", level, cwd=repo,
                    input_text="who calls `show` in `use_names.py`?\n/exit\n",
                    timeout=90,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stderr, "")
                flat = self._flat_panel_text(proc.stdout).upper()
                self.assertIn("USE_NAMES.PY LINE 5 IN GREET", flat)
                self.assertIn("CALLS SHOW (DIRECT CALL)", flat)
                if level == "MAX":
                    self.assertIn("MAX INSPECTED THE REPO:", flat)
                else:
                    self.assertIn("REPO CHECK:", flat)
        proc = self.run_cli(
            "--repo", repo, "--plain", "--level", "Simple", "--json", "-p",
            "which file calls `total` from `use_maths.py`?",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "answered")
        self.assertIn("use_maths.py line 5 in main", data["message"])
        self.assertIn("direct call", data["message"].lower())

    def test_round98_call_site_zero_callers_says_zero_and_does_not_refuse(self):
        repo = _r98_tree(self.root, "r98-zero-callers", {
            "names.py": (
                "def unused():\n"
                "    return 1\n"
                "\n"
                "def helper():\n"
                "    return 2\n"
            ),
        })
        for level in ("Simple", "MAX"):
            for prompt in (
                "who calls `unused` in `names.py`?",
                "who calls `unused`?",
            ):
                with self.subTest(level=level, prompt=prompt):
                    answer = repo_answers.answer_question(repo, prompt, level)
                    low = answer.lower()
                    self.assertIn("zero callers", low)
                    self.assertIn("unused", low)
                    self.assertNotIn("won't guess", low)
                    self.assertNotIn("don't know", low)
                    self.assertNotIn("no facts", low)
                    self.assertNotIn("max will not guess", low)
                    if level == "MAX":
                        self.assertEqual(answer, answer.upper())
                        self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))

    def test_round98_call_site_reference_only_named_reference_only(self):
        repo = _r98_tree(self.root, "r98-reference-only", {
            "names.py": _NAMES_SHOW,
            "use_ref.py": (
                "from names import show\n"
                "\n"
                "def register():\n"
                "    callback = show\n"
                "    return callback\n"
            ),
        })
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                answer = repo_answers.answer_question(
                    repo, "who calls `show`?", level,
                )
                low = answer.lower()
                self.assertIn("use_ref.py line 4", low)
                self.assertIn("in register", low)
                self.assertIn("reference-only use", low)
                self.assertIn("as a reference only", low)
                self.assertNotIn("direct call", low)
                self.assertNotIn("line 1", low)
                if level == "MAX":
                    self.assertEqual(answer, answer.upper())
                    self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))

    def test_round98_call_site_string_only_named_string_only(self):
        repo = _r98_tree(self.root, "r98-string-only", {
            "names.py": _NAMES_SHOW,
            "use_text.py": (
                "from names import show\n"
                "\n"
                "def build_text():\n"
                "    return \"show('Ada')\"\n"
            ),
        })
        answer = repo_answers.answer_question(repo, "who calls `show`?", "Smart")
        low = answer.lower()
        self.assertIn("use_text.py line 4", low)
        self.assertIn("in build_text", low)
        self.assertIn("string-only use", low)
        self.assertIn("inside a string", low)
        self.assertNotIn("direct call", low)
        self.assertNotIn("line 1", low)
        self.assertTrue(answer.startswith("I checked the repo: "))

    def test_round98_call_site_unresolved_indirect_reported_not_guessed(self):
        repo = _r98_tree(self.root, "r98-unresolved", {
            "names.py": _NAMES_SHOW,
            "use_dynamic.py": (
                "def dispatch(obj):\n"
                "    getter = getattr(obj, \"show\")\n"
                "    return obj.show()\n"
            ),
        })
        result = symbol_graph.repo_call_sites(repo, "show")
        self.assertEqual(result["callers"], [])
        self.assertEqual(
            {(item["file"], item["line"], item["caller"], item["kind"])
             for item in result["unresolved"]},
            {
                ("use_dynamic.py", 2, "dispatch", "unresolved indirect use"),
                ("use_dynamic.py", 3, "dispatch", "unresolved indirect use"),
            },
        )
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                answer = repo_answers.answer_question(
                    repo, "where is `show` called?", level,
                )
                low = answer.lower()
                self.assertIn("zero resolved callers", low)
                self.assertIn("not counted as callers", low)
                self.assertIn("use_dynamic.py line 2 in dispatch", low)
                self.assertIn("use_dynamic.py line 3 in dispatch", low)
                self.assertIn("cannot be resolved", low)
                self.assertIn("unresolved indirect use", low)
                self.assertNotIn("(direct call)", low)
                self.assertNotIn("in dispatch calls show", low)
                if level == "MAX":
                    self.assertEqual(answer, answer.upper())
                    self.assertTrue(answer.startswith("MAX INSPECTED THE REPO: "))

    def test_round98_non_call_site_questions_keep_old_path(self):
        repo = self.make_repo(name="r98-old-path", files={
            "names.py": (
                "def load():\n"
                "    return \"alice\"\n"
                "\n"
                "def unused():\n"
                "    return 1\n"
            ),
            "use_names.py": (
                "from names import load\n"
                "\n"
                "def greet():\n"
                "    return load()\n"
            ),
        })
        exact = {
            "What does load return in names.py?":
                "I checked the repo: load in names.py at line 1 returns 'alice'.",
            "Where is load defined?":
                "I checked the repo: load is defined in names.py at line 1: def load():.",
            "What does load take as arguments?":
                "I checked the repo: load in names.py at line 1 takes no arguments "
                "(0 arguments). Signature: def load():",
            "What does greet return?":
                "I checked the repo: greet in use_names.py at line 3 returns load().",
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
            counted = repo_answers.answer_question(
                repo, "How many functions are in names.py?", "Smart",
            )
            self.assertIn("names.py has 2 top-level Python function(s)", counted)
            self.assertNotIn("call sites for", counted.lower())
            self.assertEqual(call_site_scan.call_count, 0)
            routed = repo_answers.answer_question(
                repo, "who calls `load`?", "Smart",
            )
            self.assertGreaterEqual(call_site_scan.call_count, 1)
            routed_low = routed.lower()
            self.assertIn("use_names.py line 4", routed_low)
            self.assertIn("in greet", routed_low)
            self.assertIn("direct call", routed_low)
        self.assertEqual(
            talk.classify_intent("What is the weather?", repo=repo),
            "general_question",
        )
        self.assertEqual(
            talk.classify_intent("Where is load defined?", repo=repo),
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

    def test_round98_symbol_graph_repo_call_sites_reports_kinds_and_docstring(self):
        repo = _r98_tree(self.root, "r98-graph-kinds", {
            "names.py": _NAMES_SHOW,
            "use_mixed.py": (
                "from names import show\n"
                "\n"
                "def direct():\n"
                "    return show(\"x\")\n"
                "\n"
                "def ref():\n"
                "    return show\n"
                "\n"
                "def text():\n"
                "    return \"show('x')\"\n"
                "\n"
                "def dyn(obj):\n"
                "    return getattr(obj, \"show\")\n"
            ),
        })
        result = symbol_graph.repo_call_sites(repo, "show")
        self.assertFalse(result["ambiguous"])
        self.assertEqual(
            [item["file"] for item in result["definitions"]], ["names.py"],
        )
        self.assertEqual(
            {(item["file"], item["line"], item["caller"], item["kind"])
             for item in result["callers"]},
            {
                ("use_mixed.py", 4, "direct", "direct call"),
                ("use_mixed.py", 7, "ref", "reference-only use"),
                ("use_mixed.py", 10, "text", "string-only use"),
            },
        )
        self.assertEqual(
            {(item["file"], item["line"], item["caller"], item["kind"])
             for item in result["unresolved"]},
            {("use_mixed.py", 13, "dyn", "unresolved indirect use")},
        )
        doc = symbol_graph.__doc__ or ""
        for token in (
            "direct call",
            "reference-only use",
            "string-only use",
            "unresolved indirect use",
            "zero callers",
        ):
            self.assertIn(token, doc)
