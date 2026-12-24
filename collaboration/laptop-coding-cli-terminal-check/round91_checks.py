#!/usr/bin/env python3
"""Bounded Round 91 checks for head b1ff9011.

Re-runs all Round 89, 90 and 91 defect probes, checks the Round 91 honesty
claims (old test-body changes, 1 MiB read cap, loader count and R91Mixin
loading), checks changed files, and checks the gate result. Uses small temp
fixtures and read-only repository commands; does not change product code.
Writes round91_checks.json next to this script.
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
EXPECTED_HEAD = "b1ff9011f317d91e71be107f2953cca82fcbea9d"
OLD_HEAD = "5bdd28a4adc3b55b184a178eaaabf8bb926a642c"
TARGET = Path("/tmp/naroth-cli-head-r91-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r90-24405f95")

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
    "ternary_unpicked": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        flag = False\n"
        "        value = samplemod.add_numbers(2, 3) if flag else 0\n"
        "        self.assertEqual(value, 0)\n"
    ),
    "comprehension_zero": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        values = [samplemod.add_numbers(2, 3) for _ in range(0)]\n"
        "        self.assertEqual(values, [])\n"
    ),
    "same_line_dead_call_live_other": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        flag = False\n"
        "        self.assertEqual(samplemod.helper(), 1); ok = samplemod.add_numbers(2, 3) if flag else 0\n"
        "        self.assertFalse(ok)\n"
    ),
    "short_and_semicolon": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        flag = False\n"
        "        self.assertTrue(True); ok = False and samplemod.add_numbers(2, 3)\n"
        "        self.assertFalse(ok)\n"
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

ROUND91_NEW_OPEN_CASES = {
    "uncalled_nested_def": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        def helper():\n"
        "            return samplemod.add_numbers(2, 3)\n"
        "        self.assertTrue(callable(helper))\n"
    ),
    "same_named_method_other_receiver": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class Fake:\n"
        "    @staticmethod\n"
        "    def add_numbers(a, b):\n"
        "        return a + b\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        fake = Fake()\n"
        "        self.assertEqual(fake.add_numbers(2, 3), 5)\n"
    ),
    "uncalled_lambda": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        fn = lambda: samplemod.add_numbers(2, 3)\n"
        "        self.assertTrue(callable(fn))\n"
    ),
    "string_literal_only": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        text = 'from naroth_cli import samplemod; samplemod.add_numbers(2, 3)'\n"
        "        self.assertIn('add_numbers', text)\n"
    ),
    "dead_live_ref_only": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        ref = samplemod.add_numbers\n"
        "        self.assertTrue(callable(ref))\n"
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
    if "call-count wrapper saw no call" in detail:
        return "call count 0: wrapper saw no call"
    if "call-count wrapper could not replace" in detail:
        return "wrapper could not replace target"
    if "call-count check did not confirm" in detail:
        return "call-count subprocess did not confirm"
    if "did not pass with the call-count wrapper" in detail:
        return "test failed with wrapper (stayed open)"
    if "does not name" in detail:
        return "static parser excluded the site"
    if "counted call" in detail and "and the test passes" in detail:
        return "call count > 0: gap closed"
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

    with tempfile.TemporaryDirectory(prefix="naroth-r91-checks-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ---------- A. Every Round 89/90/91 dead-shape probe ----------
            probe_results = {}
            for name, source in ROUND89_CASES.items():
                module_source = BROKEN
                if name == "same_line_dead_call_live_other":
                    module_source = (
                        "def helper():\n    return 1\n\n"
                        "def add_numbers(a, b):\n    raise RuntimeError('broken')\n"
                    )
                prep = prepare_gap(root, gap_discovery, selfdev, "r91-" + name, module_source)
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

            def joined(names: list[str]) -> str:
                return "; ".join(
                    f"{n}={probe_results[n]['probe_after']} [{probe_results[n]['mechanism']}]"
                    for n in names
                )

            def group_ok(names: list[str]) -> bool:
                return all(probe_results[n]["ok"] for n in names)

            groups = [
                ("R89-AFTER-RETURN", "Calls after return / return None stay open",
                 ["after_return", "after_return_none"]),
                ("R89-AFTER-RAISE", "Call after raise in try/except stays open",
                 ["after_raise_in_try"]),
                ("R89-AFTER-BREAK", "Call after break in a loop that runs stays open",
                 ["after_break_for_range3", "after_break_while_true"]),
                ("R90-AFTER-CONTINUE", "Call after continue stays open",
                 ["after_continue_for_range1"]),
                ("R89-SHORT-AND", "False and add_numbers(...) call stays open",
                 ["short_and"]),
                ("R89-SHORT-OR", "True or add_numbers(...) call stays open",
                 ["short_or"]),
                ("R90-TERNARY", "Unpicked ternary call stays open",
                 ["ternary_unpicked"]),
                ("R90-COMPREHENSION", "Zero-iteration comprehension call stays open",
                 ["comprehension_zero"]),
                ("R90-SAME-LINE-DEAD-LIVE", "Dead call and live call on one line stay open",
                 ["same_line_dead_call_live_other"]),
                ("R90-SHORT-AND-SEMICOLON", "Semicolon dead short-circuit call stays open",
                 ["short_and_semicolon"]),
                ("R89-TOP-LEVEL-REASSIGN", "Top-level reassignment of imported module name stays open",
                 ["top_level_reassignment"]),
                ("R89-SELF-MODULE-SHADOW", "Local name shadowing self.<module> stays open",
                 ["self_mod_from_local_shadow", "self_samplemod_from_local_shadow"]),
                ("R89-COMPARE-DEAD", "Dead comparison branches if 1 == 2 and if 1 > 2 stay open",
                 ["if_one_eq_two", "if_one_gt_two"]),
                ("R89-OTHER-DEAD", "range(0) and if __name__ == '__never__' stay open",
                 ["for_range_zero", "if_name_never"]),
            ]
            for cid, cname, names in groups:
                add(cid, cname, group_ok(names), joined(names) + "; direct call still fails.")
            detail["linear_probes"] = probe_results

            # Round 91 new candidate shapes: all must stay open.
            new_results = {}
            for name, source in ROUND91_NEW_OPEN_CASES.items():
                prep = prepare_gap(root, gap_discovery, selfdev, "r91-new-" + name, BROKEN)
                base, gap, before = prep["base"], prep["gap"], prep["probe_before"]
                (base / "tests" / "test_naroth_cli.py").write_text(source, encoding="utf-8")
                after = list(gap["probe"](base)) if gap else None
                rc, direct_out = direct_call(base)
                after_open = bool(after and after[0] is True)
                ok = bool(after_open and rc != 0 and "RuntimeError" in direct_out)
                new_results[name] = {
                    "ok": ok, "probe_before": before, "probe_after": after,
                    "mechanism": mechanism(str(after[1])) if after else "no gap",
                    "direct_rc": rc, "direct_out": direct_out,
                }
            add(
                "R91-NEW-SHAPES-OPEN",
                "Round 91 candidate shapes (uncalled nested def/lambda, other receiver, string-only, reference-only) stay open",
                all(v["ok"] for v in new_results.values()),
                "; ".join(f"{k}={v['probe_after']} [{v['mechanism']}]" for k, v in new_results.items()),
            )
            detail["new_shape_probes"] = new_results

            # ---------- B. Real call closes; failure paths keep open ----------
            real_src = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            prep = prepare_gap(root, gap_discovery, selfdev, "r91-real-close", GOOD)
            base, gap = prep["base"], prep["gap"]
            (base / "tests" / "test_naroth_cli.py").write_text(real_src, encoding="utf-8")
            after_close = list(gap["probe"](base)) if gap else None
            counted, count_error = gap_discovery._run_unittest_count(
                base, ["tests.test_naroth_cli.T.test_x"], "samplemod", "add_numbers",
            )
            add(
                "R91-REAL-CLOSE",
                "A real call in a passing test closes with the wrapper and the count is 1",
                bool(prep["probe_before"] and prep["probe_before"][0] is True
                     and after_close and after_close[0] is False
                     and counted and counted.get("count") == 1
                     and counted.get("ok") is True and not count_error),
                f"probe before={prep['probe_before']}; after={after_close}; "
                f"counted={counted}; count_error={count_error!r}.",
            )

            prep_fail = prepare_gap(root, gap_discovery, selfdev, "r91-count-mock-fail", GOOD)
            base_f, gap_f = prep_fail["base"], prep_fail["gap"]
            (base_f / "tests" / "test_naroth_cli.py").write_text(real_src, encoding="utf-8")
            with mock.patch.object(gap_discovery, "_run_unittest_count",
                                   return_value=(None, "no subprocess")):
                after_mock = list(gap_f["probe"](base_f)) if gap_f else None
            add(
                "R91-COUNT-FAIL-OPEN",
                "When the count subprocess cannot run, the gap stays open",
                bool(after_mock and after_mock[0] is True
                     and "call-count check did not confirm" in after_mock[1]),
                f"probe before={prep_fail['probe_before']}; after with count=None={after_mock}.",
            )

            prep_bad = prepare_gap(root, gap_discovery, selfdev, "r91-test-fails", BROKEN)
            base_b, gap_b = prep_bad["base"], prep_bad["gap"]
            (base_b / "tests" / "test_naroth_cli.py").write_text(real_src, encoding="utf-8")
            with mock.patch.object(gap_discovery, "_run_unittest_count",
                                   side_effect=AssertionError("count must not run")) as mocked:
                after_bad = list(gap_b["probe"](base_b)) if gap_b else None
                called_count = mocked.called
            add(
                "R91-FAIL-NO-COUNT",
                "A failing test keeps the gap open and does not reach the count step",
                bool(after_bad and after_bad[0] is True
                     and "did not pass" in after_bad[1] and not called_count),
                f"probe after={after_bad}; count function called={called_count}.",
            )

            # Built-in / C target, missing module, import error keep the gap open.
            builtin_module = "def add_numbers(a, b):\n    return a + b\n\nadd_numbers = abs\n"
            prep_b = prepare_gap(root, gap_discovery, selfdev, "r91-builtin", builtin_module)
            base_bi, gap_bi = prep_b["base"], prep_b["gap"]
            (base_bi / "tests" / "test_naroth_cli.py").write_text(
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(-2), 2)\n",
                encoding="utf-8",
            )
            after_builtin = list(gap_bi["probe"](base_bi)) if gap_bi else None
            add(
                "R91-BUILTIN-OPEN",
                "A C built-in target cannot be wrapped and the gap stays open",
                bool(after_builtin and after_builtin[0] is True
                     and "could not replace the target" in after_builtin[1]
                     and "built-in" in after_builtin[1]),
                f"probe after={after_builtin}.",
            )

            # Missing module: gap prepared first, then module file removed.
            import_target_src = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            prep_m = prepare_gap(root, gap_discovery, selfdev, "r91-missing-module", GOOD)
            base_m, gap_m = prep_m["base"], prep_m["gap"]
            (base_m / "tests" / "test_naroth_cli.py").write_text(
                import_target_src, encoding="utf-8")
            (base_m / "naroth_cli" / "samplemod.py").unlink()
            after_missing = list(gap_m["probe"](base_m)) if gap_m else None
            add(
                "R91-MISSING-OPEN",
                "A missing module keeps the gap open (static module list loses it)",
                bool(after_missing and after_missing[0] is True),
                f"probe after={after_missing}.",
            )

            # Import error: module raises on import, test import fails and stays open.
            prep_i = prepare_gap(root, gap_discovery, selfdev, "r91-import-error", GOOD)
            base_i, gap_i = prep_i["base"], prep_i["gap"]
            (base_i / "tests" / "test_naroth_cli.py").write_text(
                import_target_src, encoding="utf-8")
            (base_i / "naroth_cli" / "samplemod.py").write_text(
                "raise RuntimeError('import boom')\n", encoding="utf-8")
            after_import = list(gap_i["probe"](base_i)) if gap_i else None
            add(
                "R91-IMPORT-ERROR-OPEN",
                "An import error keeps the gap open",
                bool(after_import and after_import[0] is True
                     and "did not pass" in after_import[1]),
                f"probe after={after_import}.",
            )

            # Wrapper-visible test failure keeps the gap open.
            prep_w = prepare_gap(root, gap_discovery, selfdev, "r91-wrapper-fail", GOOD)
            base_w, gap_w = prep_w["base"], prep_w["gap"]
            (base_w / "tests" / "test_naroth_cli.py").write_text(
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertIsNone(getattr(samplemod.add_numbers, '__wrapped__', None))\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
                encoding="utf-8",
            )
            after_wrapper_fail = list(gap_w["probe"](base_w)) if gap_w else None
            add(
                "R91-WRAPPER-VISIBLE-OPEN",
                "A test that fails only when the wrapper is present keeps the gap open",
                bool(after_wrapper_fail and after_wrapper_fail[0] is True
                     and "did not pass with the call-count wrapper" in after_wrapper_fail[1]),
                f"probe after={after_wrapper_fail}.",
            )

            # Two different functions on the same line: dead first open, live second closes.
            two_module = "def first(n):\n    return n - 1\n\ndef second(n):\n    return n - 2\n"
            base2 = make_base(root, "r91-two-funcs", two_module, PLACEHOLDER)
            inspect2 = selfdev._inspect_code(base2)
            gaps2 = {g["function_name"]: g for g in gap_discovery.scan_untested_functions(inspect2, base2.parent)}
            (base2 / "tests" / "test_naroth_cli.py").write_text(
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        flag = False\n"
                "        self.assertEqual(samplemod.second(3), 1); value = samplemod.first(3) if flag else 0\n"
                "        self.assertEqual(value, 0)\n",
                encoding="utf-8",
            )
            first_open, first_detail = gaps2["first"]["probe"](base2)
            second_open, second_detail = gaps2["second"]["probe"](base2)
            add(
                "R91-TWO-FUNCTIONS-SAME-LINE",
                "Two functions on one line are counted separately: dead first stays open, live second closes",
                bool(first_open and "saw no call" in first_detail
                     and not second_open and "1 counted call" in second_detail),
                f"first={[first_open, first_detail]}; second={[second_open, second_detail]}.",
            )

            # ---------- C. Honesty: changed files, 1 MiB cap, loader count, R91Mixin ----------
            diff_names = git([
                "diff", "--name-status", f"{OLD_HEAD}..{head}",
            ]).strip().splitlines()
            expected_diff = sorted([
                "M\tcollaboration/laptop-coding-cli.md",
                "M\tnaroth/naroth_cli/gap_discovery.py",
                "M\tnaroth/tests/cli_gap_discovery_round88_tests.py",
                "M\tnaroth/tests/cli_gap_discovery_round89_tests.py",
                "M\tnaroth/tests/cli_gap_discovery_round90_tests.py",
                "A\tnaroth/tests/cli_gap_discovery_round91_tests.py",
                "M\tnaroth/tests/test_naroth_cli.py",
            ])
            add(
                "C-FILES",
                "Changed files match the seven claimed files",
                sorted(diff_names) == expected_diff,
                f"diff {OLD_HEAD[:7]}..{head[:7]} name-status={diff_names}.",
            )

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
            add(
                "C-SIZE-READ-CAP",
                "test_naroth_cli.py stays under the 1 MiB cap; no method is missing or altered",
                bool(size <= cap and old_text and new_text
                     and inspect_real.get("test_file_exists") is True
                     and inspect_real.get("test_parse_error") is False
                     and "test_naroth_cli.py" in test_file_paths
                     and not missing and not altered and len(old_funcs) == len(new_funcs)
                     and old_size == size),
                f"R90 size={old_size} B; R91 size={size} B; cap={cap} B (margin={cap - size} B); "
                f"AST functions R90={len(old_funcs)}, R91={len(new_funcs)}, missing={missing}, "
                f"altered={altered}; test_file_exists={inspect_real.get('test_file_exists')}, "
                f"test_lines={inspect_real.get('test_lines')}, "
                f"test_parse_error={inspect_real.get('test_parse_error')}.",
            )

            r91_loader = loader_ids(TARGET / "naroth", home)
            r90_loader = loader_ids(OLD_TARGET / "naroth", home) if OLD_TARGET.is_dir() else {
                "count": None, "ids": [], "error": "R90 worktree missing"
            }
            old_ids = set(r90_loader["ids"])
            new_ids = set(r91_loader["ids"])
            added_ids = sorted(new_ids - old_ids)
            removed_ids = sorted(old_ids - new_ids)
            r91_file = TARGET / "naroth" / "tests" / "cli_gap_discovery_round91_tests.py"
            tree91 = ast.parse(r91_file.read_text(encoding="utf-8"))
            r91_tests = sorted(
                node.name for node in ast.walk(tree91)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            )
            loaded_r91 = [
                test_id for test_id in r91_loader["ids"]
                if any(("." + name) in test_id for name in r91_tests)
            ]
            mixin_tree = ast.parse((TARGET / "naroth" / "tests" / "cli_gap_discovery_round90_tests.py").read_text(encoding="utf-8"))
            r90_bases = []
            for node in ast.walk(mixin_tree):
                if isinstance(node, ast.ClassDef) and node.name == "R90Mixin":
                    r90_bases = [ast.unparse(base) for base in node.bases]
            renamed_old = "tests.test_naroth_cli.NarothCliTests.test_round90_trace_failure_keeps_gap_open"
            renamed_new = "tests.test_naroth_cli.NarothCliTests.test_round90_count_failure_keeps_gap_open"
            added_zero_new = sorted(set(added_ids) - {renamed_new})
            add(
                "C-COUNTS-LOADER",
                "Loader count 536 is real; all 12 R91Mixin tests load; only the renamed R90 test id is replaced",
                bool(r90_loader["count"] == 524 and r91_loader["count"] == 536
                     and new_expected == 536 and removed_ids == [renamed_old]
                     and renamed_new in added_ids and len(added_zero_new) == 12
                     and len(r91_tests) == 12 and len(loaded_r91) == 12
                     and r90_bases == ["R91Mixin"]),
                f"R90 loader={r90_loader['count']}; R91 loader={r91_loader['count']}; "
                f"EXPECTED_CLI_TEST_COUNT={new_expected}; R91Mixin defs={len(r91_tests)}; "
                f"R91Mixin tests loaded={len(loaded_r91)}; R90Mixin bases={r90_bases}; "
                f"added ids={len(added_ids)} (12 new R91 ids + renamed R90 id); "
                f"removed ids={removed_ids}; rename old->new={renamed_old} -> {renamed_new}; "
                f"loader errors R90={r90_loader['error']!r}, R91={r91_loader['error']!r}.",
            )
            detail["loader"] = {
                "r90_count": r90_loader["count"], "r91_count": r91_loader["count"],
                "expected_constant": new_expected,
                "r91_test_methods": r91_tests, "loaded_r91": loaded_r91,
                "added_ids": added_ids, "removed_ids": removed_ids,
                "r90_mixin_bases": r90_bases,
                "r90_ast_functions": len(old_funcs), "r91_ast_functions": len(new_funcs),
                "missing": missing, "altered": altered,
                "r90_size": old_size, "r91_size": size, "cap": cap,
            }

            # Old test-body changes: list diffs and compare function counts per old file.
            old_change_detail = {}
            honesty_ok = True
            for name in (
                "cli_gap_discovery_round88_tests.py",
                "cli_gap_discovery_round89_tests.py",
                "cli_gap_discovery_round90_tests.py",
            ):
                old_src = git(["show", f"{OLD_HEAD}:naroth/tests/{name}"])
                new_src = (TARGET / "naroth" / "tests" / name).read_text(encoding="utf-8")
                ot = ast.parse(old_src, filename=name)
                nt = ast.parse(new_src, filename=name)
                old_names = sorted(
                    node.name for node in ast.walk(ot)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name.startswith("test_")
                )
                new_names = sorted(
                    node.name for node in ast.walk(nt)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name.startswith("test_")
                )
                diff = git(["diff", f"{OLD_HEAD}..{head}", "--", f"naroth/tests/{name}"])
                old_change_detail[name] = {
                    "old_test_methods": old_names,
                    "new_test_methods": new_names,
                    "diff": diff,
                }
            r88 = old_change_detail["cli_gap_discovery_round88_tests.py"]
            r89 = old_change_detail["cli_gap_discovery_round89_tests.py"]
            r90 = old_change_detail["cli_gap_discovery_round90_tests.py"]

            def changed_lines(diff: str) -> list[str]:
                return [line for line in diff.splitlines()
                        if (line.startswith("+") and not line.startswith("+++"))
                        or (line.startswith("-") and not line.startswith("---"))]

            r88_changed = changed_lines(r88["diff"])
            r89_changed = changed_lines(r89["diff"])
            r90_changed = changed_lines(r90["diff"])
            r88_ok = (
                r88_changed == [
                    '-        self.assertIn("does not name", detail)',
                    '-        self.assertIn("test call", detail)',
                    '+        self.assertIn("call-count wrapper saw no call", detail)',
                ]
                and r88["old_test_methods"] == r88["new_test_methods"]
            )
            r89_ok = (
                r89_changed == [
                    '-    def _r89_assert_gap_open(self, base):',
                    '+    def _r89_assert_gap_open(self, base, expected_detail="does not name"):',
                    '-        self.assertIn("does not name", detail)',
                    '+        self.assertIn(expected_detail, detail)',
                    '-        self._r89_assert_gap_open(base)',
                    '+        self._r89_assert_gap_open(base, "call-count wrapper saw no call")',
                ]
                and r89["old_test_methods"] == r89["new_test_methods"]
            )
            r90_ok = (
                r90_changed == [
                    '+from tests.cli_gap_discovery_round91_tests import R91Mixin',
                    '-class R90Mixin:',
                    '+class R90Mixin(R91Mixin):',
                    '-        self.assertIn("runtime trace did not execute", detail)',
                    '+        self.assertIn("call-count wrapper saw no call", detail)',
                    '-    def test_round90_trace_failure_keeps_gap_open(self):',
                    '-        base = self._r90_write_fixture("r90-trace-fail", _WORKING_MODULE, _PLACEHOLDER)',
                    '+    def test_round90_count_failure_keeps_gap_open(self):',
                    '+        base = self._r90_write_fixture("r90-count-fail", _WORKING_MODULE, _PLACEHOLDER)',
                    '-            gap_discovery, "_run_unittest_trace", return_value=(None, "no subprocess"),',
                    '+            gap_discovery, "_run_unittest_count", return_value=(None, "no subprocess"),',
                    '-        self.assertIn("runtime trace did not confirm", detail)',
                    '+        self.assertIn("call-count check did not confirm", detail)',
                ]
                and r90["new_test_methods"] == sorted(
                    "test_round90_count_failure_keeps_gap_open"
                    if n == "test_round90_trace_failure_keeps_gap_open" else n
                    for n in r90["old_test_methods"]
                )
                and "self.assertTrue(still_open, detail)" in r90["diff"]
                and "self.assertFalse(closed, detail)" in r90["diff"]
            )
            add(
                "C-OLD-TEST-CHANGES",
                "Round 88/89/90 test-body changes only update expected detail messages and the count mock; gap open/close asserts kept",
                bool(r88_ok and r89_ok and r90_ok),
                f"R88 changed lines={len(r88_changed)} (two detail assertIns replaced by one count-message assertIn; same test methods={r88['old_test_methods'] == r88['new_test_methods']}); "
                f"R89 changed lines={len(r89_changed)} (helper adds expected_detail with old default; nested-def expects count message; same test methods={r89['old_test_methods'] == r89['new_test_methods']}); "
                f"R90 changed lines={len(r90_changed)} (R91Mixin import/base, detail messages, test rename, count mock; open/close asserts context unchanged={r90_ok}); "
                f"changed lines R90={r90_changed}.",
            )
            detail["old_test_changes"] = {
                k: {"old_test_methods": v["old_test_methods"],
                    "new_test_methods": v["new_test_methods"],
                    "diff": v["diff"]}
                for k, v in old_change_detail.items()
            }

            # test_naroth_cli.py AST diff: only EXPECTED_CLI_TEST_COUNT and comment text changed.
            test_diff = git(["diff", f"{OLD_HEAD}..{head}", "--", "naroth/tests/test_naroth_cli.py"])
            changed_lines = [line for line in test_diff.splitlines()
                             if (line.startswith("+") and not line.startswith("+++"))
                             or (line.startswith("-") and not line.startswith("---"))]
            add(
                "C-CAPPED-FILE-DIFF",
                "test_naroth_cli.py diff is only EXPECTED_CLI_TEST_COUNT 524 -> 536",
                bool(changed_lines == ["-EXPECTED_CLI_TEST_COUNT = 524",
                                       "+EXPECTED_CLI_TEST_COUNT = 536"]),
                f"changed diff lines={changed_lines}; test_naroth_cli.py diff:\n{test_diff}",
            )

            # Gate result.
            gate_path = HERE / "gate_r91.json"
            gate_info = json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.is_file() else None
            gate_line = (gate_info or {}).get("full_cli_line", "")
            gate_overall = (gate_info or {}).get("overall", "")
            gate_exit = (gate_info or {}).get("exit_code")
            suite_seconds = (gate_info or {}).get("suite_seconds")
            add(
                "C-GATE",
                "Gate OVERALL PASS with 536 tests and limit 1800 s",
                bool(
                    gate_info is not None
                    and gate_info.get("checked_head") == head
                    and gate_overall in ("PASS", "OVERALL: PASS")
                    and gate_exit == 0
                    and gate_info.get("suite_status") == "PASS"
                    and gate_info.get("suite_count") == 536
                    and re.search(r"\b536 tests in [0-9.]+s; limit 1800s\b", gate_line)
                ),
                f"gate_r91.json present={gate_info is not None}; full-cli line={gate_line!r}; "
                f"suite_seconds={suite_seconds}; overall={gate_overall!r}; exit={gate_exit}; "
                f"wall_seconds={(gate_info or {}).get('elapsed_seconds')}.",
            )
            detail["gate"] = {
                "present": gate_info is not None,
                "gate_line": gate_line,
                "overall": gate_overall,
                "exit_code": gate_exit,
                "suite_seconds": suite_seconds,
                "wall_seconds": (gate_info or {}).get("elapsed_seconds"),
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
    (HERE / "round91_checks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"], flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
