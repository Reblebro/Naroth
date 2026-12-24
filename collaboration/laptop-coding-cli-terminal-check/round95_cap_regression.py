#!/usr/bin/env python3
"""Round 95 cap regression checks C1-C5, adapted from the Round 93 attacks.

Confirms the 4-step plan cap is unchanged at head 7038ea86.  Uses temp fixtures
and does not change product code.  Writes round95_cap_regression.json.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from unittest import mock

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "7038ea86b7dbe0a2b9b079972e92f4e86dcacd96"
PARENT_HEAD = "f5d8113fcc18ce6e8432b11f835683e3c948976f"
OLD_TARGET = Path("/tmp/naroth-cli-head-r94-24405f95")
TARGET = Path("/tmp/naroth-cli-head-r95-24405f95")

BATCH14_CALC = (
    'RESET = "\\x1b[0m"\n\n'
    "def _render_ansi_range(visible: str, prefixes: list[str], active_before: list[str],\n"
    "                       start: int, end: int) -> str:\n"
    "    if start >= end:\n"
    '        return ""\n'
    '    out = active_before[start] if start < len(active_before) else ""\n'
    "    for index in range(start, end):\n"
    "        if index < start:\n"
    "            out += prefixes[index]\n"
    "        out += visible[index]\n"
    "    if end == len(visible):\n"
    "        out += prefixes[len(visible)]\n"
    '    if "\\x1b[" in out and not out.endswith(RESET):\n'
    "        out += RESET\n"
    "    return out\n"
)
BATCH14_TASK = (
    "Fix calc._render_ansi_range; include prefixes only after the first visible character."
)
RETRY_CALC = "def add(a, b):\n    return 0\n"
RETRY_TEST = (
    "import unittest\nfrom calc import add\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_wrong(self):\n"
    "        self.assertEqual(add(2, 3), 99)\n"
)
THREE_CALC = "def ratio(a, b):\n    return a + b\n"
THREE_TEST = (
    "import unittest\nfrom calc import ratio\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_ratio(self):\n"
    "        self.assertEqual(ratio(7, 2), 3)\n"
    "        self.assertEqual(ratio(9, 3), 3)\n"
    "        self.assertEqual(ratio(5, 2), 2)\n"
)
GAP_CALC = "def gap(a, b):\n    return 0\n"
GAP_TEST = (
    "import unittest\nfrom calc import gap\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_gap(self):\n"
    "        self.assertEqual(gap(0, 0), 0)\n"
)
AVG_CALC = "def avg(a, b):\n    return 0\n"
AVG_TEST = (
    "import unittest\nfrom calc import avg\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_avg(self):\n"
    "        self.assertEqual(avg(7, 2), 4)\n"
    "        self.assertEqual(avg(9, 3), 6)\n"
)
DBL_CALC = "def dbl(a, b):\n    return 0\n"
DBL_TEST = (
    "import unittest\nfrom calc import dbl\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_dbl(self):\n"
    "        self.assertEqual(dbl(3, 4), 14)\n"
    "        self.assertEqual(dbl(1, 2), 6)\n"
)


def batch14_test() -> str:
    esc = "\x1b"
    calls = [
        (("abc", ["P0", "P1", "P2", "P3"], ["A0", "A1", "A2", "A3"], 1, 3), "A1bP2cP3"),
        (("abcde", ["P0", "P1", "P2", "P3", "P4", "P5"], ["A0", "A1", "A2", "A3"], 4, 5), "eP5"),
        (("abc", ["P0", "P1", "P2", "P3"], ["A0", "A1", "A2", "A3"], 2, 2), ""),
        (("abc", ["P0", "P1", "P2", "P3"], [], 0, 2), "aP1b"),
        (("ab", ["P0", "P1", "P2"], ["", esc + "[1m"], 1, 2), esc + "[1mbP2" + esc + "[0m"),
    ]
    lines = [
        "import unittest", "from calc import _render_ansi_range", "",
        "class T(unittest.TestCase):", "    def test_render_range(self):",
    ]
    for args, expected in calls:
        literal_args = ", ".join(repr(value) for value in args)
        lines.append(
            f"        self.assertEqual(_render_ansi_range({literal_args}), {expected!r})"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    head = subprocess.run(
        ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    from naroth_cli import core, native_planner, repo as repo_mod, runner, theme  # noqa: E402

    checks: list[dict] = []
    detail: dict = {"checked_head": head, "expected_head": EXPECTED_HEAD, "target": str(TARGET)}

    def add(cid: str, name: str, passed: bool, evidence: str) -> None:
        checks.append({"id": cid, "name": name, "passed": bool(passed),
                       "outcome": "PASS" if passed else "FAIL", "evidence": evidence})
        print(cid, "PASS" if passed else "FAIL", evidence[:500], flush=True)

    def make_repo(root: Path, name: str, calc: str, test: str) -> Path:
        repo = root / name
        repo.mkdir(parents=True)
        (repo / "calc.py").write_text(calc, encoding="utf-8")
        (repo / "test_calc.py").write_text(test, encoding="utf-8")
        (repo / ".naroth.json").write_text(
            json.dumps({"test": ["python3", "-m", "unittest", "-q"],
                        "docker_image": "missing:0"}, indent=2) + "\n",
            encoding="utf-8",
        )
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "initial fixture")
        return repo

    def plan_row(res: dict) -> str:
        return dict(theme.step_rows({"planner": res, "status": res.get("status")})).get("plan", "")

    def plan_rows_ok(res: dict) -> bool:
        cap = res.get("step_cap")
        row = plan_row(res)
        return (isinstance(cap, int) and not isinstance(cap, bool) and cap > 0
                and f"step cap={cap}" in row)

    product_text = (TARGET / "naroth" / "naroth_cli" / "native_planner.py").read_bytes()
    old_product = (OLD_TARGET / "naroth" / "naroth_cli" / "native_planner.py").read_bytes()
    def planner_funcs(data: bytes) -> dict[str, str]:
        tree = ast.parse(data.decode("utf-8"))
        out = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[node.name] = ast.dump(node, include_attributes=False)
        return out
    old_funcs = planner_funcs(old_product)
    new_funcs = planner_funcs(product_text)
    changed_funcs = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
    added_funcs = sorted(set(new_funcs) - set(old_funcs))
    removed_funcs = sorted(set(old_funcs) - set(new_funcs))
    cap_func_same = old_funcs.get("plan_step_cap") == new_funcs.get("plan_step_cap")
    c0_ok = (changed_funcs == ["_plan_impl", "plan"]
             and added_funcs == ["_clean_callers"]
             and not removed_funcs and cap_func_same)
    add("C0-NATIVE-PLANNER-CAP-PLUMBING-ONLY",
        "native_planner.py differs from Round 94 only by _clean_callers and callers plumbing in plan/_plan_impl; plan_step_cap and other functions are unchanged",
        c0_ok,
        f"changed_funcs={changed_funcs}; added_funcs={added_funcs}; removed_funcs={removed_funcs}; "
        f"plan_step_cap_same={cap_func_same}; sha256={hashlib.sha256(product_text).hexdigest()}.")

    with tempfile.TemporaryDirectory(prefix="naroth-r94-cap-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            def unavailable(*_args, **_kwargs):
                raise runner.RunnerUnavailable("docker missing in test")

            # C1
            batch_repo = make_repo(root, "c1-batch14", BATCH14_CALC, batch14_test())
            with mock.patch.object(runner, "docker_image_id", side_effect=unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                batch_report = core.run_task(batch_repo, task=BATCH14_TASK,
                                             level="Smart", allow_tests=True)
            bp = batch_report.get("planner", {})
            brows = dict(theme.step_rows(batch_report))
            brendered = theme.render_task_report(batch_report, level="Smart", color=False, width=80)
            work_copy = Path(batch_report["work_copy"]) / "calc.py" if batch_report.get("work_copy") else None
            work_text = work_copy.read_text(encoding="utf-8") if work_copy and work_copy.exists() else None
            expected_work = BATCH14_CALC.replace("if index < start:", "if index > start:")
            c1_ok = (
                batch_report.get("status") == "passed_unverified"
                and bp.get("strategy") == "example-repair"
                and bp.get("steps") == 3
                and bp.get("attempts") == 1
                and bp.get("step_budget") == 8
                and bp.get("step_cap") == 4
                and bp.get("chain_cap") == 4
                and bp.get("evidence", {}).get("expression") == "index > start"
                and batch_report.get("changed_files") == ["calc.py"]
                and work_text == expected_work
                and batch_report.get("diff") is not None
                and "step cap=4" in (brows.get("plan") or "")
                and "steps: 3" in brendered
                and "step cap: 4" in brendered
                and "steps: 5" not in brendered
                and "NOT_PLANNED" not in brendered
                and plan_rows_ok(bp)
            )
            native_batch = native_planner.plan(
                batch_repo, BATCH14_TASK, step_budget=8, retry_budget=1,
                test_command=["python3", "-B", "-m", "unittest", "-q"],
            )
            add("C1-BATCH14-SMART",
                "batch14 fixture through core.run_task Smart stops at 3 steps under cap 4",
                c1_ok,
                f"status={batch_report.get('status')}; strategy={bp.get('strategy')}; steps={bp.get('steps')}; "
                f"attempts={bp.get('attempts')}; step_budget={bp.get('step_budget')}; step_cap={bp.get('step_cap')}; "
                f"chain_cap={bp.get('chain_cap')}; expression={bp.get('evidence', {}).get('expression')}; "
                f"changed={batch_report.get('changed_files')}; work_copy_matches={work_text == expected_work}; "
                f"plan_row={brows.get('plan')!r}; rendered_has_steps3={'steps: 3' in brendered}; "
                f"rendered_has_stepcap4={'step cap: 4' in brendered}; rendered_has_steps5={'steps: 5' in brendered}; "
                f"native_plan steps={native_batch.get('steps')} status={native_batch.get('status')} "
                f"cap={native_batch.get('step_cap')} budget={native_batch.get('step_budget')}; "
                f"native row ok={plan_rows_ok(native_batch)}.")
            detail["C1"] = {
                "core": {"status": batch_report.get("status"), "steps": bp.get("steps"),
                         "attempts": bp.get("attempts"), "step_budget": bp.get("step_budget"),
                         "step_cap": bp.get("step_cap"), "plan_row": brows.get("plan")},
                "native": {"status": native_batch.get("status"), "steps": native_batch.get("steps"),
                           "attempts": native_batch.get("attempts"),
                           "step_budget": native_batch.get("step_budget"),
                           "step_cap": native_batch.get("step_cap")},
            }

            # C2
            retry_repo = make_repo(root, "c2-retry", RETRY_CALC, RETRY_TEST)
            retry_matrix = {}
            c2_bad = []
            for budget in (4, 8, 40, 80):
                for retry in (0, 1, 5):
                    res = native_planner.plan(
                        retry_repo, "Make add return the sum of a and b.",
                        step_budget=budget, retry_budget=retry,
                        test_command=["python3", "-B", "-m", "unittest", "-q"],
                    )
                    passes = res.get("evidence", {}).get("fallback_passes", [])
                    fb_steps = sum((item.get("steps") or 0) for item in passes)
                    cap = min(budget, 4)
                    item_ok = (
                        res.get("step_budget") == budget
                        and res.get("step_cap") == cap
                        and res.get("chain_cap") == 4
                        and isinstance(res.get("steps"), int)
                        and 0 <= res["steps"] <= cap
                        and fb_steps <= cap
                        and all((p.get("steps") or 0) <= cap for p in passes)
                        and res.get("attempts") <= retry + 1
                        and plan_rows_ok(res)
                    )
                    key = f"{budget}/{retry}"
                    retry_matrix[key] = {
                        "status": res.get("status"), "steps": res.get("steps"),
                        "attempts": res.get("attempts"), "step_budget": res.get("step_budget"),
                        "step_cap": res.get("step_cap"), "chain_cap": res.get("chain_cap"),
                        "fallback_count": len(passes), "fallback_steps": fb_steps,
                        "fallback": [(p.get("pass"), p.get("strategy"), p.get("steps")) for p in passes],
                        "summary": str(res.get("summary"))[:200],
                    }
                    if not item_ok:
                        c2_bad.append(key)
            add("C2-RETRY-MATRIX-BUDGETS-RETRIES",
                "Retry matrix budgets 4/8/40/80 x retries 0/1/5 keeps steps, fallback passes and attempts within the cap",
                not c2_bad,
                f"bad={c2_bad}; matrix={retry_matrix}.")
            detail["C2"] = retry_matrix

            # C3
            core_results = {}
            c3_bad = []
            for level in ("Smart", "MAX"):
                with mock.patch.object(runner, "docker_image_id", side_effect=unavailable), \
                        contextlib.redirect_stderr(io.StringIO()):
                    report = core.run_task(retry_repo, task="Make add return the sum of a and b.",
                                           level=level, allow_tests=True)
                pl = report.get("planner", {})
                steps = pl.get("steps")
                cap = pl.get("step_cap")
                rows = dict(theme.step_rows(report))
                rendered = theme.render_task_report(report, level=level, color=False, width=80)
                item_ok = (
                    report.get("status") == "planner_failed"
                    and isinstance(steps, int) and 0 <= steps <= 4
                    and cap == 4
                    and pl.get("chain_cap") == 4
                    and report.get("changed_files") == []
                    and "step cap=4" in (rows.get("plan") or "")
                    and f"steps: {steps}" in rendered
                    and "step cap: 4" in rendered
                    and "steps: 21" not in rendered
                    and "attempts: 6" not in rendered
                )
                core_results[level] = {
                    "status": report.get("status"), "steps": steps, "attempts": pl.get("attempts"),
                    "step_budget": pl.get("step_budget"), "step_cap": cap,
                    "retry_budget": pl.get("retry_budget"),
                    "changed_files": report.get("changed_files"),
                    "plan_row": rows.get("plan"),
                    "has_steps_row": f"steps: {steps}" in rendered,
                    "has_stepcap_row": "step cap: 4" in rendered,
                    "has_steps21": "steps: 21" in rendered,
                    "has_attempts6": "attempts: 6" in rendered,
                    "summary": str(report.get("error") or "")[:200],
                }
                if not item_ok:
                    c3_bad.append(level)
            add("C3-CORE-SMART-MAX-RETRY-FIXTURE",
                "Retry fixture through core.run_task Smart and MAX gives planner_failed with steps <= 4 and matching rows",
                not c3_bad,
                f"bad={c3_bad}; results={core_results}.")
            detail["C3"] = core_results

            # C4
            three_repo = make_repo(root, "c4-three", THREE_CALC, THREE_TEST)
            three_results = {}
            c4_bad = []
            for budget in (4, 8, 80):
                res = native_planner.plan(
                    three_repo, "Fix calc.ratio so the tests pass.",
                    step_budget=budget, retry_budget=1,
                    test_command=["python3", "-B", "-m", "unittest", "-q"],
                )
                item_ok = (
                    res.get("status") == "planned"
                    and res.get("strategy") == "example-repair"
                    and res.get("steps") == 3
                    and res.get("step_budget") == budget
                    and res.get("step_cap") == min(budget, 4)
                    and res.get("evidence", {}).get("expression") == "a // b"
                    and plan_rows_ok(res)
                )
                three_results[f"plan/{budget}"] = {
                    "status": res.get("status"), "strategy": res.get("strategy"),
                    "steps": res.get("steps"), "step_budget": res.get("step_budget"),
                    "step_cap": res.get("step_cap"),
                    "expression": res.get("evidence", {}).get("expression"),
                }
                if not item_ok:
                    c4_bad.append(f"plan/{budget}")
            with mock.patch.object(runner, "docker_image_id", side_effect=unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                three_report = core.run_task(three_repo, task="Fix calc.ratio so the tests pass.",
                                             level="Smart", allow_tests=True)
            tp = three_report.get("planner", {})
            trews = dict(theme.step_rows(three_report))
            trendered = theme.render_task_report(three_report, level="Smart", color=False, width=80)
            core_three_ok = (
                three_report.get("status") == "passed_unverified"
                and tp.get("steps") == 3 and tp.get("step_cap") == 4 and tp.get("step_budget") == 8
                and three_report.get("changed_files") == ["calc.py"]
                and "steps: 3" in trendered and "step cap: 4" in trendered
                and "steps: 4" not in trendered
                and "step cap=4" in (trews.get("plan") or "")
            )
            three_results["core/Smart"] = {
                "status": three_report.get("status"), "steps": tp.get("steps"),
                "step_budget": tp.get("step_budget"), "step_cap": tp.get("step_cap"),
                "changed_files": three_report.get("changed_files"),
                "plan_row": trews.get("plan"),
                "has_steps3": "steps: 3" in trendered,
                "has_stepcap4": "step cap: 4" in trendered,
                "has_steps4": "steps: 4" in trendered,
            }
            if not core_three_ok:
                c4_bad.append("core/Smart")
            add("C4-THREE-STEP-NOT-PADDED",
                "A genuine 3-step plan stays at 3 steps under budgets 4/8/80 and through core Smart",
                not c4_bad,
                f"bad={c4_bad}; results={three_results}.")
            detail["C4"] = three_results

            # C5
            steps8 = [f"step {number}" for number in range(1, 9)]
            cap_builds = {b: native_planner.build_multi_step_plan(steps8, step_budget=b)
                          for b in (4, 8, 40, 80)}
            three_helper = native_planner.build_multi_step_plan(["one", "two", "three"], step_budget=8)
            three_text = native_planner.format_multi_step_plan(three_helper)
            nested_plan = native_planner.build_multi_step_plan(
                [{"steps": ["a", "b", "c", "d", "e"]} for _ in range(6)], step_budget=80)
            helper_ok = (
                all(item["step_count"] == 4 and item["step_cap"] == 4
                    and item["chain_cap"] == 4 and item["requested_steps"] == 8
                    and item["cut_steps"] == 4 for item in cap_builds.values())
                and three_helper["step_count"] == 3 and three_helper["requested_steps"] == 3
                and three_helper["cut_steps"] == 0 and three_helper["capped"] is False
                and three_text.startswith("plan: 3 of 3 step(s) shown\n")
                and "no steps cut" in three_text and "step 4" not in three_text
                and nested_plan["step_count"] == 4 and nested_plan["requested_steps"] == 6
                and nested_plan["cut_steps"] == 2
            )
            product_calls = {}
            for source_path in sorted((TARGET / "naroth" / "naroth_cli").glob("*.py")):
                text = source_path.read_text(encoding="utf-8", errors="replace")
                product_calls[source_path.name] = {
                    "build_multi_step_plan": text.count("build_multi_step_plan"),
                    "plan_step_cap": text.count("plan_step_cap"),
                    "chain": len(re.findall(r"(?i)\bchain(?:ed|ing)?[-_ ]?plan", text)),
                }
            fallback_fixtures = {
                "gap": (make_repo(root, "c5-gap", GAP_CALC, GAP_TEST),
                        "Make gap return the absolute difference of a and b."),
                "avg": (make_repo(root, "c5-avg", AVG_CALC, AVG_TEST),
                        "Make avg return the average of a and b."),
                "dbl": (make_repo(root, "c5-dbl", DBL_CALC, DBL_TEST),
                        "Make dbl return double the sum of a and b."),
                "vague": (retry_repo, "Fix add."),
            }
            fallback_results = {}
            c5_bad = []
            for label, (fixture, task) in fallback_fixtures.items():
                for budget, retry in ((8, 5), (40, 5), (80, 5)):
                    res = native_planner.plan(
                        fixture, task, step_budget=budget, retry_budget=retry,
                        test_command=["python3", "-B", "-m", "unittest", "-q"],
                    )
                    passes = res.get("evidence", {}).get("fallback_passes", [])
                    fb_steps = sum((item.get("steps") or 0) for item in passes)
                    cap = min(budget, 4)
                    item_ok = (
                        res.get("step_cap") == cap
                        and isinstance(res.get("steps"), int) and 0 <= res["steps"] <= cap
                        and fb_steps <= cap
                        and all((p.get("steps") or 0) <= cap for p in passes)
                        and res.get("attempts") <= retry + 1
                        and plan_rows_ok(res)
                    )
                    key = f"{label}/{budget}/{retry}"
                    fallback_results[key] = {
                        "status": res.get("status"), "strategy": res.get("strategy"),
                        "steps": res.get("steps"), "attempts": res.get("attempts"),
                        "step_budget": res.get("step_budget"), "step_cap": res.get("step_cap"),
                        "fallback": [(p.get("pass"), p.get("strategy"), p.get("steps")) for p in passes],
                        "fb_steps": fb_steps,
                    }
                    if not item_ok:
                        c5_bad.append(key)
            add("C5-MULTISTEP-HELPER-SUBPLAN-FALLBACK",
                "Multi-step helper caps at 4, 3-step helper is not cut, sub-plan items stay opaque, and fallback-heavy real plans stay within cap",
                helper_ok and not c5_bad,
                f"helper_ok={helper_ok}; cap_builds="
                f"{ {b: (v['step_count'], v['step_cap'], v['cut_steps']) for b, v in cap_builds.items()} }; "
                f"three={three_helper}; nested=({nested_plan['step_count']}, {nested_plan['requested_steps']}, {nested_plan['cut_steps']}); "
                f"product_call_counts={product_calls}; bad={c5_bad}; fallback_results={fallback_results}.")
            detail["C5"] = {"cap_builds": {str(k): {"steps": v["step_count"],
                                                   "cap": v["step_cap"],
                                                   "cut": v["cut_steps"]} for k, v in cap_builds.items()},
                            "three": three_helper, "nested": nested_plan,
                            "product_calls": product_calls, "fallback": fallback_results}
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    failed = [c["id"] for c in checks if not c["passed"]]
    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "passed": not failed,
        "failed": failed,
        "counts": {"total": len(checks), "pass": len(checks) - len(failed), "fail": len(failed)},
        "checks": checks,
        "detail": detail,
    }
    (HERE / "round95_cap_regression.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"], "FAILED", failed, flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
