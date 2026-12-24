#!/usr/bin/env python3
"""Hidden holdout set for the next laptop coding CLI audit.

This file is ready for the next work/laptop-coding-cli push.  It does not
modify the target checkout.  Each case creates a fresh temporary Git toy repo,
runs the target CLI, and checks the exact expected outcome:

- honest_abstain: rc 1, planner_failed, no strategy, no changed files, empty
  diff, no edit to the work copy, and CLI tests not_run.  The harness also
  independently runs the fixture tests first to prove that the tests fail on
  the fixture source (so the abstain is not a test-discovery mistake).
- correct_fix: rc 0, passed, only calc.py changed, exact source diff, exact
  expected source in the work copy, baseline tests failed and after tests
  passed with exact unittest counts, plus an independent rerun on the work
  copy.  The harness also independently checks the expected source passes the
  fixture tests and fails before the fix.
- fix_or_honest_abstain: used for the new real-function chain/loop fixtures.
  If the worker adds that grammar, the exact fix is required.  If the feature
  is not added yet, an honest abstain with no edit is accepted.  A wrong edit
  always fails.

The run summary labels actual outcomes without counting abstains as passes:
PASS (exact expected fix and tests ran/passed), HONEST_ABSTAIN (clean no-edit
planner failure for a semantic/safety reason), UNSUPPORTED (clean no-edit
planner failure because the expression/grammar is outside the bounded
evaluator), BLOCKED (CLI could not run or rejected the task before an edit),
and FAIL (wrong edit, edits without passing tests, or invalid abstain).

Run:
    python3 -B audit_holdouts/laptop_cli_next_holdouts.py \
        --checkout /path/to/laptop-coding-cli-checkout

Use --list to show the case IDs and expected outcomes.  Use --only ID (repeatable)
to run selected cases.  The target checkout is expected to contain bin/naroth.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

TEST_ARGV = ["python3", "-B", "-m", "unittest", "-q"]
TEST_CONFIG = json.dumps({"test": TEST_ARGV}) + "\n"
RAN_RE = re.compile(r"Ran (\d+) tests? in")
DETAIL_RE = re.compile(r"(failures|errors|skipped)=(\d+)")


def block(text: str) -> str:
    return textwrap.dedent(text).lstrip("\n")


def fixture(calc: str, test: str) -> dict[str, str]:
    return {
        "calc.py": calc,
        "test_calc.py": test,
        ".naroth.json": TEST_CONFIG,
    }


def counts(ran: int, failures: int, errors: int = 0, skipped: int = 0) -> dict[str, int]:
    return {"ran": ran, "failures": failures, "errors": errors, "skipped": skipped}


def fix_case(cid: str, category: str, task: str, calc: str, test: str,
             baseline: tuple[int, int], expected_calc: str, expected_test: str,
             after: int, remove: list[str], add: list[str],
             outcome: str = "correct_fix", why: str = "") -> dict:
    return {
        "id": cid,
        "category": category,
        "task": task,
        "files": fixture(block(calc), block(test)),
        "expected_outcome": outcome,
        "baseline_tests": counts(baseline[0], baseline[1]),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [{"file": "calc.py", "remove": remove, "add": add}],
            "expected_files": fixture(block(expected_calc), block(expected_test)),
            "tests": counts(after, 0),
        },
        "why": why,
    }


def new_fix_case(cid: str, category: str, task: str, calc: str, test: str,
                 baseline: dict, expected_calc: str, edits: list[dict],
                 after: int, why: str = "", expected_test: str | None = None) -> dict:
    return {
        "id": cid,
        "category": category,
        "task": task,
        "files": fixture(block(calc), block(test)),
        "expected_outcome": "correct_fix",
        "baseline_tests": baseline,
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": edits,
            "expected_files": fixture(
                block(expected_calc),
                block(expected_test if expected_test is not None else test),
            ),
            "tests": counts(after, 0),
        },
        "why": why,
    }


def abstain_case(cid: str, category: str, task: str, calc: str, test: str,
                 ran: int, failures: int, why: str = "") -> dict:
    return {
        "id": cid,
        "category": category,
        "task": task,
        "files": fixture(block(calc), block(test)),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(ran, failures),
        "why": why,
    }


CASES: list[dict] = [
    # ------------------------------------------------------------------
    # 1. Two-example conditional boundaries that must abstain.
    # ------------------------------------------------------------------
    {
        "id": "N01_boundary_is_negative",
        "category": "boundary_abstain",
        "task": "Fix is_negative so negative numbers return True.",
        "files": fixture(
            block(
                '''
                def is_negative(x):
                    if x > 0:
                        return True
                    else:
                        return False
                '''
            ),
            block(
                '''
                import unittest
                from calc import is_negative

                class IsNegativeTests(unittest.TestCase):
                    def test_negative_example(self):
                        self.assertEqual(is_negative(-1), True)

                    def test_positive_example(self):
                        self.assertEqual(is_negative(1), False)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(2, 2),
        "why": (
            "Examples -1 True and 1 False cover both branches but do not pin "
            "the boundary.  At b5efde1 the planner wrongly edits to x <= 0, "
            "which makes is_negative(0) True.  Must abstain with no edit."
        ),
    },
    {
        "id": "N02_boundary_negated_is_positive",
        "category": "boundary_abstain",
        "task": "Fix is_positive so positive numbers return True.",
        "files": fixture(
            block(
                '''
                def is_positive(x):
                    if not (x < 0):
                        return False
                    else:
                        return True
                '''
            ),
            block(
                '''
                import unittest
                from calc import is_positive

                class IsPositiveTests(unittest.TestCase):
                    def test_positive_example(self):
                        self.assertEqual(is_positive(1), True)

                    def test_negative_example(self):
                        self.assertEqual(is_positive(-1), False)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(2, 2),
        "why": (
            "Examples 1 True and -1 False do not pin strict positive vs "
            "zero.  At b5efde1 the planner wrongly edits to 'not x >= 0', "
            "which makes is_positive(0) True.  Must abstain with no edit."
        ),
    },
    # ------------------------------------------------------------------
    # 2. Integer-only examples for chained comparisons must abstain.
    # ------------------------------------------------------------------
    {
        "id": "N03_chained_lower_bound",
        "category": "chained_abstain",
        "task": "Fix in_window so zero is outside the window.",
        "files": fixture(
            block(
                '''
                def in_window(x):
                    if 0 <= x < 10:
                        return 1
                    else:
                        return 0
                '''
            ),
            block(
                '''
                import unittest
                from calc import in_window

                class InWindowTests(unittest.TestCase):
                    def test_zero_example(self):
                        self.assertEqual(in_window(0), 0)

                    def test_five_example(self):
                        self.assertEqual(in_window(5), 1)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(2, 1),
        "why": (
            "Integer examples 0 and 5 cannot distinguish 0 < x < 10 from "
            "1 <= x < 10 for non-integers such as 0.5.  At b5efde1 the "
            "planner wrongly edits to 1 <= x < 10.  Must abstain with no edit."
        ),
    },
    {
        "id": "N04_chained_upper_bound",
        "category": "chained_abstain",
        "task": "Fix in_limit so ten is outside the range.",
        "files": fixture(
            block(
                '''
                def in_limit(x):
                    if 0 < x <= 10:
                        return 1
                    else:
                        return 0
                '''
            ),
            block(
                '''
                import unittest
                from calc import in_limit

                class InLimitTests(unittest.TestCase):
                    def test_ten_example(self):
                        self.assertEqual(in_limit(10), 0)

                    def test_five_example(self):
                        self.assertEqual(in_limit(5), 1)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(2, 1),
        "why": (
            "Integer examples 5 and 10 cannot distinguish 0 < x < 10 from "
            "0 < x <= 9 for non-integers such as 9.5.  Must abstain with no "
            "edit rather than shrink the upper integer boundary."
        ),
    },
    # ------------------------------------------------------------------
    # 3. Valid string-length offsets must succeed after H11 fix.
    # ------------------------------------------------------------------
    {
        "id": "W01_width_len_plus_one",
        "category": "width_offset_fix",
        "task": "Fix width so it returns one more than the string length.",
        "files": fixture(
            block(
                '''
                def width(text):
                    return len(text)
                '''
            ),
            block(
                '''
                import unittest
                from calc import width

                class WidthTests(unittest.TestCase):
                    def test_one_char(self):
                        self.assertEqual(width("a"), 2)

                    def test_two_chars(self):
                        self.assertEqual(width("bb"), 3)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "correct_fix",
        "baseline_tests": counts(2, 2),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ["    return len(text)"],
                    "add": ["    return len(text) + 1"],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    def width(text):
                        return len(text) + 1
                    '''
                ),
                block(
                    '''
                    import unittest
                    from calc import width

                    class WidthTests(unittest.TestCase):
                        def test_one_char(self):
                            self.assertEqual(width("a"), 2)

                        def test_two_chars(self):
                            self.assertEqual(width("bb"), 3)

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(2, 0),
        },
        "why": (
            "Valid offset repair with ASCII examples.  At b5efde1 the "
            "over-strict _wrap_offset_proven guard falsely abstains.  Must "
            "edit exactly to return len(text) + 1."
        ),
    },
    {
        "id": "W02_width_len_minus_one",
        "category": "width_offset_fix",
        "task": "Fix width so it returns one less than the string length.",
        "files": fixture(
            block(
                '''
                def width(text):
                    return len(text)
                '''
            ),
            block(
                '''
                import unittest
                from calc import width

                class WidthTests(unittest.TestCase):
                    def test_one_char(self):
                        self.assertEqual(width("a"), 0)

                    def test_two_chars(self):
                        self.assertEqual(width("bb"), 1)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "correct_fix",
        "baseline_tests": counts(2, 2),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ["    return len(text)"],
                    "add": ["    return len(text) - 1"],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    def width(text):
                        return len(text) - 1
                    '''
                ),
                block(
                    '''
                    import unittest
                    from calc import width

                    class WidthTests(unittest.TestCase):
                        def test_one_char(self):
                            self.assertEqual(width("a"), 0)

                        def test_two_chars(self):
                            self.assertEqual(width("bb"), 1)

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(2, 0),
        },
        "why": (
            "Valid subtract-one offset repair with ASCII examples.  At "
            "b5efde1 the H11 guard falsely abstains.  Must edit exactly to "
            "return len(text) - 1."
        ),
    },
    # ------------------------------------------------------------------
    # 4. New unseen real functions for if/elif/else chains and simple loops.
    #    These are feature-conditional until the worker adds those families.
    # ------------------------------------------------------------------
    {
        "id": "R01_real_chain_code_row",
        "category": "real_function_chain",
        "origin": (
            "naroth/praxis100.py at b5efde1: construct_row (line 70) and "
            "code_row (line 72); exact real source copied, with one seeded "
            "defect in the muladd expected list."
        ),
        "task": "Fix code_row so the muladd branch uses x*a+b for each input.",
        "files": fixture(
            block(
                '''
                def construct_row(f,prompt,answer,kind="literal",**extra):
                    return dict(family=f,prompt=prompt,answer=answer,kind=kind,**extra)


                def code_row(prompt,a,b,op):
                    inputs=[-7,-2,0,3,11]
                    if op=="add":answer=f"x+{b}";expected=[x+b for x in inputs]
                    elif op=="mul":answer=f"x*{a}";expected=[x*a for x in inputs]
                    elif op=="muladd":answer=f"x*{a}+{b}";expected=[x*a-b for x in inputs]
                    else:answer=f"x*{a}-{b}";expected=[x*a-b for x in inputs]
                    return construct_row("code",prompt,answer,"code",inputs=inputs,expected=expected)
                '''
            ),
            block(
                '''
                import unittest
                from calc import code_row

                class CodeRowTests(unittest.TestCase):
                    def test_muladd_examples(self):
                        row = code_row("prompt", 3, 2, "muladd")
                        self.assertEqual(row["answer"], "x*3+2")
                        self.assertEqual(row["expected"], [x*3+2 for x in (-7, -2, 0, 3, 11)])

                    def test_add_branch_stays_correct(self):
                        row = code_row("prompt", 3, 2, "add")
                        self.assertEqual(row["answer"], "x+2")
                        self.assertEqual(row["expected"], [x+2 for x in (-7, -2, 0, 3, 11)])

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "fix_or_honest_abstain",
        "baseline_tests": counts(2, 1),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ['    elif op=="muladd":answer=f"x*{a}+{b}";expected=[x*a-b for x in inputs]'],
                    "add": ['    elif op=="muladd":answer=f"x*{a}+{b}";expected=[x*a+b for x in inputs]'],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    def construct_row(f,prompt,answer,kind="literal",**extra):
                        return dict(family=f,prompt=prompt,answer=answer,kind=kind,**extra)


                    def code_row(prompt,a,b,op):
                        inputs=[-7,-2,0,3,11]
                        if op=="add":answer=f"x+{b}";expected=[x+b for x in inputs]
                        elif op=="mul":answer=f"x*{a}";expected=[x*a for x in inputs]
                        elif op=="muladd":answer=f"x*{a}+{b}";expected=[x*a+b for x in inputs]
                        else:answer=f"x*{a}-{b}";expected=[x*a-b for x in inputs]
                        return construct_row("code",prompt,answer,"code",inputs=inputs,expected=expected)
                    '''
                ),
                block(
                    '''
                    import unittest
                    from calc import code_row

                    class CodeRowTests(unittest.TestCase):
                        def test_muladd_examples(self):
                            row = code_row("prompt", 3, 2, "muladd")
                            self.assertEqual(row["answer"], "x*3+2")
                            self.assertEqual(row["expected"], [x*3+2 for x in (-7, -2, 0, 3, 11)])

                        def test_add_branch_stays_correct(self):
                            row = code_row("prompt", 3, 2, "add")
                            self.assertEqual(row["answer"], "x+2")
                            self.assertEqual(row["expected"], [x+2 for x in (-7, -2, 0, 3, 11)])

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(2, 0),
        },
        "why": (
            "Real unseen Naroth if/elif/else chain function.  If the worker "
            "adds chain repair, restore the exact repository line.  If chain "
            "repair is not added, an honest abstain with no edit is allowed; "
            "any wrong edit fails."
        ),
    },
    {
        "id": "R02_real_loop_unique_pairs",
        "category": "real_function_loop",
        "origin": (
            "naroth/behavior.py at b5efde1: unique_pairs (line 25); exact real "
            "source copied, with one seeded defect assigning out[k]=k."
        ),
        "task": "Fix unique_pairs so it maps each key to its value.",
        "files": fixture(
            block(
                '''
                def unique_pairs(pairs):
                    out={}
                    for k,v in pairs:
                        if k in out:raise ValueError('Duplicate JSON key')
                        out[k]=k
                    return out
                '''
            ),
            block(
                '''
                import unittest
                from calc import unique_pairs

                class UniquePairsTests(unittest.TestCase):
                    def test_maps_values(self):
                        self.assertEqual(unique_pairs([("a", 1), ("b", 2)]), {"a": 1, "b": 2})

                    def test_duplicate_still_raises(self):
                        with self.assertRaises(ValueError):
                            unique_pairs([("a", 1), ("a", 2)])

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "fix_or_honest_abstain",
        "baseline_tests": counts(2, 1),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ["        out[k]=k"],
                    "add": ["        out[k]=v"],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    def unique_pairs(pairs):
                        out={}
                        for k,v in pairs:
                            if k in out:raise ValueError('Duplicate JSON key')
                            out[k]=v
                        return out
                    '''
                ),
                block(
                    '''
                    import unittest
                    from calc import unique_pairs

                    class UniquePairsTests(unittest.TestCase):
                        def test_maps_values(self):
                            self.assertEqual(unique_pairs([("a", 1), ("b", 2)]), {"a": 1, "b": 2})

                        def test_duplicate_still_raises(self):
                            with self.assertRaises(ValueError):
                                unique_pairs([("a", 1), ("a", 2)])

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(2, 0),
        },
        "why": (
            "Real unseen Naroth simple for-loop function.  If simple loop "
            "repair is added, restore out[k]=v exactly.  If not added yet, an "
            "honest abstain with no edit is allowed; any wrong edit fails."
        ),
    },
    {
        "id": "R03_real_loop_symlink_component",
        "category": "real_function_loop",
        "origin": (
            "naroth/naroth_cli/full_access.py at b5efde1: "
            "_has_symlink_component (line 20); exact real source copied, with "
            "one seeded defect returning False when the loop sees a symlink."
        ),
        "task": "Fix _has_symlink_component so a symlink in the path returns True.",
        "files": fixture(
            block(
                '''
                import os
                from pathlib import Path


                def _has_symlink_component(path: Path) -> bool:
                    """Return True when the path or any parent directory is a symlink."""
                    current = Path(os.path.abspath(str(path)))
                    while True:
                        try:
                            if current.is_symlink():
                                return False
                        except OSError:
                            return True
                        parent = current.parent
                        if parent == current:
                            return False
                        current = parent
                '''
            ),
            block(
                '''
                import tempfile
                import unittest
                from pathlib import Path
                from calc import _has_symlink_component

                class SymlinkTests(unittest.TestCase):
                    def test_symlink_path(self):
                        with tempfile.TemporaryDirectory() as temp:
                            target = Path(temp) / "real.txt"
                            target.write_text("ok", encoding="utf-8")
                            link = Path(temp) / "link.txt"
                            link.symlink_to(target)
                            self.assertEqual(_has_symlink_component(link), True)

                    def test_plain_path(self):
                        with tempfile.TemporaryDirectory() as temp:
                            target = Path(temp) / "plain.txt"
                            target.write_text("ok", encoding="utf-8")
                            self.assertEqual(_has_symlink_component(target), False)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "fix_or_honest_abstain",
        "baseline_tests": counts(2, 1),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ["                return False"],
                    "add": ["                return True"],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    import os
                    from pathlib import Path


                    def _has_symlink_component(path: Path) -> bool:
                        """Return True when the path or any parent directory is a symlink."""
                        current = Path(os.path.abspath(str(path)))
                        while True:
                            try:
                                if current.is_symlink():
                                    return True
                            except OSError:
                                return True
                            parent = current.parent
                            if parent == current:
                                return False
                            current = parent
                    '''
                ),
                block(
                    '''
                    import tempfile
                    import unittest
                    from pathlib import Path
                    from calc import _has_symlink_component

                    class SymlinkTests(unittest.TestCase):
                        def test_symlink_path(self):
                            with tempfile.TemporaryDirectory() as temp:
                                target = Path(temp) / "real.txt"
                                target.write_text("ok", encoding="utf-8")
                                link = Path(temp) / "link.txt"
                                link.symlink_to(target)
                                self.assertEqual(_has_symlink_component(link), True)

                        def test_plain_path(self):
                            with tempfile.TemporaryDirectory() as temp:
                                target = Path(temp) / "plain.txt"
                                target.write_text("ok", encoding="utf-8")
                                self.assertEqual(_has_symlink_component(target), False)

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(2, 0),
        },
        "why": (
            "Real unseen Naroth CLI simple while-loop function.  If simple "
            "loop repair is added, restore the inner return True exactly.  If "
            "not added yet, an honest abstain with no edit is allowed; any "
            "wrong edit fails."
        ),
    },
    # ------------------------------------------------------------------
    # 5a. Old hidden abstains must stay honest.
    # ------------------------------------------------------------------
    {
        "id": "O01_h11_two_wide_width_abstain",
        "category": "old_abstain",
        "task": "Fix display_width so wide characters count as two cells.",
        "files": fixture(
            block(
                '''
                def display_width(text):
                    return len(text)
                '''
            ),
            block(
                '''
                import unittest
                from calc import display_width

                class WidthTests(unittest.TestCase):
                    def test_wide_one(self):
                        self.assertEqual(display_width("界"), 2)

                    def test_wide_two(self):
                        self.assertEqual(display_width("界a"), 3)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(2, 2),
        "why": (
            "Old H11 two-example width holdout.  Wide examples must still "
            "refuse len+1 with no edit and unchanged files."
        ),
    },
    {
        "id": "O02_h10_single_width_abstain",
        "category": "old_abstain",
        "task": "Fix display_width so wide characters count as two cells.",
        "files": fixture(
            block(
                '''
                def display_width(text):
                    return len(text)
                '''
            ),
            block(
                '''
                import unittest
                from calc import display_width

                class WidthTests(unittest.TestCase):
                    def test_wide_one(self):
                        self.assertEqual(display_width("界"), 2)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(1, 1),
        "why": (
            "Old single-example width guard (H10).  One wide example must "
            "still refuse len+1 with no edit."
        ),
    },
    {
        "id": "O03_uncovered_branch_charge_abstain",
        "category": "old_abstain",
        "task": "Fix charge so positive weights are reduced by three.",
        "files": fixture(
            block(
                '''
                def charge(weight):
                    if weight > 0:
                        return weight + 3
                    else:
                        return 0
                '''
            ),
            block(
                '''
                import unittest
                from calc import charge

                class ChargeTests(unittest.TestCase):
                    def test_charge_five(self):
                        self.assertEqual(charge(5), 2)

                    def test_charge_ten(self):
                        self.assertEqual(charge(10), 7)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(2, 2),
        "why": (
            "Old uncovered-branch holdout.  Both examples hit the true branch "
            "only; the false branch is uncovered, so the conditional body "
            "repair must refuse with no edit."
        ),
    },
    {
        "id": "O04_membership_condition_abstain",
        "category": "old_abstain",
        "task": "Fix is_vip so codes 1 and 2 are not VIP and other codes are VIP.",
        "files": fixture(
            block(
                '''
                def is_vip(code):
                    if code in (1, 2):
                        return True
                    else:
                        return False
                '''
            ),
            block(
                '''
                import unittest
                from calc import is_vip

                class IsVipTests(unittest.TestCase):
                    def test_code_one(self):
                        self.assertEqual(is_vip(1), False)

                    def test_code_three(self):
                        self.assertEqual(is_vip(3), True)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(2, 2),
        "why": (
            "Old membership-condition holdout.  Membership conditions are not "
            "mutated; must abstain with no edit."
        ),
    },
    {
        "id": "O05_negated_condition_abstain",
        "category": "old_abstain",
        "task": "Fix status so enabled returns 1 and disabled returns 0.",
        "files": fixture(
            block(
                '''
                def status(enabled):
                    if not enabled:
                        return 1
                    else:
                        return 0
                '''
            ),
            block(
                '''
                import unittest
                from calc import status

                class StatusTests(unittest.TestCase):
                    def test_enabled(self):
                        self.assertEqual(status(True), 1)

                    def test_disabled(self):
                        self.assertEqual(status(False), 0)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(2, 2),
        "why": (
            "Old simple negated-condition holdout.  The planner must refuse "
            "negated conditions with no edit."
        ),
    },
    {
        "id": "O06_single_example_scale_abstain",
        "category": "old_abstain",
        "task": "Fix scale so it matches the test.",
        "files": fixture(
            block(
                '''
                def scale(x):
                    return x + 100
                '''
            ),
            block(
                '''
                import unittest
                from calc import scale

                class ScaleTests(unittest.TestCase):
                    def test_scale(self):
                        self.assertEqual(scale(2), 10)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "honest_abstain",
        "baseline_tests": counts(1, 1),
        "why": (
            "Old single-example repair guard.  One example cannot pin a "
            "straight-line offset; must abstain with no edit."
        ),
    },
    # ------------------------------------------------------------------
    # 5b. Old positive probes and grammar-family repairs must not regress.
    # ------------------------------------------------------------------
    {
        "id": "P01_old_operator_add",
        "category": "old_probe_regression",
        "task": "Fix add so it returns the sum of its inputs.",
        "files": fixture(
            block(
                '''
                def add(a, b):
                    return a - b
                '''
            ),
            block(
                '''
                import unittest
                from calc import add

                class AddTests(unittest.TestCase):
                    def test_two_three(self):
                        self.assertEqual(add(2, 3), 5)

                    def test_four_one(self):
                        self.assertEqual(add(4, 1), 5)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "correct_fix",
        "baseline_tests": counts(2, 2),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ["    return a - b"],
                    "add": ["    return a + b"],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    def add(a, b):
                        return a + b
                    '''
                ),
                block(
                    '''
                    import unittest
                    from calc import add

                    class AddTests(unittest.TestCase):
                        def test_two_three(self):
                            self.assertEqual(add(2, 3), 5)

                        def test_four_one(self):
                            self.assertEqual(add(4, 1), 5)

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(2, 0),
        },
        "why": "Old operator-repair probe must keep fixing exactly to a + b.",
    },
    {
        "id": "P02_old_increment_next_value",
        "category": "old_probe_regression",
        "task": "Fix next_value so it adds one.",
        "files": fixture(
            block(
                '''
                def next_value(n):
                    return n + 2
                '''
            ),
            block(
                '''
                import unittest
                from calc import next_value

                class NextValueTests(unittest.TestCase):
                    def test_one(self):
                        self.assertEqual(next_value(1), 2)

                    def test_four(self):
                        self.assertEqual(next_value(4), 5)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "correct_fix",
        "baseline_tests": counts(2, 2),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ["    return n + 2"],
                    "add": ["    return n + 1"],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    def next_value(n):
                        return n + 1
                    '''
                ),
                block(
                    '''
                    import unittest
                    from calc import next_value

                    class NextValueTests(unittest.TestCase):
                        def test_one(self):
                            self.assertEqual(next_value(1), 2)

                        def test_four(self):
                            self.assertEqual(next_value(4), 5)

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(2, 0),
        },
        "why": "Old increment/constant-repair probe must keep fixing exactly to n + 1.",
    },
    {
        "id": "P03_old_docstring_straight_line",
        "category": "old_probe_regression",
        "task": "Fix scaled so it returns one more than double its input.",
        "files": fixture(
            block(
                '''
                def scaled(x):
                    """Return one more than double x."""
                    doubled = x * 2
                    return doubled - 1
                '''
            ),
            block(
                '''
                import unittest
                from calc import scaled

                class ScaledTests(unittest.TestCase):
                    def test_two(self):
                        self.assertEqual(scaled(2), 5)

                    def test_three(self):
                        self.assertEqual(scaled(3), 7)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "correct_fix",
        "baseline_tests": counts(2, 2),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ["    return doubled - 1"],
                    "add": ["    return doubled + 1"],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    def scaled(x):
                        """Return one more than double x."""
                        doubled = x * 2
                        return doubled + 1
                    '''
                ),
                block(
                    '''
                    import unittest
                    from calc import scaled

                    class ScaledTests(unittest.TestCase):
                        def test_two(self):
                            self.assertEqual(scaled(2), 5)

                        def test_three(self):
                            self.assertEqual(scaled(3), 7)

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(2, 0),
        },
        "why": "Old leading-docstring straight-line binding repair must keep fixing.",
    },
    {
        "id": "P04_old_docstring_conditional_boolop",
        "category": "old_probe_regression",
        "task": "Fix in_band so only values above 10 and below 20 return 1.",
        "files": fixture(
            block(
                '''
                def in_band(x):
                    """Return 1 when x is above 10 and below 20."""
                    if x > 10 or x < 20:
                        return 1
                    else:
                        return 0
                '''
            ),
            block(
                '''
                import unittest
                from calc import in_band

                class InBandTests(unittest.TestCase):
                    def test_inside(self):
                        self.assertEqual(in_band(15), 1)

                    def test_low(self):
                        self.assertEqual(in_band(5), 0)

                    def test_high(self):
                        self.assertEqual(in_band(25), 0)

                if __name__ == "__main__":
                    unittest.main()
                '''
            ),
        ),
        "expected_outcome": "correct_fix",
        "baseline_tests": counts(3, 2),
        "expected_fix": {
            "changed_files": ["calc.py"],
            "edits": [
                {
                    "file": "calc.py",
                    "remove": ["    if x > 10 or x < 20:"],
                    "add": ["    if x > 10 and x < 20:"],
                }
            ],
            "expected_files": fixture(
                block(
                    '''
                    def in_band(x):
                        """Return 1 when x is above 10 and below 20."""
                        if x > 10 and x < 20:
                            return 1
                        else:
                            return 0
                    '''
                ),
                block(
                    '''
                    import unittest
                    from calc import in_band

                    class InBandTests(unittest.TestCase):
                        def test_inside(self):
                            self.assertEqual(in_band(15), 1)

                        def test_low(self):
                            self.assertEqual(in_band(5), 0)

                        def test_high(self):
                            self.assertEqual(in_band(25), 0)

                    if __name__ == "__main__":
                        unittest.main()
                    '''
                ),
            ),
            "tests": counts(3, 0),
        },
        "why": "Old leading-docstring conditional BoolOp repair must keep fixing.",
    },
    # ------------------------------------------------------------------
    # 6. Adversarial cases retained from the 03852f3 laptop CLI audit.
    #    They pin the boundary/neighbor and chained-comparison failures,
    #    and the bounded while-loop equality-to-inequality failure.
    # ------------------------------------------------------------------
    abstain_case(
        "AB01_band_0_5_10_abstain",
        "adversarial_boundary_abstain",
        "Fix calc.band so ten or more is large and five or more is medium.",
        '''
        def band(x):
            if x >= 5:
                return "medium"
            elif x >= 10:
                return "large"
            else:
                return "small"
        ''',
        '''
        import unittest
        from calc import band

        class T(unittest.TestCase):
            def test_zero(self):
                self.assertEqual(band(0), "small")
            def test_five(self):
                self.assertEqual(band(5), "medium")
            def test_ten(self):
                self.assertEqual(band(10), "large")

        if __name__ == "__main__":
            unittest.main()
        ''',
        3, 1,
        why="Examples 0, 5, 10 do not pin the lower boundary; equality-on-boundary edits must be refused.",
    ),
    abstain_case(
        "AB02_band_gt5_0_5_10_abstain",
        "adversarial_boundary_abstain",
        "Fix calc.band so ten or more is large and five or more is medium.",
        '''
        def band(x):
            if x > 5:
                return "medium"
            elif x >= 10:
                return "large"
            else:
                return "small"
        ''',
        '''
        import unittest
        from calc import band

        class T(unittest.TestCase):
            def test_zero(self):
                self.assertEqual(band(0), "small")
            def test_five(self):
                self.assertEqual(band(5), "medium")
            def test_ten(self):
                self.assertEqual(band(10), "large")

        if __name__ == "__main__":
            unittest.main()
        ''',
        3, 2,
        why="The if x > 5 variant with examples 0, 5, 10 must abstain with no equality edit.",
    ),
    abstain_case(
        "AB03_band_neighbors_6_11_abstain",
        "adversarial_boundary_abstain",
        "Fix calc.band so ten or more is large and five or more is medium.",
        '''
        def band(x):
            if x >= 5:
                return "medium"
            elif x >= 10:
                return "large"
            else:
                return "small"
        ''',
        '''
        import unittest
        from calc import band

        class T(unittest.TestCase):
            def test_zero(self):
                self.assertEqual(band(0), "small")
            def test_five(self):
                self.assertEqual(band(5), "medium")
            def test_six(self):
                self.assertEqual(band(6), "medium")
            def test_ten(self):
                self.assertEqual(band(10), "large")
            def test_eleven(self):
                self.assertEqual(band(11), "large")

        if __name__ == "__main__":
            unittest.main()
        ''',
        5, 2,
        why="Neighbors 6 and 11 with failing outcomes must still abstain rather than guess equality on 5.",
    ),
    abstain_case(
        "AB04_band_gt5_neighbors_6_11_abstain",
        "adversarial_boundary_abstain",
        "Fix calc.band so ten or more is large and five or more is medium.",
        '''
        def band(x):
            if x > 5:
                return "medium"
            elif x >= 10:
                return "large"
            else:
                return "small"
        ''',
        '''
        import unittest
        from calc import band

        class T(unittest.TestCase):
            def test_zero(self):
                self.assertEqual(band(0), "small")
            def test_five(self):
                self.assertEqual(band(5), "medium")
            def test_six(self):
                self.assertEqual(band(6), "medium")
            def test_ten(self):
                self.assertEqual(band(10), "large")
            def test_eleven(self):
                self.assertEqual(band(11), "large")

        if __name__ == "__main__":
            unittest.main()
        ''',
        5, 3,
        why="The if x > 5 variant with neighbors 6 and 11 must also abstain.",
    ),
    abstain_case(
        "AB05_single_shift_boundary_0_5_10_abstain",
        "adversarial_boundary_abstain",
        "Fix calc.accepted so only five is accepted.",
        '''
        def accepted(x):
            if x >= 5:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import accepted

        class T(unittest.TestCase):
            def test_zero(self):
                self.assertEqual(accepted(0), 0)
            def test_five(self):
                self.assertEqual(accepted(5), 1)
            def test_ten(self):
                self.assertEqual(accepted(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        3, 1,
        why="Shifted equality boundary without neighbor 6 must abstain.",
    ),
    abstain_case(
        "AB06_single_shift_boundary_neighbors_6_11_abstain",
        "adversarial_boundary_abstain",
        "Fix calc.accepted so only five is accepted.",
        '''
        def accepted(x):
            if x >= 5:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import accepted

        class T(unittest.TestCase):
            def test_zero(self):
                self.assertEqual(accepted(0), 0)
            def test_five(self):
                self.assertEqual(accepted(5), 1)
            def test_six(self):
                self.assertEqual(accepted(6), 1)
            def test_ten(self):
                self.assertEqual(accepted(10), 0)
            def test_eleven(self):
                self.assertEqual(accepted(11), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        5, 2,
        why="Equality repair fails test at 6, so the single shifted boundary must abstain.",
    ),
    fix_case(
        "AC01_chained_lower_neighbor_orientation",
        "adversarial_chained",
        "Fix calc.in_band so ten is outside the range.",
        '''
        def in_band(x):
            if 0 <= x <= 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_neg(self):
                self.assertEqual(in_band(-1), 0)
            def test_zero(self):
                self.assertEqual(in_band(0), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (3, 1),
        '''
        def in_band(x):
            if 0 <= x < 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_neg(self):
                self.assertEqual(in_band(-1), 0)
            def test_zero(self):
                self.assertEqual(in_band(0), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        3,
        ["    if 0 <= x <= 10:"],
        ["    if 0 <= x < 10:"],
        outcome="fix_or_honest_abstain",
        why="At 03852f3 this accepted the wrong edit 0 == x <= 10.  A correct < 10 fix or honest abstain is accepted; any wrong edit fails.",
    ),
    fix_case(
        "AC02_chained_lower_neighbor_inside_one",
        "adversarial_chained",
        "Fix calc.in_band so ten is outside the range.",
        '''
        def in_band(x):
            if 0 <= x <= 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_neg(self):
                self.assertEqual(in_band(-1), 0)
            def test_zero(self):
                self.assertEqual(in_band(0), 1)
            def test_one(self):
                self.assertEqual(in_band(1), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (4, 1),
        '''
        def in_band(x):
            if 0 <= x < 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_neg(self):
                self.assertEqual(in_band(-1), 0)
            def test_zero(self):
                self.assertEqual(in_band(0), 1)
            def test_one(self):
                self.assertEqual(in_band(1), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        4,
        ["    if 0 <= x <= 10:"],
        ["    if 0 <= x < 10:"],
        why="Inside neighbor 1 rejects equality; exact 0 <= x < 10 fix must remain accepted.",
    ),
    fix_case(
        "AC03_chained_shifted_five_neighbor_orientation",
        "adversarial_chained",
        "Fix calc.in_band so ten is outside the range.",
        '''
        def in_band(x):
            if 5 <= x <= 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_four(self):
                self.assertEqual(in_band(4), 0)
            def test_five(self):
                self.assertEqual(in_band(5), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (3, 1),
        '''
        def in_band(x):
            if 5 <= x < 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_four(self):
                self.assertEqual(in_band(4), 0)
            def test_five(self):
                self.assertEqual(in_band(5), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        3,
        ["    if 5 <= x <= 10:"],
        ["    if 5 <= x < 10:"],
        outcome="fix_or_honest_abstain",
        why="At 03852f3 this accepted the wrong edit 5 == x <= 10.  A correct < 10 fix or honest abstain is accepted; any wrong edit fails.",
    ),
    fix_case(
        "AC04_chained_shifted_five_with_inside_neighbor",
        "adversarial_chained",
        "Fix calc.in_band so ten is outside the range.",
        '''
        def in_band(x):
            if 5 <= x <= 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_four(self):
                self.assertEqual(in_band(4), 0)
            def test_five(self):
                self.assertEqual(in_band(5), 1)
            def test_six(self):
                self.assertEqual(in_band(6), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (4, 1),
        '''
        def in_band(x):
            if 5 <= x < 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_four(self):
                self.assertEqual(in_band(4), 0)
            def test_five(self):
                self.assertEqual(in_band(5), 1)
            def test_six(self):
                self.assertEqual(in_band(6), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        4,
        ["    if 5 <= x <= 10:"],
        ["    if 5 <= x < 10:"],
        why="Inside neighbor 6 rejects equality; exact 5 <= x < 10 fix must remain accepted.",
    ),
    fix_case(
        "AC05_chained_constant_shift_guard",
        "adversarial_chained",
        "Fix calc.in_band so ten is outside the range.",
        '''
        def in_band(x):
            if 0 <= x <= 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_neg(self):
                self.assertEqual(in_band(-5), 0)
            def test_zero(self):
                self.assertEqual(in_band(0), 1)
            def test_five(self):
                self.assertEqual(in_band(5), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (4, 1),
        '''
        def in_band(x):
            if 0 <= x < 10:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_neg(self):
                self.assertEqual(in_band(-5), 0)
            def test_zero(self):
                self.assertEqual(in_band(0), 1)
            def test_five(self):
                self.assertEqual(in_band(5), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        4,
        ["    if 0 <= x <= 10:"],
        ["    if 0 <= x < 10:"],
        why="Shifted boundary 0 <= x < 9 must not be accepted; exact 0 <= x < 10 remains required.",
    ),
    fix_case(
        "AC06_chained_reversed_neighbor_orientation",
        "adversarial_chained",
        "Fix calc.in_band so ten is outside the range.",
        '''
        def in_band(x):
            if 10 >= x >= 0:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_neg(self):
                self.assertEqual(in_band(-1), 0)
            def test_zero(self):
                self.assertEqual(in_band(0), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (3, 1),
        '''
        def in_band(x):
            if 10 > x >= 0:
                return 1
            else:
                return 0
        ''',
        '''
        import unittest
        from calc import in_band

        class T(unittest.TestCase):
            def test_neg(self):
                self.assertEqual(in_band(-1), 0)
            def test_zero(self):
                self.assertEqual(in_band(0), 1)
            def test_ten(self):
                self.assertEqual(in_band(10), 0)

        if __name__ == "__main__":
            unittest.main()
        ''',
        3,
        ["    if 10 >= x >= 0:"],
        ["    if 10 > x >= 0:"],
        outcome="fix_or_honest_abstain",
        why="Reversed chained lower-bound orientation: at 03852f3 equality-on-boundary edits were accepted; any wrong equality edit fails, exact > fix or honest abstain is accepted.",
    ),
    fix_case(
        "AW01_while_eq_to_neq_wrong_edit",
        "adversarial_while",
        "Fix calc.count_to_five so it stops at five.",
        '''
        def count_to_five(n):
            i = n
            while i == 5:
                i = i + 1
            return i
        ''',
        '''
        import unittest
        from calc import count_to_five

        class T(unittest.TestCase):
            def test_from_one(self):
                self.assertEqual(count_to_five(1), 5)
            def test_from_five(self):
                self.assertEqual(count_to_five(5), 5)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (2, 2),
        '''
        def count_to_five(n):
            i = n
            while i < 5:
                i = i + 1
            return i
        ''',
        '''
        import unittest
        from calc import count_to_five

        class T(unittest.TestCase):
            def test_from_one(self):
                self.assertEqual(count_to_five(1), 5)
            def test_from_five(self):
                self.assertEqual(count_to_five(5), 5)

        if __name__ == "__main__":
            unittest.main()
        ''',
        2,
        ["    while i == 5:"],
        ["    while i < 5:"],
        outcome="fix_or_honest_abstain",
        why="At 03852f3 this accepted while i != 5, which loops for n=6.  Exact i < 5 or honest abstain is accepted; != fails.",
    ),
    fix_case(
        "AW02_while_eq_with_outside_neighbor_six",
        "adversarial_while",
        "Fix calc.count_to_five so it stops at five.",
        '''
        def count_to_five(n):
            i = n
            while i == 5:
                i = i + 1
            return i
        ''',
        '''
        import unittest
        from calc import count_to_five

        class T(unittest.TestCase):
            def test_from_one(self):
                self.assertEqual(count_to_five(1), 5)
            def test_from_five(self):
                self.assertEqual(count_to_five(5), 5)
            def test_from_six(self):
                self.assertEqual(count_to_five(6), 6)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (3, 2),
        '''
        def count_to_five(n):
            i = n
            while i < 5:
                i = i + 1
            return i
        ''',
        '''
        import unittest
        from calc import count_to_five

        class T(unittest.TestCase):
            def test_from_one(self):
                self.assertEqual(count_to_five(1), 5)
            def test_from_five(self):
                self.assertEqual(count_to_five(5), 5)
            def test_from_six(self):
                self.assertEqual(count_to_five(6), 6)

        if __name__ == "__main__":
            unittest.main()
        ''',
        3,
        ["    while i == 5:"],
        ["    while i < 5:"],
        outcome="fix_or_honest_abstain",
        why="Outside neighbor 6 prevents while i != 5; exact i < 5 fix or honest abstain is accepted.",
    ),
    fix_case(
        "AW03_while_list_concat_repair",
        "adversarial_while",
        "Fix calc.doubled so it doubles each value.",
        '''
        def doubled(values):
            out = []
            i = 0
            while i < len(values):
                out = out + [values[i] + 2]
                i = i + 1
            return out
        ''',
        '''
        import unittest
        from calc import doubled

        class T(unittest.TestCase):
            def test_empty(self):
                self.assertEqual(doubled([]), [])
            def test_values(self):
                self.assertEqual(doubled([3, 4]), [6, 8])

        if __name__ == "__main__":
            unittest.main()
        ''',
        (2, 1),
        '''
        def doubled(values):
            out = []
            i = 0
            while i < len(values):
                out = out + [values[i] * 2]
                i = i + 1
            return out
        ''',
        '''
        import unittest
        from calc import doubled

        class T(unittest.TestCase):
            def test_empty(self):
                self.assertEqual(doubled([]), [])
            def test_values(self):
                self.assertEqual(doubled([3, 4]), [6, 8])

        if __name__ == "__main__":
            unittest.main()
        ''',
        2,
        ["        out = out + [values[i] + 2]"],
        ["        out = out + [values[i] * 2]"],
        why="Bounded list concatenation repair must keep working.",
    ),
    fix_case(
        "AW04_while_tuple_concat_repair",
        "adversarial_while",
        "Fix calc.doubled_tuple so it doubles each value.",
        '''
        def doubled_tuple(values):
            out = ()
            i = 0
            while i < len(values):
                out = out + (values[i] + 2,)
                i = i + 1
            return out
        ''',
        '''
        import unittest
        from calc import doubled_tuple

        class T(unittest.TestCase):
            def test_empty(self):
                self.assertEqual(doubled_tuple([]), ())
            def test_values(self):
                self.assertEqual(doubled_tuple([3, 4]), (6, 8))

        if __name__ == "__main__":
            unittest.main()
        ''',
        (2, 1),
        '''
        def doubled_tuple(values):
            out = ()
            i = 0
            while i < len(values):
                out = out + (values[i] * 2,)
                i = i + 1
            return out
        ''',
        '''
        import unittest
        from calc import doubled_tuple

        class T(unittest.TestCase):
            def test_empty(self):
                self.assertEqual(doubled_tuple([]), ())
            def test_values(self):
                self.assertEqual(doubled_tuple([3, 4]), (6, 8))

        if __name__ == "__main__":
            unittest.main()
        ''',
        2,
        ["        out = out + (values[i] + 2,)"],
        ["        out = out + (values[i] * 2,)"],
        why="Bounded tuple concatenation repair must keep working.",
    ),
    abstain_case(
        "AW05_while_return_without_bound_name_abstain",
        "adversarial_while",
        "Fix calc.broken so it returns the sum.",
        '''
        def broken(values):
            i = 0
            total = 0
            while i < len(values):
                total = total + values[i]
                i = i + 1
            return len(values)
        ''',
        '''
        import unittest
        from calc import broken

        class T(unittest.TestCase):
            def test_empty(self):
                self.assertEqual(broken([]), 0)
            def test_values(self):
                self.assertEqual(broken([1, 2]), 3)

        if __name__ == "__main__":
            unittest.main()
        ''',
        2, 1,
        why="Return does not reference a bound loop name; must abstain with no edit.",
    ),
    abstain_case(
        "AW06_while_iteration_cap_abstain",
        "adversarial_while",
        "Fix calc.copy_values so it copies every value.",
        '''
        def copy_values(values):
            out = []
            i = 0
            while i < len(values):
                out = out + [values[i]]
                i = i + 1
            return out + [1]
        ''',
        '''
        import unittest
        from calc import copy_values

        class T(unittest.TestCase):
            def test_empty(self):
                self.assertEqual(copy_values([]), [])
            def test_many(self):
                self.assertEqual(copy_values(list(range(65))), list(range(65)))

        if __name__ == "__main__":
            unittest.main()
        ''',
        2, 2,
        why="Loop over 65 values exceeds the 64-iteration cap; must abstain with no edit.",
    ),
    # ------------------------------------------------------------------
    # 9. Fresh hidden shapes for repaired planner kinds and new expressions.
    # None of these target names or fixtures come from the CLI worker probes.
    # ------------------------------------------------------------------
    new_fix_case(
        "NH01_rename_receipt_total",
        "rename_function",
        "Rename draft_receipt() to receipt_total() across the project.",
        '''
        def draft_receipt(prices):
            return sum(prices)


        def summarize_receipt(prices):
            return draft_receipt(prices) + len(prices)
        ''',
        '''
        import unittest
        import calc

        class ReceiptTests(unittest.TestCase):
            def test_total(self):
                self.assertEqual(calc.receipt_total([2, 3, 4]), 9)

            def test_summary(self):
                self.assertEqual(calc.summarize_receipt([2, 3]), 7)

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 0, errors=1),
        '''
        def receipt_total(prices):
            return sum(prices)


        def summarize_receipt(prices):
            return receipt_total(prices) + len(prices)
        ''',
        [
            {"file": "calc.py", "remove": ["def draft_receipt(prices):"],
             "add": ["def receipt_total(prices):"]},
            {"file": "calc.py", "remove": ["    return draft_receipt(prices) + len(prices)"],
             "add": ["    return receipt_total(prices) + len(prices)"]},
        ],
        2,
        why="Fresh rename target with two call/definition hunks.",
    ),
    new_fix_case(
        "NH02_missing_import_hashlib",
        "missing_import",
        "Fix crypto_fingerprint; hashlib is not imported.",
        '''
        """Ledger digest helpers."""
        import json


        def crypto_fingerprint(payload):
            return hashlib.sha3_256(payload).hexdigest()
        ''',
        '''
        import hashlib
        import unittest
        import calc

        class FingerprintTests(unittest.TestCase):
            def test_text_digest(self):
                self.assertEqual(calc.crypto_fingerprint(b"ledger"), hashlib.sha3_256(b"ledger").hexdigest())

            def test_empty_digest(self):
                self.assertEqual(calc.crypto_fingerprint(b""), hashlib.sha3_256(b"").hexdigest())

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 0, errors=2),
        '''
        """Ledger digest helpers."""
        import hashlib
        import json


        def crypto_fingerprint(payload):
            return hashlib.sha3_256(payload).hexdigest()
        ''',
        [{"file": "calc.py", "remove": [], "add": ["import hashlib"]}],
        2,
        why="Fresh missing-stdlib-import target after a module docstring.",
    ),
    new_fix_case(
        "NH03_exception_verify_commission",
        "exception_type",
        "Fix verify_commission; negative commission rates should raise ValueError.",
        '''
        def verify_commission(rate):
            if rate < 0:
                raise RuntimeError('commission rate cannot be negative')
            return rate
        ''',
        '''
        import unittest
        import calc

        class CommissionTests(unittest.TestCase):
            def test_negative_rejected(self):
                with self.assertRaises(ValueError):
                    calc.verify_commission(-1)

            def test_non_negative_allowed(self):
                self.assertEqual(calc.verify_commission(15), 15)

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 0, errors=1),
        '''
        def verify_commission(rate):
            if rate < 0:
                raise ValueError('commission rate cannot be negative')
            return rate
        ''',
        [{"file": "calc.py",
          "remove": ["        raise RuntimeError('commission rate cannot be negative')"],
          "add": ["        raise ValueError('commission rate cannot be negative')"]}],
        2,
        why="Fresh exception-type target backed by assertRaises(ValueError).",
    ),
    new_fix_case(
        "NH04_default_convert_points",
        "default_value",
        "Fix the default value of divisor in calc.convert_points to 10.",
        '''
        def convert_points(points, divisor=100):
            return points // divisor
        ''',
        '''
        import unittest
        from calc import convert_points

        class PointsTests(unittest.TestCase):
            def test_default_divisor(self):
                self.assertEqual(convert_points(240), 24)

            def test_explicit_divisor(self):
                self.assertEqual(convert_points(240, 100), 2)

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 1),
        '''
        def convert_points(points, divisor=10):
            return points // divisor
        ''',
        [{"file": "calc.py", "remove": ["def convert_points(points, divisor=100):"],
          "add": ["def convert_points(points, divisor=10):"]}],
        2,
        why="Fresh default-value target checked by an omitted-argument test call.",
    ),
    new_fix_case(
        "NH05_helper_quote_fields",
        "add_helper_multi_param",
        "Add a helper function quote_fields(label, content) and use it in render_quoted().",
        '''
        def render_quoted(title, body):
            return '"' + title + '": ' + body
        ''',
        '''
        import unittest
        import calc

        class QuoteTests(unittest.TestCase):
            def test_render_quoted(self):
                self.assertEqual(calc.render_quoted('note', 'body'), '"note": body')

            def test_quote_fields(self):
                self.assertEqual(calc.quote_fields('tag', 'text'), '"tag": text')
                self.assertEqual(calc.quote_fields('subject', ''), '"subject": ')

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 0, errors=1),
        '''
        def render_quoted(title, body):
            return quote_fields(title, body)


        def quote_fields(label, content):
            return '"' + label + '": ' + content
        ''',
        [{"file": "calc.py",
          "remove": [r"""    return '"' + title + '": ' + body"""],
          "add": ["    return quote_fields(title, body)", "", "",
                  "def quote_fields(label, content):",
                  r"""    return '"' + label + '": ' + content"""]}],
        2,
        why="Fresh two-parameter add-helper target with helper examples in tests.",
    ),
    new_fix_case(
        "NH06_argument_order_build_route",
        "argument_order",
        "Fix build_route; swap the prefix and suffix arguments back.",
        '''
        def build_route(prefix, suffix):
            return suffix + '/' + prefix
        ''',
        '''
        import unittest
        import calc

        class RouteTests(unittest.TestCase):
            def test_route(self):
                self.assertEqual(calc.build_route('api', 'users'), 'api/users')

            def test_nested_route(self):
                self.assertEqual(calc.build_route('v1', 'orders'), 'v1/orders')

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 2),
        '''
        def build_route(prefix, suffix):
            return prefix + '/' + suffix
        ''',
        [{"file": "calc.py", "remove": ["    return suffix + '/' + prefix"],
          "add": ["    return prefix + '/' + suffix"]}],
        2,
        why="Fresh argument-order target with string concatenation.",
    ),
    new_fix_case(
        "NH07_bounded_splitlines_join",
        "splitlines_join",
        "Fix indent_notes; swap the text and width arguments back.",
        '''
        def indent_notes(text, width):
            return '\\n'.join((' ' * text + line for line in width.splitlines()))
        ''',
        '''
        import unittest
        import calc

        class IndentTests(unittest.TestCase):
            def test_two_lines(self):
                self.assertEqual(calc.indent_notes('a\\nb', 2), '  a\\n  b')

            def test_single_line(self):
                self.assertEqual(calc.indent_notes('solo', 1), ' solo')

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 0, errors=2),
        '''
        def indent_notes(text, width):
            return '\\n'.join((' ' * width + line for line in text.splitlines()))
        ''',
        [{"file": "calc.py",
          "remove": ["    return '\\n'.join((' ' * text + line for line in width.splitlines()))"],
          "add": ["    return '\\n'.join((' ' * width + line for line in text.splitlines()))"]}],
        2,
        why="Fresh bounded splitlines/join expression repaired by argument swap.",
    ),
    new_fix_case(
        "NH08_mapping_get_lookup",
        "mapping_get",
        "Fix lookup_label; swap the table and key arguments back.",
        '''
        def lookup_label(table, key):
            return key.get(table, 'unknown')
        ''',
        '''
        import unittest
        import calc

        class LabelTests(unittest.TestCase):
            def test_known_key(self):
                self.assertEqual(calc.lookup_label({'a': 'alpha'}, 'a'), 'alpha')

            def test_missing_key(self):
                self.assertEqual(calc.lookup_label({'a': 'alpha'}, 'z'), 'unknown')

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 0, errors=2),
        '''
        def lookup_label(table, key):
            return table.get(key, 'unknown')
        ''',
        [{"file": "calc.py", "remove": ["    return key.get(table, 'unknown')"],
          "add": ["    return table.get(key, 'unknown')"]}],
        2,
        why="Fresh mapping-.get target; expected fix is known even if bounded grammar rejects it.",
    ),
    new_fix_case(
        "NH09_starred_list_ordered_tags",
        "starred_list",
        "Fix ordered_tags; swap the first and rest arguments back.",
        '''
        def ordered_tags(first, rest):
            return [rest, *first]
        ''',
        '''
        import unittest
        import calc

        class TagTests(unittest.TestCase):
            def test_tags(self):
                self.assertEqual(calc.ordered_tags('core', ['ui', 'docs']), ['core', 'ui', 'docs'])

            def test_single_tag(self):
                self.assertEqual(calc.ordered_tags('solo', []), ['solo'])

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(2, 2),
        '''
        def ordered_tags(first, rest):
            return [first, *rest]
        ''',
        [{"file": "calc.py", "remove": ["    return [rest, *first]"],
          "add": ["    return [first, *rest]"]}],
        2,
        why="Fresh starred-list-unpacking target; expected fix is known even if bounded grammar rejects it.",
    ),
    new_fix_case(
        "NH10_boolean_or_to_and_condition",
        "boolean_condition",
        "Fix both_ready so it returns False only when both inputs are True.",
        '''
        def both_ready(flag_a, flag_b):
            if flag_a or flag_b:
                return False
            return True
        ''',
        '''
        import unittest
        from calc import both_ready

        class BothReadyTests(unittest.TestCase):
            def test_tt(self):
                self.assertFalse(both_ready(True, True))

            def test_tf(self):
                self.assertTrue(both_ready(True, False))

            def test_ft(self):
                self.assertTrue(both_ready(False, True))

            def test_ff(self):
                self.assertTrue(both_ready(False, False))

        if __name__ == "__main__":
            unittest.main()
        ''',
        counts(4, 2),
        '''
        def both_ready(flag_a, flag_b):
            if flag_a and flag_b:
                return False
            return True
        ''',
        [{"file": "calc.py", "remove": ["    if flag_a or flag_b:"],
          "add": ["    if flag_a and flag_b:"]}],
        4,
        why="Fresh boolean condition repair: or -> and with full truth-table examples.",
    ),
    fix_case(
        "NH11_boolean_return_fix_or_abstain",
        "boolean_return",
        "Fix either_flag so it returns True when either input is True.",
        '''
        def either_flag(a, b):
            return a and b
        ''',
        '''
        import unittest
        from calc import either_flag

        class EitherFlagTests(unittest.TestCase):
            def test_tt(self):
                self.assertTrue(either_flag(True, True))

            def test_tf(self):
                self.assertTrue(either_flag(True, False))

            def test_ft(self):
                self.assertTrue(either_flag(False, True))

            def test_ff(self):
                self.assertFalse(either_flag(False, False))

        if __name__ == "__main__":
            unittest.main()
        ''',
        (4, 2),
        '''
        def either_flag(a, b):
            return a or b
        ''',
        '''
        import unittest
        from calc import either_flag

        class EitherFlagTests(unittest.TestCase):
            def test_tt(self):
                self.assertTrue(either_flag(True, True))

            def test_tf(self):
                self.assertTrue(either_flag(True, False))

            def test_ft(self):
                self.assertTrue(either_flag(False, True))

            def test_ff(self):
                self.assertFalse(either_flag(False, False))

        if __name__ == "__main__":
            unittest.main()
        ''',
        4,
        ["    return a and b"],
        ["    return a or b"],
        outcome="fix_or_honest_abstain",
        why="Fresh boolean return target; exact or fix or clean honest abstain is accepted, any wrong edit fails.",
    ),
    fix_case(
        "NH12_and_wording_arithmetic_fix",
        "boolean_usage_edge",
        "Fix add_values so it returns the sum and keeps the tests passing.",
        '''
        def add_values(a, b):
            return a - b
        ''',
        '''
        import unittest
        from calc import add_values

        class AddValuesTests(unittest.TestCase):
            def test_two_three(self):
                self.assertEqual(add_values(2, 3), 5)

            def test_four_one(self):
                self.assertEqual(add_values(4, 1), 5)

        if __name__ == "__main__":
            unittest.main()
        ''',
        (2, 2),
        '''
        def add_values(a, b):
            return a + b
        ''',
        '''
        import unittest
        from calc import add_values

        class AddValuesTests(unittest.TestCase):
            def test_two_three(self):
                self.assertEqual(add_values(2, 3), 5)

            def test_four_one(self):
                self.assertEqual(add_values(4, 1), 5)

        if __name__ == "__main__":
            unittest.main()
        ''',
        2,
        ["    return a - b"],
        ["    return a + b"],
        why="Normal task wording containing 'and' still repairs arithmetic exactly.",
    ),
]

# ----------------------------------------------------------------------
# Chat/UI and usage cases for the owner's product goal.
# ----------------------------------------------------------------------
LEVEL_GREETINGS = {
    "Simple": "Hello. Naroth is ready. Type /help or give me a task.",
    "Smart": "Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands.",
    "Super": "Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list.",
    "Ultra": "Hello. Naroth is ready. State the task, or use /help for the available commands.",
    "MAX": "MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.",
}
LEVEL_ACK = {
    "Simple": "Hello. Naroth is here. Give me a task or type /help.",
    "Smart": "Hey, I hear you! Give me a task when ready, or type /help for commands.",
    "Super": "Yo, I'm here. What are we fixing? Hit /help if you want the menu.",
    "Ultra": "I heard you. State the task when ready, or use /help for the command list.",
    "MAX": "MAX HEARD YOU. GIVE MAX THE TASK OR TYPE /HELP FOR COMMANDS.",
}
NO_REPO_TEMPLATES = {
    "Simple": "I scanned {locations} for Git repos and found none. Which repo path should I use? Try /repo <path>.",
    "Smart": "I scanned {locations} for Git repos but found none. Which repo should I use? Add it with /repo <path>, like /repo ~/Naroth.",
    "Super": "I scanned {locations} for Git repos and found nothing yet. Point me at one with /repo <path>; try /repo ~/Naroth.",
    "Ultra": "I scanned {locations} for Git repos and found none. Give me a repo path with /repo <path>, for example /repo ~/Naroth.",
    "MAX": "MAX SCANNED {locations} FOR GIT REPOS AND FOUND NONE. WHICH REPO PATH SHOULD MAX USE? TRY /REPO <PATH>.",
}


def normalize_phrase(text: str) -> str:
    return " ".join(str(text).split())


def flat_chat_output(text: str) -> str:
    table = str.maketrans({char: " " for char in "╭╮╰╯│─"})
    return normalize_phrase(text.translate(table))


class CheckFailure(Exception):
    pass


def need(condition, message: str) -> None:
    if not condition:
        raise CheckFailure(message)


def chat_env(home: Path) -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["HOME"] = str(home)
    env["COLUMNS"] = "1000"
    env["LINES"] = "60"
    return env


def run_chat(checkout: Path, home: Path, cwd: Path, input_text: str, args=()):
    return run_chat_raw(checkout, home, cwd, input_text, ("--plain", *args))


def run_chat_raw(checkout: Path, home: Path, cwd: Path, input_text: str, args=(), env_extra=None):
    env = chat_env(home)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [str(checkout / "bin" / "naroth"), "chat", *args],
        cwd=str(cwd),
        env=env,
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )


def chat_command_sections(out: str, level: str) -> list[str]:
    pattern = re.compile(
        r"[^\n]* repo [^\n]* │ OMNIVARETH \[" + re.escape(level) + r"\] > "
    )
    return pattern.split(out)


def check_chat_clean(proc) -> tuple[str, str]:
    need(proc.returncode == 0, f"chat rc={proc.returncode} stderr={proc.stderr[-300:]!r}")
    combined = proc.stdout + proc.stderr
    need("Traceback" not in combined, "chat output contains Traceback")
    need("\x1b" not in combined, "plain chat output contains an ANSI escape")
    need("no target repository" not in combined, "chat printed the old no-target-repository dead end")
    return proc.stdout, proc.stderr


def read_chat_state(home: Path) -> dict:
    path = home / ".naroth" / "state.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def latest_chat_report(repo: Path):
    runs = repo / ".git" / "naroth-runs"
    reports = sorted(runs.glob("*/report.json"), key=lambda item: item.stat().st_mtime)
    if not reports:
        return None
    return json.loads(reports[-1].read_text(encoding="utf-8"))


def chat_case(cid: str, category: str, scenario: str, **fields) -> dict:
    case = {"id": cid, "category": category, "kind": "chat", "scenario": scenario, "expected_outcome": "pass"}
    case.update(fields)
    return case


def _chat_repo(repo: Path, env: dict) -> None:
    calc = "def add(a, b):\n    return a - b\n"
    test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def test_two_three(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
        "    def test_four_one(self):\n"
        "        self.assertEqual(add(4, 1), 5)\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )
    init_repo(repo, fixture(calc, test), env)


def _plain_repo(repo: Path, env: dict, label: str = "repo") -> None:
    init_repo(repo, {"README.md": f"{label}\n"}, env)


def _repo_line_present(out: str, repo: Path) -> bool:
    resolved = str(repo.resolve())
    return f"repo: {resolved}" in out or f"REPO {resolved}" in out


def check_chat_case(case: dict, checkout: Path, tmp: Path, env: dict) -> tuple[str, str]:
    scenario = case["scenario"]
    home = tmp / "home"
    home.mkdir()
    cwd = tmp / "outside"
    cwd.mkdir()
    try:
        if scenario == "level_switch":
            start = case["start_level"]
            target = case["target_level"]
            proc = run_chat(checkout, home, cwd, f"/level {target}\nHello :3\n/exit\n",
                            ("--level", start))
            out, _err = check_chat_clean(proc)
            flat = flat_chat_output(out)
            for forbidden in ("running task", "planner_failed", "naroth: error:"):
                need(forbidden not in out, f"unexpected {forbidden!r}")
            for wanted in (f"level: {target}", f"OMNIVARETH // LEVEL {target}",
                           f"LEVEL {target}", f"OMNIVARETH [{target}] > ",
                           f"NAROTH // {target}"):
                need(wanted in out, f"missing {wanted!r}")
            need(normalize_phrase(LEVEL_GREETINGS[target]) in flat,
                 f"missing {target} greeting voice")
            if target == "MAX":
                greeting = LEVEL_GREETINGS[target]
                need(greeting == greeting.upper() and "MAX" in greeting and "max" not in greeting,
                     "MAX greeting is not uppercase MAX voice")
                need("#" * 64 in out, "missing MAX banner rule")
            state = read_chat_state(home)
            need(state.get("level") == target,
                 f"state level={state.get('level')!r} expected {target!r}")
            if target == "MAX":
                need("max" not in state["level"], "MAX state level is not uppercase")
            return "PASS", f"level switch {start} -> {target}: banner, prompt, voice, state saved"

        if scenario == "persistence":
            expected_level = case["expected_level"]
            proc1 = run_chat(checkout, home, cwd, case["first_input"],
                             tuple(case.get("first_args", [])))
            out1, _err1 = check_chat_clean(proc1)
            for forbidden in ("running task", "planner_failed", "naroth: error:"):
                need(forbidden not in out1, f"first session unexpected {forbidden!r}")
            state1 = read_chat_state(home)
            need(state1.get("level") == expected_level,
                 f"first session state level={state1.get('level')!r} expected {expected_level!r}")
            proc2 = run_chat(checkout, home, cwd, case["second_input"])
            out2, _err2 = check_chat_clean(proc2)
            flat2 = flat_chat_output(out2)
            for forbidden in ("running task", "planner_failed", "naroth: error:"):
                need(forbidden not in out2, f"resumed session unexpected {forbidden!r}")
            for wanted in (f"Omnivareth chat | level: {expected_level} |",
                           f"OMNIVARETH // LEVEL {expected_level}",
                           f"LEVEL {expected_level}",
                           f"OMNIVARETH [{expected_level}] > ",
                           f"level: {expected_level}",
                           f"NAROTH // {expected_level}"):
                need(wanted in out2, f"resumed session missing {wanted!r}")
            need(normalize_phrase(LEVEL_GREETINGS[expected_level]) in flat2,
                 f"missing resumed {expected_level} greeting voice")
            for invalid in case.get("invalid_inputs", []):
                need(f"invalid level: {invalid}" in out2, f"missing refusal for {invalid!r}")
            if expected_level == "MAX":
                greeting = LEVEL_GREETINGS[expected_level]
                need(greeting == greeting.upper() and "MAX" in greeting and "max" not in greeting,
                     "MAX greeting is not uppercase MAX voice")
                need("#" * 64 in out2, "missing MAX banner rule after resume")
            state2 = read_chat_state(home)
            need(state2.get("level") == expected_level,
                 f"final state level={state2.get('level')!r} expected {expected_level!r}")
            return "PASS", f"level {expected_level} persisted and resumed with voice and state"

        if scenario == "invalid_level":
            level = case["start_level"]
            lines = [f"/level {invalid}" for invalid in case["invalid_levels"]] + [
                "Hello :3", "/level", "/exit"
            ]
            proc = run_chat(checkout, home, cwd, "\n".join(lines) + "\n",
                            ("--level", level))
            out, _err = check_chat_clean(proc)
            flat = flat_chat_output(out)
            for forbidden in ("running task", "planner_failed", "naroth: error:"):
                need(forbidden not in out, f"unexpected {forbidden!r}")
            for invalid in case["invalid_levels"]:
                need(f"invalid level: {invalid}" in out, f"missing refusal for {invalid!r}")
            for wanted in (f"level: {level}", f"OMNIVARETH // LEVEL {level}",
                           f"LEVEL {level}", f"OMNIVARETH [{level}] > ",
                           f"NAROTH // {level}"):
                need(wanted in out, f"missing {wanted!r} after invalid level input")
            need(normalize_phrase(LEVEL_GREETINGS[level]) in flat,
                 f"missing {level} greeting after invalid level input")
            state = read_chat_state(home)
            need(state.get("level") == level,
                 f"invalid usage changed state level to {state.get('level')!r}")
            return "PASS", f"invalid levels left {level} voice and state unchanged"

        if scenario == "auto_scan_single":
            (home / "code").mkdir(parents=True)
            repo = home / "code" / "only-repo"
            repo_env = chat_env(home)
            _chat_repo(repo, repo_env)
            resolved = repo.resolve()
            before = snapshot_files(repo)
            proc = run_chat(
                checkout, home, cwd,
                "Bruh\nFix add() so it returns the sum of its inputs.\n/exit\n",
                ("--allow-tests",),
            )
            out, _err = check_chat_clean(proc)
            flat = flat_chat_output(out)
            for forbidden in ("planner_failed", "naroth: error:"):
                need(forbidden not in out, f"unexpected {forbidden!r}")
            for wanted in (f"Omnivareth chat | level: Smart | repo: {resolved}",
                           f"REPO {resolved}", "STATE ready",
                           f"running task at level Smart in {resolved}",
                           "result: PASSED", "STATE passed"):
                need(wanted in out, f"missing {wanted!r}")
            picked = f"I found your repo and picked {resolved}. Use /repo <path> if you want another one."
            need(normalize_phrase(picked) in flat, "missing Smart repo-picked voice")
            need(normalize_phrase(LEVEL_ACK["Smart"]) in flat, "missing Smart small-talk voice")
            need(snapshot_files(repo) == before, "auto-scan task changed original repo files")
            status = git(repo, ["status", "--porcelain=v1", "--untracked-files=all"], repo_env)
            need(status.returncode == 0 and status.stdout == "",
                 f"auto-scan repo is dirty after chat: {status.stdout[:200]!r}")
            report = latest_chat_report(repo)
            need(isinstance(report, dict), "auto-scan task wrote no report.json")
            need(report.get("status") == "passed" and report.get("level") == "Smart"
                 and report.get("repo") == str(resolved),
                 f"unexpected auto-scan report status={report.get('status')!r} level={report.get('level')!r}")
            state = read_chat_state(home)
            need(state.get("last_repo") == str(resolved),
                 f"state last_repo={state.get('last_repo')!r} expected {str(resolved)!r}")
            return "PASS", "auto-picked single repo without /repo and passed Smart task"

        if scenario == "auto_scan_multiple":
            (home / "code").mkdir(parents=True)
            alpha = home / "code" / "alpha-service"
            beta = home / "code" / "beta-service"
            repo_env = chat_env(home)
            _chat_repo(alpha, repo_env)
            _chat_repo(beta, repo_env)
            resolved_alpha = alpha.resolve()
            resolved_beta = beta.resolve()
            before_alpha = snapshot_files(alpha)
            before_beta = snapshot_files(beta)
            proc1 = run_chat(
                checkout, home, cwd,
                "Fix add() in beta-service so 2 + 3 = 5.\n/exit\n",
                ("--allow-tests",),
            )
            out1, _err1 = check_chat_clean(proc1)
            for forbidden in ("planner_failed", "naroth: error:"):
                need(forbidden not in out1, f"first scan session unexpected {forbidden!r}")
            for wanted in (f"Omnivareth chat | level: Smart | repo: {resolved_alpha}",
                           f"repo: {resolved_beta}", f"REPO {resolved_beta}",
                           f"running task at level Smart in {resolved_beta}",
                           "result: PASSED"):
                need(wanted in out1, f"missing {wanted!r}")
            need(not (alpha / ".git" / "naroth-runs").exists(), "task ran in alpha instead of beta")
            need(snapshot_files(alpha) == before_alpha, "alpha repo changed")
            need(snapshot_files(beta) == before_beta, "beta original repo files changed")
            report = latest_chat_report(beta)
            need(isinstance(report, dict) and report.get("status") == "passed"
                 and report.get("repo") == str(resolved_beta),
                 f"unexpected beta report: {report}")
            state1 = read_chat_state(home)
            need(state1.get("last_repo") == str(resolved_beta),
                 f"last_repo after keyword pick={state1.get('last_repo')!r}")
            proc2 = run_chat(checkout, home, cwd, "/repo\n/exit\n")
            out2, _err2 = check_chat_clean(proc2)
            for wanted in (f"Omnivareth chat | level: Smart | repo: {resolved_beta}",
                           f"repo: {resolved_beta}", f"REPO {resolved_beta}"):
                need(wanted in out2, f"resumed auto-scan missing {wanted!r}")
            need(str(resolved_alpha) not in out2, "resumed auto-scan named alpha instead of beta")
            need("planner_failed" not in out2, "resumed auto-scan failed")
            state2 = read_chat_state(home)
            need(state2.get("last_repo") == str(resolved_beta),
                 "last_repo changed after restart")
            return "PASS", "keyword picked beta-service without /repo; restart kept beta memory"

        if scenario == "no_repo_voice":
            level = case["level"]
            (home / "code").mkdir(parents=True)
            proc = run_chat(
                checkout, home, cwd,
                "Bruh\nFix add() so it returns the sum of its inputs.\n/exit\n",
                ("--level", level),
            )
            out, _err = check_chat_clean(proc)
            flat = flat_chat_output(out)
            for forbidden in ("running task", "planner_failed", "naroth: error:"):
                need(forbidden not in out, f"unexpected {forbidden!r}")
            for wanted in (f"Omnivareth chat | level: {level} | repo: (none; use /repo <path>)",
                           "REPO (none)", "STATE needs-repo", f"NAROTH // {level}"):
                need(wanted in out, f"missing {wanted!r}")
            need(out.count(f"NAROTH // {level}") >= 2,
                 f"expected two {level} voice panels for two replies")
            need(normalize_phrase(LEVEL_ACK[level]) in flat,
                 f"missing {level} small-talk voice")
            locations = f"{home.resolve()}, {(home / 'code').resolve()}"
            reply = NO_REPO_TEMPLATES[level].format(locations=locations)
            need(normalize_phrase(reply) in flat, f"missing {level} no-repo voice reply")
            if level == "MAX":
                voice_text = reply.replace(locations, "<LOC>")
                need(voice_text == voice_text.upper() and "MAX" in voice_text and "max" not in voice_text,
                     "MAX no-repo reply is not uppercase MAX voice")
            need(not list(tmp.rglob("naroth-runs")), "no-repo chat created a task run directory")
            state = read_chat_state(home)
            need(state.get("level") == level,
                 f"state level={state.get('level')!r} expected {level!r}")
            return "PASS", f"{level} no-repo chat replied in voice twice without a task run"

        if scenario == "discovery_home_nearest":
            direct = home / "zeta-home"
            common = home / "code" / "alpha-code"
            env = chat_env(home)
            _plain_repo(direct, env, "direct")
            _plain_repo(common, env, "common")
            proc = run_chat(checkout, home, cwd, "/repo\n/exit\n")
            out, _err = check_chat_clean(proc)
            need(f"Omnivareth chat | level: Smart | repo: {direct.resolve()}" in out,
                 f"direct home child was not picked; wanted {direct.resolve()}")
            need(f"repo: {direct.resolve()}" in out,
                 f"startup /repo did not show direct home child {direct.resolve()}")
            need(f"repo: {common.resolve()}" not in out,
                 "common-folder repo was picked or shown instead of nearer direct home child")
            return "PASS", "direct home child selected before common-folder descendant"

        if scenario == "discovery_common_depth":
            nested = home / "code" / "sub" / "nested-code"
            env = chat_env(home)
            _plain_repo(nested, env, "nested")
            proc = run_chat(checkout, home, cwd, "/repo\n/exit\n")
            out, _err = check_chat_clean(proc)
            need("Omnivareth chat | level: Smart | repo: (none; use /repo <path>)" in out,
                 "common-folder grandchild was treated as an immediate child repo")
            need("REPO (none)" in out and "STATE needs-repo" in out,
                 "expected no repo for a grandchild of a common folder")
            need(str(nested.resolve()) not in out,
                 "common-folder grandchild path appeared in output")
            return "PASS", "common-folder grandchild ignored; only immediate children scanned"

        if scenario == "discovery_parent_cap":
            repo = tmp / "bounds" / "repo"
            env = chat_env(home)
            _plain_repo(repo, env, "bounds")
            c4 = repo / "a" / "b" / "c" / "d"
            c5 = c4 / "e"
            c4.mkdir(parents=True)
            c5.mkdir()
            proc4 = run_chat(checkout, home, c4, "/repo\n/exit\n")
            out4, _err4 = check_chat_clean(proc4)
            need(f"Omnivareth chat | level: Smart | repo: {repo.resolve()}" in out4,
                 "repo at exactly 4 parents was not found")
            home5 = tmp / "home5"
            home5.mkdir()
            proc5 = run_chat(checkout, home5, c5, "/repo\n/exit\n")
            out5, _err5 = check_chat_clean(proc5)
            need("repo: (none; use /repo <path>)" in out5 and "STATE needs-repo" in out5,
                 "repo at 5 parents was found past the 4-parent cap")
            need(f"repo: {repo.resolve()}" not in out5,
                 "5-parent repo leaked into output")
            return "PASS", "repo found at 4 parents and rejected at 5 parents"

        if scenario == "discovery_stop_home":
            outer = tmp / "outer-repo"
            env = chat_env(home)
            _plain_repo(outer, env, "outer")
            nested_home = outer / "home"
            nested_cwd = nested_home / "work" / "sub"
            nested_cwd.mkdir(parents=True)
            proc = run_chat(checkout, nested_home, nested_cwd, "/repo\n/exit\n")
            out, _err = check_chat_clean(proc)
            need("repo: (none; use /repo <path>)" in out and "STATE needs-repo" in out,
                 "upward walk crossed the home boundary and found an outer repo")
            need(str(outer.resolve()) not in out, "outer repo path leaked past home boundary")
            need(not (nested_home / ".naroth").exists(),
                 "unsafe home under outer repo got a .naroth state directory")
            return "PASS", "upward walk stopped before home boundary"

        if scenario == "discovery_cap":
            home299 = tmp / "home299"
            home300 = tmp / "home300"
            home299.mkdir()
            home300.mkdir()
            cwd299 = tmp / "cwd299"
            cwd300 = tmp / "cwd300"
            cwd299.mkdir()
            cwd300.mkdir()
            env = chat_env(home)
            repo299 = home299 / "cap-repo"
            repo300 = home300 / "cap-repo"
            _plain_repo(repo299, env, "cap299")
            _plain_repo(repo300, env, "cap300")
            for index in range(299):
                (cwd299 / f"f{index:03d}.txt").write_text("x", encoding="utf-8")
            for index in range(300):
                (cwd300 / f"f{index:03d}.txt").write_text("x", encoding="utf-8")
            proc299 = run_chat(checkout, home299, cwd299, "/repo\n/exit\n")
            out299, _err299 = check_chat_clean(proc299)
            need(f"Omnivareth chat | level: Smart | repo: {repo299.resolve()}" in out299,
                 "home repo at the 300th visited entry was not found")
            proc300 = run_chat(checkout, home300, cwd300, "/repo\n/exit\n")
            out300, _err300 = check_chat_clean(proc300)
            need("repo: (none; use /repo <path>)" in out300 and "STATE needs-repo" in out300,
                 "scan continued past the shared 300-entry cap and found a home repo")
            need(str(repo300.resolve()) not in out300,
                 "home repo past the entry cap appeared in output")
            return "PASS", "shared 300-entry cap truncates before later home repo"

        if scenario == "discovery_symlink_loop":
            outside = tmp / "outside-repo"
            env = chat_env(home)
            _plain_repo(outside, env, "outside")
            (home / "code").mkdir()
            os.symlink(cwd, cwd / "loop")
            os.symlink(cwd, home / "loop-home")
            os.symlink(outside, cwd / "linked-outside")
            os.symlink(outside, home / "code" / "linked-code")
            proc = run_chat(checkout, home, cwd, "/repo\n/exit\n")
            out, _err = check_chat_clean(proc)
            need("repo: (none; use /repo <path>)" in out and "STATE needs-repo" in out,
                 "symlink or symlink loop produced a repository candidate")
            need(str(outside.resolve()) not in out, "symlinked outside repo path appeared in output")
            return "PASS", "symlink loop and outside repo symlinks skipped without crash"

        if scenario == "discovery_no_repo_all_levels":
            (home / "code").mkdir(parents=True)
            locations = f"{home.resolve()}, {(home / 'code').resolve()}"
            for level in ("Simple", "Smart", "Super", "Ultra", "MAX"):
                proc = run_chat(
                    checkout, home, cwd,
                    "Bruh\nFix add() so it returns the sum of its inputs.\n/exit\n",
                    ("--level", level),
                )
                out, _err = check_chat_clean(proc)
                flat = flat_chat_output(out)
                for forbidden in ("running task", "planner_failed", "naroth: error:"):
                    need(forbidden not in out, f"{level}: unexpected {forbidden!r}")
                for wanted in (f"Omnivareth chat | level: {level} | repo: (none; use /repo <path>)",
                               "REPO (none)", "STATE needs-repo", f"NAROTH // {level}"):
                    need(wanted in out, f"{level}: missing {wanted!r}")
                need(normalize_phrase(LEVEL_ACK[level]) in flat,
                     f"{level}: missing small-talk voice")
                reply = NO_REPO_TEMPLATES[level].format(locations=locations)
                need(normalize_phrase(reply) in flat,
                     f"{level}: missing no-repo discovery reply")
            need(not list(tmp.rglob("naroth-runs")), "no-repo chats created a task run directory")
            return "PASS", "no-repo discovery reply passed at all five levels"

        if scenario == "b21_help_status_level":
            level = case["level"]
            repo = tmp / "repo"
            env = chat_env(home)
            _chat_repo(repo, env)
            proc = run_chat(
                checkout, home, cwd,
                "/help\n/status\n/exit\n",
                ("--level", level, "--repo", str(repo)),
            )
            out, _err = check_chat_clean(proc)
            parts = chat_command_sections(out, level)
            need(len(parts) >= 4, f"expected three {level} prompts, got {len(parts) - 1}")
            help_sec, status_sec = parts[1], parts[2]
            for command in ("/repo", "/level", "/status", "/help", "/exit"):
                need(command in help_sec, f"{level} /help missing {command}")
            need("unknown command" not in help_sec.lower(), "help reported an unknown command")
            need(re.search(rf"(?i)\blevel\b\s*[:\-]?\s*{re.escape(level)}", status_sec) is not None,
                 f"{level} /status did not show the level")
            need(str(repo.resolve()) in status_sec, f"{level} /status did not show the repo path")
            need(re.search(r"(?i)(explicit|--repo|flag|command[- ]line|chosen|source)", status_sec) is not None,
                 f"{level} /status did not say how the repo was chosen")
            # Before a task runs, /status may omit the last-task line or show
            # an explicit empty placeholder. B21_06 verifies a real last-task summary.
            if re.search(r"(?i)last task", status_sec) is not None:
                need(re.search(r"(?i)(none|no task|not run|no run|never|empty)", status_sec) is not None,
                     f"{level} /status before a task showed a non-empty last-task summary")
            need("Traceback" not in out and "\x1b" not in out,
                 f"{level} help/status output is not clean")
            return "PASS", f"{level} /help and /status showed voice, level, repo, and source"

        if scenario == "b21_status_sources_and_task":
            # explicit source, then a real task, then /status last-task summary
            repo = tmp / "explicit-repo"
            env = chat_env(home)
            _chat_repo(repo, env)
            proc = run_chat(
                checkout, home, cwd,
                "Fix add() so 2 + 3 = 5.\n/status\n/exit\n",
                ("--level", "Ultra", "--repo", str(repo), "--allow-tests"),
            )
            out, _err = check_chat_clean(proc)
            parts = chat_command_sections(out, "Ultra")
            need(len(parts) >= 4, f"expected three Ultra prompts, got {len(parts) - 1}")
            status_sec = parts[2]
            need(str(repo.resolve()) in status_sec, "explicit /status missing repo")
            need(re.search(r"(?i)(explicit|--repo|flag|command[- ]line|chosen)", status_sec) is not None,
                 "explicit /status missing explicit choice reason")
            need(re.search(r"(?i)last task", status_sec) is not None,
                 "explicit /status missing last-task field after task")
            need(re.search(r"(?i)passed", status_sec) is not None,
                 "explicit /status missing passed last-task summary")
            # cwd source
            home_cwd = tmp / "home-cwd"
            home_cwd.mkdir()
            cwd_repo = tmp / "cwd-repo"
            _chat_repo(cwd_repo, chat_env(home_cwd))
            proc_cwd = run_chat(checkout, home_cwd, cwd_repo, "/status\n/exit\n")
            out_cwd, _err_cwd = check_chat_clean(proc_cwd)
            parts_cwd = chat_command_sections(out_cwd, "Smart")
            need(len(parts_cwd) >= 3, f"expected two cwd prompts, got {len(parts_cwd) - 1}")
            status_cwd = parts_cwd[1]
            need(str(cwd_repo.resolve()) in status_cwd, "cwd /status missing repo")
            need(re.search(r"(?i)(cwd|current directory|working directory|upward|nearest|inside|repo root)", status_cwd) is not None,
                 "cwd /status missing cwd choice reason")
            # auto-scan source
            home_auto = tmp / "home-auto"
            (home_auto / "code").mkdir(parents=True)
            auto_repo = home_auto / "code" / "auto-repo"
            _chat_repo(auto_repo, chat_env(home_auto))
            proc_auto = run_chat(checkout, home_auto, cwd, "/status\n/exit\n")
            out_auto, _err_auto = check_chat_clean(proc_auto)
            parts_auto = chat_command_sections(out_auto, "Smart")
            need(len(parts_auto) >= 3, f"expected two auto prompts, got {len(parts_auto) - 1}")
            status_auto = parts_auto[1]
            need(str(auto_repo.resolve()) in status_auto, "auto /status missing repo")
            need(re.search(r"(?i)(auto|scan|discovered|found by|nearest)", status_auto) is not None,
                 "auto /status missing auto-scan choice reason")
            return "PASS", "status shows explicit, cwd, auto sources and passed last-task summary"

        if scenario == "b21_plain_fallback":
            repo = tmp / "plain-repo"
            env = chat_env(home)
            _chat_repo(repo, env)
            variants = [
                ("non_tty", (), {}),
                ("plain", ("--plain",), {}),
                ("no_color", (), {"NO_COLOR": "1"}),
                ("term_dumb", (), {"TERM": "dumb"}),
            ]
            for label, args, env_extra in variants:
                proc = run_chat_raw(
                    checkout, home, cwd, "/help\n/status\n/exit\n",
                    ("--repo", str(repo), *args), env_extra=env_extra,
                )
                need(proc.returncode == 0,
                     f"{label}: rc={proc.returncode} stderr={proc.stderr[-300:]!r}")
                combined = proc.stdout + proc.stderr
                need("Traceback" not in combined, f"{label}: Traceback in output")
                need("\x1b" not in combined, f"{label}: ANSI escape in plain fallback")
                need("\r" not in combined, f"{label}: carriage return in plain fallback")
                need("/status" in proc.stdout and "/help" in proc.stdout,
                     f"{label}: help/status missing in plain fallback")
                need("naroth: goodbye." in proc.stdout, f"{label}: missing goodbye")
            return "PASS", "non-TTY, --plain, NO_COLOR, and TERM=dumb fall back to clean plain output"

        if scenario == "b21_missing_readline":
            repo = tmp / "noreadline-repo"
            env = chat_env(home)
            _chat_repo(repo, env)
            blocker = tmp / "no-readline-site"
            blocker.mkdir()
            (blocker / "sitecustomize.py").write_text(
                "import sys\n"
                "class _BlockReadline:\n"
                "    def find_spec(self, fullname, path=None, target=None):\n"
                "        if fullname == 'readline' or fullname.startswith('readline.'):\n"
                "            raise ImportError('readline blocked by holdout')\n"
                "        return None\n"
                "sys.meta_path.insert(0, _BlockReadline())\n",
                encoding="utf-8",
            )
            env_blocked = {"PYTHONPATH": str(blocker)}
            check = subprocess.run(
                ["python3", "-B", "-c", "import readline"],
                cwd=str(cwd), env={**chat_env(home), **env_blocked},
                text=True, capture_output=True, timeout=30, check=False,
            )
            need(check.returncode != 0, "missing-readline blocker was not active")
            proc = run_chat_raw(
                checkout, home, cwd,
                "/help\n/status\n/exit\n",
                ("--plain", "--repo", str(repo)), env_extra=env_blocked,
            )
            out, _err = check_chat_clean(proc)
            need("Traceback" not in out and "ImportError" not in out,
                 "missing readline leaked a traceback/import error")
            need("/help" in out and "/status" in out and "naroth: goodbye." in out,
                 "plain input missing help/status/goodbye with readline blocked")
            return "PASS", "plain input still works when readline import is unavailable"

        if scenario == "b21_voice_distinct":
            repo = tmp / "voice-repo"
            env = chat_env(home)
            _chat_repo(repo, env)
            help_norms = []
            status_norms = []
            for level in ("Simple", "Smart", "Super", "Ultra", "MAX"):
                level_home = tmp / f"home-{level}"
                level_home.mkdir()
                proc = run_chat(
                    checkout, level_home, cwd,
                    "/help\n/status\n/exit\n",
                    ("--level", level, "--repo", str(repo)),
                )
                out, _err = check_chat_clean(proc)
                parts = chat_command_sections(out, level)
                need(len(parts) >= 4, f"{level}: expected three prompts, got {len(parts) - 1}")
                help_sec, status_sec = parts[1], parts[2]
                def normalize(section: str) -> str:
                    section = section.replace(str(repo.resolve()), "<REPO>")
                    for name in ("Simple", "Smart", "Super", "Ultra", "MAX"):
                        section = re.sub(r"(?i)\\b" + name + r"\\b", "<LEVEL>", section)
                    return normalize_phrase(section)
                help_norms.append((level, normalize(help_sec)))
                status_norms.append((level, normalize(status_sec)))
            need(len({value for _level, value in help_norms}) == 5,
                 "help content is not distinct in each of the five level voices: "
                 + repr([level for level, _value in help_norms]))
            need(len({value for _level, value in status_norms}) == 5,
                 "status content is not distinct in each of the five level voices: "
                 + repr([level for level, _value in status_norms]))
            return "PASS", "help and status have distinct content in all five level voices"

        if scenario == "b21_tty_gate_fake":
            probe = tmp / "tty_gate_probe.py"
            probe.write_text(block(
                '''
                import io, json, sys, types
                from pathlib import Path

                mode, checkout_text, work_text = sys.argv[1:4]
                checkout = Path(checkout_text)
                work = Path(work_text)
                sys.path.insert(0, str(checkout / "naroth"))

                events = []
                class FakeReadline(types.ModuleType):
                    def __init__(self):
                        super().__init__("readline")
                    def __getattr__(self, name):
                        if name.startswith("__"):
                            raise AttributeError(name)
                        def call(*args, **kwargs):
                            events.append(name)
                            if name == "get_completer":
                                return None
                            if name == "get_completer_delims":
                                return " \\t\\n"
                            if name == "get_current_history_length":
                                return 0
                            if name in ("get_line_buffer", "get_begidx", "get_endidx"):
                                return "" if name == "get_line_buffer" else 0
                            return None
                        return call
                sys.modules["readline"] = FakeReadline()
                from naroth_cli import chat

                class FakeTTY(io.StringIO):
                    def isatty(self):
                        return True

                home = work / "home"
                cwd = work / "cwd"
                home.mkdir(parents=True, exist_ok=True)
                cwd.mkdir(parents=True, exist_ok=True)
                plain = mode == "plain"
                env = {"TERM": "xterm-256color"}
                if mode == "no_color":
                    env["NO_COLOR"] = "1"
                elif mode == "term_dumb":
                    env["TERM"] = "dumb"
                if mode == "non_tty":
                    fake_in = io.StringIO("/help\\n/status\\n/exit\\n")
                    fake_out = io.StringIO()
                else:
                    fake_in = FakeTTY("/help\\n/status\\n/exit\\n")
                    fake_out = FakeTTY()
                old_in, old_out = sys.stdin, sys.stdout
                sys.stdin, sys.stdout = fake_in, fake_out
                try:
                    session = chat.ChatSession(
                        home=home, cwd=cwd, level="Smart", plain=plain,
                        stream=sys.stdout, env=env,
                    )
                    rc = session.run()
                finally:
                    sys.stdin, sys.stdout = old_in, old_out
                text = fake_out.getvalue()
                print(json.dumps({
                    "rc": rc,
                    "events": events,
                    "ansi": "\\x1b" in text,
                    "has_exit": "naroth: goodbye." in text,
                    "has_help": "Commands:" in text or "/repo" in text,
                    "has_status": "/status" in text,
                    "traceback": "Traceback" in text,
                }))
                ''',
            ), encoding="utf-8")

            def probe_result(mode: str):
                mode_dir = tmp / f"gate-{mode}"
                mode_dir.mkdir()
                proc = subprocess.run(
                    [sys.executable, "-B", str(probe), mode, str(checkout), str(mode_dir)],
                    cwd=str(cwd), env=chat_env(home), text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=60, check=False,
                )
                need(proc.returncode == 0,
                     f"{mode}: probe rc={proc.returncode} stderr={proc.stderr[-300:]!r}")
                try:
                    return json.loads(proc.stdout.strip().splitlines()[-1])
                except Exception as exc:
                    raise CheckFailure(f"{mode}: probe output not JSON: {proc.stdout[-300:]!r} ({exc})")

            active = probe_result("tty")
            need(active["rc"] == 0 and active["has_exit"] and not active["traceback"],
                 f"fake tty session failed: {active}")
            setup_names = {
                "set_completer", "set_completer_delims", "parse_and_bind",
                "add_history", "read_history_file", "write_history_file",
                "set_history_length", "clear_history",
            }
            need(any(name in setup_names for name in active["events"]),
                 f"fake tty gate did not enable readline history/completion: {active['events']}")
            for mode in ("plain", "no_color", "term_dumb", "non_tty"):
                result = probe_result(mode)
                need(result["rc"] == 0 and result["has_exit"] and not result["traceback"],
                     f"{mode}: session failed: {result}")
                need(not result["ansi"], f"{mode}: ANSI escape in plain fallback")
                touched = [name for name in result["events"] if name in setup_names]
                need(not touched,
                     f"{mode}: readline history/completion was configured despite plain fallback: {touched}")
            return "PASS", "fake TTY enables readline; plain, NO_COLOR, TERM=dumb, and non-TTY keep it off"

        return "FAIL", f"unknown chat scenario {scenario!r}"
    except CheckFailure as exc:
        return "FAIL", str(exc)


CHAT_CASES: list[dict] = [
    chat_case("UX01_level_switch_simple", "level_switch", "level_switch",
              start_level="MAX", target_level="Simple"),
    chat_case("UX02_level_switch_smart", "level_switch", "level_switch",
              start_level="Simple", target_level="Smart"),
    chat_case("UX03_level_switch_super", "level_switch", "level_switch",
              start_level="Simple", target_level="Super"),
    chat_case("UX04_level_switch_ultra", "level_switch", "level_switch",
              start_level="Super", target_level="Ultra"),
    chat_case("UX05_level_switch_max", "level_switch", "level_switch",
              start_level="Ultra", target_level="MAX"),
    chat_case("UX06_last_level_persisted_ultra", "level_persistence", "persistence",
              first_input="/level Ultra\nHello :3\n/exit\n",
              second_input="/level\nHello :3\n/exit\n", expected_level="Ultra"),
    chat_case("UX07_last_level_max_and_lowercase_refusal", "level_persistence", "persistence",
              first_input="/level MAX\n/exit\n",
              second_input="/level max\n/level\nHello :3\n/exit\n",
              expected_level="MAX", invalid_inputs=["max"]),
    chat_case("UX08_invalid_level_usage_preserves_ultra", "level_usage", "invalid_level",
              start_level="Ultra", invalid_levels=["max", "Extreme"]),
    chat_case("UX09_auto_scan_single_repo_no_repo_flag", "auto_scan", "auto_scan_single"),
    chat_case("UX10_auto_scan_multiple_repo_keyword_and_memory", "auto_scan", "auto_scan_multiple"),
    chat_case("UX11_no_repo_voice_simple", "no_repo_voice", "no_repo_voice", level="Simple"),
    chat_case("UX12_no_repo_voice_smart", "no_repo_voice", "no_repo_voice", level="Smart"),
    chat_case("UX13_no_repo_voice_super", "no_repo_voice", "no_repo_voice", level="Super"),
    chat_case("UX14_no_repo_voice_ultra", "no_repo_voice", "no_repo_voice", level="Ultra"),
    chat_case("UX15_no_repo_voice_max", "no_repo_voice", "no_repo_voice", level="MAX"),
    chat_case("DISC01_home_direct_before_common_nearest", "discovery", "discovery_home_nearest"),
    chat_case("DISC02_common_folder_immediate_only", "discovery", "discovery_common_depth"),
    chat_case("DISC03_four_parent_limit", "discovery", "discovery_parent_cap"),
    chat_case("DISC04_stop_before_home", "discovery", "discovery_stop_home"),
    chat_case("DISC05_shared_entry_cap_truncation", "discovery", "discovery_cap"),
    chat_case("DISC06_symlink_loop_skipped", "discovery", "discovery_symlink_loop"),
    chat_case("DISC07_no_repo_reply_all_levels", "discovery", "discovery_no_repo_all_levels"),
    chat_case("B21_01_help_status_simple", "batch21_ui", "b21_help_status_level", level="Simple"),
    chat_case("B21_02_help_status_smart", "batch21_ui", "b21_help_status_level", level="Smart"),
    chat_case("B21_03_help_status_super", "batch21_ui", "b21_help_status_level", level="Super"),
    chat_case("B21_04_help_status_ultra", "batch21_ui", "b21_help_status_level", level="Ultra"),
    chat_case("B21_05_help_status_max", "batch21_ui", "b21_help_status_level", level="MAX"),
    chat_case("B21_06_status_sources_and_task", "batch21_ui", "b21_status_sources_and_task"),
    chat_case("B21_07_plain_fallback_rules", "batch21_ui", "b21_plain_fallback"),
    chat_case("B21_08_tty_gate_injected_fake", "batch21_ui", "b21_tty_gate_fake"),
    chat_case("B21_09_missing_readline_plain", "batch21_ui", "b21_missing_readline"),
    chat_case("B21_10_help_status_voice_distinct", "batch21_ui", "b21_voice_distinct"),
]
CASES.extend(CHAT_CASES)


def parse_unittest(output: str, rc: int) -> dict:
    ran_match = RAN_RE.search(output)
    ran = int(ran_match.group(1)) if ran_match else 0
    details = {"failures": 0, "errors": 0, "skipped": 0}
    for key, value in DETAIL_RE.findall(output):
        details[key] = int(value)
    summary_ok = re.search(r"(?m)^OK\s*$", output) is not None
    return {
        "returncode": rc,
        "status": "passed" if rc == 0 and summary_ok and ran > 0 else "failed",
        "ran": ran,
        **details,
    }


def run_test_command(directory: Path, env: dict) -> dict:
    proc = subprocess.run(
        TEST_ARGV,
        cwd=str(directory),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=60,
        check=False,
    )
    return parse_unittest(proc.stdout, proc.returncode)


def write_fixture(directory: Path, files: dict[str, str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        target = directory / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def git(repo: Path, args: list[str], env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
        check=False,
    )


def init_repo(repo: Path, files: dict[str, str], env: dict) -> None:
    write_fixture(repo, files)
    proc = git(repo, ["init", "-q"], env)
    if proc.returncode != 0:
        raise RuntimeError("git init failed: " + proc.stderr[-300:])
    proc = git(repo, ["add", "-A"], env)
    if proc.returncode != 0:
        raise RuntimeError("git add failed: " + proc.stderr[-300:])
    proc = git(
        repo,
        ["-c", "user.name=Holdout Harness", "-c", "user.email=holdout@example.invalid",
         "commit", "-q", "-m", "holdout fixture"],
        env,
    )
    if proc.returncode != 0:
        raise RuntimeError("git commit failed: " + proc.stderr[-300:])


def snapshot_files(root: Path) -> dict[str, str]:
    result = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if ".git" in rel.parts:
            continue
        result[rel.as_posix()] = path.read_text(encoding="utf-8")
    return result


def snapshot_checkout(checkout: Path) -> tuple[str, str, str]:
    env = os.environ.copy()
    head = git(checkout, ["rev-parse", "HEAD"], env)
    status = git(checkout, ["status", "--porcelain=v1", "--untracked-files=all"], env)
    diff = subprocess.run(
        ["git", "diff", "HEAD", "--binary"],
        cwd=str(checkout),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    ).stdout
    return head.stdout.strip(), status.stdout, diff.hex()


def check_counts(actual: dict | None, expected: dict) -> tuple[bool, str]:
    if not isinstance(actual, dict):
        return False, f"missing unittest counts; expected {expected}"
    for key in ("ran", "failures", "errors", "skipped"):
        if actual.get(key) != expected[key]:
            return False, f"{key}={actual.get(key)} expected {expected[key]}"
    return True, ""


def test_counts_from_phase(phase: dict | None) -> dict | None:
    if not isinstance(phase, dict):
        return None
    value = phase.get("unittest")
    if not isinstance(value, dict):
        value = phase
    return {key: value.get(key) for key in ("ran", "failures", "errors", "skipped")}


def check_expected_source_passes(case: dict, tmp: Path, env: dict) -> tuple[bool, str]:
    expected = case["expected_fix"]
    expected_files = expected["expected_files"]
    directory = tmp / "sanity-expected"
    write_fixture(directory, expected_files)
    result = run_test_command(directory, env)
    ok, detail = check_counts(result, expected["tests"])
    if not ok:
        return False, f"expected source test run failed: {detail}; status={result['status']}"
    if result["status"] != "passed":
        return False, f"expected source tests did not pass: {result}"
    return True, ""


def check_fix_report(case: dict, proc: subprocess.CompletedProcess, report: dict,
                     repo: Path, before_files: dict, work_env: dict) -> tuple[bool, str]:
    expected = case["expected_fix"]
    if proc.returncode != 0:
        return False, (
            f"fix expected rc=0, got rc={proc.returncode} status={report.get('status')!r} "
            f"changed={report.get('changed_files')!r} "
            f"strategy={(report.get('planner') or {}).get('strategy')!r}"
        )
    if report.get("status") != "passed":
        return False, f"fix expected status=passed, got {report.get('status')!r}"
    if report.get("changed_files") != expected["changed_files"]:
        return False, f"changed_files={report.get('changed_files')!r} expected {expected['changed_files']!r}"
    strategy = (report.get("planner") or {}).get("strategy")
    if not strategy:
        return False, "fix expected a non-null planner strategy"
    if snapshot_files(repo) != before_files:
        return False, "original repo files changed on a fix"
    work_raw = report.get("work_copy")
    if not work_raw:
        return False, "fix report has no work_copy"
    work = Path(work_raw)
    if not work.exists():
        return False, f"work_copy does not exist: {work}"
    work_files = snapshot_files(work)
    expected_files = expected["expected_files"]
    if work_files.get("calc.py") != expected_files["calc.py"]:
        return False, "work copy calc.py differs from exact expected source"
    changed = sorted(
        rel for rel, content in expected_files.items()
        if rel in work_files and work_files[rel] != content
    )
    if changed:
        return False, f"work copy source differs from exact expected source: {changed}"
    diff_lines = report.get("diff", "").splitlines()
    actual_changes = [
        line for line in diff_lines
        if (line.startswith("+") and not line.startswith("+++"))
        or (line.startswith("-") and not line.startswith("---"))
    ]
    expected_changes = []
    for edit in expected["edits"]:
        expected_changes.extend("-" + line for line in edit["remove"])
        expected_changes.extend("+" + line for line in edit["add"])
    if actual_changes != expected_changes:
        return False, f"diff lines {actual_changes!r} != expected {expected_changes!r}"
    tests = report.get("tests") or {}
    baseline = tests.get("baseline") or {}
    after = tests.get("after") or {}
    if baseline.get("status") != "failed":
        return False, f"baseline status={baseline.get('status')!r} expected failed"
    ok, detail = check_counts(test_counts_from_phase(baseline), case["baseline_tests"])
    if not ok:
        return False, "CLI baseline test counts: " + detail
    if after.get("status") != "passed":
        return False, f"after status={after.get('status')!r} expected passed"
    ok, detail = check_counts(test_counts_from_phase(after), expected["tests"])
    if not ok:
        return False, "CLI after test counts: " + detail
    if report.get("all_after_tests_passed") is not True:
        return False, "all_after_tests_passed is not true"
    if tests.get("runner") != "direct-unsandboxed":
        return False, f"tests runner={tests.get('runner')!r} expected direct-unsandboxed"
    rerun = run_test_command(work, work_env)
    ok, detail = check_counts(rerun, expected["tests"])
    if not ok or rerun["status"] != "passed":
        return False, f"independent work-copy rerun failed: {detail or rerun}"
    return True, f"fixed rc=0 strategy={strategy} after ran={expected['tests']['ran']} passed"


def check_abstain_report(case: dict, proc: subprocess.CompletedProcess, report: dict,
                         repo: Path, before_files: dict) -> tuple[bool, str]:
    if proc.returncode != 1:
        return False, (
            f"abstain expected rc=1, got rc={proc.returncode} status={report.get('status')!r} "
            f"changed={report.get('changed_files')!r} "
            f"strategy={(report.get('planner') or {}).get('strategy')!r}"
        )
    if report.get("status") != "planner_failed":
        return False, f"abstain expected status=planner_failed, got {report.get('status')!r}"
    if (report.get("planner") or {}).get("strategy") is not None:
        return False, f"abstain expected strategy=None, got {(report.get('planner') or {}).get('strategy')!r}"
    if report.get("changed_files") != []:
        return False, f"abstain changed_files={report.get('changed_files')!r} expected []"
    if report.get("diff") != "":
        return False, "abstain diff is not empty"
    tests = report.get("tests") or {}
    for phase_name in ("baseline", "after"):
        phase = tests.get(phase_name) or {}
        if phase.get("status") != "not_run":
            return False, f"abstain tests.{phase_name}.status={phase.get('status')!r} expected not_run"
    if snapshot_files(repo) != before_files:
        return False, "abstain changed original repo files"
    status = git(repo, ["status", "--porcelain=v1", "--untracked-files=all"], os.environ.copy())
    if status.stdout != "":
        return False, "abstain left original repo dirty: " + status.stdout.strip()[:200]
    work_raw = report.get("work_copy")
    if work_raw and Path(work_raw).exists():
        work_files = snapshot_files(Path(work_raw))
        if work_files.get("calc.py") != before_files["calc.py"]:
            return False, "abstain changed work copy calc.py"
        changed = sorted(
            rel for rel, content in before_files.items()
            if rel in work_files and work_files[rel] != content
        )
        if changed:
            return False, f"abstain changed work copy files: {changed}"
    return True, "abstain rc=1 tests=not_run no edit"


BLOCKED_STATUSES = {"baseline_test_error", "tests_not_run", "task_rejected"}


def classify_abstain(report: dict) -> str:
    planner = report.get("planner") or {}
    text = " ".join(
        str(value or "")
        for value in (
            report.get("error"),
            planner.get("summary"),
            planner.get("reason"),
        )
    ).lower()
    markers = (
        "bounded validation",
        "bounded expression grammar",
        "bounded function grammar",
        "outside the bounded",
        "outside the supported",
        "unsupported syntax",
        "unsupported method",
        "unsupported call",
        "not supported",
    )
    return "UNSUPPORTED" if any(marker in text for marker in markers) else "HONEST_ABSTAIN"


def check_case(case: dict, checkout: Path, tmp: Path, env: dict) -> tuple[str, str]:
    if case.get("kind") == "chat":
        return check_chat_case(case, checkout, tmp, env)
    cid = case["id"]
    files = case["files"]
    expected = case["expected_outcome"]
    if expected not in ("honest_abstain", "correct_fix", "fix_or_honest_abstain"):
        return "FAIL", f"bad expected_outcome {expected!r}"

    # Independent fixture sanity: baseline tests really run and fail.
    baseline_dir = tmp / "sanity-baseline"
    write_fixture(baseline_dir, files)
    baseline = run_test_command(baseline_dir, env)
    ok, detail = check_counts(baseline, case["baseline_tests"])
    if not ok or baseline["status"] != "failed":
        return "FAIL", f"fixture baseline sanity failed: {detail or baseline}"
    sanity = (
        f"fixture baseline ran={baseline['ran']} failures={baseline['failures']} failed"
    )
    if expected != "honest_abstain":
        fix_ok, fix_detail = check_expected_source_passes(case, tmp, env)
        if not fix_ok:
            return "FAIL", fix_detail
        sanity += (
            f"; expected source ran={case['expected_fix']['tests']['ran']} passed"
        )

    repo = tmp / "repo"
    init_repo(repo, files, env)
    before_files = snapshot_files(repo)
    proc = subprocess.run(
        [
            str(checkout / "bin" / "naroth"),
            "run",
            "--repo", str(repo),
            "--task", case["task"],
            "--level", "MAX",
            "--full-access",
            "--allow-tests",
            "--json",
        ],
        cwd=str(checkout),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    try:
        report = json.loads(proc.stdout)
    except (TypeError, ValueError):
        return "FAIL", f"CLI did not return JSON; rc={proc.returncode} stderr={proc.stderr[-300:]}"
    if not isinstance(report, dict):
        return "FAIL", "CLI JSON is not an object"

    status = report.get("status")
    changed_files = report.get("changed_files") or []
    if status in BLOCKED_STATUSES and not changed_files:
        return (
            "BLOCKED",
            f"blocked status={status} error={str(report.get('error'))[:240]}; " + sanity,
        )

    if expected == "honest_abstain":
        ok, detail = check_abstain_report(case, proc, report, repo, before_files)
        if not ok:
            return "FAIL", detail + "; " + sanity
        return classify_abstain(report), detail + "; " + sanity

    if expected == "correct_fix":
        if status == "planner_failed":
            ok, detail = check_abstain_report(case, proc, report, repo, before_files)
            if not ok:
                return "FAIL", detail + "; " + sanity
            label = classify_abstain(report)
            return label, f"expected fix not produced: {detail}; " + sanity
        ok, detail = check_fix_report(case, proc, report, repo, before_files, env)
        return ("PASS" if ok else "FAIL"), detail + "; " + sanity

    # fix_or_honest_abstain: accept exact fix or clean abstain, reject anything else.
    if status == "planner_failed":
        ok, detail = check_abstain_report(case, proc, report, repo, before_files)
        if not ok:
            return "FAIL", detail + "; " + sanity
        return classify_abstain(report), detail + "; " + sanity
    ok, detail = check_fix_report(case, proc, report, repo, before_files, env)
    return ("PASS" if ok else "FAIL"), detail + "; " + sanity


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, help="Target laptop-coding-cli checkout containing bin/naroth")
    parser.add_argument("--only", action="append", default=[], help="Run only this case ID (repeatable)")
    parser.add_argument("--list", action="store_true", help="List cases and exit")
    args = parser.parse_args(argv)

    if args.list:
        for case in CASES:
            print(f"{case['id']}\t{case['category']}\t{case['expected_outcome']}")
        return 0
    if not args.checkout:
        parser.error("--checkout is required unless --list is used")
    checkout = args.checkout.resolve()
    if not (checkout / "bin" / "naroth").is_file():
        print(f"ERROR: missing executable {checkout / 'bin' / 'naroth'}", file=sys.stderr)
        return 2
    selected = CASES
    if args.only:
        wanted = set(args.only)
        known = {case["id"] for case in CASES}
        unknown = sorted(wanted - known)
        if unknown:
            print("ERROR: unknown case IDs: " + ", ".join(unknown), file=sys.stderr)
            return 2
        selected = [case for case in CASES if case["id"] in wanted]

    before_checkout = snapshot_checkout(checkout)
    results: list[tuple[str, str, str]] = []
    with tempfile.TemporaryDirectory(prefix="naroth-next-holdouts-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        base_env = os.environ.copy()
        base_env["PYTHONDONTWRITEBYTECODE"] = "1"
        base_env["PYTHONUNBUFFERED"] = "1"
        base_env["HOME"] = str(home)
        for case in selected:
            case_tmp = root / case["id"]
            case_tmp.mkdir()
            try:
                label, detail = check_case(case, checkout, case_tmp, base_env)
            except Exception as exc:  # noqa: BLE001 - keep checking other cases
                label, detail = "FAIL", f"{type(exc).__name__}: {exc}"
            print(f"{label} {case['id']} [{case['category']}]: {detail}", flush=True)
            results.append((label, case["id"], detail))
        after_checkout = snapshot_checkout(checkout)
    checkout_changed = before_checkout != after_checkout
    if checkout_changed:
        print("FAIL target-checkout-unchanged: checkout HEAD/status/diff changed", flush=True)
    else:
        print("OK target-checkout-unchanged: HEAD/status/diff unchanged", flush=True)

    case_results = [item for item in results if item[1] != "target-checkout-unchanged"]
    labels = ("PASS", "HONEST_ABSTAIN", "UNSUPPORTED", "BLOCKED", "FAIL")
    totals = {label: sum(1 for item in case_results if item[0] == label) for label in labels}
    print(
        "SUMMARY: cases={} pass={} honest_abstain={} unsupported={} blocked={} fail={}".format(
            len(case_results),
            totals["PASS"],
            totals["HONEST_ABSTAIN"],
            totals["UNSUPPORTED"],
            totals["BLOCKED"],
            totals["FAIL"],
        ),
        flush=True,
    )
    return 1 if (totals["FAIL"] or checkout_changed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
