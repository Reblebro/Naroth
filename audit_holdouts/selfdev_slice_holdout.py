#!/usr/bin/env python3
"""Hidden holdout checks for Worker 9 slice-boundary repair.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_slice_holdout.py --checkout <path>

The checks create disposable toy repositories. They never edit the checkout.
They cover the bounded repair, refusal labels, wrong-edit traps, and parameter
shape boundaries recorded in collaboration/selfdev-champ.md.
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
TASK = "Fix the slice boundary in f() from values[:n + 1] to values[:n]."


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

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, bool(ok), detail))

    def run_plan(root: Path, calc: str, body: str, task: str = TASK):
        repo = make_repo(repo_mod, root, calc, body)
        result = native_planner.plan(repo, task, test_command=CONFIG["test"])
        kind = (result.get("evidence") or {}).get("refusal_kind")
        return repo, result, kind

    def expect_planned(name: str, root: Path, calc: str, body: str, edit: str,
                       task: str = TASK) -> None:
        _repo, result, _kind = run_plan(root, calc, body, task)
        got = (result.get("plan") or {}).get("edits", [{}])[0].get("new")
        check(name, result.get("status") == "planned"
              and result.get("strategy") == "slice-boundary" and got == edit,
              f"status={result.get('status')} strategy={result.get('strategy')} edit={got!r}")

    def expect_refused(name: str, root: Path, calc: str, body: str,
                       reason: str = "") -> None:
        _repo, result, kind = run_plan(root, calc, body)
        ok = result.get("status") == "unsupported" and kind == "slice-boundary-refused"
        if reason:
            ok = ok and reason in str(result.get("summary") or "")
        check(name, ok, f"status={result.get('status')} kind={kind} summary={result.get('summary')!r}")

    prefix = "def f(values, n):\n    return values[:n + 1]\n"
    prefix_body = (
        "self.assertEqual(f([1, 2, 3], 0), [])\n"
        "self.assertEqual(f([1, 2, 3], 2), [1, 2])\n"
        "self.assertEqual(f([1, 2, 3], 3), [1, 2, 3])"
    )
    suffix = "def f(values, i):\n    return values[i - 1:]\n"
    suffix_body = (
        "self.assertEqual(f([1, 2, 3], 0), [1, 2, 3])\n"
        "self.assertEqual(f([1, 2, 3], 1), [2, 3])\n"
        "self.assertEqual(f([1, 2, 3], 4), [])"
    )
    zero = "def f(values, n):\n    return values[:n]\n"
    zero_body = (
        "self.assertEqual(f([1, 2, 3], 1), [1, 2])\n"
        "self.assertEqual(f([], 0), [])"
    )

    with tempfile.TemporaryDirectory(prefix="selfdev-slice-holdout-") as temp:
        base = Path(temp)
        n = [0]

        def sub(name: str) -> Path:
            n[0] += 1
            root = base / f"{n[0]:02d}-{name}"
            root.mkdir()
            return root

        expect_planned(
            "prefix_offset_plus_one_repair", sub("prefix"),
            prefix, prefix_body,
            "def f(values, n):\n    return values[:n]",
        )
        expect_planned(
            "suffix_offset_minus_one_repair", sub("suffix"),
            suffix, suffix_body,
            "def f(values, i):\n    return values[i:]",
            "Fix the slice boundary in f() from values[i - 1:] to values[i:].",
        )
        expect_planned(
            "zero_offset_unique_repair", sub("zero"),
            zero, zero_body,
            "def f(values, n):\n    return values[:n + 1]",
            "Fix the slice boundary in f() from values[:n] to values[:n + 1].",
        )

        # Refusal boundaries.
        expect_refused(
            "ambiguous_adjacent_offsets_refused", sub("ambiguous"),
            zero,
            "self.assertEqual(f([1, 2], -1), [])\nself.assertEqual(f([], 0), [])",
            "several adjacent slice-boundary changes",
        )
        expect_refused(
            "base_passes_refused", sub("basepass"), prefix,
            "self.assertEqual(f([1, 2, 3], 2), [1, 2, 3])\n"
            "self.assertEqual(f([1, 2, 3], 3), [1, 2, 3])",
            "tests do not fail at base",
        )
        expect_refused(
            "candidate_fails_refused", sub("altfail"), prefix,
            "self.assertEqual(f([1, 2, 3], 0), [])\n"
            "self.assertEqual(f([1, 2, 3], 1), [999])\n"
            "self.assertEqual(f([1, 2, 3], 3), [1, 2, 3])",
            "tests do not pass with exactly one adjacent slice-boundary change",
        )
        expect_refused(
            "no_control_example_refused", sub("nocontrol"), prefix,
            "self.assertEqual(f([1, 2, 3], 0), [])\n"
            "self.assertEqual(f([1, 2, 3], 2), [1, 2])",
            "tests do not pin a control example where base passes",
        )
        normal = native_planner.plan(
            make_repo(repo_mod, sub("classify-repo"), prefix, "self.assertEqual(f([1, 2], 0), [1, 2])"),
            TASK, test_command=CONFIG["test"],
        )
        classifications = []
        for baseline in ("passed", "failed"):
            report = {
                "status": "planner_failed",
                "planner": {"evidence": normal.get("evidence")},
                "tests": {"baseline": {"status": baseline}, "after": {"status": baseline}},
                "changed_files": [],
            }
            classifications.append(selfdev._classify(
                report, original_unchanged=True, work_branch_ok=True,
            ))
        check("ordinary_refusal_classifies_honest_abstain",
              classifications == ["honest_abstain", "honest_abstain"],
              f"classifications={classifications}")

        expect_refused(
            "duplicate_function_text_refused", sub("duplicate"),
            "def f(values, n):\n    return values[:n + 1]\n\n"
            "NOTE = \"\"\"def f(values, n):\n    return values[:n + 1]\"\"\"\n",
            prefix_body,
            "could not build a unique slice-boundary edit",
        )
        expect_refused(
            "slice_step_refused", sub("step"),
            "def f(values, n):\n    return values[n + 1::1]\n", prefix_body,
            "slice step is not supported",
        )

        # Documented shape: sequence is the first parameter; bound is second.
        expect_refused(
            "reversed_parameter_order_refused_by_docs", sub("reversed"),
            "def f(n, values):\n    return values[:n + 1]\n",
            "self.assertEqual(f(0, [1, 2, 3]), [])\n"
            "self.assertEqual(f(2, [1, 2, 3]), [1, 2])\n"
            "self.assertEqual(f(3, [1, 2, 3]), [1, 2, 3])",
        )

        # Refusal labels and classification for non-simple parameter shapes.
        shape_cases = {
            "default_parameter": (
                "def f(values, n=0):\n    return values[:n + 1]\n",
                "target function needs exactly two simple positional parameters",
            ),
            "keyword_only_parameter": (
                "def f(values, *, n):\n    return values[:n + 1]\n",
                "target function needs exactly two simple positional parameters",
            ),
            "positional_only_parameters": (
                "def f(values, n, /):\n    return values[:n + 1]\n",
                "target function needs exactly two simple positional parameters",
            ),
            "vararg_parameter": (
                "def f(values, *n):\n    return values[:n + 1]\n",
                "target function needs exactly two simple positional parameters",
            ),
        }
        for label, (source, reason) in shape_cases.items():
            root = sub(label)
            repo, result, kind = run_plan(root, source, prefix_body)
            report = {
                "status": "planner_failed",
                "planner": {"evidence": result.get("evidence")},
                "tests": {"baseline": {"status": "passed"}, "after": {"status": "passed"}},
                "changed_files": [],
            }
            classification = selfdev._classify(
                report, original_unchanged=True, work_branch_ok=True,
            )
            check(
                f"{label}_refusal_kind_and_abstain",
                result.get("status") == "unsupported"
                and result.get("summary", "").startswith("Naroth native planner cannot plan this task yet:")
                and reason in str(result.get("summary") or "")
                and kind == "slice-boundary-refused"
                and classification == "honest_abstain",
                f"status={result.get('status')} kind={kind} summary={result.get('summary')!r} "
                f"classification={classification}",
            )

        # Wrong-edit trap: planner sees literal examples only, but the actual
        # test suite rejects the edit. Selfdev must not mark it fixed_verified.
        dynamic = make_repo(
            repo_mod, sub("dynamic"),
            prefix,
            "self.assertEqual(f([1, 2, 3], 0), [])\n"
            "self.assertEqual(f([1, 2, 3], 3), [1, 2, 3])",
        )
        test = (
            "import unittest\n"
            "from calc import *\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_literal(self):\n"
            "        self.assertEqual(f([1, 2, 3], 0), [])\n"
            "        self.assertEqual(f([1, 2, 3], 3), [1, 2, 3])\n"
            "    def test_dynamic(self):\n"
            "        values = [1, 2, 3]\n"
            "        self.assertEqual(f(values, 2), [1, 2, 3])\n"
        )
        (dynamic / "test_calc.py").write_text(test, encoding="utf-8")
        repo_mod.git(dynamic, "add", ".")
        repo_mod.git(dynamic, "-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                     "commit", "-m", "dynamic assertion")
        summary = selfdev.run_selfdev(dynamic, level="MAX", full_access=True)
        check(
            "nonliteral_assertion_wrong_edit_not_fixed",
            summary.get("fixed_verified") == 0 and summary.get("wrong_edits") == 1
            and summary.get("original_unchanged") is True,
            f"fixed_verified={summary.get('fixed_verified')} "
            f"wrong_edits={summary.get('wrong_edits')} "
            f"original_unchanged={summary.get('original_unchanged')}",
        )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
