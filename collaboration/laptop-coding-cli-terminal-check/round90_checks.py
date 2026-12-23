#!/usr/bin/env python3
"""Bounded Round 90 checks for head 5bdd28a4.

Re-runs all Round 89 defect probes at Round 90, checks the Round 90 static and
runtime-trace claims, checks the 1 MiB read-cap and test-method claims, and
checks the gate result. Uses small temp fixtures and read-only repository
commands; does not change product code. Writes round90_checks.json next to
this script.
"""
from __future__ import annotations

import ast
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
EXPECTED_HEAD = "5bdd28a4adc3b55b184a178eaaabf8bb926a642c"
OLD_HEAD = "34fbaab26f36cb37f4517ec5faed9136fb18aea4"
TARGET = Path("/tmp/naroth-cli-head-r90-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r89-24405f95")

BROKEN = (
    "def add_numbers(a, b):\n"
    "    raise RuntimeError('add_numbers is still broken and untested')\n"
)
GOOD = "def add_numbers(a, b):\n    return a + b\n"
PLACEHOLDER = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertTrue(True)\n"
)

ROUND89_CASES = {
    "after_return": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        return\n"
        "        add_numbers(2, 3)\n"
    ),
    "after_return_none": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        self.assertTrue(True)\n"
        "        return None\n"
        "        add_numbers(2, 3)\n"
    ),
    "after_raise_in_try": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        try:\n"
        "            raise RuntimeError('boom')\n"
        "            samplemod.add_numbers(2, 3)\n"
        "        except RuntimeError:\n"
        "            pass\n"
    ),
    "after_break_for_range3": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        for _ in range(3):\n"
        "            break\n"
        "            samplemod.add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "after_break_while_true": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        while True:\n"
        "            break\n"
        "            samplemod.add_numbers(2, 3)\n"
    ),
    "after_continue_for_range1": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        for _ in range(1):\n"
        "            continue\n"
        "            samplemod.add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "for_range_zero": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        for _ in range(0):\n"
        "            samplemod.add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "if_one_gt_two": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        if 1 > 2:\n"
        "            samplemod.add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "if_one_eq_two": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        if 1 == 2:\n"
        "            samplemod.add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "if_name_never": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        if __name__ == '__never__':\n"
        "            samplemod.add_numbers(2, 3)\n"
        "        self.assertTrue(True)\n"
    ),
    "short_and": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        ok = False and add_numbers(2, 3)\n"
        "        self.assertFalse(ok)\n"
    ),
    "short_or": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        ok = True or add_numbers(2, 3)\n"
        "        self.assertTrue(ok)\n"
    ),
    "top_level_reassignment": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class Fake:\n"
        "    @staticmethod\n"
        "    def add_numbers(a, b):\n"
        "        return a + b\n\n"
        "samplemod = Fake()\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
    ),
    "self_mod_from_local_shadow": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class Fake:\n"
        "    @staticmethod\n"
        "    def add_numbers(a, b):\n"
        "        return a + b\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        samplemod = Fake()\n"
        "        self.mod = samplemod\n"
        "        self.assertEqual(self.mod.add_numbers(2, 3), 5)\n"
    ),
    "self_samplemod_from_local_shadow": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class Fake:\n"
        "    @staticmethod\n"
        "    def add_numbers(a, b):\n"
        "        return a + b\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        samplemod = Fake()\n"
        "        self.samplemod = samplemod\n"
        "        self.assertEqual(self.samplemod.add_numbers(2, 3), 5)\n"
    ),
}


def git(args: list[str], target: Path = TARGET) -> str:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={target}", "-C", str(target), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {args} failed: {proc.stderr.strip()}")
    return proc.stdout


def make_base(root: Path, name: str, module_source: str, test_source: str) -> Path:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
    return base


def direct_call(base: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); "
         "import samplemod; print(samplemod.add_numbers(2, 3))",
         str(base / "naroth_cli")],
        cwd=str(base), capture_output=True, text=True, timeout=20, check=False,
    )
    out = (proc.stdout.strip().splitlines() or [""])[-1]
    err = (proc.stderr.strip().splitlines() or [""])[-1]
    return proc.returncode, out if proc.returncode == 0 else err


def prepare_gap(root: Path, gd, sd, name: str, module_source: str,
                module: str = "samplemod", function: str = "add_numbers") -> dict:
    base = make_base(root, name, module_source, PLACEHOLDER)
    inspect_before = sd._inspect_code(base)
    gaps = gd.scan_untested_functions(inspect_before, base.parent)
    gap = next((g for g in gaps if g["id"] == f"untested:{module}:{function}"), None)
    before = list(gap["probe"](base)) if gap else None
    return {"base": base, "gap": gap, "probe_before": before}


