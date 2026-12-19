#!/usr/bin/env python3
"""Hidden holdout checks for Worker 9 comparison-boundary repair.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_comparison_boundary_holdout.py --checkout <path>

The checks create disposable toy repositories. They never edit the checkout.
They test adjacent integer boundary repairs, preservation of surrounding code,
honest refusals for unsupported shapes, and selfdev classification.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import sys
import tempfile
from pathlib import Path

CONFIG = {
    "test": ["python3", "-m", "unittest", "-q"],
    "docker_image": "naroth-test-image-not-present:0",
}


def load_modules(checkout: Path):
    naroth = (checkout / "naroth").resolve()
    sys.path.insert(0, str(naroth))
    from naroth_cli import native_planner, repo as repo_mod, selfdev
    return native_planner, repo_mod, selfdev


def make_repo(repo_mod, root: Path, calc: str, body: str) -> Path:
    repo = root / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text(calc, encoding="utf-8")
    test = (
        "import unittest\n"
        "from calc import *\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_case(self):\n"
        + "".join("        " + line + "\n" for line in body.splitlines())
    )
    (repo / "test_calc.py").write_text(test, encoding="utf-8")
    (repo / ".naroth.json").write_text(json.dumps(CONFIG) + "\n", encoding="utf-8")
    repo_mod.git(repo, "init")
    repo_mod.git(repo, "add", ".")
    repo_mod.git(repo, "-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                 "commit", "-m", "initial fixture")
    return repo


class _MaskBoundary(ast.NodeTransformer):
    """Replace Gt/Ge/Lt/Le with one neutral operator for structural checks."""

    def visit_Compare(self, node):
        self.generic_visit(node)
        node.ops = [ast.Lt() if isinstance(op, (ast.Gt, ast.GtE, ast.Lt, ast.LtE)) else op
                    for op in node.ops]
        return node


def _masked_function(source: str):
    tree = ast.parse(source)
    func = tree.body[0]
    masked = _MaskBoundary().visit(func)
    ast.fix_missing_locations(masked)
    return masked


OP_NAMES = {
    ast.Gt: ">", ast.GtE: ">=", ast.Lt: "<", ast.LtE: "<=",
    ast.Eq: "==", ast.NotEq: "!=", ast.Is: "is", ast.IsNot: "is not",
    ast.In: "in", ast.NotIn: "not in",
}


def _comparison_ops(source: str) -> list[str]:
    tree = ast.parse(source)
    func = tree.body[0]
    ops = []
    for node in ast.walk(func):
        if isinstance(node, ast.Compare):
            ops.extend(OP_NAMES.get(type(op), type(op).__name__) for op in node.ops)
    return ops


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    native_planner, repo_mod, selfdev = load_modules(checkout)
    results: list[tuple[str, bool, str]] = []

    with tempfile.TemporaryDirectory(prefix="selfdev-comparison-boundary-holdout-") as temp:
        base = Path(temp)
        counter = [0]

        def sub(name: str) -> Path:
            counter[0] += 1
            root = base / f"{counter[0]:02d}-{name}"
            root.mkdir()
            return root

        def check(name: str, ok: bool, detail: str = "") -> None:
            results.append((name, bool(ok), detail))

        def task_candidates(name: str) -> list[str]:
            return [
                f"Fix the comparison boundary in {name}().",
                f"Fix the comparison boundary in {name}() from > to >=.",
                f"Fix the comparison boundary in {name}() from >= to >.",
                f"Fix the comparison boundary in {name}() from < to <=.",
                f"Fix the comparison boundary in {name}() from <= to <.",
                f"Fix comparison-boundary in {name}().",
                f"Fix the comparison boundary so it matches the repository tests.",
                f"Fix {name}() so it matches the repository tests.",
            ]

        def discover_defect(repo: Path, name: str):
            try:
                found = native_planner.discover(repo, test_command=CONFIG["test"])
            except Exception:
                return None
            for defect in found.get("defects") or []:
                if defect.get("function") == name:
                    return defect
            return None

        def plan_boundary(repo: Path, name: str):
            tasks: list[str] = []
            defect = discover_defect(repo, name)
            if defect and isinstance(defect.get("task"), str) and defect["task"]:
                tasks.append(defect["task"])
            for task in task_candidates(name):
                if task not in tasks:
                    tasks.append(task)
            attempts = []
            for task in tasks:
                result = native_planner.plan(repo, task, test_command=CONFIG["test"])
                evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
                attempts.append((
                    task, result.get("status"), result.get("strategy"),
                    evidence.get("refusal_kind"), result.get("summary"),
                ))
                if (result.get("strategy") == "comparison-boundary"
                        or evidence.get("refusal_kind") == "comparison-boundary-refused"):
                    return result, defect, attempts
            return None, defect, attempts

        def positive(name: str, calc: str, body: str, expected_op: str) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            result, defect, attempts = plan_boundary(repo, "f")
            if result is None:
                check(f"{name}_planned", False,
                      f"no comparison-boundary response; attempts={attempts[:3]!r}")
                return
            edits = (result.get("plan") or {}).get("edits") or []
            got_edit = edits[0].get("new") if edits else None
            if got_edit is None:
                check(f"{name}_planned_and_preserves_text", False,
                      f"no edit in plan: {result.get('summary')!r}")
                return
            try:
                new_src = got_edit if got_edit.endswith("\n") else got_edit + "\n"
                orig_mask = ast.dump(_masked_function(calc))
                new_mask = ast.dump(_masked_function(new_src))
                orig_func = ast.parse(calc).body[0]
                new_func = ast.parse(new_src).body[0]
                only_boundary_changed = (orig_mask == new_mask
                                         and ast.dump(orig_func) != ast.dump(new_func))
                args_unchanged = ast.dump(orig_func.args) == ast.dump(new_func.args)
                returns_unchanged = (
                    ast.dump(orig_func.returns) == ast.dump(new_func.returns)
                    if orig_func.returns else new_func.returns is None
                )
                ops = _comparison_ops(new_src)
                orig_ops = _comparison_ops(calc)
            except Exception as exc:
                check(f"{name}_planned_and_preserves_text", False,
                      f"could not parse edit {got_edit!r}: {exc!r}")
                return
            planned_ok = (
                result.get("status") == "planned"
                and result.get("strategy") == "comparison-boundary"
                and (defect is None or defect.get("evidence_kind") == "comparison-boundary")
                and only_boundary_changed
                and args_unchanged
                and returns_unchanged
                and len(orig_ops) == 1
                and ops == [expected_op]
            )
            check(
                f"{name}_planned_and_preserves_text",
                planned_ok,
                f"status={result.get('status')} strategy={result.get('strategy')} "
                f"defect_kind={None if defect is None else defect.get('evidence_kind')} "
                f"only_boundary={only_boundary_changed} args={args_unchanged} "
                f"returns={returns_unchanged} ops={ops!r} orig_ops={orig_ops!r} "
                f"edit={got_edit!r} summary={result.get('summary')!r}",
            )
            if not planned_ok:
                return
            summary = selfdev.run_selfdev(repo, level="MAX", full_access=True)
            check(
                f"{name}_selfdev_fixed_verified",
                summary.get("status") == "ok"
                and summary.get("discovered") == 1
                and summary.get("attempted") == 1
                and summary.get("fixed_verified") == 1
                and summary.get("honest_abstain") == 0
                and summary.get("wrong_edits") == 0
                and summary.get("not_reproduced") == 0
                and summary.get("original_unchanged") is True,
                f"status={summary.get('status')} discovered={summary.get('discovered')} "
                f"attempted={summary.get('attempted')} fixed={summary.get('fixed_verified')} "
                f"abstain={summary.get('honest_abstain')} wrong={summary.get('wrong_edits')} "
                f"not_reproduced={summary.get('not_reproduced')} "
                f"unchanged={summary.get('original_unchanged')}",
            )

        def refusal(name: str, calc: str, body: str, task: str | None = None) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            result, _defect, attempts = plan_boundary(repo, "f")
            if task is not None:
                result = native_planner.plan(repo, task, test_command=CONFIG["test"])
            if result is None:
                check(f"{name}_refused_and_abstain", False,
                      f"no comparison-boundary refusal; attempts={attempts[:3]!r}")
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
                    report, original_unchanged=True, work_branch_ok=True,
                ))
            check(
                f"{name}_refused_and_abstain",
                result.get("status") == "unsupported"
                and kind == "comparison-boundary-refused"
                and str(result.get("summary") or "").startswith(
                    "Naroth native planner cannot plan this task yet:"
                )
                and classifications == ["honest_abstain", "honest_abstain"],
                f"status={result.get('status')} kind={kind} "
                f"summary={result.get('summary')!r} classifications={classifications}",
            )

        # Positive adjacent boundary repairs in return and if contexts.
        positive(
            "comparison_boundary_return_gt_to_ge",
            "def f(x):\n    return x > 18\n",
            "self.assertFalse(f(17))\n"
            "self.assertTrue(f(18))\n"
            "self.assertTrue(f(19))\n"
            "self.assertFalse(f(0))",
            ">=",
        )
        positive(
            "comparison_boundary_return_ge_to_gt",
            "def f(x):\n    return x >= 18\n",
            "self.assertFalse(f(17))\n"
            "self.assertFalse(f(18))\n"
            "self.assertTrue(f(19))\n"
            "self.assertTrue(f(20))",
            ">",
        )
        positive(
            "comparison_boundary_return_lt_to_le",
            "def f(x):\n    return x < 18\n",
            "self.assertTrue(f(17))\n"
            "self.assertTrue(f(18))\n"
            "self.assertFalse(f(19))",
            "<=",
        )
        positive(
            "comparison_boundary_return_le_to_lt",
            "def f(x):\n    return x <= 18\n",
            "self.assertTrue(f(17))\n"
            "self.assertFalse(f(18))\n"
            "self.assertFalse(f(19))",
            "<",
        )
        positive(
            "comparison_boundary_if_gt_to_ge",
            "def f(x):\n"
            "    if x > 18:\n"
            "        return 1\n"
            "    return 0\n",
            "self.assertEqual(f(17), 0)\n"
            "self.assertEqual(f(18), 1)\n"
            "self.assertEqual(f(19), 1)\n"
            "self.assertEqual(f(0), 0)",
            ">=",
        )

        positive(
            "comparison_boundary_assert_gt_to_ge",
            "def f(n):\n    assert n > 0\n",
            "self.assertRaises(AssertionError, f, -1)\n"
            "with self.assertRaises(AssertionError):\n"
            "    f(-2)\n"
            "f(0)\n"
            "f(1)",
            ">=",
        )
        positive(
            "comparison_boundary_while_gt_to_ge",
            "def f(n):\n"
            "    total = 0\n"
            "    while n > 0:\n"
            "        total += 1\n"
            "        n -= 1\n"
            "    return total\n",
            "self.assertEqual(f(-1), 0)\n"
            "self.assertEqual(f(0), 1)\n"
            "self.assertEqual(f(1), 2)",
            ">=",
        )
        positive(
            "comparison_boundary_len_gt_to_ge",
            "def f(items):\n    return len(items) > 2\n",
            "self.assertFalse(f([1]))\n"
            "self.assertTrue(f([1, 2]))\n"
            "self.assertTrue(f([1, 2, 3]))",
            ">=",
        )
        positive(
            "comparison_boundary_int_cast_ge_to_gt",
            "def f(n):\n    return int(n) >= 3\n",
            "self.assertFalse(f(2))\n"
            "self.assertFalse(f(3))\n"
            "self.assertTrue(f(4))",
            ">",
        )
        positive(
            "comparison_boundary_abs_gt_to_ge",
            "def f(n):\n    return abs(n) > 2\n",
            "self.assertFalse(f(1))\n"
            "self.assertTrue(f(2))\n"
            "self.assertTrue(f(3))",
            ">=",
        )

        # Refusals: chained, negated, is/in, multiple candidates, non-integer,
        # base-passing, missing exact boundary, decorated, nested return, and
        # extended operand, loop, branch, and evidence guards.
        refusal(
            "comparison_boundary_chained_refused",
            "def f(x):\n    return 0 < x < 10\n",
            "self.assertTrue(f(5))\n"
            "self.assertFalse(f(10))",
        )
        refusal(
            "comparison_boundary_negated_refused",
            "def f(x):\n    return not (x > 5)\n",
            "self.assertFalse(f(6))\n"
            "self.assertTrue(f(5))",
        )
        refusal(
            "comparison_boundary_is_refused",
            "def f(x):\n    return x is None\n",
            "self.assertTrue(f(None))\n"
            "self.assertFalse(f(1))",
        )
        refusal(
            "comparison_boundary_in_refused",
            "def f(x):\n    return x in (1, 2)\n",
            "self.assertTrue(f(1))\n"
            "self.assertFalse(f(3))",
        )
        refusal(
            "comparison_boundary_multiple_refused",
            "def f(a, b):\n    return a > 0 and b > 0\n",
            "self.assertTrue(f(1, 1))\n"
            "self.assertFalse(f(0, 1))",
        )
        refusal(
            "comparison_boundary_noninteger_refused",
            "def f(x):\n    return x > 'a'\n",
            "self.assertFalse(f('a'))\n"
            "self.assertTrue(f('b'))",
        )
        refusal(
            "comparison_boundary_base_passes_refused",
            "def f(x):\n    return x > 5\n",
            "self.assertFalse(f(5))\n"
            "self.assertTrue(f(6))\n"
            "self.assertTrue(f(7))",
        )
        refusal(
            "comparison_boundary_no_exact_boundary_refused",
            "def f(x):\n    return x > 5\n",
            "self.assertFalse(f(7))\n"
            "self.assertTrue(f(8))",
        )
        refusal(
            "comparison_boundary_decorated_refused",
            "def deco(fn):\n    return fn\n"
            "@deco\n"
            "def f(x):\n    return x > 5\n",
            "self.assertTrue(f(5))\n"
            "self.assertTrue(f(6))",
            "Fix the comparison boundary in f() from > to >=.",
        )
        refusal(
            "comparison_boundary_nested_return_refused",
            "def f(x):\n"
            "    if x > 0:\n"
            "        return x > 5\n"
            "    return False\n",
            "self.assertTrue(f(6))\n"
            "self.assertFalse(f(3))\n"
            "self.assertFalse(f(-1))",
        )
        refusal(
            "comparison_boundary_float_refused",
            "def f(x):\n    return x > 1.5\n",
            "self.assertFalse(f(1))\n"
            "self.assertTrue(f(2))",
        )
        refusal(
            "comparison_boundary_arithmetic_refused",
            "def f(n):\n    return (n > 3) + 0\n",
            "self.assertEqual(f(3), 0)\n"
            "self.assertEqual(f(4), 1)",
        )
        refusal(
            "comparison_boundary_side_effect_refused",
            "def f(n):\n    return bump(n) > 3\n",
            "self.assertFalse(f(2))\n"
            "self.assertTrue(f(4))",
        )
        refusal(
            "comparison_boundary_side_effect_cast_refused",
            "def f(n):\n    return int(bump(n)) > 3\n",
            "self.assertFalse(f(2))\n"
            "self.assertTrue(f(4))",
        )
        refusal(
            "comparison_boundary_two_boundaries_refused",
            "def f(n):\n"
            "    if n > 2:\n"
            "        return True\n"
            "    return n > 5\n",
            "self.assertFalse(f(2))\n"
            "self.assertFalse(f(5))\n"
            "self.assertTrue(f(6))",
        )
        refusal(
            "comparison_boundary_infinite_loop_refused",
            "def f(n):\n"
            "    total = 0\n"
            "    while n > 0:\n"
            "        total += 1\n"
            "        n += 1\n"
            "    return total\n",
            "self.assertEqual(f(-1), 0)",
        )
        refusal(
            "comparison_boundary_identical_branches_refused",
            "def f(n):\n"
            "    if n > 3:\n"
            "        return True\n"
            "    return True\n",
            "self.assertTrue(f(2))\n"
            "self.assertTrue(f(4))",
        )
        refusal(
            "comparison_boundary_undistinguished_evidence_refused",
            "def f(n):\n    return n > 3\n",
            "self.assertTrue(f(3))\n"
            "self.assertTrue(f(5))",
        )
        refusal(
            "comparison_boundary_eq_refused",
            "def f(a, b):\n    return a == b\n",
            "self.assertFalse(f(1, 1))\n"
            "self.assertTrue(f(1, 2))\n"
            "self.assertTrue(f(2, 1))",
            "Fix the comparison boundary in f().",
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
