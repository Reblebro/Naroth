#!/usr/bin/env python3
"""Hidden holdout checks for Worker 9 sort-reverse repair.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_sort_reverse_holdout.py --checkout <path>

The checks create disposable toy repositories. They never edit the checkout.
They test literal descending/ascending sorted() repairs, preservation of the
rest of the function, honest refusals for unsupported shapes, and selfdev
classification.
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


class _MaskReverse(ast.NodeTransformer):
    """Remove the reverse keyword from sorted() calls."""

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "sorted":
            node.keywords = [kw for kw in node.keywords if kw.arg != "reverse"]
        return node


def _masked_function(source: str):
    tree = ast.parse(source)
    func = tree.body[0]
    masked = _MaskReverse().visit(func)
    ast.fix_missing_locations(masked)
    return masked


def _sorted_call_info(source: str):
    tree = ast.parse(source)
    func = tree.body[0]
    calls = [
        node for node in ast.walk(func)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "sorted"
    ]
    if len(calls) != 1:
        return {"count": len(calls)}
    call = calls[0]
    reverse = "missing"
    for kw in call.keywords:
        if kw.arg == "reverse":
            try:
                reverse = ast.literal_eval(kw.value)
            except Exception:
                reverse = "other"
    return {
        "count": 1,
        "reverse": reverse,
        "args": [ast.dump(arg, include_attributes=False) for arg in call.args],
        "keywords": sorted(kw.arg or "**" for kw in call.keywords if kw.arg != "reverse"),
    }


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

    with tempfile.TemporaryDirectory(prefix="selfdev-sort-reverse-holdout-") as temp:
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
                f"Fix the sort order in {name}().",
                f"Fix the sort direction in {name}().",
                f"Fix the reverse sort in {name}().",
                f"Fix sort-reverse in {name}().",
                f"Fix the sorting order in {name}().",
                f"Fix the sorted order in {name}().",
                f"Fix the sort in {name}() from ascending to descending.",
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

        def plan_sort(repo: Path, name: str):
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
                if (result.get("strategy") == "sort-reverse"
                        or evidence.get("refusal_kind") == "sort-reverse-refused"):
                    return result, defect, attempts
            return None, defect, attempts

        def positive(name: str, calc: str, body: str, expected_reverse) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            result, defect, attempts = plan_sort(repo, "f")
            if result is None:
                check(f"{name}_planned", False,
                      f"no sort-reverse response; attempts={attempts[:3]!r}")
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
                only_reverse_changed = (orig_mask == new_mask
                                        and ast.dump(orig_func) != ast.dump(new_func))
                args_unchanged = ast.dump(orig_func.args) == ast.dump(new_func.args)
                returns_unchanged = (
                    ast.dump(orig_func.returns) == ast.dump(new_func.returns)
                    if orig_func.returns else new_func.returns is None
                )
                info = _sorted_call_info(new_src)
                orig_info = _sorted_call_info(calc)
                new_reverse = info.get("reverse")
                if expected_reverse is True:
                    reverse_ok = new_reverse is True
                else:
                    reverse_ok = new_reverse in ("missing", False)
            except Exception as exc:
                check(f"{name}_planned_and_preserves_text", False,
                      f"could not parse edit {got_edit!r}: {exc!r}")
                return
            planned_ok = (
                result.get("status") == "planned"
                and result.get("strategy") == "sort-reverse"
                and (defect is None or defect.get("evidence_kind") == "sort-reverse")
                and only_reverse_changed
                and args_unchanged
                and returns_unchanged
                and info.get("count") == 1
                and info.get("args") == orig_info.get("args")
                and info.get("keywords") == orig_info.get("keywords")
                and reverse_ok
            )
            check(
                f"{name}_planned_and_preserves_text",
                planned_ok,
                f"status={result.get('status')} strategy={result.get('strategy')} "
                f"defect_kind={None if defect is None else defect.get('evidence_kind')} "
                f"only_reverse={only_reverse_changed} args={args_unchanged} "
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
            result, _defect, attempts = plan_sort(repo, "f")
            if result is None:
                check(f"{name}_refused_and_abstain", False,
                      f"no sort-reverse refusal; attempts={attempts[:3]!r}")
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
                and kind == "sort-reverse-refused"
                and str(result.get("summary") or "").startswith(
                    "Naroth native planner cannot plan this task yet:"
                )
                and classifications == ["honest_abstain", "honest_abstain"],
                f"status={result.get('status')} kind={kind} "
                f"summary={result.get('summary')!r} classifications={classifications}",
            )

        # Positive repairs: missing reverse -> descending, reverse=True -> ascending.
        positive(
            "sort_reverse_missing",
            "def f(values):\n    return sorted(values)\n",
            "self.assertEqual(f([3, 1, 2]), [3, 2, 1])\n"
            "self.assertEqual(f([-1, 4]), [4, -1])",
            True,
        )
        positive(
            "sort_reverse_present",
            "def f(values):\n    return sorted(values, reverse=True)\n",
            "self.assertEqual(f([3, 1, 2]), [1, 2, 3])\n"
            "self.assertEqual(f([-1, 4]), [-1, 4])",
            False,
        )

        # Refusals: two sort calls needing two changes, unsupported control flow,
        # a body needing more than a reverse toggle, and base-passing tests.
        refusal(
            "sort_reverse_multiple_refused",
            "def f(a, b):\n    return sorted(a) + sorted(b)\n",
            "self.assertEqual(f([1, 2], [3, 4]), [2, 1, 4, 3])",
        )
        refusal(
            "sort_reverse_loop_refused",
            "def f(values):\n"
            "    out = []\n"
            "    for value in values:\n"
            "        out.append(value)\n"
            "    return sorted(out)\n",
            "self.assertEqual(f([3, 1, 2]), [3, 2, 1])",
        )
        refusal(
            "sort_reverse_body_wrong_refused",
            "def f(values):\n    return sorted(values) + [0]\n",
            "self.assertEqual(f([1, 3, 2]), [3, 2, 1, 9])",
        )
        refusal(
            "sort_reverse_base_passes_refused",
            "def f(values):\n    return sorted(values)\n",
            "self.assertEqual(f([1, 2, 3]), [1, 2, 3])",
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
