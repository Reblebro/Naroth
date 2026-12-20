#!/usr/bin/env python3
"""Holdout for Worker 9 string-prefix-suffix repair and refusal behavior.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_string_prefix_suffix_holdout.py --checkout <path>

The checks create disposable toy repositories. They cover swapped
startswith/endswith ends, wrong prefix/suffix literals, slice flips, equivalent
slice/call forms, and honest refusal shapes. Refusals must use
refusal_kind=string-prefix-suffix-refused and must not edit the source.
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
STRATEGY = "string-prefix-suffix"
REFUSAL = "string-prefix-suffix-refused"


def load_modules(checkout: Path):
    sys.path.insert(0, str((checkout / "naroth").resolve()))
    from naroth_cli import native_planner, repo as repo_mod, selfdev
    return native_planner, repo_mod, selfdev


def make_repo(repo_mod, root: Path, calc: str, body: str, task=None) -> Path:
    repo = root / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text(calc, encoding="utf-8")
    test = (
        "import unittest\nfrom calc import *\n\nclass T(unittest.TestCase):\n"
        "    def test_case(self):\n"
        + "".join("        " + line + "\n" for line in body.splitlines())
    )
    (repo / "test_calc.py").write_text(test, encoding="utf-8")
    (repo / ".naroth.json").write_text(json.dumps(CONFIG) + "\n", encoding="utf-8")
    if task:
        (repo / "TASK.md").write_text(task.rstrip() + "\n", encoding="utf-8")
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

    with tempfile.TemporaryDirectory(prefix="selfdev-string-prefix-holdout-") as temp:
        base = Path(temp)
        counter = [0]

        def sub(name):
            counter[0] += 1
            root = base / f"{counter[0]:02d}-{name}"
            root.mkdir()
            return root

        def task_candidates(old_expr, new_expr):
            return [
                "Fix the string prefix/suffix check in f().",
                "Fix the string prefix/suffix in f().",
                "Fix the string prefix check in f().",
                "Fix the string suffix check in f().",
                "Fix the string prefix check in f() so tests pass.",
                "Fix the string suffix check in f() so tests pass.",
                "Fix the prefix check in f().",
                "Fix the suffix check in f().",
                "Fix the prefix/suffix check in f().",
                "Fix f() so it matches the repository tests.",
                f"Fix the string prefix/suffix check in f() from {old_expr} to {new_expr}.",
                f"Fix the string prefix/suffix in f() from {old_expr} to {new_expr}.",
                f"Fix the prefix/suffix in f() from {old_expr} to {new_expr}.",
                f"Fix f() from {old_expr} to {new_expr}.",
            ]

        def plan_one(repo, old_expr, new_expr, *, explicit=None, want="planned"):
            tasks = []
            if explicit:
                tasks.append(explicit)
            else:
                try:
                    found = native_planner.discover(repo, test_command=CONFIG["test"])
                    for defect in found.get("defects") or []:
                        if defect.get("function") == "f" and isinstance(defect.get("task"), str):
                            tasks.append(defect["task"])
                except Exception:
                    pass
            for task in task_candidates(old_expr, new_expr):
                if task not in tasks:
                    tasks.append(task)
            attempts = []
            for task in tasks:
                result = native_planner.plan(repo, task, test_command=CONFIG["test"])
                evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
                attempts.append((task, result.get("status"), result.get("strategy"),
                                 evidence.get("refusal_kind"), result.get("summary")))
                if want == "planned" and result.get("status") == "planned" and result.get("strategy") == STRATEGY:
                    return result, attempts
                if want == "refused" and result.get("status") == "unsupported" and evidence.get("refusal_kind") == REFUSAL:
                    return result, attempts
            return None, attempts

        def positive(name, calc, body, old_expr, new_expr, expected_source, explicit=None, task_md=None,
                     require_selfdev=True):
            repo = make_repo(repo_mod, sub(name), calc, body, task=explicit or task_md)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            result, attempts = plan_one(repo, old_expr, new_expr, explicit=explicit)
            if result is None:
                check(f"{name}_planned", False,
                      f"no {STRATEGY} response; attempts={attempts[:4]!r}")
                return
            edits = (result.get("plan") or {}).get("edits") or []
            edit = edits[0] if edits else {}
            got = str(edit.get("new") or "")
            evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
            info = evidence.get("string_prefix_suffix") or evidence.get("string-prefix-suffix") or {}
            planned_ok = (
                result.get("status") == "planned"
                and result.get("strategy") == STRATEGY
                and edit.get("path") == "calc.py"
                and got.rstrip("\n") == expected_source.rstrip("\n")
                and info.get("verified") is True
                and (repo / "calc.py").read_text(encoding="utf-8") == before
            )
            check(f"{name}_planned", planned_ok,
                  f"status={result.get('status')} strategy={result.get('strategy')} "
                  f"edit={edit!r} info={info!r} summary={result.get('summary')!r}")
            if not planned_ok or not require_selfdev:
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
                f"summary={summary!r}",
            )

        def refusal(name, calc, body):
            repo = make_repo(repo_mod, sub(name), calc, body)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            result, attempts = plan_one(repo, "old", "new", want="refused")
            if result is None:
                check(f"{name}_refused_and_abstain", False,
                      f"no {STRATEGY} or {REFUSAL} response; attempts={attempts[:4]!r}")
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
            "swapped_start_to_end",
            'def f(s):\n    return s.startswith("pre")\n',
            'self.assertTrue(f("xpre"))\nself.assertFalse(f("prex"))',
            's.startswith("pre")', 's.endswith("pre")',
            'def f(s):\n    return s.endswith("pre")',
            task_md="Fix the string suffix check in f() so tests pass.",
        )
        positive(
            "swapped_end_to_start",
            'def f(s):\n    return s.endswith("tail")\n',
            'self.assertTrue(f("tailx"))\nself.assertFalse(f("xtail"))',
            's.endswith("tail")', 's.startswith("tail")',
            'def f(s):\n    return s.startswith("tail")',
            task_md="Fix the string prefix check in f() so tests pass.",
        )
        positive(
            "wrong_prefix_literal",
            'def f(s):\n    return s.startswith("cat")\n',
            'self.assertTrue(f("doghouse"))\nself.assertTrue(f("dogma"))\n'
            'self.assertFalse(f("cathouse"))\nself.assertFalse(f("hotdog"))\n'
            'self.assertFalse(f("dollar"))\nself.assertTrue(f("dog"))',
            's.startswith("cat")', 's.startswith("dog")',
            'def f(s):\n    return s.startswith("dog")',
            task_md="Fix the string prefix check in f() so tests pass.",
        )
        positive(
            "wrong_suffix_literal",
            'def f(s):\n    return s.endswith("cat")\n',
            'self.assertTrue(f("house dog"))\nself.assertTrue(f("hotdog"))\n'
            'self.assertFalse(f("house cat"))\nself.assertFalse(f("doghouse"))\n'
            'self.assertFalse(f("fog"))\nself.assertTrue(f("dog"))',
            's.endswith("cat")', 's.endswith("dog")',
            'def f(s):\n    return s.endswith("dog")',
            task_md="Fix the string suffix check in f() so tests pass.",
        )
        positive(
            "slice_prefix_wrong_end_to_suffix_call",
            'def f(s):\n    return s[:3] == "abc"\n',
            'self.assertTrue(f("xxabc"))\nself.assertFalse(f("abcxx"))',
            's[:3] == "abc"', 's.endswith("abc")',
            'def f(s):\n    return s.endswith("abc")',
            task_md="Fix the string suffix check in f() so tests pass.",
        )
        positive(
            "slice_suffix_wrong_end_to_prefix_call",
            'def f(s):\n    return s[-3:] == "xyz"\n',
            'self.assertTrue(f("xyzxx"))\nself.assertFalse(f("xxxyz"))',
            's[-3:] == "xyz"', 's.startswith("xyz")',
            'def f(s):\n    return s.startswith("xyz")',
            task_md="Fix the string prefix check in f() so tests pass.",
        )
        positive(
            "slice_flip_explicit",
            'def f(s):\n    return s[-3:] == "xyz"\n',
            'self.assertTrue(f("xyzxx"))\nself.assertFalse(f("xxxyz"))',
            's[-3:] == "xyz"', 's[:3] == "xyz"',
            'def f(s):\n    return s[:3] == "xyz"',
            explicit='Fix the string prefix check in f() from s[-3:] == "xyz" to s[:3] == "xyz".',
        )
        positive(
            "slice_to_call_explicit",
            'def f(s):\n    return s[:2] == "dog"\n',
            'self.assertTrue(f("doghouse"))\nself.assertFalse(f("xdog"))',
            's[:2] == "dog"', 's.startswith("dog")',
            'def f(s):\n    return s.startswith("dog")',
            explicit='Fix the string prefix check in f() from s[:2] == "dog" to s.startswith("dog").',
        )
        positive(
            "call_to_slice_explicit",
            'def f(s):\n    return s.startswith("dog")\n',
            'self.assertTrue(f("doghouse"))\nself.assertFalse(f("xdog"))',
            's.startswith("dog")', 's[:3] == "dog"',
            'def f(s):\n    return s[:3] == "dog"',
            explicit='Fix the string prefix check in f() from s.startswith("dog") to s[:3] == "dog".',
            require_selfdev=False,
        )

        refusal(
            "base_passes_refused",
            'def f(s):\n    return s.startswith("pre")\n',
            'self.assertTrue(f("prefix"))\nself.assertFalse(f("xprefix"))\n'
            'self.assertTrue(f("pre"))',
        )
        refusal(
            "multiple_prefix_suffix_refused",
            'def f(s):\n    return s.startswith("a") and s.endswith("b")\n',
            'self.assertTrue(f("ab"))\nself.assertTrue(f("axb"))',
        )
        refusal(
            "nonliteral_argument_refused",
            'def f(s):\n    return s.startswith(prefix)\n',
            'self.assertTrue(f("prex"))',
        )
        refusal(
            "ambiguous_prefix_suffix_refused",
            'def f(s):\n    return s.startswith("ab")\n',
            'self.assertTrue(f("abx"))\nself.assertTrue(f("xab"))',
        )
        refusal(
            "non_string_input_refused",
            'def f(s):\n    return s.startswith("pre")\n',
            'self.assertTrue(f(123))',
        )
        refusal(
            "control_flow_refused",
            'def f(s):\n    if s:\n        return s.startswith("pre")\n    return False\n',
            'self.assertTrue(f("prefix"))\nself.assertFalse(f("xprefix"))',
        )
        refusal(
            "regex_refused",
            'import re\n\ndef f(s):\n    return s.startswith(re.compile("pre"))\n',
            'self.assertTrue(f("prefix"))',
        )
        refusal(
            "tuple_refused",
            'def f(s):\n    return s.startswith(("pre", "pr"))\n',
            'self.assertTrue(f("prefix"))',
        )
        refusal(
            "start_end_argument_refused",
            'def f(s):\n    return s.startswith("pre", 1)\n',
            'self.assertTrue(f("xpre"))',
        )
        refusal(
            "side_effect_argument_refused",
            'def touch(s):\n    return s\n\ndef f(s):\n    return s.startswith(touch("pre"))\n',
            'self.assertTrue(f("prefix"))',
        )
        refusal(
            "alters_valid_input_refused",
            'def f(s):\n    return s.endswith("pre")\n',
            'self.assertTrue(f("prefix"))\nself.assertTrue(f("xpre"))',
        )
        refusal(
            "multiple_wrong_checks_refused",
            'def f(s):\n    return s.startswith("pr") and s.endswith("fx")\n',
            'self.assertTrue(f("prefix"))\nself.assertFalse(f("prfix"))\n'
            'self.assertFalse(f("prprefix"))',
        )
        refusal(
            "unproven_string_refused",
            'def f(s):\n    return (s or "").startswith("pre")\n',
            'self.assertTrue(f("pre"))',
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
