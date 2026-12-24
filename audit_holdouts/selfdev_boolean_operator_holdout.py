#!/usr/bin/env python3
"""Hidden holdout checks for Worker 9 boolean-operator repair.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_boolean_operator_holdout.py --checkout <path>

The checks create disposable toy repositories. They never edit the checkout.
They test literal boolean operator repairs, preservation of the rest of the
function, honest refusals for unsupported shapes, and selfdev classification.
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


def make_repo(repo_mod, root: Path, calc: str, body: str, extra_files=None) -> Path:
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
    for filename, content in (extra_files or {}).items():
        (repo / filename).write_text(content, encoding="utf-8")
    repo_mod.git(repo, "init")
    repo_mod.git(repo, "add", ".")
    repo_mod.git(repo, "-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                 "commit", "-m", "initial fixture")
    return repo


class _MaskBoolOp(ast.NodeTransformer):
    """Replace and/or with a neutral marker operator."""

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        node.op = ast.BitAnd()
        return node


def _masked_function(source: str):
    tree = ast.parse(source)
    func = tree.body[0]
    masked = _MaskBoolOp().visit(func)
    ast.fix_missing_locations(masked)
    return masked


def _bool_info(source: str) -> dict:
    tree = ast.parse(source)
    func = tree.body[0]
    ops = []
    for node in ast.walk(func):
        if isinstance(node, ast.BoolOp):
            ops.append("and" if isinstance(node.op, ast.And) else "or")
    return {"count": len(ops), "ops": ops}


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

    with tempfile.TemporaryDirectory(prefix="selfdev-boolean-operator-holdout-") as temp:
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
                f"Fix the boolean operator in {name}().",
                f"Fix boolean-operator in {name}().",
                f"Fix the boolean operator in {name}() from and to or.",
                f"Fix the boolean operator in {name}() from or to and.",
                f"Fix the boolean logic in {name}().",
                f"Fix the and/or operator in {name}().",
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

        def plan_boolean(repo: Path, name: str):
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
                if (result.get("strategy") == "boolean-operator"
                        or evidence.get("refusal_kind") == "boolean-operator-refused"):
                    return result, defect, attempts
            return None, defect, attempts

        def positive(name: str, calc: str, body: str, expected_op: str) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            result, defect, attempts = plan_boolean(repo, "f")
            if result is None:
                check(f"{name}_planned", False,
                      f"no boolean-operator response; attempts={attempts[:3]!r}")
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
                only_bool_changed = (orig_mask == new_mask
                                     and ast.dump(orig_func) != ast.dump(new_func))
                args_unchanged = ast.dump(orig_func.args) == ast.dump(new_func.args)
                returns_unchanged = (
                    ast.dump(orig_func.returns) == ast.dump(new_func.returns)
                    if orig_func.returns else new_func.returns is None
                )
                info = _bool_info(new_src)
                orig_info = _bool_info(calc)
            except Exception as exc:
                check(f"{name}_planned_and_preserves_text", False,
                      f"could not parse edit {got_edit!r}: {exc!r}")
                return
            planned_ok = (
                result.get("status") == "planned"
                and result.get("strategy") == "boolean-operator"
                and (defect is None or defect.get("evidence_kind") == "boolean-operator")
                and only_bool_changed
                and args_unchanged
                and returns_unchanged
                and orig_info.get("count") == 1
                and info == {"count": 1, "ops": [expected_op]}
            )
            check(
                f"{name}_planned_and_preserves_text",
                planned_ok,
                f"status={result.get('status')} strategy={result.get('strategy')} "
                f"defect_kind={None if defect is None else defect.get('evidence_kind')} "
                f"only_bool={only_bool_changed} args={args_unchanged} "
                f"returns={returns_unchanged} info={info!r} orig={orig_info!r} "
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

        def refusal(name: str, calc: str, body: str) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            result, _defect, attempts = plan_boolean(repo, "f")
            if result is None:
                check(f"{name}_refused_and_abstain", False,
                      f"no boolean-operator refusal; attempts={attempts[:3]!r}")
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
                and kind == "boolean-operator-refused"
                and str(result.get("summary") or "").startswith(
                    "Naroth native planner cannot plan this task yet:"
                )
                and classifications == ["honest_abstain", "honest_abstain"],
                f"status={result.get('status')} kind={kind} "
                f"summary={result.get('summary')!r} classifications={classifications}",
            )

        # Positive repairs: or -> and, and -> or, if-condition and while.
        positive(
            "boolean_operator_or_to_and",
            "def f(a, b):\n    return a or b\n",
            "self.assertTrue(f(True, True))\n"
            "self.assertFalse(f(True, False))\n"
            "self.assertFalse(f(False, True))\n"
            "self.assertFalse(f(False, False))",
            "and",
        )
        positive(
            "boolean_operator_and_to_or",
            "def f(a, b):\n    return a and b\n",
            "self.assertTrue(f(True, True))\n"
            "self.assertTrue(f(True, False))\n"
            "self.assertTrue(f(False, True))\n"
            "self.assertFalse(f(False, False))",
            "or",
        )
        positive(
            "boolean_operator_if_or_to_and",
            "def f(a, b):\n"
            "    if a or b:\n"
            "        return 1\n"
            "    return 0\n",
            "self.assertEqual(f(True, False), 0)\n"
            "self.assertEqual(f(False, True), 0)\n"
            "self.assertEqual(f(True, True), 1)\n"
            "self.assertEqual(f(False, False), 0)",
            "and",
        )

        positive(
            "boolean_operator_assert_or_to_and",
            "def f(a, b):\n    assert a or b\n",
            "f(True, True)\n"
            "with self.assertRaises(AssertionError):\n"
            "    f(True, False)\n"
            "with self.assertRaises(AssertionError):\n"
            "    f(False, True)\n"
            "with self.assertRaises(AssertionError):\n"
            "    f(False, False)",
            "and",
        )
        positive(
            "boolean_operator_assert_comparison_or_to_and",
            "def f(n, flag):\n    assert n > 0 or flag\n    return True\n",
            "self.assertTrue(f(1, True))\n"
            "with self.assertRaises(AssertionError):\n"
            "    f(0, True)\n"
            "with self.assertRaises(AssertionError):\n"
            "    f(1, False)\n"
            "with self.assertRaises(AssertionError):\n"
            "    f(0, False)",
            "and",
        )

        # Refusals: multiple boolean operators, chained boolean expression,
        # nested return boolean inside control, and base-passing tests.
        refusal(
            "boolean_operator_multiple_refused",
            "def f(a, b, c):\n"
            "    return (a and b) or c\n",
            "self.assertTrue(f(True, False, True))\n"
            "self.assertFalse(f(False, False, False))",
        )
        refusal(
            "boolean_operator_chained_refused",
            "def f(a, b, c):\n"
            "    return a and b and c\n",
            "self.assertTrue(f(True, True, True))\n"
            "self.assertFalse(f(True, True, False))",
        )
        refusal(
            "boolean_operator_nested_return_refused",
            "def f(a, b):\n"
            "    if a:\n"
            "        return a and b\n"
            "    return False\n",
            "self.assertFalse(f(True, False))\n"
            "self.assertTrue(f(True, True))",
        )
        refusal(
            "boolean_operator_base_passes_refused",
            "def f(a, b):\n    return a and b\n",
            "self.assertTrue(f(True, True))\n"
            "self.assertFalse(f(True, False))\n"
            "self.assertFalse(f(False, True))\n"
            "self.assertFalse(f(False, False))",
        )
        refusal(
            "boolean_operator_not_refused",
            "def f(a, b):\n    return not (a and b)\n",
            "self.assertFalse(f(True, False))",
        )
        refusal(
            "boolean_operator_call_refused",
            "def helper(x):\n    return x\n"
            "def f(a, b):\n    return a and helper(b)\n",
            "self.assertFalse(f(False, False))",
        )
        refusal(
            "boolean_operator_same_branches_refused",
            "def f(a, b):\n"
            "    if a and b:\n"
            "        return True\n"
            "    else:\n"
            "        return True\n",
            "self.assertTrue(f(True, True))",
        )
        refusal(
            "boolean_operator_same_fallthrough_refused",
            "def f(a, b):\n"
            "    if a and b:\n"
            "        return True\n"
            "    return True\n",
            "self.assertTrue(f(True, True))",
        )
        refusal(
            "boolean_operator_constants_refused",
            "def f(a, b):\n    return True and True\n",
            "self.assertTrue(f(True, True))",
        )
        refusal(
            "boolean_operator_false_side_refused",
            "def f(a):\n    return a or False\n",
            "self.assertFalse(f(False))",
        )
        refusal(
            "boolean_operator_evidence_refused",
            "def f(a, b):\n    return a and b\n",
            "self.assertTrue(f(True, False))\n"
            "self.assertTrue(f(False, True))",
        )
        refusal(
            "boolean_operator_nonplain_refused",
            "def f(a, b):\n    return (a + b) and b\n",
            "self.assertTrue(f(1, 1))",
        )

        # Tracked request files with boolean wording must be discovered; an
        # accepted request plans, and a refused request becomes an honest abstain.
        def request_case(name: str, calc: str, body: str, task: str, accepted: bool) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body, extra_files={"TASK.md": task + "\n"})
            defects = native_planner.discover(repo, test_command=CONFIG["test"]).get("defects") or []
            matching = [d for d in defects if d.get("evidence_kind") == "boolean-operator"]
            detail = f"defects={[(d.get('evidence_kind'), d.get('refusal_kind'), d.get('task')) for d in defects]!r}"
            if accepted:
                ok = (
                    len(matching) == 1
                    and not matching[0].get("refusal_kind")
                    and matching[0].get("task") == task
                )
                if ok:
                    planned = native_planner.plan(repo, task, test_command=CONFIG["test"])
                    ok = planned.get("status") == "planned" and planned.get("strategy") == "boolean-operator"
                    detail += f" plan={planned.get('status')}/{planned.get('strategy')}"
                check(f"{name}_discovered", ok, detail)
                return
            ok = (
                len(matching) == 1
                and matching[0].get("refusal_kind") == "boolean-operator-refused"
                and matching[0].get("task") == task
            )
            summary = selfdev.run_selfdev(repo, level="MAX", full_access=True)
            ok = ok and (
                summary.get("status") == "ok"
                and summary.get("discovered") == 1
                and summary.get("attempted") == 1
                and summary.get("fixed_verified") == 0
                and summary.get("honest_abstain") == 1
                and summary.get("wrong_edits") == 0
                and summary.get("not_reproduced") == 0
                and summary.get("original_unchanged") is True
            )
            check(
                f"{name}_discovered_and_abstain",
                ok,
                detail + f" summary_status={summary.get('status')} discovered={summary.get('discovered')} "
                f"attempted={summary.get('attempted')} fixed={summary.get('fixed_verified')} "
                f"abstain={summary.get('honest_abstain')} wrong={summary.get('wrong_edits')} "
                f"not_reproduced={summary.get('not_reproduced')} unchanged={summary.get('original_unchanged')}",
            )

        request_case(
            "boolean_operator_request_accepted",
            "def check(a, b):\n    assert a or b\n",
            "check(True, True)\n"
            "with self.assertRaises(AssertionError):\n"
            "    check(True, False)\n"
            "with self.assertRaises(AssertionError):\n"
            "    check(False, True)\n"
            "with self.assertRaises(AssertionError):\n"
            "    check(False, False)",
            "Fix the boolean operator in check() from or to and.",
            True,
        )
        request_case(
            "boolean_operator_request_refused",
            "def f(a, b):\n"
            "    if a and b:\n"
            "        return True\n"
            "    else:\n"
            "        return True\n",
            "self.assertTrue(f(True, True))",
            "Fix the boolean operator in f() from and to or.",
            False,
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
