#!/usr/bin/env python3
"""Hidden holdout checks for Worker 9 string-case repair.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_string_case_holdout.py --checkout <path>

The checks create disposable toy repositories. They never edit the checkout.
They test literal string-case method repairs, preservation of the rest of the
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
CASE_METHODS = {"lower", "upper", "title", "capitalize", "swapcase", "casefold"}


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


class _MaskCaseMethod(ast.NodeTransformer):
    def visit_Call(self, node):
        self.generic_visit(node)
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in CASE_METHODS:
            func.attr = "__case_method__"
        return node


def _masked_function(source: str):
    tree = ast.parse(source)
    func = tree.body[0]
    masked = _MaskCaseMethod().visit(func)
    ast.fix_missing_locations(masked)
    return masked


def _case_method(source: str):
    tree = ast.parse(source)
    func = tree.body[0]
    for node in ast.walk(func):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in CASE_METHODS):
            return node.func.attr
    return None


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

    with tempfile.TemporaryDirectory(prefix="selfdev-string-case-holdout-") as temp:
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
                f"Fix the string case in {name}().",
                f"Fix the string case method in {name}().",
                f"Fix the case method in {name}().",
                f"Fix string-case in {name}().",
                f"Fix the case of the string in {name}().",
                f"Fix the string method in {name}().",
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

        def plan_case(repo: Path, name: str):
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
                if (result.get("strategy") == "string-case"
                        or evidence.get("refusal_kind") == "string-case-refused"):
                    return result, defect, attempts
            return None, defect, attempts

        def positive(name: str, calc: str, body: str, expected_method: str) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            result, defect, attempts = plan_case(repo, "f")
            if result is None:
                check(f"{name}_planned", False,
                      f"no string-case response; attempts={attempts[:3]!r}")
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
                only_method_changed = orig_mask == new_mask and orig_mask != ast.dump(
                    ast.parse(new_src).body[0]
                )
                args_unchanged = ast.dump(orig_func.args) == ast.dump(new_func.args)
                returns_unchanged = (
                    ast.dump(orig_func.returns) == ast.dump(new_func.returns)
                    if orig_func.returns else new_func.returns is None
                )
                new_method = _case_method(new_src)
            except Exception as exc:
                check(f"{name}_planned_and_preserves_text", False,
                      f"could not parse edit {got_edit!r}: {exc!r}")
                return
            planned_ok = (
                result.get("status") == "planned"
                and result.get("strategy") == "string-case"
                and (defect is None or defect.get("evidence_kind") == "string-case")
                and only_method_changed
                and args_unchanged
                and returns_unchanged
                and new_method == expected_method
            )
            check(
                f"{name}_planned_and_preserves_text",
                planned_ok,
                f"status={result.get('status')} strategy={result.get('strategy')} "
                f"defect_kind={None if defect is None else defect.get('evidence_kind')} "
                f"only_method={only_method_changed} args={args_unchanged} "
                f"returns={returns_unchanged} method={new_method!r} expected={expected_method!r} "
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
            result, _defect, attempts = plan_case(repo, "f")
            if result is None:
                check(f"{name}_refused_and_abstain", False,
                      f"no string-case refusal; attempts={attempts[:3]!r}")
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
                and kind == "string-case-refused"
                and str(result.get("summary") or "").startswith(
                    "Naroth native planner cannot plan this task yet:"
                )
                and classifications == ["honest_abstain", "honest_abstain"],
                f"status={result.get('status')} kind={kind} "
                f"summary={result.get('summary')!r} classifications={classifications}",
            )

        # Positive repairs: lower -> upper and upper -> lower.
        positive(
            "string_case_lower_to_upper",
            "def f(s):\n    return s.lower()\n",
            "self.assertEqual(f('abc'), 'ABC')\n"
            "self.assertEqual(f('Abc'), 'ABC')",
            "upper",
        )
        positive(
            "string_case_upper_to_lower",
            "def f(s):\n    return s.upper()\n",
            "self.assertEqual(f('ABC'), 'abc')\n"
            "self.assertEqual(f('AbC'), 'abc')",
            "lower",
        )

        # Refusals: chained call, multiple calls needing two changes, unsupported
        # non-case method, and body also wrong.
        refusal(
            "string_case_chained_refused",
            "def f(s):\n    return s.lower().strip()\n",
            "self.assertEqual(f(' AbC '), 'ABC')",
        )
        refusal(
            "string_case_multiple_refused",
            "def f(s):\n    return s.lower() + s.upper()\n",
            "self.assertEqual(f('ab'), 'ABab')",
        )
        refusal(
            "string_case_encode_refused",
            "def f(s):\n    return s.encode()\n",
            "self.assertEqual(f('AbC'), b'ABC')",
        )
        refusal(
            "string_case_body_wrong_refused",
            "def f(s):\n    return s.lower() + '!'\n",
            "self.assertEqual(f('AB'), 'ab?')",
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
