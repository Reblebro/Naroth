#!/usr/bin/env python3
"""Hidden holdout checks for Worker 9 string-method repair.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_string_method_holdout.py --checkout <path>

The checks create disposable toy repositories. They never edit the checkout.
They test strip/lstrip/rstrip zero-argument repairs, method arguments and
character sets, chained calls, long strings, non-string inputs, control flow,
decorators, async functions, and nested definitions. Refusals must carry
refusal_kind=string-method-refused and classify as honest_abstain.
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

    with tempfile.TemporaryDirectory(prefix="selfdev-string-holdout-") as temp:
        base = Path(temp)
        counter = [0]

        def sub(name: str) -> Path:
            counter[0] += 1
            root = base / f"{counter[0]:02d}-{name}"
            root.mkdir()
            return root

        def check(name: str, ok: bool, detail: str = "") -> None:
            results.append((name, bool(ok), detail))

        def task_for(base_method: str, target_method: str) -> str:
            return f"Fix the string method in f() from {base_method}() to {target_method}()."

        def positive(name: str, base_method: str, target_method: str,
                     calc: str, body: str) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            task = task_for(base_method, target_method)
            result = native_planner.plan(repo, task, test_command=CONFIG["test"])
            info = (result.get("evidence") or {}).get("string_method") or {}
            expected_edit = (
                f"def f(s):\n    return s.{target_method}()"
            )
            got_edit = (result.get("plan") or {}).get("edits", [{}])[0].get("new")
            planned_ok = (
                result.get("status") == "planned"
                and result.get("strategy") == "string-method"
                and got_edit == expected_edit
                and info.get("from") == f"{base_method}()"
                and info.get("to") == f"{target_method}()"
                and info.get("verified") is True
            )
            check(
                f"{name}_planned",
                planned_ok,
                f"status={result.get('status')} strategy={result.get('strategy')} "
                f"edit={got_edit!r} info={info!r} summary={result.get('summary')!r}",
            )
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

        def refusal(name: str, base_method: str, target_method: str,
                    calc: str, body: str, reason: str) -> None:
            repo = make_repo(repo_mod, sub(name), calc, body)
            task = task_for(base_method, target_method)
            result = native_planner.plan(repo, task, test_command=CONFIG["test"])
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
                and kind == "string-method-refused"
                and reason in str(result.get("summary") or "")
                and classifications == ["honest_abstain", "honest_abstain"],
                f"status={result.get('status')} kind={kind} "
                f"summary={result.get('summary')!r} classifications={classifications}",
            )

        # Supported zero-argument repairs, one for each base method. The target
        # is unique because the other methods fail at least one expected value.
        positive(
            "strip_no_argument_repair", "strip", "rstrip",
            "def f(s):\n    return s.strip()\n",
            "self.assertEqual(f('  hi'), '  hi')\n"
            "self.assertEqual(f('hi'), 'hi')",
        )
        positive(
            "lstrip_no_argument_repair", "lstrip", "rstrip",
            "def f(s):\n    return s.lstrip()\n",
            "self.assertEqual(f('  hi'), '  hi')\n"
            "self.assertEqual(f('hi'), 'hi')",
        )
        positive(
            "rstrip_no_argument_repair", "rstrip", "lstrip",
            "def f(s):\n    return s.rstrip()\n",
            "self.assertEqual(f('hi  '), 'hi  ')\n"
            "self.assertEqual(f('hi'), 'hi')",
        )

        methods = ("strip", "lstrip", "rstrip")
        targets = {"strip": "rstrip", "lstrip": "rstrip", "rstrip": "lstrip"}

        for base_method in methods:
            target_method = targets[base_method]
            normal_body = (
                "self.assertEqual(f('  hi'), '  hi')\n"
                "self.assertEqual(f('hi'), 'hi')"
            )

            # Method arguments: a simple string argument and a character set.
            refusal(
                f"{base_method}_simple_string_argument_refused",
                base_method, target_method,
                f"def f(s):\n    return s.{base_method}('-')\n",
                "self.assertEqual(f('-hi-'), 'hi')\n"
                "self.assertEqual(f('hi'), 'hi')",
                "string method must take no arguments",
            )
            refusal(
                f"{base_method}_character_set_refused",
                base_method, target_method,
                f"def f(s):\n    return s.{base_method}('xy')\n",
                "self.assertEqual(f('xyhiyx'), 'hi')\n"
                "self.assertEqual(f('hi'), 'hi')",
                "string method must take no arguments",
            )

            # Chained calls.
            refusal(
                f"{base_method}_chained_call_refused",
                base_method, target_method,
                f"def f(s):\n    return s.{base_method}().{target_method}()\n",
                normal_body,
                "more than one candidate method call",
            )

            # String longer than 64 characters.
            long_value = " " + "a" * 63 + " "
            refusal(
                f"{base_method}_long_string_refused",
                base_method, target_method,
                f"def f(s):\n    return s.{base_method}()\n",
                f"self.assertEqual(f({long_value!r}), 'a')\n"
                "self.assertEqual(f('hi'), 'hi')",
                "string argument is not a bounded string",
            )

            # Non-string input.
            refusal(
                f"{base_method}_non_string_input_refused",
                base_method, target_method,
                f"def f(s):\n    return s.{base_method}()\n",
                "self.assertEqual(f(123), 123)\n"
                "self.assertEqual(f('hi'), 'hi')",
                "string argument is not a bounded string",
            )

            # Control flow in the body.
            refusal(
                f"{base_method}_control_flow_refused",
                base_method, target_method,
                "def f(s):\n"
                "    if s:\n"
                f"        return s.{base_method}()\n"
                f"    return s.{base_method}()\n",
                normal_body,
                "nested or unsupported control flow",
            )

            # Decorated target.
            refusal(
                f"{base_method}_decorator_refused",
                base_method, target_method,
                "@deco\n"
                "def f(s):\n"
                f"    return s.{base_method}()\n",
                normal_body,
                "function f is decorated",
            )

            # Async target.
            refusal(
                f"{base_method}_async_refused",
                base_method, target_method,
                "async def f(s):\n"
                f"    return s.{base_method}()\n",
                normal_body,
                "function f is async",
            )

            # Nested definition inside the target.
            refusal(
                f"{base_method}_nested_inside_refused",
                base_method, target_method,
                "def f(s):\n"
                "    def helper(x):\n"
                "        return x\n"
                f"    return s.{base_method}()\n",
                normal_body,
                "function body contains nested definitions",
            )

            # Target function nested inside another function.
            refusal(
                f"{base_method}_nested_target_refused",
                base_method, target_method,
                "def outer():\n"
                "    def f(s):\n"
                f"        return s.{base_method}()\n"
                "    return f\n",
                "self.assertEqual(outer()('  hi'), '  hi')\n"
                "self.assertEqual(outer()('hi'), 'hi')",
                "function f is nested",
            )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
