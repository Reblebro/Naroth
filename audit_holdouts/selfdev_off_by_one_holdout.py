#!/usr/bin/env python3
"""Independent holdout for off-by-one repair and refusal guards.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_off_by_one_holdout.py --checkout <path>

The checks use fresh examples and disposable Git toy repositories. They cover
guard, range, slice, counter, and skip-first boundary repairs, edit
preservation, selfdev fixed_verified, and refusals for float, equality, already
correct, alters-behavior, and side-effect boundary shapes.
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
STRATEGY = "off-by-one"
REFUSAL = "off-by-one-refused"


def load_modules(checkout: Path):
    sys.path.insert(0, str((checkout / "naroth").resolve()))
    from naroth_cli import native_planner, repo as repo_mod, selfdev
    return native_planner, repo_mod, selfdev


def make_repo(repo_mod, root: Path, calc: str, body: str, task: str | None = None) -> Path:
    repo = root / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text(calc, encoding="utf-8")
    if task:
        (repo / "TASK.md").write_text(task + "\n", encoding="utf-8")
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

    with tempfile.TemporaryDirectory(prefix="selfdev-off-by-one-holdout-") as temp:
        base = Path(temp)
        counter = [0]

        def sub(name: str) -> Path:
            counter[0] += 1
            root = base / f"{counter[0]:02d}-{name}"
            root.mkdir()
            return root

        def check(name: str, ok: bool, detail: str = "") -> None:
            results.append((name, bool(ok), detail))

        def discover_defect(repo: Path, name: str):
            try:
                found = native_planner.discover(repo, test_command=CONFIG["test"])
            except Exception:
                return None
            for defect in found.get("defects") or []:
                if defect.get("function") == name:
                    return defect
            return None

        def plan_off_by_one(repo: Path, name: str):
            tasks: list[str] = []
            defect = discover_defect(repo, name)
            if defect and isinstance(defect.get("task"), str) and defect["task"]:
                tasks.append(defect["task"])
            for task in (
                f"Fix the off-by-one boundary in {name}() so tests pass.",
                f"Fix the off-by-one boundary in {name}().",
                f"Fix the off-by-one in {name}().",
                f"Repair the off-by-one boundary in {name}().",
                f"Fix {name}() so it matches the repository tests.",
            ):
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
                if (result.get("strategy") == STRATEGY
                        or evidence.get("refusal_kind") == REFUSAL):
                    return result, defect, attempts
            return None, defect, attempts

        def positive(name: str, func: str, calc: str, body: str, expected_source: str) -> None:
            task = f"Fix the off-by-one boundary in {func}() so tests pass."
            repo = make_repo(repo_mod, sub(name), calc, body, task)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            result, defect, attempts = plan_off_by_one(repo, func)
            if result is None:
                check(f"{name}_planned", False,
                      f"no {STRATEGY} response; attempts={attempts[:3]!r}")
                return
            edits = (result.get("plan") or {}).get("edits") or []
            got = edits[0].get("new") if edits else None
            try:
                new_src = (got or "") if (got or "").endswith("\n") else (got or "") + "\n"
                tree = ast.parse(new_src)
                expected = ast.parse(expected_source + "\n")
                planned_ok = (
                    result.get("status") == "planned"
                    and result.get("strategy") == STRATEGY
                    and (defect is None or defect.get("evidence_kind") == STRATEGY)
                    and edits and edits[0].get("path") == "calc.py"
                    and ast.dump(tree) == ast.dump(expected)
                    and (repo / "calc.py").read_text(encoding="utf-8") == before
                )
            except Exception as exc:
                planned_ok = False
                got = f"parse error: {exc!r}"
            check(f"{name}_planned_and_preserves_text", planned_ok,
                  f"status={result.get('status')} strategy={result.get('strategy')} "
                  f"defect_kind={None if defect is None else defect.get('evidence_kind')} "
                  f"edit={got!r} expected={expected_source!r} "
                  f"summary={result.get('summary')!r}")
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

        def refusal(name: str, func: str, calc: str, body: str) -> None:
            task = f"Fix the off-by-one boundary in {func}() so tests pass."
            repo = make_repo(repo_mod, sub(name), calc, body, task)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            result, _defect, attempts = plan_off_by_one(repo, func)
            if result is None:
                check(f"{name}_refused_and_abstain", False,
                      f"no {REFUSAL} response; attempts={attempts[:3]!r}")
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
            ok = (
                result.get("status") == "unsupported"
                and result.get("plan") is None
                and kind == REFUSAL
                and str(result.get("summary") or "").startswith(
                    "Naroth native planner cannot plan this task yet:"
                )
                and classifications == ["honest_abstain", "honest_abstain"]
                and (repo / "calc.py").read_text(encoding="utf-8") == before
            )
            check(f"{name}_refused_and_abstain", ok,
                  f"status={result.get('status')} kind={kind} plan={result.get('plan')!r} "
                  f"summary={result.get('summary')!r} classifications={classifications}")

        positive(
            "guard_boundary_repair",
            "choose",
            "def choose(values, pos):\n"
            "    if pos <= len(values):\n"
            "        return values[pos]\n"
            "    return 'out'\n",
            "self.assertEqual(choose([4, 5], 0), 4)\n"
            "self.assertEqual(choose([4, 5], 2), 'out')",
            "def choose(values, pos):\n"
            "    if pos < len(values):\n"
            "        return values[pos]\n"
            "    return 'out'",
        )
        positive(
            "range_stop_repair",
            "sum_all",
            "def sum_all(values):\n"
            "    total = 0\n"
            "    for i in range(len(values) - 1):\n"
            "        total += values[i]\n"
            "    return total\n",
            "self.assertEqual(sum_all([2, 4, 6]), 12)\n"
            "self.assertEqual(sum_all([]), 0)",
            "def sum_all(values):\n"
            "    total = 0\n"
            "    for i in range(len(values)):\n"
            "        total += values[i]\n"
            "    return total",
        )
        positive(
            "slice_end_repair",
            "take",
            "def take(values, end):\n"
            "    return values[:end - 1]\n",
            "self.assertEqual(take([1, 2, 3], 2), [1, 2])\n"
            "self.assertEqual(take([1, 2, 3], 3), [1, 2, 3])",
            "def take(values, end):\n    return values[:end]",
        )
        positive(
            "counter_compare_repair",
            "tick",
            "def tick(limit):\n"
            "    count = 0\n"
            "    while count < limit - 1:\n"
            "        count += 1\n"
            "    return count\n",
            "self.assertEqual(tick(3), 3)\n"
            "self.assertEqual(tick(0), 0)",
            "def tick(limit):\n"
            "    count = 0\n"
            "    while count < limit:\n"
            "        count += 1\n"
            "    return count",
        )
        positive(
            "skip_first_repair",
            "drop_first",
            "def drop_first(values):\n"
            "    return values[:-1]\n",
            "self.assertEqual(drop_first([1, 2, 3]), [2, 3])\n"
            "self.assertEqual(drop_first([1, 2]), [2])",
            "def drop_first(values):\n    return values[1:]",
        )

        refusal(
            "float_compare_refused",
            "f",
            "def f(items, index):\n"
            "    if index < 2.5:\n"
            "        return items[index]\n"
            "    return None\n",
            "self.assertEqual(f([10, 20], 0), 10)",
        )
        refusal(
            "equality_refused",
            "f",
            "def f(items, index):\n"
            "    if index == len(items):\n"
            "        return True\n"
            "    return False\n",
            "self.assertFalse(f([1, 2], 0))\n"
            "self.assertTrue(f([1, 2], 2))",
        )
        refusal(
            "already_correct_refused",
            "f",
            "def f(items, index):\n"
            "    if index < len(items):\n"
            "        return items[index]\n"
            "    return None\n",
            "self.assertEqual(f([10, 20], 0), 10)\n"
            "self.assertEqual(f([10, 20], 2), None)",
        )
        refusal(
            "alters_behavior_refused",
            "f",
            "def f(items, end):\n    return items[:end - 1]\n",
            "self.assertEqual(f([1, 2, 3], 1), [])\n"
            "self.assertEqual(f([1, 2, 3], 3), [1, 2, 3])",
        )
        refusal(
            "side_effect_refused",
            "f",
            "def limit(items):\n"
            "    return len(items)\n\n"
            "def f(items, index):\n"
            "    if limit(items) <= len(items):\n"
            "        return items[index]\n"
            "    return None\n",
            "self.assertEqual(f([10, 20], 0), 10)",
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
