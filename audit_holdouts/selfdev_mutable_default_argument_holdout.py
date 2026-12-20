#!/usr/bin/env python3
"""Independent holdout for mutable-default-argument repair and refusal guards.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_mutable_default_argument_holdout.py --checkout <path>

The checks use fresh examples and disposable Git toy repositories. They cover
safe fixes for mutable list and dict defaults, edit preservation, selfdev
fixed_verified, and refusals for multiple mutable defaults, call defaults, and
body-also-wrong shapes.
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
STRATEGY = "mutable-default"
REFUSAL = "mutable-default-refused"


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

    with tempfile.TemporaryDirectory(prefix="selfdev-mutable-default-holdout-") as temp:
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

        def plan_mutable(repo: Path, name: str):
            tasks: list[str] = []
            defect = discover_defect(repo, name)
            if defect and isinstance(defect.get("task"), str) and defect["task"]:
                tasks.append(defect["task"])
            for task in (
                f"Fix the mutable default argument in {name}() so tests pass.",
                f"Fix the mutable default argument in {name}().",
                f"Fix the mutable default parameter in {name}().",
                f"Fix mutable-default in {name}().",
                f"Fix {name}() so it does not share a mutable default.",
                f"Fix {name}() so each call gets a fresh default.",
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

        def default_mutable_literal(func: ast.FunctionDef) -> bool:
            for default in list(func.args.defaults) + [
                item for item in func.args.kw_defaults if item is not None
            ]:
                if isinstance(default, (ast.List, ast.Dict, ast.Set, ast.ListComp,
                                        ast.DictComp, ast.SetComp)):
                    return True
                if isinstance(default, ast.Call) and isinstance(default.func, ast.Name) \
                        and default.func.id in ("list", "dict", "set"):
                    return True
            return False

        def positive(name: str, func_name: str, calc: str, body: str,
                     expected_original_expr: str) -> None:
            task = f"Fix the mutable default argument in {func_name}() so tests pass."
            repo = make_repo(repo_mod, sub(name), calc, body, task)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            result, defect, attempts = plan_mutable(repo, func_name)
            if result is None:
                check(f"{name}_planned", False,
                      f"no {STRATEGY} response; attempts={attempts[:3]!r}")
                return
            edits = (result.get("plan") or {}).get("edits") or []
            got = edits[0].get("new") if edits else None
            planned_ok = False
            detail = ""
            try:
                new_src = (got or "") if (got or "").endswith("\n") else (got or "") + "\n"
                tree = ast.parse(new_src)
                func = tree.body[0]
                orig = ast.parse(calc).body[0]
                mapped = [item for item in func.args.defaults
                          if isinstance(item, ast.Constant) and item.value is None]
                body_calls_expected = expected_original_expr in new_src
                planned_ok = (
                    result.get("status") == "planned"
                    and result.get("strategy") == STRATEGY
                    and (defect is None or defect.get("evidence_kind") == STRATEGY)
                    and edits and edits[0].get("path") == "calc.py"
                    and isinstance(func, ast.FunctionDef)
                    and func.name == func_name
                    and len(func.args.args) == len(orig.args.args)
                    and [a.arg for a in func.args.args] == [a.arg for a in orig.args.args]
                    and bool(mapped)
                    and not default_mutable_literal(func)
                    and body_calls_expected
                    and (repo / "calc.py").read_text(encoding="utf-8") == before
                )
                detail = (
                    f"status={result.get('status')} strategy={result.get('strategy')} "
                    f"defect_kind={None if defect is None else defect.get('evidence_kind')} "
                    f"defaults_none={bool(mapped)} mutable_left={default_mutable_literal(func)} "
                    f"body_expr={body_calls_expected} edit={got!r} "
                    f"summary={result.get('summary')!r}"
                )
            except Exception as exc:
                detail = f"parse error: {exc!r}; edit={got!r}"
            check(f"{name}_planned_and_preserves_text", planned_ok, detail)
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
            task = "Fix the mutable default argument in f() so tests pass."
            repo = make_repo(repo_mod, sub(name), calc, body, task)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            result, _defect, attempts = plan_mutable(repo, "f")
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
            "mutable_list_default",
            "add_item",
            "def add_item(item, items=[]):\n"
            "    items.append(item)\n"
            "    return items\n",
            "self.assertEqual(add_item(1), [1])\n"
            "self.assertEqual(add_item(2), [2])\n"
            "self.assertEqual(add_item(3, [9]), [9, 3])",
            "items.append(item)",
        )
        positive(
            "mutable_dict_default",
            "remember",
            "def remember(key, data={}):\n"
            "    data[key] = True\n"
            "    return data\n",
            "self.assertEqual(remember('a'), {'a': True})\n"
            "self.assertEqual(remember('b'), {'b': True})\n"
            "self.assertEqual(remember('c', {'x': 1}), {'x': 1, 'c': True})",
            "data[key] = True",
        )
        positive(
            "mutable_constructor_default",
            "collect",
            "def collect(value, items=list()):\n"
            "    items.append(value)\n"
            "    return items\n",
            "self.assertEqual(collect(1), [1])\n"
            "self.assertEqual(collect(2), [2])",
            "items.append(value)",
        )

        refusal(
            "never_mutated_refused",
            "def f(x, items=[]):\n"
            "    return x + len(items)\n",
            "self.assertEqual(f(2), 2)",
        )
        refusal(
            "immutable_default_refused",
            "def f(x, n=1):\n"
            "    return x + n\n",
            "self.assertEqual(f(2), 3)",
        )
        refusal(
            "decorator_refused",
            "def wrap(func):\n"
            "    return func\n\n"
            "@wrap\n"
            "def f(item, items=[]):\n"
            "    items.append(item)\n"
            "    return items\n",
            "self.assertEqual(f(1), [1])",
        )
        refusal(
            "body_also_wrong_refused",
            "def f(items=[]):\n"
            "    items.append(1)\n"
            "    return len(items)\n",
            "self.assertEqual(f(), 2)\n"
            "self.assertEqual(f(), 2)",
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
