#!/usr/bin/env python3
"""Independent holdout for extended missing-return repair and discovery filter.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_missing_return_holdout.py --checkout <path>

The checks use fresh examples and disposable Git toy repositories. They cover
fallthrough returns, one wrong branch return, loop-return placement, one-yield
conversion, refusal guards, and discovery that keeps boolean-operator defects
as boolean-operator defects instead of missing-return.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

CONFIG = {"test": ["python3", "-m", "unittest", "-q"],
          "docker_image": "naroth-test-image-not-present:0"}
STRATEGY = "missing-return"
REFUSAL = "missing-return-refused"


def load_modules(checkout: Path):
    sys.path.insert(0, str((checkout / "naroth").resolve()))
    from naroth_cli import native_planner, repo as repo_mod, selfdev
    return native_planner, repo_mod, selfdev


def make_repo(repo_mod, root: Path, calc: str, test_body: str) -> Path:
    repo = root / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text(calc, encoding="utf-8")
    test = (
        "import unittest\nfrom calc import *\n\nclass T(unittest.TestCase):\n"
        "    def test_case(self):\n"
        + "".join("        " + line + "\n" for line in test_body.splitlines())
    )
    (repo / "test_calc.py").write_text(test, encoding="utf-8")
    (repo / ".naroth.json").write_text(json.dumps(CONFIG) + "\n", encoding="utf-8")
    repo_mod.git(repo, "init")
    repo_mod.git(repo, "add", ".")
    repo_mod.git(repo, "-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                 "commit", "-m", "initial fixture")
    return repo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    native_planner, repo_mod, selfdev = load_modules(checkout)
    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    with tempfile.TemporaryDirectory(prefix="selfdev-missing-return-holdout-") as temp:
        base = Path(temp)
        counter = [0]

        def sub(name):
            counter[0] += 1
            root = base / f"{counter[0]:02d}-{name}"
            root.mkdir()
            return root

        def try_plan(repo, tasks):
            attempts = []
            for task in tasks:
                result = native_planner.plan(repo, task, test_command=CONFIG["test"])
                evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
                attempts.append((task, result.get("status"), result.get("strategy"),
                                 evidence.get("refusal_kind"), result.get("summary")))
                if result.get("status") == "planned" and result.get("strategy") == STRATEGY:
                    return result, attempts
                if result.get("status") == "unsupported" and evidence.get("refusal_kind") == REFUSAL:
                    return result, attempts
            return None, attempts

        def discovered_tasks(repo, function):
            tasks = []
            try:
                found = native_planner.discover(repo, test_command=CONFIG["test"])
                for defect in found.get("defects") or []:
                    if defect.get("function") == function and isinstance(defect.get("task"), str):
                        tasks.append(defect["task"])
            except Exception:
                pass
            return tasks

        def positive(name, calc, test_body, tasks, expected_source, function):
            repo = make_repo(repo_mod, sub(name), calc, test_body)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            candidates = tasks + discovered_tasks(repo, function)
            result, attempts = try_plan(repo, candidates)
            if result is None:
                check(f"{name}_planned", False,
                      f"no {STRATEGY} response; attempts={attempts[:5]!r}")
                return
            edits = (result.get("plan") or {}).get("edits") or []
            edit = edits[0] if edits else {}
            got = str(edit.get("new") or "")
            evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
            planned_ok = (
                result.get("status") == "planned"
                and result.get("strategy") == STRATEGY
                and edit.get("path") == "calc.py"
                and got.rstrip("\n") == expected_source.rstrip("\n")
                and (repo / "calc.py").read_text(encoding="utf-8") == before
            )
            check(f"{name}_planned", planned_ok,
                  f"status={result.get('status')} strategy={result.get('strategy')} "
                  f"edit={edit!r} evidence={evidence!r} summary={result.get('summary')!r}")
            if not planned_ok:
                return
            summary = selfdev.run_selfdev(repo, level="MAX", full_access=True)
            receipt_kinds = [r.get("evidence_kind") for r in summary.get("receipts", [])]
            check(
                f"{name}_selfdev_fixed_verified",
                summary.get("status") == "ok"
                and summary.get("discovered") == 1
                and summary.get("attempted") == 1
                and summary.get("fixed_verified") == 1
                and summary.get("honest_abstain") == 0
                and summary.get("wrong_edits") == 0
                and summary.get("not_reproduced") == 0
                and summary.get("original_unchanged") is True
                and "missing-return" in receipt_kinds,
                f"summary={summary!r} receipt_kinds={receipt_kinds}",
            )

        def refusal(name, calc, test_body, tasks):
            repo = make_repo(repo_mod, sub(name), calc, test_body)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            candidates = tasks + discovered_tasks(repo, "f")
            result, attempts = try_plan(repo, candidates)
            if result is None:
                check(f"{name}_refused_and_abstain", False,
                      f"no {STRATEGY} or {REFUSAL} response; attempts={attempts[:5]!r}")
                return
            evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
            kind = evidence.get("refusal_kind")
            classifications = []
            for baseline in ("passed", "failed"):
                report = {
                    "status": "planner_failed",
                    "planner": {"evidence": evidence},
                    "tests": {"baseline": {"status": baseline}, "after": {"status": baseline}},
                    "changed_files": [],
                }
                classifications.append(selfdev._classify(
                    report, original_unchanged=True, work_branch_ok=True))
            ok = (
                result.get("status") == "unsupported"
                and result.get("plan") is None
                and kind == REFUSAL
                and str(result.get("summary") or "").startswith(
                    "Naroth native planner cannot plan this task yet:")
                and classifications == ["honest_abstain", "honest_abstain"]
                and (repo / "calc.py").read_text(encoding="utf-8") == before
            )
            check(f"{name}_refused_and_abstain", ok,
                  f"status={result.get('status')} kind={kind} plan={result.get('plan')!r} "
                  f"summary={result.get('summary')!r} classifications={classifications}")

        positive(
            "fallthrough_if",
            'def sign(n):\n    if n > 0:\n        return "pos"\n',
            'self.assertEqual(sign(1), "pos")\n'
            'self.assertEqual(sign(0), "zero")\n'
            'self.assertEqual(sign(-1), "zero")',
            [
                'Add a missing return to sign(n) that returns "zero".',
                'Fix the missing return in sign() so tests pass.',
                'Fix the missing return in sign().',
                'Add a return to sign() that returns "zero".',
                'Restore the return in sign().',
            ],
            "def sign(n):\n    if n > 0:\n        return \"pos\"\n    return 'zero'",
            "sign",
        )
        positive(
            "one_wrong_branch_return",
            'def label(flag):\n    if flag:\n        return "yes"\n    return "yes"\n',
            'self.assertEqual(label(True), "yes")\n'
            'self.assertEqual(label(False), "no")',
            [
                "Fix the wrong return in label() so tests pass.",
                "Fix the wrong return in label().",
                "Fix the missing return in label().",
                'Add a missing return to label(flag) that returns "no".',
            ],
            "def label(flag):\n    if flag:\n        return \"yes\"\n    return 'no'",
            "label",
        )
        positive(
            "loop_return_placement",
            'def total(items):\n'
            '    total = 0\n'
            '    for item in items:\n'
            '        total += item\n'
            '        return total\n',
            'self.assertEqual(total([1, 2, 3]), 6)\n'
            'self.assertEqual(total([]), 0)',
            [
                'Fix the missing return in total() so tests pass.',
                'Fix the missing return in total().',
                'Move the return after the loop in total().',
            ],
            'def total(items):\n'
            '    total = 0\n'
            '    for item in items:\n'
            '        total += item\n'
            '    return total',
            "total",
        )
        positive(
            "loop_fallthrough",
            'def total(items):\n'
            '    total = 0\n'
            '    for item in items:\n'
            '        total += item\n',
            'self.assertEqual(total([1, 2, 3]), 6)\n'
            'self.assertEqual(total([]), 0)',
            [
                'Fix the missing return in total() so tests pass.',
                'Fix the missing return in total().',
                'Add a missing return to total(items) that returns total.',
            ],
            'def total(items):\n'
            '    total = 0\n'
            '    for item in items:\n'
            '        total += item\n'
            '    return total',
            "total",
        )
        positive(
            "one_yield_conversion",
            'def value(x):\n    yield x + 1\n',
            'self.assertEqual(value(2), 3)\n'
            'self.assertEqual(value(0), 1)',
            [
                'Fix the missing return in value().',
                'Add a missing return to value(x) that returns x + 1.',
                'Convert the yield in value() to a return.',
                'Fix value() so it returns x + 1.',
            ],
            'def value(x):\n    return x + 1',
            "value",
        )

        refusal(
            "fallthrough_one_example_refused",
            'def sign(n):\n    if n > 0:\n        return "pos"\n',
            'self.assertEqual(sign(0), "zero")',
            ['Fix the missing return in sign().', 'Add a missing return to sign(n) that returns "zero".'],
        )
        refusal(
            "fallthrough_conflicting_examples_refused",
            'def sign(n):\n    if n > 0:\n        return "pos"\n',
            'self.assertEqual(sign(0), "zero")\n'
            'self.assertEqual(sign(-1), "neg")',
            ['Fix the missing return in sign().'],
        )
        refusal(
            "two_yields_refused",
            'def pair(x):\n    yield x\n    yield x + 1\n',
            'self.assertEqual(list(pair(1)), [1, 2])',
            ['Fix the missing return in pair().', 'Convert the yields in pair() to a return.'],
        )
        refusal(
            "yield_from_refused",
            'def f(items):\n    yield from items\n',
            'self.assertEqual(list(f([1, 2])), [1, 2])',
            ['Fix the missing return in f().'],
        )
        refusal(
            "unsafe_yield_call_refused",
            'def touch(x):\n    return x\n\ndef f(x):\n    yield touch(x)\n',
            'self.assertEqual(list(f(2)), [2])',
            ['Fix the missing return in f().'],
        )
        refusal(
            "two_wrong_branches_refused",
            'def f(flag):\n    if flag:\n        return "a"\n    return "b"\n',
            'self.assertEqual(f(True), "yes")\n'
            'self.assertEqual(f(False), "no")',
            ['Fix the wrong return in f().', 'Fix the missing return in f().'],
        )
        refusal(
            "caller_ignores_result_refused",
            'def f(x):\n    if x < 0:\n        return 0\n    x + 1\n',
            'f(-1)\nf(2)',
            ['Fix the missing return in f() so tests pass.'],
        )
        refusal(
            "exception_behavior_refused",
            'def f(x):\n    if x < 0:\n        raise ValueError("neg")\n    x + 1\n',
            'with self.assertRaises(ValueError):\n    f(-1)\n'
            'self.assertEqual(f(2), 3)',
            ['Fix the missing return in f() so tests pass.'],
        )
        refusal(
            "decorated_function_refused",
            'def deco(fn):\n    return fn\n@deco\ndef f(x):\n    x + 1\n',
            'self.assertEqual(f(2), 3)',
            ['Fix the missing return in f() so tests pass.'],
        )
        refusal(
            "async_function_refused",
            'async def f(x):\n    pass\n',
            'self.assertEqual(1, 1)',
            ['Fix the missing return in f() so tests pass.'],
        )
        refusal(
            "unclear_intent_refused",
            'def f(x):\n    if x < 0:\n        return 0\n    return x\n',
            'self.assertEqual(f(1), 2)\nself.assertEqual(f(1), 3)',
            ['Fix the missing return in f() so tests pass.'],
        )

        # Boolean discovery filter: boolean-operator defects must not be
        # reported or planned as missing-return.
        repo = make_repo(
            repo_mod, sub("boolean_discovery_filter"),
            'def sign(n):\n'
            '    if n < 0:\n'
            '        return -1\n'
            '    n\n\n'
            'def guard(a, b):\n'
            '    if a or b:\n'
            '        return True\n'
            '    return False\n',
            'self.assertEqual(sign(-1), -1)\n'
            'self.assertEqual(sign(0), 0)\n'
            'self.assertEqual(sign(2), 2)\n'
            'self.assertTrue(guard(True, True))\n'
            'self.assertFalse(guard(True, False))\n'
            'self.assertFalse(guard(False, True))\n'
            'self.assertFalse(guard(False, False))',
        )
        found = native_planner.discover(repo, test_command=CONFIG["test"])
        by_function = {}
        for defect in found.get("defects") or []:
            by_function.setdefault(defect.get("function"), []).append(defect)
        sign_defect = (by_function.get("sign") or [{}])[0]
        guard_defect = (by_function.get("guard") or [{}])[0]
        check(
            "boolean_discovery_filter_keeps_boolean_operator",
            sign_defect.get("evidence_kind") == "missing-return"
            and guard_defect.get("evidence_kind") == "boolean-operator"
            and guard_defect.get("refusal_kind") is None
            and "boolean" in str(guard_defect.get("task", "")).lower(),
            f"sign={sign_defect!r} guard={guard_defect!r} found={found!r}",
        )
        guard_plan = native_planner.plan(
            repo, guard_defect.get("task") or "Fix the boolean operator in guard() from or to and.",
            test_command=CONFIG["test"],
        )
        guard_edits = (guard_plan.get("plan") or {}).get("edits") or []
        check(
            "boolean_discovery_filter_plans_boolean_operator",
            guard_plan.get("status") == "planned"
            and guard_plan.get("strategy") == "boolean-operator"
            and bool(guard_edits)
            and "if a and b:" in str(guard_edits[0].get("new", "")),
            f"guard_plan={guard_plan!r}",
        )

        repo2 = make_repo(
            repo_mod, sub("boolean_assert_discovery_filter"),
            'def guard(a, b):\n'
            '    assert a or b\n',
            'guard(True, True)\n'
            'with self.assertRaises(AssertionError):\n'
            '    guard(True, False)\n'
            'with self.assertRaises(AssertionError):\n'
            '    guard(False, True)\n'
            'with self.assertRaises(AssertionError):\n'
            '    guard(False, False)',
        )
        found2 = native_planner.discover(repo2, test_command=CONFIG["test"])
        kinds2 = [(d.get("function"), d.get("evidence_kind"), d.get("refusal_kind"))
                  for d in found2.get("defects") or []]
        check(
            "boolean_discovery_filter_assert_shape",
            ("guard", "boolean-operator", None) in kinds2
            and not any(k == "missing-return" for _f, k, _r in kinds2),
            f"defects={kinds2!r} found={found2!r}",
        )
        assert_task = next(
            (d.get("task") for d in found2.get("defects") or []
             if d.get("function") == "guard" and d.get("evidence_kind") == "boolean-operator"),
            "Fix the boolean operator in guard() from or to and.",
        )
        assert_plan = native_planner.plan(repo2, assert_task, test_command=CONFIG["test"])
        assert_edits = (assert_plan.get("plan") or {}).get("edits") or []
        check(
            "boolean_discovery_filter_assert_plans_boolean_operator",
            assert_plan.get("status") == "planned"
            and assert_plan.get("strategy") == "boolean-operator"
            and bool(assert_edits)
            and "assert a and b" in str(assert_edits[0].get("new", "")),
            f"assert_plan={assert_plan!r}",
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