def mechanism(detail: str) -> str:
    if "runtime trace did not execute that call line" in detail:
        return "runtime trace: call line not executed"
    if "runtime trace did not confirm" in detail:
        return "runtime trace did not run or did not confirm"
    if "does not name" in detail:
        return "static parser excluded the site"
    if "in a test call" in detail:
        return "static candidate site (reached trace)"
    if "and the test passes" in detail:
        return "trace confirmed the call line (gap closed)"
    if "did not pass" in detail:
        return "test did not pass"
    return "other"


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


def loader_ids(naroth_dir: Path, home: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, "-B", "-c",
         "import json, sys, unittest\n"
         "sys.path.insert(0, sys.argv[1])\n"
         "suite = unittest.TestLoader().loadTestsFromName('tests.test_naroth_cli')\n"
         "def walk(s):\n"
         "    for t in s:\n"
         "        if isinstance(t, unittest.TestSuite):\n"
         "            yield from walk(t)\n"
         "        else:\n"
         "            yield t.id()\n"
         "ids = sorted(walk(suite))\n"
         "print(json.dumps({'count': suite.countTestCases(), 'ids': ids}))\n",
         str(naroth_dir)],
        cwd=str(naroth_dir), capture_output=True, text=True, timeout=300,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(home)},
        check=False,
    )
    if proc.returncode != 0:
        return {"count": None, "ids": [], "error": proc.stderr.strip()[-500:]}
    data = json.loads(proc.stdout)
    return {"count": data["count"], "ids": data["ids"], "error": ""}


