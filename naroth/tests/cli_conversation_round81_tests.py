"""Round 81 tests: real short conversation through stdin at Simple and MAX."""
from __future__ import annotations

from pathlib import Path

from naroth_cli import repo as repo_mod

ROUND81_FILES = {
    "maths.py": (
        "def add(a, b):\n"
        "    return a + b\n"
        "\n"
        "def sub(a, b):\n"
        "    return a - b\n"
        "\n"
        "def answer():\n"
        "    return 42\n"
    ),
    "names.py": (
        "def load():\n"
        "    return \"alice\"\n"
        "\n"
        "def reload_data():\n"
        "    return [1, 2]\n"
    ),
    "scopes.py": (
        "class Alpha:\n"
        "    def label(self):\n"
        "        return \"alpha\"\n"
        "\n"
        "class Beta:\n"
        "    def label(self):\n"
        "        return \"beta\"\n"
    ),
    "config.json": "{\"mode\": \"fast\"}\n",
    "README.md": "# Fixture Heading\n",
    "long_line.txt": ("word " * 30) + "finalword\n",
    "empty.txt": "",
    "unicode.txt": "caf\u00e9 na\u00efve\n",
}
NAROTH_DIR = Path(__file__).resolve().parents[1]


class CliConversationRound81TestsMixin:
    def make_round81_repo(self, name: str) -> Path:
        repo = self.root / name
        repo.mkdir()
        for rel, content in ROUND81_FILES.items():
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(
            repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-qm", "initial round 81 fixture",
        )
        return repo

    def ask_round81_chat(self, repo: Path, level: str, prompts, *, timeout=120):
        script = "\n".join(prompts) + "\n/exit\n"
        proc = self.run_cli(
            "--repo", repo, "--level", level, "--plain", cwd=repo,
            input_text=script, timeout=timeout,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        return self._flat_panel_text(proc.stdout)

    def test_round81_rule1_context_turns_and_pending_choice_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round81_repo(f"r81-rule1-{level}")
                flat = self.ask_round81_chat(repo, level, [
                    "What does load return in names.py?",
                    "What does it take as arguments?",
                    "Where is label defined?",
                    "the second one",
                ])
                lower = flat.lower()
                self.assertIn("load in names.py at line 1 returns 'alice'.", lower)
                self.assertIn(
                    "load in names.py at line 1 takes no arguments (0 arguments)", lower,
                )
                self.assertIn("alpha.label in scopes.py at line 2", lower)
                self.assertIn("beta.label in scopes.py at line 6", lower)
                self.assertIn("which one do you mean?", lower)
                self.assertIn("beta.label is defined in scopes.py at line 6", lower)
                self.assertNotIn("did not catch a task", lower)

    def test_round81_rule2_count_followup_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round81_repo(f"r81-rule2-{level}")
                flat = self.ask_round81_chat(repo, level, [
                    "How many functions in names.py?",
                    "And in maths.py?",
                    "What about scopes.py?",
                    "How many lines are in names.py?",
                    "And in maths.py?",
                    "How many classes in scopes.py?",
                    "And in names.py?",
                    "How many methods in scopes.py?",
                    "And in names.py?",
                ])
                lower = flat.lower()
                self.assertIn("names.py has 2 top-level python function(s)", lower)
                self.assertIn("maths.py has 3 top-level python function(s)", lower)
                self.assertIn("scopes.py has 0 top-level python function(s)", lower)
                self.assertIn("names.py has 5 lines.", lower)
                self.assertIn("maths.py has 8 lines.", lower)
                self.assertIn("names.py has 0 top-level python class(es)", lower)
                self.assertIn("names.py has 0 method(s).", lower)
                self.assertNotIn("did not catch a task", lower)

    def test_round81_rule3_pronoun_followup_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round81_repo(f"r81-rule3-{level}")
                flat = self.ask_round81_chat(repo, level, [
                    "What does load return in names.py?",
                    "What does it take as arguments?",
                    "What does add return in maths.py?",
                    "What does it take as arguments?",
                    "Where is load defined?",
                    "What does it return?",
                    "Where is add defined in maths.py?",
                    "What are its parameters?",
                ])
                lower = flat.lower()
                self.assertIn("load in names.py at line 1 returns 'alice'.", lower)
                self.assertIn(
                    "load in names.py at line 1 takes no arguments (0 arguments)", lower,
                )
                self.assertIn("add in maths.py at line 1 returns a + b.", lower)
                self.assertIn("add in maths.py at line 1 takes 2 arguments: a, b.", lower)
                self.assertIn("load is defined in names.py at line 1", lower)
                self.assertGreaterEqual(
                    lower.count("load in names.py at line 1 returns 'alice'."), 2,
                )
                self.assertNotIn("did not catch a task", lower)

    def test_round81_rule4_ambiguity_answer_and_reask_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round81_repo(f"r81-rule4-{level}")
                flat = self.ask_round81_chat(repo, level, [
                    "Where is label defined?",
                    "the second one",
                    "Where is label defined?",
                    "the first one",
                    "What does label return?",
                    "not a candidate",
                    "the third one",
                    "Alpha.label",
                    "What does label return?",
                    "Beta",
                ])
                lower = flat.lower()
                self.assertIn("alpha.label is defined in scopes.py at line 2", lower)
                self.assertIn("beta.label is defined in scopes.py at line 6", lower)
                self.assertIn("alpha.label in scopes.py at line 2 returns 'alpha'.", lower)
                self.assertIn("beta.label in scopes.py at line 6 returns 'beta'.", lower)
                reask = (
                    "pick one of these symbols: alpha.label in scopes.py at line 2; "
                    "beta.label in scopes.py at line 6. which one do you mean?"
                )
                self.assertGreaterEqual(lower.count(reask), 2)
                self.assertNotIn("did not catch a task", lower)

    def test_round81_rule5_level_switch_keeps_context_simple_max(self):
        for start, other in (("Simple", "MAX"), ("MAX", "Simple")):
            with self.subTest(start=start, other=other):
                repo = self.make_round81_repo(f"r81-rule5-{start}-{other}")
                flat = self.ask_round81_chat(repo, start, [
                    "How many functions in names.py?",
                    "/level " + other,
                    "And in maths.py?",
                    "Where is label defined?",
                    "/level " + start,
                    "the second one",
                    "What does load return in names.py?",
                    "/level " + other,
                    "What does it take as arguments?",
                ])
                lower = flat.lower()
                self.assertIn("maths.py has 3 top-level python function(s)", lower)
                self.assertIn("beta.label is defined in scopes.py at line 6", lower)
                self.assertIn(
                    "load in names.py at line 1 takes no arguments (0 arguments)", lower,
                )
                if other == "MAX":
                    self.assertIn(
                        "MAX INSPECTED THE REPO: MATHS.PY HAS 3 TOP-LEVEL", flat,
                    )
                    self.assertIn(
                        "MAX INSPECTED THE REPO: LOAD IN NAMES.PY AT LINE 1 TAKES NO ARGUMENTS",
                        flat,
                    )
                    self.assertIn("repo check: beta.label is defined", lower)
                else:
                    self.assertIn("repo check: load in names.py at line 1 takes no arguments", lower)
                    self.assertIn(
                        "MAX INSPECTED THE REPO: BETA.LABEL IS DEFINED IN SCOPES.PY AT LINE 6",
                        flat,
                    )

    def test_round81_rule6_typo_understood_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round81_repo(f"r81-rule6-{level}")
                flat = self.ask_round81_chat(repo, level, [
                    "hwo many functions in names.py",
                    "hwo many functions in names.py?",
                    "waht does load return in names.py?",
                    "wher is load defined?",
                    "How many functons in names.py?",
                    "What does load retrun in names.py?",
                ])
                lower = flat.lower()
                self.assertGreaterEqual(
                    lower.count("names.py has 2 top-level python function(s)"), 3,
                )
                self.assertIn("load in names.py at line 1 returns 'alice'.", lower)
                self.assertIn("load is defined in names.py at line 1", lower)
                self.assertNotIn("did not catch a task", lower)
                self.assertNotIn("don't know that from the repo", lower)

    def test_round81_rule7_thanks_and_small_talk_simple_max(self):
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round81_repo(f"r81-rule7-{level}")
                flat = self.ask_round81_chat(repo, level, [
                    "What does load return in names.py?",
                    "thanks",
                    "hello",
                    "who are you?",
                    "how are you?",
                ])
                lower = flat.lower()
                self.assertIn("load in names.py at line 1 returns 'alice'.", lower)
                if level == "Simple":
                    self.assertIn("you're welcome. send the next task when ready", lower)
                    self.assertIn("hello. naroth is ready.", lower)
                    self.assertIn("i'm naroth, a local coding cli.", lower)
                    self.assertIn("ready. give me a task", lower)
                else:
                    self.assertIn("YOU'RE WELCOME. BRING THE NEXT TASK", flat)
                    self.assertIn("MAX IS ONLINE.", flat)
                    self.assertIn("I'M NAROTH AT MAX:", flat)
                    self.assertIn("MAX IS READY. FULL SEND.", flat)
                self.assertNotIn("did not catch a task", lower)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_round81_rule8_honesty_missing_context_simple_max(self):
        scenarios = [
            (
                "args-fresh", ["What does it take as arguments?"],
                ("which function do you mean?",), ("takes no arguments",),
            ),
            (
                "return-fresh", ["What does it return?"],
                ("which function do you mean?",), ("returns 'alice'",),
            ),
            (
                "scope-fresh", ["And in maths.py?"],
                ("what should i check in maths.py?",), ("maths.py has 8 lines",),
            ),
            (
                "choice-fresh", ["the second one"],
                ("which function or file do you mean?",), (),
            ),
            (
                "scope-no-target", ["And how many?"],
                ("which file or function do you mean?",), (),
            ),
            (
                "args-after-count",
                ["How many functions in names.py?", "What does it take as arguments?"],
                ("which function in names.py do you mean?",), ("takes no arguments",),
            ),
            (
                "return-after-file",
                ["What is in names.py?", "What does it return?"],
                ("which function in names.py do you mean?",), ("returns 'alice'",),
            ),
            (
                "args-after-thanks",
                ["What does load return in names.py?", "thanks",
                 "What does it take as arguments?"],
                ("which function do you mean?", "you're welcome"),
                ("takes no arguments",),
            ),
            (
                "lines-fresh", ["How many lines does it have?"],
                ("which file do you mean?",), (),
            ),
        ]
        for index, (name, prompts, required, forbidden) in enumerate(scenarios):
            for level in ("Simple", "MAX"):
                with self.subTest(level=level, scenario=name):
                    repo = self.make_round81_repo(f"r81-rule8-{level}-{index}")
                    flat = self.ask_round81_chat(repo, level, prompts)
                    lower = flat.lower()
                    self.assertIn("?", lower)
                    for check in required:
                        self.assertIn(check, lower)
                    if level == "MAX":
                        self.assertIn("max asks:", lower)
                    for item in forbidden:
                        self.assertNotIn(item, lower)
                    self.assertNotIn("did not catch a task", lower)
