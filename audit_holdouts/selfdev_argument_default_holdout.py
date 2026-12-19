#!/usr/bin/env python3
"""Hidden holdout checks for Worker 9 argument-default repair.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_argument_default_holdout.py --checkout <path>

The checks create disposable toy repositories. They never edit the checkout.
They test direct fixes for int, float, str, bool, and None defaults, refusal
cases for mutable, call/name, ambiguous, body-also-wrong, and keyword-only
shapes, and preservation of parameter order, annotations, and function body.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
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

    with tempfile.TemporaryDirectory(prefix="selfdev-default-holdout-") as temp:
        base = Path(temp)
        counter = [0]

        def sub(name: str) -> Path:
            counter[0] += 1
            root = base / f"{counter[0]:02d}-{name}"
            root.mkdir()
            return root

        def check(name: str, ok: bool, detail: str = "") -> None:
            results.append((name, bool(ok), detail))

        def task_candidates(name: str, old: str, new: str) -> list[str]:
            return [
                f"Fix the argument default in {name}() from {old} to {new}.",
                f"Fix the default argument in {name}() from {old} to {new}.",
                f"Fix the default value in {name}() from {old} to {new}.",
                f"Fix argument-default in {name}() from {old} to {new}.",
                f"Fix {name}() default argument from {old} to {new}.",
                f"Fix the argument default in {name}().",
                f"Fix the default argument in {name}().",
                f"Fix {name}() so it matches the repository tests.",
            ]

        def discover_task(repo: Path, name: str) -> str | None:
            try:
                found = native_planner.discover(repo, test_command=CONFIG["test"])
            except Exception:
                return None
            for defect in found.get("defects") or []:
                if defect.get("function") == name:
                    task = defect.get("task")
                    if isinstance(task, str) and task:
                        return task
            return None

        def plan_default(repo: Path, name: str, old: str, new: str):
            tasks: list[str] = []
            found = discover_task(repo, name)
            if found:
                tasks.append(found)
            for task in task_candidates(name, old, new):
                if task not in tasks:
                    tasks.append(task)
            attempts = []
            for task in tasks:
                result = native_planner.plan(repo, task, test_command=CONFIG["test"])
                evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
                attempts.append((
                    task,
                    result.get("status"),
                    result.get("strategy"),
                    evidence.get("refusal_kind"),
                    result.get("summary"),
                ))
                if result.get("strategy") == "argument-default" or evidence.get("refusal_kind") == "argument-default-refused":
                    return result, attempts
            return None, attempts

        def positive(name: str, calc: str, body: str, old: str, new: str,
                     expected_edit: str) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            result, attempts = plan_default(repo, "f", old, new)
            if result is None:
                check(f"{name}_planned", False,
                      f"no argument-default response; attempts={attempts[:3]!r}")
                return
            got_edit = (result.get("plan") or {}).get("edits", [{}])[0].get("new")
            planned_ok = (
                result.get("status") == "planned"
                and result.get("strategy") == "argument-default"
                and got_edit == expected_edit
            )
            check(
                f"{name}_planned_and_preserves_text",
                planned_ok,
                f"status={result.get('status')} strategy={result.get('strategy')} "
                f"edit={got_edit!r} expected={expected_edit!r} summary={result.get('summary')!r}",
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

        def refusal(name: str, calc: str, body: str, old: str, new: str) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            result, attempts = plan_default(repo, "f", old, new)
            if result is None:
                check(f"{name}_refused_and_abstain", False,
                      f"no argument-default refusal; attempts={attempts[:3]!r}")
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
                and kind == "argument-default-refused"
                and str(result.get("summary") or "").startswith(
                    "Naroth native planner cannot plan this task yet:"
                )
                and classifications == ["honest_abstain", "honest_abstain"],
                f"status={result.get('status')} kind={kind} "
                f"summary={result.get('summary')!r} classifications={classifications}",
            )

        # Direct fixes for each requested default type.
        positive(
            "int_default_repair",
            "def f(x=1):\n    return x\n",
            "self.assertEqual(f(), 7)\n"
            "self.assertEqual(f(9), 9)",
            "1", "7",
            "def f(x=7):\n    return x",
        )
        positive(
            "float_default_repair",
            "def f(x=1.0):\n    return x\n",
            "self.assertEqual(f(), 2.5)\n"
            "self.assertEqual(f(9.0), 9.0)",
            "1.0", "2.5",
            "def f(x=2.5):\n    return x",
        )
        positive(
            "str_default_repair",
            "def f(x='old'):\n    return x\n",
            "self.assertEqual(f(), 'new')\n"
            "self.assertEqual(f('ok'), 'ok')",
            "'old'", "'new'",
            "def f(x='new'):\n    return x",
        )
        positive(
            "bool_default_repair",
            "def f(x=False):\n    return x\n",
            "self.assertEqual(f(), True)\n"
            "self.assertEqual(f(False), False)",
            "False", "True",
            "def f(x=True):\n    return x",
        )
        positive(
            "none_default_repair",
            "def f(x='missing'):\n    return x\n",
            "self.assertEqual(f(), None)\n"
            "self.assertEqual(f('ok'), 'ok')",
            "'missing'", "None",
            "def f(x=None):\n    return x",
        )
        positive(
            "annotations_order_body_preserved",
            "def f(a: int, b: str = 'old') -> str:\n"
            "    \"\"\"Return b unchanged.\"\"\"\n"
            "    return b\n",
            "self.assertEqual(f(1), 'new')\n"
            "self.assertEqual(f(1, 'ok'), 'ok')",
            "'old'", "'new'",
            "def f(a: int, b: str = 'new') -> str:\n"
            "    \"\"\"Return b unchanged.\"\"\"\n"
            "    return b",
        )

        # Refusal cases.
        refusal(
            "mutable_default_refused",
            "def f(x=[]):\n    return x\n",
            "self.assertEqual(f(), [1])\n"
            "self.assertEqual(f([2]), [2])",
            "[]", "[1]",
        )
        refusal(
            "name_default_refused",
            "DEFAULT = 1\n\n"
            "def f(x=DEFAULT):\n    return x\n",
            "self.assertEqual(f(), 7)\n"
            "self.assertEqual(f(9), 9)",
            "DEFAULT", "7",
        )
        refusal(
            "call_default_refused",
            "def make_default():\n    return 1\n\n"
            "def f(x=make_default()):\n    return x\n",
            "self.assertEqual(f(), 7)\n"
            "self.assertEqual(f(9), 9)",
            "make_default()", "7",
        )
        refusal(
            "ambiguous_default_refused",
            "def f(a=0, b=0):\n    return a + b\n",
            "self.assertEqual(f(), 2)\n"
            "self.assertEqual(f(1, 1), 2)",
            "0", "2",
        )
        refusal(
            "body_also_wrong_refused",
            "def f(x=0):\n    return 0\n",
            "self.assertEqual(f(), 5)\n"
            "self.assertEqual(f(5), 0)",
            "0", "5",
        )
        refusal(
            "keyword_only_default_refused",
            "def f(*, x=1):\n    return x\n",
            "self.assertEqual(f(x=1), 1)\n"
            "self.assertEqual(f(x=9), 9)",
            "1", "7",
        )
        refusal(
            "mixed_keyword_only_default_refused",
            "def f(a, *, x=1):\n    return a + x\n",
            "self.assertEqual(f(1), 3)\n"
            "self.assertEqual(f(1, x=9), 10)",
            "1", "2",
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