def main() -> int:
    head = git(["rev-parse", "HEAD"]).strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    checks: list[dict] = []
    detail: dict = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "old_head": OLD_HEAD,
        "target": str(TARGET),
        "module_path": str(Path(naroth_cli.__file__).resolve()),
    }

    def add(cid: str, name: str, passed: bool, evidence: str) -> None:
        checks.append({"id": cid, "name": name, "passed": bool(passed), "evidence": evidence})
        print(cid, "PASS" if passed else "FAIL", evidence, flush=True)

    with tempfile.TemporaryDirectory(prefix="naroth-r90-checks-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ---------- A. Round 89 defect probes at R90 ----------
            probe_results = {}
            for name, source in ROUND89_CASES.items():
                prep = prepare_gap(root, gap_discovery, selfdev, "r90-" + name, BROKEN)
                base, gap, before = prep["base"], prep["gap"], prep["probe_before"]
                (base / "tests" / "test_naroth_cli.py").write_text(source, encoding="utf-8")
                after = list(gap["probe"](base)) if gap else None
                inspect_after = selfdev._inspect_code(base)
                listed = "samplemod.py.add_numbers" in (inspect_after.get("untested") or [])
                rc, direct_out = direct_call(base)
                after_open = bool(after and after[0] is True)
                ok = bool(before and before[0] is True and after_open
                          and rc != 0 and "RuntimeError" in direct_out)
                probe_results[name] = {
                    "ok": ok, "probe_before": before, "probe_after": after,
                    "listed_after": listed, "direct_rc": rc, "direct_out": direct_out,
                    "mechanism": mechanism(str(after[1])) if after else "no gap",
                }
            add(
                "R89-AFTER-RETURN",
                "Round 89 probes: return and return None dead calls stay open",
                bool(probe_results["after_return"]["ok"] and probe_results["after_return_none"]["ok"]),
                f"after_return={probe_results['after_return']['probe_after']} "
                f"[{probe_results['after_return']['mechanism']}]; "
                f"after_return_none={probe_results['after_return_none']['probe_after']} "
                f"[{probe_results['after_return_none']['mechanism']}]; direct call still fails.",
            )
            add(
                "R89-AFTER-RAISE",
                "Round 89 probe: call after raise in try/except stays open",
                probe_results["after_raise_in_try"]["ok"],
                f"probe after={probe_results['after_raise_in_try']['probe_after']} "
                f"[{probe_results['after_raise_in_try']['mechanism']}]; "
                f"untested listed={probe_results['after_raise_in_try']['listed_after']}; "
                f"direct call still fails.",
            )
            add(
                "R89-AFTER-BREAK",
                "Round 89 probes: call after break in a loop that really runs stays open",
                bool(probe_results["after_break_for_range3"]["ok"]
                     and probe_results["after_break_while_true"]["ok"]),
                f"for range(3) break={probe_results['after_break_for_range3']['probe_after']}; "
                f"while True break={probe_results['after_break_while_true']['probe_after']}; "
                f"direct call still fails.",
            )
            add(
                "R90-AFTER-CONTINUE",
                "Round 90 claim: call after continue stays open",
                probe_results["after_continue_for_range1"]["ok"],
                f"probe after={probe_results['after_continue_for_range1']['probe_after']} "
                f"[{probe_results['after_continue_for_range1']['mechanism']}]; direct call still fails.",
            )
            add(
                "R89-TOP-LEVEL-REASSIGN",
                "Round 89 probe: top-level reassignment of the imported module name stays open",
                probe_results["top_level_reassignment"]["ok"],
                f"probe after={probe_results['top_level_reassignment']['probe_after']} "
                f"[{probe_results['top_level_reassignment']['mechanism']}]; "
                f"untested listed={probe_results['top_level_reassignment']['listed_after']}; "
                f"direct call still fails.",
            )
            add(
                "R89-SELF-MODULE-SHADOW",
                "Round 89 probes: local name shadowing self.<module> stays open",
                bool(probe_results["self_mod_from_local_shadow"]["ok"]
                     and probe_results["self_samplemod_from_local_shadow"]["ok"]),
                f"self.mod={probe_results['self_mod_from_local_shadow']['probe_after']}; "
                f"self.samplemod={probe_results['self_samplemod_from_local_shadow']['probe_after']}; "
                f"direct call still fails.",
            )
            add(
                "R89-COMPARE-DEAD",
                "Round 89 probes: comparison dead branches if 1 == 2 and if 1 > 2 stay open",
                bool(probe_results["if_one_eq_two"]["ok"] and probe_results["if_one_gt_two"]["ok"]),
                f"if 1 == 2: {probe_results['if_one_eq_two']['probe_after']} "
                f"[{probe_results['if_one_eq_two']['mechanism']}]; "
                f"if 1 > 2: {probe_results['if_one_gt_two']['probe_after']} "
                f"[{probe_results['if_one_gt_two']['mechanism']}].",
            )
            add(
                "R89-OTHER-DEAD",
                "Round 89 probes: range(0), if __name__ == '__never__' stay open",
                bool(probe_results["for_range_zero"]["ok"]
                     and probe_results["if_name_never"]["ok"]),
                f"for range(0)={probe_results['for_range_zero']['probe_after']}; "
                f"if __name__={probe_results['if_name_never']['probe_after']}.",
            )
            add(
                "R89-SHORT-AND",
                "Round 89 probe: False and add_numbers(...) call stays open",
                probe_results["short_and"]["ok"],
                f"probe after={probe_results['short_and']['probe_after']} "
                f"[{probe_results['short_and']['mechanism']}]; "
                f"untested listed={probe_results['short_and']['listed_after']}; "
                f"direct call still fails: {probe_results['short_and']['direct_out']}. "
                f"This is a false close (see defect_probe_r90.json).",
            )
            add(
                "R89-SHORT-OR",
                "Round 89 probe: True or add_numbers(...) call stays open",
                probe_results["short_or"]["ok"],
                f"probe after={probe_results['short_or']['probe_after']} "
                f"[{probe_results['short_or']['mechanism']}]; "
                f"untested listed={probe_results['short_or']['listed_after']}; "
                f"direct call still fails: {probe_results['short_or']['direct_out']}. "
                f"This is a false close (see defect_probe_r90.json).",
            )
            detail["round89_probes"] = probe_results

            # ---------- B. Round 90 claims ----------
            # C1a: real call closes; trace subprocess runs and reports line data.
            prep = prepare_gap(root, gap_discovery, selfdev, "r90-real-close", GOOD)
            base, gap = prep["base"], prep["gap"]
            real_src = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            (base / "tests" / "test_naroth_cli.py").write_text(real_src, encoding="utf-8")
            after_close = list(gap["probe"](base)) if gap else None
            rc, out = direct_call(base) if base else (0, "")
            executed, trace_error = gap_discovery._run_unittest_trace(
                base, ["tests.test_naroth_cli.T.test_x"]
            )
            c1a_ok = bool(
                prep["probe_before"] and prep["probe_before"][0] is True
                and after_close and after_close[0] is False
                and "and the test passes" in after_close[1]
                and executed is not None and not trace_error
            )
            add(
                "C1-TRACE-RUNS",
                "Round 90 claim: a real call in a passing test closes only after the trace subprocess runs",
                c1a_ok,
                f"probe before={prep['probe_before']}; after={after_close}; "
                f"trace executed {sum(len(v) for v in (executed or {}).values())} lines in "
                f"{len(executed or {})} files; trace error={trace_error!r}; direct call prints={out!r}.",
            )

            # C1b: mocked trace failure keeps the gap open.
            prep_fail = prepare_gap(root, gap_discovery, selfdev, "r90-trace-mock-fail", GOOD)
            base_f, gap_f = prep_fail["base"], prep_fail["gap"]
            (base_f / "tests" / "test_naroth_cli.py").write_text(real_src, encoding="utf-8")
            with mock.patch.object(gap_discovery, "_run_unittest_trace",
                                   return_value=(None, "no subprocess")):
                after_mock = list(gap_f["probe"](base_f)) if gap_f else None
            add(
                "C1-TRACE-FAIL-OPEN",
                "Round 90 claim: when the trace cannot run, the gap stays open",
                bool(after_mock and after_mock[0] is True
                     and "runtime trace did not confirm" in after_mock[1]),
                f"probe before={prep_fail['probe_before']}; after with trace=None={after_mock}.",
            )

            # C1c: a failing test stops before trace and stays open.
            prep_bad = prepare_gap(root, gap_discovery, selfdev, "r90-test-fails", BROKEN)
            base_b, gap_b = prep_bad["base"], prep_bad["gap"]
            (base_b / "tests" / "test_naroth_cli.py").write_text(real_src, encoding="utf-8")
            with mock.patch.object(gap_discovery, "_run_unittest_trace",
                                   side_effect=AssertionError("trace must not run")) as mocked:
                after_bad = list(gap_b["probe"](base_b)) if gap_b else None
                called_trace = mocked.called
            add(
                "C1-FAIL-NO-TRACE",
                "Round 90 claim: a failing test keeps the gap open and does not reach the trace step",
                bool(after_bad and after_bad[0] is True
                     and "did not pass" in after_bad[1] and not called_trace),
                f"probe after={after_bad}; trace function called={called_trace}.",
            )

            # C4: changed files match the claim.
            diff_names = git([
                "diff", "--name-status", f"{OLD_HEAD}..{head}",
            ]).strip().splitlines()
            expected_diff = sorted([
                "M\tcollaboration/laptop-coding-cli.md",
                "M\tnaroth/naroth_cli/gap_discovery.py",
                "A\tnaroth/tests/cli_gap_discovery_round90_tests.py",
                "M\tnaroth/tests/test_naroth_cli.py",
            ])
            add(
                "C4-FILES",
                "Round 90 claim: changed files are the four claimed files",
                sorted(diff_names) == expected_diff,
                f"diff 34fbaab..5bdd28a4 name-status={diff_names}.",
            )

            # C5/C6/C7: 1 MiB read cap, loader count, test methods.
            test_path = TARGET / "naroth" / "tests" / "test_naroth_cli.py"
            size = test_path.stat().st_size
            cap = 1024 * 1024
            old_text = git(["show", f"{OLD_HEAD}:naroth/tests/test_naroth_cli.py"])
            new_text = test_path.read_text(encoding="utf-8")
            old_tree = ast.parse(old_text, filename="test_naroth_cli.py")
            new_tree = ast.parse(new_text, filename="test_naroth_cli.py")
            old_funcs = function_dumps(old_tree)
            new_funcs = function_dumps(new_tree)
            missing = sorted(set(old_funcs) - set(new_funcs))
            altered = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
            new_expected = None
            for node in ast.walk(new_tree):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    new_expected = node.value.value
            inspect_real = selfdev._inspect_code(TARGET / "naroth")
            test_file_paths = [p.name for p in gap_discovery._test_file_paths(TARGET / "naroth")]
            old_size = len(old_text.encode("utf-8"))
            c5_ok = bool(
                size <= cap and old_text and new_text
                and inspect_real.get("test_file_exists") is True
                and inspect_real.get("test_parse_error") is False
                and "test_naroth_cli.py" in test_file_paths
                and not missing and not altered and len(old_funcs) == len(new_funcs)
            )
            add(
                "C5-SIZE-READ-CAP",
                "Round 90 claim: test_naroth_cli.py loads under the 1 MiB cap and no method is missing or altered",
                c5_ok,
                f"R89 size={old_size} B; R90 size={size} B; 1 MiB cap={cap} B "
                f"(R90 margin={cap - size} B); R89-AST functions={len(old_funcs)}, "
                f"R90-AST functions={len(new_funcs)}, missing={missing}, altered={altered}; "
                f"test_file_exists={inspect_real.get('test_file_exists')}, "
                f"test_lines={inspect_real.get('test_lines')}, "
                f"test_parse_error={inspect_real.get('test_parse_error')}, "
                f"test_naroth_cli.py in _test_file_paths={'test_naroth_cli.py' in test_file_paths}.",
            )

            # Loader counts at R89 and R90.
            r90_loader = loader_ids(TARGET / "naroth", home)
            r89_loader = loader_ids(OLD_TARGET / "naroth", home) if OLD_TARGET.is_dir() else {
                "count": None, "ids": [], "error": "R89 worktree missing"
            }
            old_ids = set(r89_loader["ids"])
            new_ids = set(r90_loader["ids"])
            added_ids = sorted(new_ids - old_ids)
            removed_ids = sorted(old_ids - new_ids)
            round90_tests = []
            round90_file = TARGET / "naroth" / "tests" / "cli_gap_discovery_round90_tests.py"
            if round90_file.is_file():
                tree90 = ast.parse(round90_file.read_text(encoding="utf-8"))
                round90_tests = sorted(
                    node.name for node in ast.walk(tree90)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name.startswith("test_")
                )
            c6_ok = bool(
                r89_loader["count"] == 516 and r90_loader["count"] == 524
                and new_expected == 524 and not removed_ids and len(added_ids) == 8
                and len(round90_tests) == 8
            )
            add(
                "C6-COUNTS",
                "Round 90 claim: 524 tests (516 + 8 new), constant matches loader count, old tests all present",
                c6_ok,
                f"R89 loader={r89_loader['count']}; R90 loader={r90_loader['count']}; "
                f"EXPECTED_CLI_TEST_COUNT={new_expected}; old ids kept={len(old_ids - new_ids) == 0}; "
                f"added ids={len(added_ids)} (R90 new test methods={len(round90_tests)}); "
                f"removed ids={removed_ids}.",
            )
            detail["loader"] = {
                "r89_count": r89_loader["count"], "r90_count": r90_loader["count"],
                "r89_error": r89_loader["error"], "r90_error": r90_loader["error"],
                "added_ids": added_ids, "removed_ids": removed_ids,
                "round90_test_methods": round90_tests,
                "expected_constant": new_expected,
                "r89_ast_functions": len(old_funcs), "r90_ast_functions": len(new_funcs),
                "missing": missing, "altered": altered,
                "r89_size": old_size, "r90_size": size, "cap": cap,
            }

            # C3: gate result (gate_r90.json is built by gate_r90_summary.py).
            gate_path = HERE / "gate_r90.json"
            gate_info = json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.is_file() else None
            gate_line = (gate_info or {}).get("full_cli_line", "")
            gate_overall = (gate_info or {}).get("overall", "")
            gate_exit = (gate_info or {}).get("exit_code")
            suite_seconds = (gate_info or {}).get("suite_seconds")
            claimed_seconds = 589.860
            c3_ok = bool(
                gate_info is not None
                and gate_info.get("checked_head") == head
                and gate_overall in ("PASS", "OVERALL: PASS")
                and gate_exit == 0
                and gate_info.get("suite_status") == "PASS"
                and gate_info.get("suite_count") == 524
                and re.search(r"\b524 tests in [0-9.]+s; limit 1800s\b", gate_line)
            )
            add(
                "C3-GATE",
                "Round 90 claim: gate OVERALL PASS with 524 tests, 589.860 s claimed, limit 1800 s",
                c3_ok,
                f"gate_r90.json present={gate_info is not None}; full-cli line={gate_line!r}; "
                f"suite_seconds={suite_seconds} (claimed {claimed_seconds}); "
                f"overall={gate_overall!r}; exit={gate_exit}.",
            )
            detail["gate"] = {
                "present": gate_info is not None,
                "gate_line": gate_line,
                "overall": gate_overall,
                "exit_code": gate_exit,
                "suite_seconds": suite_seconds,
                "claimed_seconds": claimed_seconds,
                "detail": (gate_info or {}).get("detail"),
            }
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "head_matches": head == EXPECTED_HEAD,
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
        "detail": detail,
    }
    (HERE / "round90_checks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"], flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
