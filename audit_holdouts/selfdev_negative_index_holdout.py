#!/usr/bin/env python3
"""Independent holdout checks for Worker 9 negative-index-slice repairs.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_negative_index_holdout.py --checkout <path>

The checks create disposable toy repositories. They never edit the checkout.
They use fresh examples (different constants and inputs from the committed
corpus) for negative index, len-minus index/slice, slice start/stop, and
negative slice bounds, plus independent refusal shapes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

CONFIG = {
    "test": ["python3", "-m", "unittest", "-q"],
    "docker_image": "naroth-test-image-not-present:0",
}
TASK = "Fix the negative-index slice in f() so tests pass."

REPAIRS = [
    ("neg_idx_-3_to_-2",
     "def f(items):\n    return items[-3]\n",
     "self.assertEqual(f([10,20,30,40]), 30)\n"
     "self.assertEqual(f([10,20,30,40,50]), 40)",
     "def f(items):\n    return items[-2]",
     "-3", "-2"),
    ("neg_idx_-4_to_-3",
     "def f(items):\n    return items[-4]\n",
     "self.assertEqual(f([1,2,3,4,5]), 3)\n"
     "self.assertEqual(f([1,2,3,4,5,6]), 4)",
     "def f(items):\n    return items[-3]",
     "-4", "-3"),
    ("slice_start_2_to_1",
     "def f(items):\n    return items[2:]\n",
     "self.assertEqual(f([1,2,3,4]), [2,3,4])\n"
     "self.assertEqual(f([1,2,3,4,5]), [2,3,4,5])",
     "def f(items):\n    return items[1:]",
     "2", "1"),
    ("slice_stop_3_to_4",
     "def f(items):\n    return items[:3]\n",
     "self.assertEqual(f([1,2,3,4,5]), [1,2,3,4])\n"
     "self.assertEqual(f([1,2,3,4,5,6]), [1,2,3,4])",
     "def f(items):\n    return items[:4]",
     "3", "4"),
    ("len_idx_3_to_2",
     "def f(items):\n    return items[len(items) - 3]\n",
     "self.assertEqual(f([10,20,30,40]), 30)\n"
     "self.assertEqual(f([10,20,30,40,50]), 40)",
     "def f(items):\n    return items[len(items) - 2]",
     "len(items) - 3", "len(items) - 2"),
    ("len_slice_3_to_2",
     "def f(items):\n    return items[:len(items) - 3]\n",
     "self.assertEqual(f([1,2,3,4]), [1,2])\n"
     "self.assertEqual(f([1,2,3,4,5]), [1,2,3])",
     "def f(items):\n    return items[:len(items) - 2]",
     "len(items) - 3", "len(items) - 2"),
    ("neg_slice_start_-4_to_-3",
     "def f(items):\n    return items[-4:]\n",
     "self.assertEqual(f([1,2,3,4,5]), [3,4,5])\n"
     "self.assertEqual(f([1,2,3,4]), [2,3,4])",
     "def f(items):\n    return items[-3:]",
     "-4", "-3"),
]

REFUSALS = [
    ("alters_valid",
     "def f(items):\n    return items[-2]\n",
     "self.assertEqual(f([10,20,30]), 30)\n"
     "self.assertEqual(f([10,20]), 10)",
     "alters the result for valid input"),
    ("two_bounds",
     "def f(items):\n    return items[2:4]\n",
     "self.assertEqual(f([1,2,3,4]), [2,3])",
     "more than one bound is wrong"),
    ("side_effect",
     "def pos():\n    return -1\n\ndef f(items):\n    return items[pos()]\n",
     "self.assertEqual(f([10,20]), 20)",
     "call has side effects"),
    ("not_sequence",
     "def f(value):\n    return value[-2]\n",
     "self.assertEqual(f(7), 7)",
     "operand is not a sequence"),
    ("ambiguous",
     "def f(items):\n    return items[-2]\n",
     "self.assertEqual(f([7,5,8,5]), 5)",
     "evidence is ambiguous"),
    ("loop_nonterminate",
     "def f(items, n):\n    total = 0\n    while n > 0:\n"
     "        total += 1\n    return items[-2]\n",
     "self.assertEqual(f([1,2,3], 0), 2)",
     "loop does not terminate"),
]


def load_modules(checkout: Path):
    sys.path.insert(0, str((checkout / "naroth").resolve()))
    from naroth_cli import native_planner, repo as repo_mod, selfdev
    return native_planner, repo_mod, selfdev


def make_repo(repo_mod, root: Path, calc: str, body: str, *, task_md: bool = False) -> Path:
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
    if task_md:
        (repo / "TASK.md").write_text(TASK + "\n", encoding="utf-8")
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

    with tempfile.TemporaryDirectory(prefix="selfdev-negative-index-holdout-") as temp:
        base = Path(temp)
        counter = [0]

        def sub(name: str) -> Path:
            counter[0] += 1
            root = base / f"{counter[0]:02d}-{name}"
            root.mkdir()
            return root

        def check(name: str, ok: bool, detail: str = "") -> None:
            results.append((name, bool(ok), detail))

        for name, calc, body, expected_new, old_text, new_text in REPAIRS:
            repo = make_repo(repo_mod, sub(name), calc, body)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            discovered = native_planner.discover(repo, test_command=CONFIG["test"])
            defects = [d for d in discovered.get("defects") or []
                       if d.get("function") == "f"]
            defect = defects[0] if len(defects) == 1 else {}
            evidence_d = defect.get("negative_index_slice") or {}
            planned = native_planner.plan(repo, TASK, test_command=CONFIG["test"])
            edits = (planned.get("plan") or {}).get("edits") or []
            edit = edits[0] if edits else {}
            evidence_p = (planned.get("evidence") or {}).get("negative_index_slice") or {}
            plan_ok = (
                len(defects) == 1
                and defect.get("evidence_kind") == "negative-index-slice"
                and (evidence_d.get("from"), evidence_d.get("to")) == (old_text, new_text)
                and evidence_d.get("verified") is True
                and planned.get("status") == "planned"
                and planned.get("strategy") == "negative-index-slice"
                and (evidence_p.get("from"), evidence_p.get("to")) == (old_text, new_text)
                and evidence_p.get("verified") is True
                and edit.get("path") == "calc.py"
                and edit.get("new") == expected_new
                and old_text in str(edit.get("old") or "")
                and edit.get("old") != edit.get("new")
                and (repo / "calc.py").read_text(encoding="utf-8") == before
            )
            check(
                f"{name}_planned",
                plan_ok,
                f"defect={defect!r} status={planned.get('status')} "
                f"strategy={planned.get('strategy')} ev={evidence_p!r} "
                f"edit={edit!r} summary={planned.get('summary')!r}",
            )
            if not plan_ok:
                continue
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

        for name, calc, body, expected_reason in REFUSALS:
            repo = make_repo(repo_mod, sub(name), calc, body, task_md=True)
            before = (repo / "calc.py").read_text(encoding="utf-8")
            discovered = native_planner.discover(repo, test_command=CONFIG["test"])
            defects = [d for d in discovered.get("defects") or []
                       if d.get("function") == "f"]
            defect = defects[0] if len(defects) == 1 else {}
            planned = native_planner.plan(repo, TASK, test_command=CONFIG["test"])
            evidence = planned.get("evidence") or {}
            refusal_ok = (
                len(defects) == 1
                and defect.get("evidence_kind") == "negative-index-slice"
                and defect.get("refusal_kind") == "negative-index-slice-refused"
                and expected_reason in str(defect.get("observed") or "")
                and planned.get("status") == "unsupported"
                and planned.get("plan") is None
                and evidence.get("refusal_kind") == "negative-index-slice-refused"
                and expected_reason in str(planned.get("summary") or "")
                and str(planned.get("summary") or "").startswith(
                    "Naroth native planner cannot plan this task yet:")
                and (repo / "calc.py").read_text(encoding="utf-8") == before
            )
            check(
                f"{name}_refused",
                refusal_ok,
                f"defect={defect!r} status={planned.get('status')} "
                f"plan={planned.get('plan')!r} evidence={evidence!r} "
                f"summary={planned.get('summary')!r}",
            )
            if not refusal_ok:
                continue
            summary = selfdev.run_selfdev(repo, level="MAX", full_access=True)
            receipts = summary.get("receipts") or []
            receipt = receipts[0] if receipts else {}
            check(
                f"{name}_selfdev_honest_abstain",
                summary.get("status") == "ok"
                and summary.get("discovered") == 1
                and summary.get("attempted") == 1
                and summary.get("fixed_verified") == 0
                and summary.get("honest_abstain") == 1
                and summary.get("wrong_edits") == 0
                and summary.get("original_unchanged") is True
                and receipt.get("classification") == "honest_abstain"
                and receipt.get("refusal_kind") == "negative-index-slice-refused",
                f"summary={summary!r}",
            )

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
