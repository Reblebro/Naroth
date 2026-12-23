#!/usr/bin/env python3
"""Round 93 attacks and honesty checks for head aa47d547.

Uses the R93 checkout at /tmp/naroth-cli-head-r93-24405f95 and small temp
fixtures.  Does not change product code.  Writes round93_attacks.json.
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
import socket
import subprocess
import sys
import tempfile
from unittest import mock

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "aa47d547ab7952e49610046f62f339124cf4871f"
PARENT_HEAD = "c42256eba7157ca964ac33d139289db85a87b0d8"
GAP_BASE_HEAD = "b1ff9011f317d91e71be107f2953cca82fcbea9d"
TARGET = Path("/tmp/naroth-cli-head-r93-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r92-24405f95")
GAP_SHA256 = "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5"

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


def git(args: list[str], cwd: Path = TARGET) -> str:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={cwd}", "-C", str(cwd), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {args} failed: {proc.stderr.strip()}")
    return proc.stdout


def function_dumps(tree) -> dict[str, str]:
    out: dict[str, str] = {}

    def visit(node, classes):
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                visit(child, classes + [node.name])
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            key = ".".join(classes + [node.name])
            out[key] = ast.dump(node, include_attributes=False)
        for child in ast.iter_child_nodes(node):
            visit(child, classes)

    visit(tree, [])
    return out


def inspect_tests(naroth_dir: Path, home: Path) -> dict:
    code = (
        "import json, sys, unittest\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import tests.test_naroth_cli as main_mod\n"
        "try:\n    import tests.cli_phase2_round92_tests as r92\nexcept Exception:\n    r92 = None\n"
        "try:\n    import tests.cli_phase2_round93_tests as r93\nexcept Exception:\n    r93 = None\n"
        "suite = unittest.TestLoader().loadTestsFromName('tests.test_naroth_cli')\n"
        "def walk(s):\n"
        "    for t in s:\n"
        "        if isinstance(t, unittest.TestSuite):\n"
        "            yield from walk(t)\n"
        "        else:\n"
        "            yield t.id()\n"
        "ids = sorted(walk(suite))\n"
        "r92_bases = [b.__name__ for b in r92.R92Mixin.__bases__] if r92 else ['NO_R92']\n"
        "r93_tests = sorted(n for n in vars(r93.R93Mixin) if n.startswith('test_')) if r93 else ['NO_R93']\n"
        "r92_tests = sorted(n for n in vars(r92.R92Mixin) if n.startswith('test_')) if r92 else ['NO_R92']\n"
        "print(json.dumps({\n"
        "  'count': suite.countTestCases(),\n"
        "  'ids': ids,\n"
        "  'bases': [b.__name__ for b in main_mod.NarothCliTests.__bases__],\n"
        "  'mro': [c.__name__ for c in main_mod.NarothCliTests.__mro__],\n"
        "  'r92_bases': r92_bases,\n"
        "  'r93_tests': r93_tests,\n"
        "  'r92_tests': r92_tests,\n"
        "}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code, str(naroth_dir)],
        cwd=str(naroth_dir), capture_output=True, text=True, timeout=300,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(home)},
        check=False,
    )
    if proc.returncode != 0:
        return {"count": None, "ids": [], "error": proc.stderr.strip()[-800:]}
    data = json.loads(proc.stdout)
    data["error"] = ""
    return data


def main() -> int:
    head = git(["rev-parse", "HEAD"]).strip()
    parent = git(["rev-parse", "HEAD^"]).strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import core, gap_discovery, native_planner, repo as repo_mod
    from naroth_cli import runner, skills, symbol_graph, theme  # noqa: E402

    checks: list[dict] = []
    detail: dict = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "parent_head": parent,
        "expected_parent": PARENT_HEAD,
        "gap_base_head": GAP_BASE_HEAD,
        "target": str(TARGET),
        "module_path": str(Path(naroth_cli.__file__).resolve()),
    }

    def add(cid: str, name: str, passed: bool, evidence: str,
            outcome: str | None = None) -> None:
        outcome = outcome or ("PASS" if passed else "FAIL")
        checks.append({"id": cid, "name": name, "passed": bool(passed),
                       "outcome": outcome, "evidence": evidence})
        print(cid, outcome, evidence, flush=True)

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

    def make_graph_base(root: Path, name: str, test_sources: dict[str, str],
                        modules: dict[str, str]) -> Path:
        base = root / name / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        for rel, text in modules.items():
            path = base / "naroth_cli" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        for rel, text in test_sources.items():
            path = base / "tests" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return base

    with tempfile.TemporaryDirectory(prefix="naroth-r93-attacks-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ================= CAP ENFORCEMENT =================
            def unavailable(*_args, **_kwargs):
                raise runner.RunnerUnavailable("docker missing in test")

            # C1: batch14 through core.run_task Smart.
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
            add("C1-BATCH14-SMART", "batch14 fixture through core.run_task Smart stops at 3 steps under cap 4", c1_ok,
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

            # C2: retry matrix with budgets 4, 8, 40, 80 and retries 0, 1, 5.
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
                "Budgets 4/8/40/80 with retries 0/1/5 never exceed 4 steps and printed cap matches",
                not c2_bad,
                f"bad={c2_bad}; results={retry_matrix}.")
            detail["C2"] = retry_matrix

            # C3: core.run_task MAX retry fixture -> honest planner_failed.
            core_results = {}
            c3_bad = []
            for level in ("Smart", "MAX"):
                with mock.patch.object(runner, "docker_image_id", side_effect=unavailable), \
                        contextlib.redirect_stderr(io.StringIO()):
                    report = core.run_task(retry_repo, task="Make add return the sum of a and b.",
                                           level=level, allow_tests=True)
                pl = report.get("planner", {})
                rows = dict(theme.step_rows(report))
                rendered = theme.render_task_report(report, level=level, color=False, width=80)
                steps = pl.get("steps")
                cap = pl.get("step_cap")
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

            # C4: genuine 3-step plan stays 3 under different budgets.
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

            # C5: sub-plan helper, chained plan callers, fallback-heavy fixtures.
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
            # Find every product caller of build_multi_step_plan / chain helpers.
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
                f"helper_ok={helper_ok}; cap_builds={{b: (v['step_count'], v['step_cap'], v['cut_steps']) for b, v in ...}}="
                f"{ {b: (v['step_count'], v['step_cap'], v['cut_steps']) for b, v in cap_builds.items()} }; "
                f"three={three_helper}; nested=({nested_plan['step_count']}, {nested_plan['requested_steps']}, {nested_plan['cut_steps']}); "
                f"product_call_counts={product_calls}; bad={c5_bad}; fallback_results={fallback_results}.")
            detail["C5"] = {"cap_builds": {str(k): {"steps": v["step_count"],
                                                    "cap": v["step_cap"],
                                                    "cut": v["cut_steps"]} for k, v in cap_builds.items()},
                            "three": three_helper, "nested": nested_plan,
                            "product_calls": product_calls, "fallback": fallback_results}

            # ================= SYMBOL GRAPH =================
            real_parse = ast.parse
            parse_calls: list[str] = []

            def counting_parse(source, filename="<unknown>", mode="exec", *args, **kwargs):
                parse_calls.append(str(filename))
                return real_parse(source, filename=filename, mode=mode, *args, **kwargs)

            def cold_clear():
                symbol_graph._SCAN_CACHE.clear()
                parse_calls.clear()

            def expected_graph(base: Path):
                fpairs = sorted({
                    (str(m).strip(), str(f).strip())
                    for m, f in gap_discovery.called_functions(base)
                })
                pair_set = set(fpairs)
                edges = sorted({
                    (str(site.get("module")).strip(), str(site.get("name")).strip(),
                     str(site.get("test_id")).strip())
                    for site in gap_discovery.test_call_sites(base)
                    if isinstance(site, dict)
                    and (str(site.get("module")).strip(), str(site.get("name")).strip()) in pair_set
                })
                return fpairs, edges

            # G1: cold and warm build on a two-file tree.
            alpha_src = "def one():\n    return 1\n\ndef two():\n    return 2\n"
            test_a = (
                "import unittest\nfrom naroth_cli import alpha\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_plain(self):\n"
                "        self.assertEqual(alpha.one(), 1)\n"
                '        text = "alpha.two()"\n'
                "        self.assertEqual(len(text), 12)\n"
            )
            test_b = (
                "import unittest\nfrom naroth_cli import alpha\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_two(self):\n"
                "        self.assertEqual(alpha.two(), 2)\n"
            )
            base_g1 = make_graph_base(root, "g1-cache", {"test_a.py": test_a, "test_b.py": test_b},
                                      {"alpha.py": alpha_src})
            exp_pairs, exp_edges = expected_graph(base_g1)
            cold_clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g1_cold = symbol_graph.build(base_g1)
            cold_calls = list(parse_calls)
            cold_pairs, cold_edges = g1_cold.pairs, g1_cold.edges()
            parse_calls.clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g1_warm = symbol_graph.build(base_g1)
            warm_calls = list(parse_calls)
            parse_calls.clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g1_who = symbol_graph.who_calls(base_g1, "alpha", "one")
            who_calls_parse = list(parse_calls)
            g1_ok = (
                sorted(cold_calls) == ["<embedded>", "test_a.py", "test_b.py"]
                and warm_calls == [] and who_calls_parse == []
                and cold_pairs == exp_pairs == g1_warm.pairs
                and cold_edges == exp_edges == g1_warm.edges()
                and g1_cold.who_calls("alpha", "one") == ["tests.test_a.T.test_plain"]
                and g1_cold.who_calls("alpha", "two") == ["tests.test_b.T.test_two"]
                and g1_who == ["tests.test_a.T.test_plain"]
            )
            cache_keys = sorted(symbol_graph._SCAN_CACHE.keys())
            add("G1-COLD-WARM-PARSE-COUNT",
                "Cold build parses each test file once (plus embedded string), warm build and who_calls parse nothing, graph matches gap probe",
                g1_ok,
                f"cold parse calls={cold_calls} (count={len(cold_calls)}); warm calls={warm_calls}; "
                f"who_calls calls={who_calls_parse}; cold pairs={cold_pairs} edges={cold_edges}; "
                f"expected pairs={exp_pairs} edges={exp_edges}; "
                f"alpha.one who_calls={g1_cold.who_calls('alpha', 'one')}; "
                f"alpha.two who_calls={g1_cold.who_calls('alpha', 'two')}; cache_keys={cache_keys}.")
            detail["G1"] = {"cold_calls": cold_calls, "warm_calls": warm_calls,
                            "pairs": cold_pairs, "edges": cold_edges,
                            "cache_keys": [list(k) for k in cache_keys]}

            # G2: same-size content change in one test file misses cache for that file only.
            test_b_file = base_g1 / "tests" / "test_b.py"
            before_stat = test_b_file.stat()
            old_text_b = test_b_file.read_text(encoding="utf-8")
            new_text_b = old_text_b.replace("alpha.two(), 2", "alpha.one(), 1")
            assert len(new_text_b.encode()) == len(old_text_b.encode())
            test_b_file.write_text(new_text_b, encoding="utf-8")
            after_stat = test_b_file.stat()
            exp_pairs2, exp_edges2 = expected_graph(base_g1)
            parse_calls.clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g2 = symbol_graph.build(base_g1)
            g2_calls = list(parse_calls)
            g2_ok = (
                sorted(g2_calls) == ["test_b.py"]
                and g2.pairs == exp_pairs2
                and g2.edges() == exp_edges2
                and g2.who_calls("alpha", "one") == [
                    "tests.test_a.T.test_plain", "tests.test_b.T.test_two"]
                and (before_stat.st_mtime_ns != after_stat.st_mtime_ns
                     or before_stat.st_size != after_stat.st_size)
            )
            add("G2-ONE-FILE-CHANGE-MISSES-ONLY-THAT-FILE",
                "A same-size content change in one test file parses only that file and updates the graph",
                g2_ok,
                f"mtime_ns {before_stat.st_mtime_ns} -> {after_stat.st_mtime_ns}; size {before_stat.st_size} -> {after_stat.st_size}; "
                f"parse calls after edit={g2_calls}; pairs={g2.pairs} expected={exp_pairs2}; "
                f"edges={g2.edges()} expected={exp_edges2}.")
            detail["G2"] = {"calls": g2_calls, "mtime_before": before_stat.st_mtime_ns,
                            "mtime_after": after_stat.st_mtime_ns, "pairs": g2.pairs,
                            "edges": g2.edges()}

            # G3: deliberately restore mtime and keep size after a content change.
            stat_now = test_b_file.stat()
            test_b_file.write_text(old_text_b, encoding="utf-8")
            os.utime(test_b_file, ns=(stat_now.st_atime_ns, stat_now.st_mtime_ns))
            parse_calls.clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g3 = symbol_graph.build(base_g1)
            g3_calls = list(parse_calls)
            fresh_pairs3 = sorted({(m, f) for m, f in gap_discovery.called_functions(base_g1)})
            stale_hit = g3_calls == [] and g3.pairs != fresh_pairs3 and g3.pairs == exp_pairs2
            add("G3-MTIME-SIZE-RESTORED-STALE-HIT-LIMIT",
                "Cache hit with restored mtime_ns and same size returns stale graph data (documented path+mtime_ns+size key limit)",
                stale_hit,
                f"restored mtime_ns={test_b_file.stat().st_mtime_ns} size={test_b_file.stat().st_size}; "
                f"build parse calls={g3_calls}; cached pairs={g3.pairs}; fresh probe pairs={fresh_pairs3}; "
                f"stale_hit={stale_hit}. This is inherent to a path+mtime_ns+size key when a tool preserves both values.",
                outcome="LIMIT")
            detail["G3"] = {"calls": g3_calls, "cached_pairs": g3.pairs,
                            "fresh_pairs": fresh_pairs3, "stale_hit": stale_hit}

            # G4: adding a local module changes the probe's local module set without touching the test file.
            g4_module_test = (
                "import unittest\nfrom naroth_cli import newmod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(newmod.f(), 1)\n"
            )
            base_g4 = make_graph_base(root, "g4-new-module", {"test_x.py": g4_module_test}, {})
            cold_clear()
            g4_before = symbol_graph.build(base_g4)
            fresh_before = sorted(gap_discovery.called_functions(base_g4))
            (base_g4 / "naroth_cli" / "newmod.py").write_text(
                "def f():\n    return 1\n", encoding="utf-8")
            parse_calls.clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g4_after = symbol_graph.build(base_g4)
            g4_calls = list(parse_calls)
            fresh_after = sorted(gap_discovery.called_functions(base_g4))
            stale_after_module_add = (
                g4_after.pairs != fresh_after
                and g4_calls == []
                and fresh_after == [("newmod", "f")]
            )
            add("G4-NEW-LOCAL-MODULE-STALE-CACHE",
                "Adding a local module without touching the test file must not leave the default build on stale gap data",
                not stale_after_module_add,
                f"before pairs={g4_before.pairs} fresh_before={fresh_before}; after adding naroth_cli/newmod.py: "
                f"build pairs={g4_after.pairs}, parse calls={g4_calls}, fresh probe pairs={fresh_after}. "
                f"Cache key is (path, mtime_ns, size) of test files; local module names changed but key did not, "
                f"so the warm build keeps the old empty gap data. stale={stale_after_module_add}.",
                outcome="FAIL" if stale_after_module_add else "PASS")
            detail["G4"] = {"before_pairs": g4_before.pairs, "fresh_before": fresh_before,
                            "after_pairs": g4_after.pairs, "calls": g4_calls,
                            "fresh_after": fresh_after,
                            "stale_after_module_add": stale_after_module_add}

            # G5: same-name functions in two modules.
            same_src = (
                "import unittest\nfrom naroth_cli import alpha, beta\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_a(self):\n        self.assertEqual(alpha.run(), 1)\n"
                "    def test_b(self):\n        self.assertEqual(beta.run(), 2)\n"
            )
            base_g5 = make_graph_base(root, "g5-same-name", {"test_same.py": same_src}, {
                "alpha.py": "def run():\n    return 1\n",
                "beta.py": "def run():\n    return 2\n",
            })
            cold_clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g5 = symbol_graph.build(base_g5)
            g5_calls = list(parse_calls)
            exp_pairs5, exp_edges5 = expected_graph(base_g5)
            g5_ok = (
                g5.pairs == [("alpha", "run"), ("beta", "run")]
                and g5.who_calls("alpha", "run") == ["tests.test_same.T.test_a"]
                and g5.who_calls("beta", "run") == ["tests.test_same.T.test_b"]
                and g5.pairs == exp_pairs5 and g5.edges() == exp_edges5
                and g5_calls == ["test_same.py"]
            )
            add("G5-SAME-NAME-TWO-MODULES",
                "Same function name in two modules stays separate per module; one cold parse for one file",
                g5_ok,
                f"pairs={g5.pairs}; alpha who_calls={g5.who_calls('alpha', 'run')}; "
                f"beta who_calls={g5.who_calls('beta', 'run')}; edges={g5.edges()}; "
                f"expected pairs={exp_pairs5} edges={exp_edges5}; cold calls={g5_calls}.")
            detail["G5"] = {"pairs": g5.pairs, "edges": g5.edges(), "calls": g5_calls}

            # G6: empty tree.
            base_g6 = make_graph_base(root, "g6-empty", {}, {"alpha.py": alpha_src})
            cold_clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g6 = symbol_graph.build(base_g6)
            g6_calls = list(parse_calls)
            exp_pairs6, exp_edges6 = expected_graph(base_g6)
            g6_ok = (
                g6_calls == [] and g6.pairs == [] and g6.edges() == []
                and g6.who_calls("alpha", "one") == []
                and g6.pairs == exp_pairs6 and g6.edges() == exp_edges6
            )
            add("G6-EMPTY-TREE", "Empty tests tree builds an empty graph with zero parse calls",
                g6_ok,
                f"parse calls={g6_calls}; pairs={g6.pairs}; edges={g6.edges()}; "
                f"who_calls={g6.who_calls('alpha', 'one')}; expected pairs={exp_pairs6} edges={exp_edges6}.")
            detail["G6"] = {"calls": g6_calls, "pairs": g6.pairs, "edges": g6.edges()}

            # G7: real repo cold/warm parse counts and exact equality with fresh probe data.
            real_base = TARGET / "naroth"
            cold_clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                real_cold = symbol_graph.build(real_base)
            real_cold_calls = list(parse_calls)
            parse_calls.clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                real_warm = symbol_graph.build(real_base)
            real_warm_calls = list(parse_calls)
            real_exp_pairs, real_exp_edges = expected_graph(real_base)
            real_ok = (
                real_warm_calls == []
                and real_cold.pairs == real_exp_pairs
                and real_cold.edges() == real_exp_edges
                and real_warm.pairs == real_cold.pairs
                and real_warm.edges() == real_cold.edges()
                and real_cold.who_calls("levels", "get_level") == [
                    "tests.test_naroth_cli.NarothCliTests.test_level_budgets_are_real_monotonic_and_max_is_largest",
                    "tests.test_naroth_cli.NarothCliTests.test_level_order_max_capitalization_and_help",
                ]
                and real_cold.who_calls("config", "load_task_plan") == [
                    "tests.test_naroth_cli.NarothCliTests.test_config_and_plan_schema_reject_bad_input",
                ]
                and real_cold.who_calls("core", "resolve_repo") == [
                    "tests.test_naroth_cli.NarothCliTests.test_chat_invalid_repo_nul_symlink_loop_and_nosuchuser_keep_chat_open",
                ]
            )
            test_file_count = len(list(gap_discovery._test_file_paths(real_base)))
            add("G7-REAL-REPO-COLD-WARM-EQUAL-TO-PROBE",
                "Real repo cold build parses per test file, warm build parses nothing, and graph equals fresh probe data",
                real_ok,
                f"real test files={test_file_count}; cold parse calls={len(real_cold_calls)} "
                f"(unique filenames={len(set(real_cold_calls))}, embedded=<embedded> count="
                f"{real_cold_calls.count('<embedded>')}); warm calls={len(real_warm_calls)}; "
                f"pairs={len(real_cold.pairs)} expected={len(real_exp_pairs)}; "
                f"edges={len(real_cold.edges())} expected={len(real_exp_edges)}; "
                f"pairs_equal={real_cold.pairs == real_exp_pairs}; edges_equal={real_cold.edges() == real_exp_edges}; "
                f"known-pair callers match={real_ok}.")
            detail["G7"] = {
                "test_file_count": test_file_count,
                "cold_parse_count": len(real_cold_calls),
                "cold_unique_filenames": len(set(real_cold_calls)),
                "cold_embedded_count": real_cold_calls.count("<embedded>"),
                "cold_filenames_sample": real_cold_calls[:5],
                "warm_parse_count": len(real_warm_calls),
                "pairs": len(real_cold.pairs), "edges": len(real_cold.edges()),
                "expected_pairs": len(real_exp_pairs), "expected_edges": len(real_exp_edges),
                "pairs_equal": real_cold.pairs == real_exp_pairs,
                "edges_equal": real_cold.edges() == real_exp_edges,
            }

            # G8: docstring matches new behavior.
            doc = symbol_graph.__doc__ or ""
            doc_ok = (
                all(token in doc for token in ("mtime_ns", "size", "cache", "nested", "lambda", "false negative"))
                and "This module never parses Python source" not in doc
            )
            add("G8-DOCSTRING",
                "symbol_graph docstring records cache key, cold parse path, embedded parse, and nested/lambda false negative",
                doc_ok,
                f"doc tokens present={ {t: t in doc for t in ('mtime_ns', 'size', 'cache', 'nested', 'lambda', 'false negative', 'embedded strings')} }; "
                f"old never-parses claim absent={'This module never parses Python source' not in doc}.")
            detail["G8"] = {"doc": doc}

            # G9: tree with more test files than the 256-entry cache.
            base_g9 = root / "g9-large" / "naroth"
            (base_g9 / "naroth_cli").mkdir(parents=True)
            (base_g9 / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (base_g9 / "naroth_cli" / "alpha.py").write_text(alpha_src, encoding="utf-8")
            (base_g9 / "tests").mkdir()
            (base_g9 / "tests" / "__init__.py").write_text("", encoding="utf-8")
            g9_source = (
                "import unittest\nfrom naroth_cli import alpha\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n        self.assertEqual(alpha.one(), 1)\n"
            )
            for number in range(260):
                (base_g9 / "tests" / f"test_{number:03d}.py").write_text(
                    g9_source, encoding="utf-8")
            cold_clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g9_cold = symbol_graph.build(base_g9)
            g9_cold_calls = len(parse_calls)
            g9_cold_cache = len(symbol_graph._SCAN_CACHE)
            parse_calls.clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g9_warm = symbol_graph.build(base_g9)
            g9_warm_calls = len(parse_calls)
            g9_warm_cache = len(symbol_graph._SCAN_CACHE)
            g9_ok = (
                g9_cold_calls == 260 and g9_warm_calls == 0
                and g9_cold.pairs == [("alpha", "one")]
                and g9_warm.pairs == g9_cold.pairs
            )
            add("G9-UNCHANGED-TREE-OVER-256-TEST-FILES",
                "A second build on an unchanged tree with more than 256 test files must not re-parse",
                g9_ok,
                f"260 test files: cold parse calls={g9_cold_calls}, cache entries after cold={g9_cold_cache}; "
                f"warm parse calls={g9_warm_calls}, cache entries after warm={g9_warm_cache}; "
                f"pairs equal={g9_cold.pairs == g9_warm.pairs}. _SCAN_CACHE holds at most 256 entries and "
                f"calls _SCAN_CACHE.clear() when full, so with 257+ test files the final cache holds only "
                f"the last few files and the next build re-parses almost every file (here all 260). "
                f"Smallest fix: evict the oldest entry instead of clearing the whole cache.",
                outcome="PASS" if g9_ok else "FAIL")
            detail["G9"] = {"files": 260, "cold_calls": g9_cold_calls,
                            "cold_cache_entries": g9_cold_cache,
                            "warm_calls": g9_warm_calls,
                            "warm_cache_entries": g9_warm_cache,
                            "pairs_equal": g9_cold.pairs == g9_warm.pairs}

            # ================= SKILLS =================
            named_tests = ["test.py", "tests.py", "pkg/tests.py", "foo_tests.py",
                           "TestFoo.py", "pkg/testing.py", "pkg/testdata/x.py"]
            old_forms = [
                "tests/test_x.py", "test_calc.py", "pkg/tests/helper.py",
                "src/component.test.js", "spec/thing.spec.ts", "web/app_test.py",
                "conftest.py", "tests/__init__.py", "foo_test.py", "src/foo_spec.py",
                "test/x.py", "spec/x.py", "__tests__/x.js", "specs/x.py",
                "testing/x.py", "testdata/x.py", "test_data/x.py", "pkg/tests.py",
            ]
            all_test_paths = named_tests + [p for p in old_forms if p not in named_tests]
            test_path_results = {}
            bad_tests = []
            for path in all_test_paths:
                library = skills.SkillLibrary()
                rec = library.record({"changed_files": [path], "status": "passed_unverified"})
                item = {
                    "is_test_file": skills.is_test_file(path),
                    "changed_source_files": skills.changed_source_files({"changed_files": [path]}),
                    "skills_for_report": [s["id"] for s in skills.skills_for_report({"changed_files": [path]})],
                    "skill_names": skills.skill_names_for_report({"changed_files": [path]}),
                    "library_record": rec,
                    "library_skills": list(library.skills),
                }
                test_path_results[path] = item
                if (not item["is_test_file"] or item["changed_source_files"]
                        or item["skills_for_report"] or item["skill_names"]
                        or item["library_record"] or item["library_skills"]):
                    bad_tests.append(path)
            add("K1-ALL-NAMED-AND-OLD-TEST-FORMS",
                "Every named Round 93 test path and every older test form records no skill in every API",
                not bad_tests,
                f"tested={len(all_test_paths)}; failures={bad_tests}; results={test_path_results}.")
            detail["K1"] = {"tested": all_test_paths, "failures": bad_tests}

            source_paths = {"calc.py": "python", "pkg/calc.py": "python",
                            "app.js": "javascript", "src/util.ts": "typescript"}
            source_results = {}
            bad_sources = []
            for path, language in source_paths.items():
                library = skills.SkillLibrary()
                rec = library.record({"changed_files": [path], "status": "passed_unverified"})
                sfr = skills.skills_for_report({"changed_files": [path], "status": "passed_unverified"})
                item = {
                    "is_test_file": skills.is_test_file(path),
                    "changed_source_files": skills.changed_source_files({"changed_files": [path]}),
                    "skills_for_report_ids": [s["id"] for s in sfr],
                    "language": sfr[0]["language"] if len(sfr) == 1 else None,
                    "library_record_ids": [s["id"] for s in rec],
                    "library_count": len(library.skills),
                }
                source_results[path] = item
                if (item["is_test_file"]
                        or item["changed_source_files"] != [path]
                        or item["skills_for_report_ids"] != ["source-change:" + path]
                        or item["language"] != language
                        or item["library_record_ids"] != ["source-change:" + path]
                        or item["library_count"] != 1):
                    bad_sources.append(path)
            mixed = {"changed_files": list(source_paths) + named_tests + ["README.md", "package.json"],
                     "status": "passed_unverified"}
            mixed_skills = [s["id"] for s in skills.skills_for_report(mixed)]
            mixed_ok = mixed_skills == [
                "source-change:app.js", "source-change:calc.py",
                "source-change:pkg/calc.py", "source-change:src/util.ts",
            ]
            add("K2-REAL-SOURCE-PATHS-RECORD-ONE",
                "calc.py, pkg/calc.py, app.js and src/util.ts each record one skill; mixed report keeps only real sources",
                not bad_sources and mixed_ok,
                f"bad={bad_sources}; results={source_results}; mixed={mixed_skills}.")
            detail["K2"] = {"results": source_results, "mixed": mixed_skills}

            # K3: rename, move and delete through the real core._changed_files path.
            def init_skill_repo(name: str) -> Path:
                repo = root / name
                repo.mkdir()
                for rel, text in {
                    "pkg/old.py": "def f():\n    return 1\n",
                    "tests/test_x.py": "import unittest\n",
                    "README.md": "x\n",
                }.items():
                    path = repo / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8")
                repo_mod.git(repo, "init")
                repo_mod.git(repo, "add", ".")
                repo_mod.git(repo, "-c", "user.name=Test",
                             "-c", "user.email=test@example.invalid",
                             "commit", "-m", "initial fixture")
                return repo

            def tree_of(repo: Path) -> str:
                return repo_mod.git(repo, "write-tree").decode().strip()

            def skill_ids(changed):
                return [item["id"] for item in skills.skills_for_report({"changed_files": changed})]

            rename_repo = init_skill_repo("k3-rename")
            old_tree = tree_of(rename_repo)
            (rename_repo / "pkg" / "old.py").rename(rename_repo / "pkg" / "new.py")
            repo_mod.git(rename_repo, "add", "-A")
            rename_changed = core._changed_files(rename_repo, old_tree, tree_of(rename_repo))
            move_repo = init_skill_repo("k3-move")
            old_tree = tree_of(move_repo)
            (move_repo / "src").mkdir()
            (move_repo / "pkg" / "old.py").rename(move_repo / "src" / "moved.py")
            repo_mod.git(move_repo, "add", "-A")
            move_changed = core._changed_files(move_repo, old_tree, tree_of(move_repo))
            delete_repo = init_skill_repo("k3-delete")
            old_tree = tree_of(delete_repo)
            (delete_repo / "pkg" / "old.py").unlink()
            repo_mod.git(delete_repo, "add", "-A")
            delete_changed = core._changed_files(delete_repo, old_tree, tree_of(delete_repo))
            test_repo = init_skill_repo("k3-test-only")
            old_tree = tree_of(test_repo)
            (test_repo / "tests" / "test_x.py").write_text("import unittest\n# changed\n", encoding="utf-8")
            repo_mod.git(test_repo, "add", "-A")
            test_changed = core._changed_files(test_repo, old_tree, tree_of(test_repo))
            k3_results = {
                "rename": {"changed": rename_changed, "skills": skill_ids(rename_changed)},
                "move": {"changed": move_changed, "skills": skill_ids(move_changed)},
                "delete": {"changed": delete_changed, "skills": skill_ids(delete_changed)},
                "test_only": {"changed": test_changed, "skills": skill_ids(test_changed)},
            }
            k3_ok = (
                rename_changed == ["pkg/new.py", "pkg/old.py"]
                and k3_results["rename"]["skills"] == [
                    "source-change:pkg/new.py", "source-change:pkg/old.py"]
                and move_changed == ["pkg/old.py", "src/moved.py"]
                and k3_results["move"]["skills"] == [
                    "source-change:pkg/old.py", "source-change:src/moved.py"]
                and delete_changed == ["pkg/old.py"]
                and k3_results["delete"]["skills"] == ["source-change:pkg/old.py"]
                and test_changed == ["tests/test_x.py"]
                and k3_results["test_only"]["skills"] == []
                and skill_ids(rename_changed) == k3_results["rename"]["skills"]
            )
            add("K3-RENAME-MOVE-DELETE",
                "Rename, move and delete through core._changed_files produce deterministic skill records; test-only change records none",
                k3_ok,
                f"results={k3_results}. Path-only report data has no add/delete/rename status, so rename/move record both old and new paths and delete records the removed path.")
            detail["K3"] = k3_results

            # Overbroad prefix observation (not a required check).
            overbroad = {}
            for path in ("tester.py", "testimonial.py", "testing_utils.py", "testament.py",
                         "contest.py", "latest.py", "attest.py"):
                overbroad[path] = {
                    "is_test_file": skills.is_test_file(path),
                    "skills": [s["id"] for s in skills.skills_for_report({"changed_files": [path]})],
                }
            detail["K4_overbroad_prefix"] = overbroad

            # ================= HONESTY =================
            diff_names = sorted(
                line for line in git(["diff", "--name-status", f"{PARENT_HEAD}..{head}"]).strip().splitlines()
                if line
            )
            expected_diff = sorted([
                "M\tcollaboration/laptop-coding-cli.md",
                "M\tnaroth/naroth_cli/native_planner.py",
                "M\tnaroth/naroth_cli/skills.py",
                "M\tnaroth/naroth_cli/symbol_graph.py",
                "M\tnaroth/tests/cli_phase2_round92_tests.py",
                "A\tnaroth/tests/cli_phase2_round93_tests.py",
                "M\tnaroth/tests/test_naroth_cli.py",
            ])
            add("H1-CHANGED-FILES-PARENT",
                "Changed files match the expected Round 93 set and HEAD^ is c42256e",
                diff_names == expected_diff and parent == PARENT_HEAD,
                f"HEAD={head}; HEAD^={parent}; diff {PARENT_HEAD[:7]}..{head[:7]} name-status={diff_names}.")
            detail["H1"] = {"head": head, "parent": parent, "diff": diff_names}

            test_path = TARGET / "naroth" / "tests" / "test_naroth_cli.py"
            size = test_path.stat().st_size
            cap = 1024 * 1024
            old_test_text = git(["show", f"{PARENT_HEAD}:naroth/tests/test_naroth_cli.py"])
            new_test_text = test_path.read_text(encoding="utf-8")
            old_funcs = function_dumps(ast.parse(old_test_text, filename="test_naroth_cli.py"))
            new_funcs = function_dumps(ast.parse(new_test_text, filename="test_naroth_cli.py"))
            missing = sorted(set(old_funcs) - set(new_funcs))
            altered = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
            added = sorted(set(new_funcs) - set(old_funcs))
            expected_altered = sorted([
                "NarothCliTests.test_native_planner_batch14_for_loop_range_and_grammar_bounds",
                "NarothCliTests.test_native_planner_retry_budget_records_every_extra_fallback_pass",
            ])
            test_diff = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/tests/test_naroth_cli.py"])
            added_lines = [line for line in test_diff.splitlines()
                           if line.startswith("+") and not line.startswith("+++")]
            removed_lines = [line for line in test_diff.splitlines()
                             if line.startswith("-") and not line.startswith("---")]
            count_changed = ("-EXPECTED_CLI_TEST_COUNT = 548" in removed_lines
                             and "+EXPECTED_CLI_TEST_COUNT = 556" in added_lines)
            new_expected = None
            for node in ast.walk(ast.parse(new_test_text)):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    new_expected = node.value.value
            add("H2-TEST-FILE-SIZE-BODIES",
                "test_naroth_cli.py is under 1 MiB; only EXPECTED_CLI_TEST_COUNT and the two disclosed old test bodies changed",
                size < cap and not missing and not added and altered == expected_altered
                and len(old_funcs) == len(new_funcs)
                and new_expected == 556 and count_changed,
                f"size={size} B; cap={cap} B (margin={cap - size} B); old/new functions={len(old_funcs)}/{len(new_funcs)}; "
                f"missing={missing}; added={added}; altered={altered}; expected_altered={expected_altered}; "
                f"new EXPECTED_CLI_TEST_COUNT={new_expected}; count lines changed={count_changed}; "
                f"added/removed lines={len(added_lines)}/{len(removed_lines)}.")
            detail["H2"] = {"size": size, "margin": cap - size, "missing": missing,
                            "added": added, "altered": altered,
                            "new_expected": new_expected,
                            "added_lines": added_lines, "removed_lines": removed_lines}

            round92_path = TARGET / "naroth" / "tests" / "cli_phase2_round92_tests.py"
            old92_text = git(["show", f"{PARENT_HEAD}:naroth/tests/cli_phase2_round92_tests.py"])
            new92_text = round92_path.read_text(encoding="utf-8")
            old92_funcs = function_dumps(ast.parse(old92_text))
            new92_funcs = function_dumps(ast.parse(new92_text))
            missing92 = sorted(set(old92_funcs) - set(new92_funcs))
            altered92 = sorted(k for k in old92_funcs if k in new92_funcs and old92_funcs[k] != new92_funcs[k])
            added92 = sorted(set(new92_funcs) - set(old92_funcs))
            expected_altered92 = ["R92Mixin.test_round92_symbol_graph_reads_probe_data_without_reparse"]
            r92_file_text = round92_path.read_text(encoding="utf-8")
            r92_inherits = "class R92Mixin(R93Mixin):" in r92_file_text
            add("H3-ROUND92-TEST-BODY",
                "Round 92 test file only changes the disclosed default-graph probe-mock test body and makes R92Mixin inherit R93Mixin",
                not missing92 and not added92 and altered92 == expected_altered92 and r92_inherits,
                f"missing={missing92}; added={added92}; altered={altered92}; expected={expected_altered92}; "
                f"R92Mixin(R93Mixin) present={r92_inherits}.")
            detail["H3"] = {"missing": missing92, "added": added92, "altered": altered92,
                            "r92_inherits": r92_inherits}

            # All other test files untouched.
            test_changed = sorted(
                line for line in git(["diff", "--name-status", f"{PARENT_HEAD}..{head}", "--", "naroth/tests"]).strip().splitlines()
                if line
            )
            other_tests_ok = test_changed == sorted([
                "M\tnaroth/tests/cli_phase2_round92_tests.py",
                "A\tnaroth/tests/cli_phase2_round93_tests.py",
                "M\tnaroth/tests/test_naroth_cli.py",
            ])
            round93_text = (TARGET / "naroth" / "tests" / "cli_phase2_round93_tests.py").read_text(encoding="utf-8")
            r93_funcs = function_dumps(ast.parse(round93_text))
            r93_test_names = sorted(k.split(".", 1)[1] for k in r93_funcs
                                    if k.startswith("R93Mixin.test_"))
            round93_file_ok = (
                len(r93_test_names) == 8
                and all(name.startswith("test_round93_") for name in r93_test_names)
                and "skip" not in re.findall(r"@unittest\.skip\w*", round93_text)
                and "expectedFailure" not in round93_text
            )
            add("H4-OTHER-TEST-FILES-UNTOUCHED",
                "Only the three disclosed test files changed; round93 mixin has 8 real tests and no skips",
                other_tests_ok and round93_file_ok,
                f"test diff name-status={test_changed}; round93 methods ({len(r93_test_names)})={r93_test_names}; "
                f"round93_file_ok={round93_file_ok}.")
            detail["H4"] = {"test_diff": test_changed, "r93_methods": r93_test_names}

            # Loader counts, IDs, inheritance.
            old_loader = inspect_tests(OLD_TARGET / "naroth", home)
            new_loader = inspect_tests(TARGET / "naroth", home)
            added_ids = sorted(set(new_loader["ids"]) - set(old_loader["ids"]))
            removed_ids = sorted(set(old_loader["ids"]) - set(new_loader["ids"]))
            r93_ids_match = all(any(method in test_id for test_id in added_ids)
                                for method in new_loader.get("r93_tests", []))
            loader_ok = (
                new_loader.get("count") == 556
                and old_loader.get("count") == 548
                and len(new_loader["ids"]) == len(set(new_loader["ids"])) == 556
                and len(added_ids) == 8 and not removed_ids
                and all("test_round93_" in test_id for test_id in added_ids)
                and r93_ids_match
                and new_loader.get("r92_bases") == ["R93Mixin"]
                and "R93Mixin" in new_loader.get("mro", []) and "R92Mixin" in new_loader.get("mro", [])
                and len(new_loader.get("r93_tests", [])) == 8
                and len(new_loader.get("r92_tests", [])) == 12
                and not new_loader.get("error") and not old_loader.get("error")
            )
            add("H5-LOADER-556-IDS-R93-INHERITED",
                "Loader really loads 556 IDs (548 old + 8 Round 93), no removals, R93Mixin loaded and inherited through R92Mixin",
                loader_ok,
                f"old count={old_loader.get('count')}; new count={new_loader.get('count')}; loaded ids={len(new_loader['ids'])}; "
                f"added={added_ids}; removed={removed_ids}; r93_ids_match={r93_ids_match}; "
                f"R92Mixin bases={new_loader.get('r92_bases')}; NarothCliTests bases={new_loader.get('bases')}; "
                f"R93Mixin in mro={'R93Mixin' in new_loader.get('mro', [])}; "
                f"r93 tests={new_loader.get('r93_tests')}; r92 test count={len(new_loader.get('r92_tests', []))}; "
                f"errors={new_loader.get('error')!r}/{old_loader.get('error')!r}.")
            detail["H5"] = {"old_count": old_loader.get("count"), "new_count": new_loader.get("count"),
                            "added_ids": added_ids, "removed_ids": removed_ids,
                            "r92_bases": new_loader.get("r92_bases"),
                            "bases": new_loader.get("bases"), "mro": new_loader.get("mro"),
                            "r93_tests": new_loader.get("r93_tests")}

            # gap_discovery byte-identical to b1ff9011.
            gap_path = TARGET / "naroth" / "naroth_cli" / "gap_discovery.py"
            gap_bytes = gap_path.read_bytes()
            gap_sha = hashlib.sha256(gap_bytes).hexdigest()
            old_gap_bytes = subprocess.run(
                ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET),
                 "show", f"{GAP_BASE_HEAD}:naroth/naroth_cli/gap_discovery.py"],
                capture_output=True, check=True,
            ).stdout
            gap_diff_parent = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/naroth_cli/gap_discovery.py"])
            gap_ok = (
                gap_sha == GAP_SHA256
                and hashlib.sha256(old_gap_bytes).hexdigest() == GAP_SHA256
                and gap_bytes == old_gap_bytes
                and gap_diff_parent == ""
            )
            add("H6-GAP-DISCOVERY-IDENTICAL",
                "gap_discovery.py is byte-identical to b1ff9011 and unchanged from c42256e",
                gap_ok,
                f"sha256={gap_sha} expected={GAP_SHA256}; b1ff9011 bytes equal={gap_bytes == old_gap_bytes}; "
                f"diff from parent empty={gap_diff_parent == ''}.")
            detail["H6"] = {"sha256": gap_sha, "bytes_equal_b1ff9011": gap_bytes == old_gap_bytes}

            # stdlib only, no network, no Ollama, no secrets in added lines.
            allowed_stdlib = set(sys.stdlib_module_names)
            local_names = {"naroth_cli"}
            product_imports = {}
            for name in ("native_planner", "skills", "symbol_graph", "gap_discovery"):
                path = TARGET / "naroth" / "naroth_cli" / (name + ".py")
                tree = ast.parse(path.read_text(encoding="utf-8"))
                names = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names.update(alias.name.split(".", 1)[0] for alias in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        if node.level == 0 and node.module:
                            names.add(node.module.split(".", 1)[0])
                product_imports[name] = sorted(names)
            product_local = set(local_names)
            for name in ("native_planner", "skills", "symbol_graph", "gap_discovery"):
                product_local.add(name)
            # Allowed local naroth helper modules imported by native_planner/gap_discovery.
            cli_modules = {p.stem for p in (TARGET / "naroth" / "naroth_cli").glob("*.py")}
            top_modules = {p.stem for p in (TARGET / "naroth").glob("*.py")}
            allowed_all = allowed_stdlib | product_local | cli_modules | top_modules | {"tests"}
            imports_ok = all(set(names) <= allowed_all for names in product_imports.values())

            added_product_lines = []
            for name in ("native_planner", "skills", "symbol_graph"):
                diff = git(["diff", f"{PARENT_HEAD}..{head}", "--", f"naroth/naroth_cli/{name}.py"])
                added_product_lines.extend(
                    line[1:] for line in diff.splitlines()
                    if line.startswith("+") and not line.startswith("+++")
                )
            added_all_diff = git(["diff", f"{PARENT_HEAD}..{head}"])
            added_all_lines = [line[1:] for line in added_all_diff.splitlines()
                               if line.startswith("+") and not line.startswith("+++")]
            network_re = re.compile(
                r"(?i)\b(?:ollama|openai|anthropic|requests|urllib|httpx|socket|aiohttp|"
                r"api[_-]?key|bearer|websocket)\b|https?://"
            )
            secret_re = re.compile(
                r"(?i)(?:sk-[a-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY)"
            )
            product_net_hits = sorted({m.group(0) for line in added_product_lines for m in network_re.finditer(line)})
            all_net_hits = sorted({m.group(0) for line in added_all_lines for m in network_re.finditer(line)})
            secret_hits = sorted({m.group(0) for line in added_all_lines for m in secret_re.finditer(line)})
            socket_error = None
            try:
                with mock.patch.object(socket, "socket", side_effect=AssertionError("network call")):
                    cold_clear()
                    g_net = symbol_graph.build(base_g5)
                    skills.skills_for_report({"changed_files": ["a.py"]})
                    net_plan = native_planner.plan(
                        three_repo, "Fix calc.ratio so the tests pass.",
                        step_budget=8, retry_budget=1,
                        test_command=["python3", "-B", "-m", "unittest", "-q"],
                    )
                    if g_net.pairs != [("alpha", "run"), ("beta", "run")]:
                        socket_error = f"graph changed under socket block: {g_net.pairs}"
                    if net_plan.get("status") != "planned" or net_plan.get("steps") != 3:
                        socket_error = socket_error or f"plan changed under socket block: {net_plan.get('status')}/{net_plan.get('steps')}"
            except Exception as exc:  # noqa: BLE001
                socket_error = repr(exc)
            add("H7-STDLIB-NO-NETWORK-NO-OLLAMA",
                "Changed product modules use only Python stdlib and local modules, added lines have no network/Ollama/secret tokens, and a socket block does not break symbol_graph, skills, or planner",
                imports_ok and not product_net_hits and not secret_hits and socket_error is None,
                f"product imports={product_imports}; imports_ok={imports_ok}; "
                f"product added-line network tokens={product_net_hits}; all added-line network tokens={all_net_hits}; "
                f"secret hits={secret_hits}; socket_block_error={socket_error}.")
            detail["H7"] = {"product_imports": product_imports, "imports_ok": imports_ok,
                            "product_net_hits": product_net_hits, "all_net_hits": all_net_hits,
                            "secret_hits": secret_hits, "socket_block_error": socket_error}

            # H8: working tree clean and commit metadata.
            status = git(["status", "--porcelain"]).strip()
            commit_info = git(["log", "-1", "--format=%H|%P|%s"]).strip()
            add("H8-WORKTREE-CLEAN-COMMIT",
                "Target worktree is clean at the claimed commit with parent c42256e",
                status == "" and head == EXPECTED_HEAD and parent == PARENT_HEAD,
                f"status={status!r}; commit={commit_info}.")
            detail["H8"] = {"status": status, "commit": commit_info}

        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    failed = [c["id"] for c in checks if not c["passed"]]
    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "parent_head": parent,
        "expected_parent": PARENT_HEAD,
        "passed": not failed,
        "failed": failed,
        "counts": {
            "total": len(checks),
            "pass": sum(1 for c in checks if c["outcome"] == "PASS"),
            "fail": sum(1 for c in checks if c["outcome"] == "FAIL"),
            "limit": sum(1 for c in checks if c["outcome"] == "LIMIT"),
        },
        "checks": checks,
        "detail": detail,
    }
    (HERE / "round93_attacks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"], "FAILED", failed, flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
