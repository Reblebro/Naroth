"""Round 101 tests: /level and /repo always clear the pronoun topic."""
from __future__ import annotations

from naroth_cli import voice
from tests.cli_phase2_round100_tests import R100Mixin

_R101_CALC = "def calc_helper():\n    return 0\n"
_R101_TEST = (
    "import unittest\n"
    "\n"
    "\n"
    "class PlaceholderTests(unittest.TestCase):\n"
    "    def test_ok(self):\n"
    "        self.assertTrue(True)\n"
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


class R101Mixin(R100Mixin):
    def _r101_repo(self, name: str, files: dict):
        return self.make_repo(
            name=name,
            calc=_R101_CALC,
            test=_R101_TEST,
            files=files,
        )

    def _r101_assert_refused(self, flat: str, level: str) -> None:
        lower = flat.lower()
        self.assertNotIn("call sites for ember", lower)
        self.assertNotIn("which one do you mean", lower)
        self.assertNotIn("use_one", lower)
        self.assertNotIn("use_calc", lower)
        self.assertNotIn("use_other", lower)
        self.assertNotIn("one.py line 5", lower)
        self.assertNotIn("calc.py line 5", lower)
        self.assertTrue(
            voice.general_question_reply(level) in flat
            or "which function do you mean?" in lower,
            flat,
        )

    def test_round101_level_round_trip_clears_pronoun_topic(self):
        for start in ("Simple", "MAX"):
            other = "MAX" if start == "Simple" else "Simple"
            with self.subTest(level=start, scenario="immediate"):
                repo = self._r101_repo(
                    f"r101-level-immediate-{start}",
                    {"one.py": _LEVEL_ONE, "two.py": _LEVEL_TWO},
                )
                flat = self._ask_r100_chat(repo, start, [
                    "What does ember return in one.py?",
                    "/level " + other,
                    "/level " + start,
                    "Where is it called?",
                ])
                self.assertIn("ember in one.py at line 1 returns 1.", flat.lower())
                self._r101_assert_refused(flat, start)
            with self.subTest(level=start, scenario="newer-answer"):
                repo = self._r101_repo(
                    f"r101-level-newer-{start}",
                    {"one.py": _LEVEL_ONE, "two.py": _LEVEL_TWO},
                )
                flat = self._ask_r100_chat(repo, start, [
                    "What does ember return in one.py?",
                    "/level " + other,
                    "/level " + start,
                    "What does ember return in two.py?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("ember in one.py at line 1 returns 1.", lower)
                self.assertIn("ember in two.py at line 1 returns 2.", lower)
                self.assertEqual(lower.count("call sites for ember:"), 1)
                self.assertIn(
                    "call sites for ember: two.py line 5 in use_two "
                    "calls ember (direct call).",
                    lower,
                )
                self.assertNotIn("use_one", lower)
                self.assertNotIn("one.py line 5", lower)
                self.assertNotIn("which one do you mean", lower)

    def test_round101_same_repo_twice_clears_pronoun_topic(self):
        files = {"other.py": _REPO_OTHER}
        for level in ("Simple", "MAX"):
            with self.subTest(level=level, scenario="immediate"):
                repo = self.make_repo(
                    name=f"r101-repo-same-immediate-{level}",
                    calc=_REPO_CALC,
                    test=_R101_TEST,
                    files=files,
                )
                flat = self._ask_r100_chat(repo, level, [
                    "What does ember return in calc.py?",
                    "/repo " + str(repo),
                    "/repo " + str(repo),
                    "Where is it called?",
                ])
                self.assertIn("ember in calc.py at line 1 returns 'calc'.", flat.lower())
                self._r101_assert_refused(flat, level)
            with self.subTest(level=level, scenario="newer-answer"):
                repo = self.make_repo(
                    name=f"r101-repo-same-newer-{level}",
                    calc=_REPO_CALC,
                    test=_R101_TEST,
                    files=files,
                )
                flat = self._ask_r100_chat(repo, level, [
                    "What does ember return in calc.py?",
                    "/repo " + str(repo),
                    "/repo " + str(repo),
                    "What does ember return in other.py?",
                    "Where is it called?",
                ])
                lower = flat.lower()
                self.assertIn("ember in calc.py at line 1 returns 'calc'.", lower)
                self.assertIn("ember in other.py at line 1 returns 'other'.", lower)
                self.assertEqual(lower.count("call sites for ember:"), 1)
                self.assertIn(
                    "call sites for ember: other.py line 5 in use_other "
                    "calls ember (direct call).",
                    lower,
                )
                self.assertNotIn("use_calc", lower)
                self.assertNotIn("calc.py line 5", lower)
                self.assertNotIn("which one do you mean", lower)

    def test_round101_repo_round_trip_clears_pronoun_topic(self):
        repo_p = self.make_repo(
            name="r101-repo-p",
            calc=_REPO_CALC,
            test=_R101_TEST,
        )
        repo_p3 = self.make_repo(
            name="r101-repo-p3",
            calc=_REPO_CALC,
            test=_R101_TEST,
            files={"other.py": _REPO_OTHER},
        )
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                flat = self._ask_r100_chat(repo_p, level, [
                    "What does ember return in calc.py?",
                    "/repo " + str(repo_p3),
                    "/repo " + str(repo_p),
                    "Where is it called?",
                ])
                self.assertIn("ember in calc.py at line 1 returns 'calc'.", flat.lower())
                self._r101_assert_refused(flat, level)
