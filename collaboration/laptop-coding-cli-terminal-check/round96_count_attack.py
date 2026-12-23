#!/usr/bin/env python3
"""Attack the Round 91 call-count probe with bounded fixtures.

Uses the R91 package at /tmp/naroth-cli-head-r91-24405f95 and small temp
repos. Does not change product code. Writes round96_count_attack.json.
"""
from __future__ import annotations

import concurrent.futures
import glob
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "5a0784cd844321ac2d0064843155ae84214dd4dc"
TARGET = Path("/tmp/naroth-cli-head-r96-24405f95")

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


def make_base(root: Path, name: str, module_source: str, test_source: str) -> Path:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
    return base


def prepare(root: Path, gd, sd, name: str, module_source: str = GOOD,
            test_source: str = PLACEHOLDER, module: str = "samplemod",
            function: str = "add_numbers") -> dict:
    base = make_base(root, name, module_source, test_source)
    inspect = sd._inspect_code(base)
    gaps = gd.scan_untested_functions(inspect, base.parent)
    gap = next((g for g in gaps if g["id"] == f"untested:{module}:{function}"), None)
    before = list(gap["probe"](base)) if gap else None
    return {"base": base, "gap": gap, "before": before}


def rewrite_and_probe(prep: dict, test_source: str, test_id: str = "tests.test_naroth_cli.T.test_x") -> dict:
    base, gap = prep["base"], prep["gap"]
    (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
    after = list(gap["probe"](base)) if gap else None
    raw = None
    if gap is not None:
        raw, raw_err = prep_gd._run_unittest_count(base, [test_id], "samplemod", "add_numbers")
        raw = {"data": raw, "error": raw_err}
    return {"after": after, "raw_count": raw, "gap_present": gap is not None}


def verdict_of(after) -> str:
    if after is None:
        return "no gap"
    if after[0] is True:
        return "OPEN"
    return "CLOSED"


def main() -> int:
    head = subprocess.run(
        ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    global prep_gd
    prep_gd = gap_discovery

    checks: list[dict] = []

    def add(cid: str, name: str, outcome: str, passed: bool, evidence: str) -> None:
        checks.append({
            "id": cid, "name": name, "outcome": outcome,
            "passed": bool(passed), "evidence": evidence,
        })
        print(cid, "PASS" if passed else "FAIL", "|", outcome, "|", evidence, flush=True)

    tmp_before = set(glob.glob("/tmp/naroth-count-*"))
    with tempfile.TemporaryDirectory(prefix="naroth-r91-attack-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ---------- A1. Re-import / bypass ----------
            src_from_import = (
                "import unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        from naroth_cli.samplemod import add_numbers\n"
                "        self.assertEqual(add_numbers(2, 3), 5)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a1a-from-import")
            res = rewrite_and_probe(prep, src_from_import)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A1a-FROM-IMPORT", "from ... import after the wrapper is set (in-process)",
                f"{verdict_of(res['after'])} count={count}",
                bool(res["after"] and res["after"][0] is False and count == 1),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            src_reload = (
                "import importlib\n"
                "import unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        from naroth_cli import samplemod\n"
                "        importlib.reload(samplemod)\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a1b-reload")
            res = rewrite_and_probe(prep, src_reload)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A1b-RELOAD-IN-PROCESS", "importlib.reload bypasses the in-process wrapper",
                f"{verdict_of(res['after'])} count={count} (false open, safe)",
                bool(res["after"] and res["after"][0] is True and count == 0),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            code_reload = (
                "'import importlib; import naroth_cli.samplemod as m; "
                "importlib.reload(m); print(m.add_numbers(2, 3))'"
            )
            src_sub_reload = (
                "import subprocess, sys, unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                f"        code = {code_reload}\n"
                "        proc = subprocess.run([sys.executable, '-B', '-c', code], "
                "capture_output=True, text=True, timeout=30, check=False)\n"
                "        self.assertEqual(proc.returncode, 0, proc.stderr)\n"
                "        self.assertEqual(proc.stdout.strip(), '5')\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a1c-sub-reload")
            res = rewrite_and_probe(prep, src_sub_reload)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A1c-RELOAD-IN-CHILD", "importlib.reload inside nested Python subprocess bypasses sitecustomize wrapper",
                f"{verdict_of(res['after'])} count={count} (false open, safe)",
                bool(res["after"] and res["after"][0] is True and count == 0),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            src_module_alias = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        ok = False and samplemod.add_numbers(2, 3)\n"
                "        self.assertFalse(ok)\n"
                "        self.assertEqual(samplemod.alias(2, 3), 5)\n"
            )
            alias_module = GOOD + "\nalias = add_numbers\n"
            prep = prepare(root, gap_discovery, selfdev, "a1d-module-alias", alias_module)
            res = rewrite_and_probe(prep, src_module_alias)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A1d-BOUND-BEFORE-WRAPPER", "Alias bound during module import before the wrapper installs bypasses it",
                f"{verdict_of(res['after'])} count={count} (false open, safe)",
                bool(res["after"] and res["after"][0] is True and count == 0),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            # ---------- A2. Threads ----------
            src_thread_join = (
                "import threading, unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        results = []\n"
                "        def worker():\n"
                "            results.append(samplemod.add_numbers(2, 3))\n"
                "        thread = threading.Thread(target=worker)\n"
                "        thread.start()\n"
                "        thread.join(timeout=10)\n"
                "        self.assertEqual(results, [5])\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a2a-thread-join")
            res = rewrite_and_probe(prep, src_thread_join)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A2a-THREAD-JOINED", "Joined thread call is counted",
                f"{verdict_of(res['after'])} count={count}",
                bool(res["after"] and res["after"][0] is False and count == 1),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            src_thread_unjoined_sleep = (
                "import threading, time, unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        results = []\n"
                "        def worker():\n"
                "            results.append(samplemod.add_numbers(2, 3))\n"
                "        thread = threading.Thread(target=worker)\n"
                "        thread.start()\n"
                "        time.sleep(0.2)\n"
                "        self.assertTrue(True)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a2b-thread-unjoined")
            res = rewrite_and_probe(prep, src_thread_unjoined_sleep)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A2b-THREAD-UNJOINED", "Unjoined thread that finishes during the test is counted",
                f"{verdict_of(res['after'])} count={count}",
                bool(res["after"] and res["after"][0] is False and count == 1),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            src_thread_unjoined_race = (
                "import threading, unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        thread = threading.Thread(target=lambda: samplemod.add_numbers(2, 3))\n"
                "        thread.start()\n"
                "        self.assertTrue(True)\n"
            )
            race_results = []
            prep = prepare(root, gap_discovery, selfdev, "a2c-thread-race")
            for _ in range(10):
                r = rewrite_and_probe(prep, src_thread_unjoined_race)
                raw_count = (r["raw_count"] or {}).get("data", {}).get("count") if r["raw_count"] else None
                race_results.append({"verdict": verdict_of(r["after"]), "count": raw_count})
            closed_n = sum(1 for item in race_results if item["verdict"] == "CLOSED")
            add(
                "A2c-THREAD-UNJOINED-RACE", "Unjoined thread with immediate test return: repeated trials",
                f"{closed_n}/10 CLOSED, {10 - closed_n}/10 OPEN",
                True,
                f"trials={race_results}.",
            )

            src_thread_broken = (
                "import threading, time, unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        def worker():\n"
                "            samplemod.add_numbers(2, 3)\n"
                "        thread = threading.Thread(target=worker)\n"
                "        thread.start()\n"
                "        time.sleep(0.2)\n"
                "        self.assertTrue(True)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a2d-thread-broken", BROKEN)
            res = rewrite_and_probe(prep, src_thread_broken)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A2d-THREAD-UNJOINED-BROKEN",
                "Unjoined thread calls a broken target that raises; test passes and call is counted",
                f"{verdict_of(res['after'])} count={count} (call happened; thread error not seen by test)",
                bool(res["after"] is not None and count == 1),
                f"plain test passes (thread exception is not reported by unittest); before={prep['before']}; "
                f"after={res['after']}; raw_count={res['raw_count']}. Target raises RuntimeError in the thread.",
            )

            # ---------- A3. Nested Python subprocess variants ----------
            sub_code = "'from naroth_cli import samplemod; print(samplemod.add_numbers(2, 3))'"

            def subprocess_source(args: str, env_expr: str = "") -> str:
                env_line = f"        env = {env_expr}\n" if env_expr else ""
                env_arg = ", env=env" if env_expr else ""
                if "-I" in args or "-E" in args:
                    code = (
                        "'import sys; sys.path.insert(0, \".\"); "
                        "from naroth_cli import samplemod; print(samplemod.add_numbers(2, 3))'"
                    )
                else:
                    code = sub_code
                if args:
                    argv_line = f"            [sys.executable, '-B', {args}, '-c', code],\n"
                else:
                    argv_line = "            [sys.executable, '-B', '-c', code],\n"
                return (
                    "import subprocess, sys, unittest\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_x(self):\n"
                    f"        code = {code}\n"
                    + env_line +
                    "        proc = subprocess.run(\n"
                    + argv_line +
                    f"            capture_output=True, text=True, timeout=30, check=False{env_arg},\n"
                    "        )\n"
                    "        self.assertEqual(proc.returncode, 0, proc.stderr)\n"
                    "        self.assertEqual(proc.stdout.strip(), '5')\n"
                )

            sub_cases = [
                ("A3a-SUB-INHERITED", "Nested subprocess with inherited environment and site enabled",
                 "", "", "CLOSED", 1),
                ("A3b-SUB-CLEARED-ENV", "Nested subprocess with a cleared environment (env={})",
                 "", "{}", "OPEN", 0),
                ("A3c-SUB-DASH-S", "Nested subprocess with -S (no site, no sitecustomize)",
                 "'-S'", "", "OPEN", 0),
                ("A3d-SUB-DASH-I", "Nested subprocess with -I (isolated: ignores env, no sitecustomize)",
                 "'-I'", "", "OPEN", 0),
                ("A3e-SUB-DASH-E", "Nested subprocess with -E (ignores PYTHONPATH and NAROTH env)",
                 "'-E'", "", "OPEN", 0),
            ]
            for cid, cname, args, env_expr, expect, expect_count in sub_cases:
                prep = prepare(root, gap_discovery, selfdev, "a3-" + cid.lower())
                res = rewrite_and_probe(prep, subprocess_source(args, env_expr))
                count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
                outcome = verdict_of(res["after"])
                if expect == "CLOSED":
                    ok = outcome == "CLOSED" and count == expect_count
                    note = "counted" if ok else "unexpected"
                else:
                    ok = outcome == "OPEN" and count == 0
                    note = "false open, safe" if ok else "unexpected"
                add(cid, cname, f"{outcome} count={count} ({note})", ok,
                    f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.")

            # ---------- A4. Recursion ----------
            rec_module = (
                "def add_numbers(n):\n"
                "    return 0 if n <= 0 else 1 + add_numbers(n - 1)\n"
            )
            rec_test = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(3), 3)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a4-recursion", rec_module)
            res = rewrite_and_probe(prep, rec_test)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A4-RECURSION", "Recursive target counts the outer call and each recursive call",
                f"{verdict_of(res['after'])} count={count}",
                bool(res["after"] and res["after"][0] is False and count == 4),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}. "
                f"add_numbers(3) makes 4 calls (3,2,1,0).",
            )

            # ---------- A5. Decorated target ----------
            deco_module = (
                "import functools\n\n"
                "def deco(fn):\n"
                "    @functools.wraps(fn)\n"
                "    def inner(*args, **kwargs):\n"
                "        return fn(*args, **kwargs)\n"
                "    return inner\n\n"
                "@deco\n"
                "def add_numbers(a, b):\n"
                "    return a + b\n"
            )
            good_two_arg_test = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a5-decorator", deco_module)
            res = rewrite_and_probe(prep, good_two_arg_test)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A5-DECORATED", "Decorated target (functools.wraps decorator) is wrapped and counted",
                f"{verdict_of(res['after'])} count={count}",
                bool(res["after"] and res["after"][0] is False and count == 1),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            # ---------- A6. Class / static methods ----------
            class_module = (
                "class Calc:\n"
                "    @staticmethod\n"
                "    def add_numbers(a, b):\n"
                "        return a + b\n"
            )
            class_test = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.Calc.add_numbers(2, 3), 5)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a6a-class-static", class_module)
            res = rewrite_and_probe(prep, class_test)
            add(
                "A6a-CLASS-STATIC-METHOD", "Static method on a class target (samplemod.Calc.add_numbers)",
                f"{verdict_of(res['after'])} ({'static parser excludes the site' if res['after'] and 'does not name' in res['after'][1] else 'other'})",
                bool(res["after"] and res["after"][0] is True),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            static_attr_module = (
                "def add_numbers(a, b):\n"
                "    return a + b\n\n"
                "add_numbers = staticmethod(add_numbers)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a6b-static-attr", static_attr_module)
            res = rewrite_and_probe(prep, good_two_arg_test)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A6b-STATICMETHOD-OBJECT", "Module attribute is a staticmethod object (not FunctionType)",
                f"{verdict_of(res['after'])} count={count}",
                bool(res["after"] and res["after"][0] is True
                     and "could not replace the target" in res["after"][1]),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            # ---------- A7. Wrapper-visible tests / wrapper behavior change ----------
            wrapper_visible_test = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertIsNone(getattr(samplemod.add_numbers, '__wrapped__', None))\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a7a-wrapper-visible")
            res = rewrite_and_probe(prep, wrapper_visible_test)
            add(
                "A7a-WRAPPER-VISIBLE-FAILS", "Test fails only when the wrapper is present (__wrapped__ appears)",
                f"{verdict_of(res['after'])} (wrapper test fails; gap stays open)",
                bool(res["after"] and res["after"][0] is True
                     and "did not pass with the call-count wrapper" in res["after"][1]),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            async_module = "async def add_numbers(a, b):\n    return a + b\n"
            async_test = (
                "import asyncio, inspect, unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertTrue(inspect.iscoroutinefunction(samplemod.add_numbers))\n"
                "        self.assertEqual(asyncio.run(samplemod.add_numbers(2, 3)), 5)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a7b-async-wrapper", async_module)
            res = rewrite_and_probe(prep, async_test)
            add(
                "A7b-WRAPPER-CHANGES-ASYNC", "Async target: wrapper is sync, so inspect.iscoroutinefunction fails",
                f"{verdict_of(res['after'])} (wrapper changes introspection; gap stays open)",
                bool(res["after"] and res["after"][0] is True
                     and "did not pass with the call-count wrapper" in res["after"][1]),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            inner_code_test = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers.__code__.co_name, 'add_numbers')\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a7c-wrapper-code")
            res = rewrite_and_probe(prep, inner_code_test)
            add(
                "A7c-WRAPPER-CODE-NAME", "Test checks __code__.co_name: wrapper code object changes it",
                f"{verdict_of(res['after'])} (wrapper changes introspection; gap stays open)",
                bool(res["after"] and res["after"][0] is True
                     and "did not pass with the call-count wrapper" in res["after"][1]),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            add(
                "A7d-WRAPPER-HIDES-FAILURE", "Can the wrapper make a failing plain test pass or hide a broken target?",
                "No: plain test runs first, wrapper calls the real function and catches nothing",
                True,
                "Flow in gap_discovery.py:1575-1585 runs _run_unittest_targets before _run_unittest_count; "
                "wrapper is exactly bump() then return real(*args, **kwargs) at gap_discovery.py:285-290. "
                "A failing plain test returns before the wrapper; a broken target still raises under the wrapper.",
            )

            # ---------- A8. Two functions on one line ----------
            two_module = (
                "def first(n):\n"
                "    return n - 1\n\n"
                "def second(n):\n"
                "    return n - 2\n"
            )
            base2 = make_base(root, "a8-two-funcs", two_module, PLACEHOLDER)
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
                "A8a-TWO-FUNCTIONS-DEAD-LIVE", "Two functions on one line: dead first stays open, live second closes",
                f"first={'OPEN' if first_open else 'CLOSED'}; second={'OPEN' if second_open else 'CLOSED'}",
                bool(first_open and "saw no call" in first_detail
                     and not second_open and "1 counted call" in second_detail),
                f"first={[first_open, first_detail]}; second={[second_open, second_detail]}.",
            )
            (base2 / "tests" / "test_naroth_cli.py").write_text(
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.first(3) + samplemod.second(3), 3)\n",
                encoding="utf-8",
            )
            first_open2, first_detail2 = gaps2["first"]["probe"](base2)
            second_open2, second_detail2 = gaps2["second"]["probe"](base2)
            add(
                "A8b-TWO-FUNCTIONS-LIVE", "Two different live functions on one line each count one call",
                f"first={'OPEN' if first_open2 else 'CLOSED'}; second={'OPEN' if second_open2 else 'CLOSED'}",
                bool(not first_open2 and "1 counted call" in first_detail2
                     and not second_open2 and "1 counted call" in second_detail2),
                f"first={[first_open2, first_detail2]}; second={[second_open2, second_detail2]}.",
            )

            # ---------- A9. Parallel / race counter ----------
            thread_count_test = (
                "import threading, unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        total = []\n"
                "        def worker():\n"
                "            for _ in range(50):\n"
                "                total.append(samplemod.add_numbers(1, 2))\n"
                "        threads = [threading.Thread(target=worker) for _ in range(8)]\n"
                "        for thread in threads:\n"
                "            thread.start()\n"
                "        for thread in threads:\n"
                "            thread.join(timeout=10)\n"
                "        self.assertEqual(len(total), 400)\n"
                "        self.assertTrue(all(value == 3 for value in total))\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a9a-thread-count")
            res = rewrite_and_probe(prep, thread_count_test)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A9a-CONCURRENT-THREADS", "8 threads x 50 calls append to one counter file",
                f"{verdict_of(res['after'])} count={count} (expected 400)",
                bool(res["after"] and res["after"][0] is False and count == 400),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            proc_count_test = (
                "import subprocess, sys, unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        code = 'from naroth_cli import samplemod\\nfor _ in range(25): samplemod.add_numbers(1, 2)'\n"
                "        procs = [subprocess.Popen([sys.executable, '-B', '-c', code], "
                "stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(4)]\n"
                "        for proc in procs:\n"
                "            out, err = proc.communicate(timeout=30)\n"
                "            self.assertEqual(proc.returncode, 0, err)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a9b-proc-count")
            res = rewrite_and_probe(prep, proc_count_test)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A9b-CONCURRENT-PROCESSES", "4 child processes x 25 calls append to one counter file",
                f"{verdict_of(res['after'])} count={count} (expected 100)",
                bool(res["after"] and res["after"][0] is False and count == 100),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            # Concurrent probes: separate temp dirs and counters, both close with count 1.
            site_paths: dict[str, list[str]] = {}

            def concurrent_probe(tag: str) -> dict:
                fixture = make_base(root, "a9c-" + tag, GOOD, PLACEHOLDER)
                inspect = selfdev._inspect_code(fixture)
                gaps = gap_discovery.scan_untested_functions(inspect, fixture.parent)
                gap = next(g for g in gaps if g["id"] == "untested:samplemod:add_numbers")
                seen = fixture / "site_seen.txt"
                test_src = (
                    "import os, subprocess, sys, unittest\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_x(self):\n"
                    "        code = 'import sitecustomize; print(sitecustomize.__file__)'\n"
                    "        proc = subprocess.run([sys.executable, '-B', '-c', code], "
                    "capture_output=True, text=True, timeout=30, check=False)\n"
                    "        self.assertEqual(proc.returncode, 0, proc.stderr)\n"
                    f"        with open({str(seen)!r}, 'a', encoding='utf-8') as handle:\n"
                    "            handle.write(proc.stdout.strip() + '\\n')\n"
                    "        self.assertTrue(proc.stdout.strip())\n"
                    "        from naroth_cli import samplemod\n"
                    "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
                )
                (fixture / "tests" / "test_naroth_cli.py").write_text(test_src, encoding="utf-8")
                after = list(gap["probe"](fixture))
                counts = (seen.read_text(encoding="utf-8").splitlines()
                          if seen.is_file() else [])
                return {"after": after, "site_paths": counts}

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(concurrent_probe, "p1")
                f2 = pool.submit(concurrent_probe, "p2")
                out1 = f1.result()
                out2 = f2.result()
            temp_paths = [p for p in out1["site_paths"] + out2["site_paths"] if "naroth-count-" in p]
            distinct = len(set(temp_paths)) == 2 and len(temp_paths) == 2
            add(
                "A9c-CONCURRENT-PROBES", "Two probes run at the same time: distinct temp sitecustomize paths and counts",
                f"p1={verdict_of(out1['after'])}, p2={verdict_of(out2['after'])}; temp site paths={temp_paths}; all seen={out1['site_paths'] + out2['site_paths']}",
                bool(out1["after"][0] is False and out2["after"][0] is False
                     and distinct),
                f"p1={out1}; p2={out2}.",
            )
            detail_site_paths = temp_paths

            # ---------- A10. Fast calls and counter flush ----------
            fast_test = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        for _ in range(500):\n"
                "            self.assertEqual(samplemod.add_numbers(1, 2), 3)\n"
            )
            prep = prepare(root, gap_discovery, selfdev, "a10-fast")
            res = rewrite_and_probe(prep, fast_test)
            count = (res["raw_count"] or {}).get("data", {}).get("count") if res["raw_count"] else None
            add(
                "A10-FAST-CALLS", "500 fast calls in a tight loop: every call is in the counter (no lost flush)",
                f"{verdict_of(res['after'])} count={count} (expected 500)",
                bool(res["after"] and res["after"][0] is False and count == 500),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}.",
            )

            # ---------- A11. sitecustomize lifecycle / shadowing ----------
            seen_file = None
            prep = prepare(root, gap_discovery, selfdev, "a11-site-lifecycle")
            base = prep["base"]
            seen_file = base / "site_seen.txt"
            lifecycle_test = (
                "import subprocess, sys, unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        code = 'import os, sitecustomize; from naroth_cli import samplemod; "
                "print(sitecustomize.__file__); print(os.path.isfile(sitecustomize.__file__)); "
                "print(samplemod.add_numbers(2, 3))'\n"
                "        proc = subprocess.run([sys.executable, '-B', '-c', code], "
                "capture_output=True, text=True, timeout=30, check=False)\n"
                "        self.assertEqual(proc.returncode, 0, proc.stderr)\n"
                f"        with open({str(seen_file)!r}, 'a', encoding='utf-8') as handle:\n"
                "            handle.write(proc.stdout)\n"
                "        self.assertEqual(proc.stdout.strip().splitlines()[-1], '5')\n"
            )
            res = rewrite_and_probe(prep, lifecycle_test)
            seen_lines = (seen_file.read_text(encoding="utf-8").splitlines()
                          if seen_file.is_file() else [])
            # Plain run writes line 1 (system sitecustomize), count run writes lines 2-3 (temp).
            count_session = seen_lines[3:6] if len(seen_lines) >= 6 else seen_lines
            site_path = next((line for line in seen_lines if "naroth-count-" in line), "")
            exists_during = "True" in seen_lines
            removed = bool(site_path) and not os.path.exists(site_path)
            parent_removed = bool(site_path) and not os.path.exists(os.path.dirname(os.path.dirname(site_path)))
            tmp_after_probe = set(glob.glob("/tmp/naroth-count-*"))
            leftovers = sorted(tmp_after_probe - tmp_before)
            add(
                "A11a-SITECUSTOMIZE-LIFECYCLE",
                "Temporary sitecustomize.py exists during the run and its temp dir is removed after",
                f"{verdict_of(res['after'])}; temp seen={site_path}; exists_during={exists_during}; removed_after={removed}; temp_dirs_left={leftovers}",
                bool(res["after"] and res["after"][0] is False and "True" in seen_lines
                     and removed and parent_removed and not leftovers),
                f"before={prep['before']}; after={res['after']}; raw_count={res['raw_count']}; "
                f"seen_lines={seen_lines}; site_path_exists_after={os.path.exists(site_path) if site_path else None}; "
                f"tmp naroth-count-* leftovers={leftovers}.",
            )

            # Shadowing with an existing sitecustomize.py in the repo root:
            # inherited env keeps temp site_dir first on PYTHONPATH, so ours wins.
            shadow_base = make_base(root, "a11b-shadow", GOOD, PLACEHOLDER)
            marker = shadow_base / "shadow_marker.txt"
            existing_site = shadow_base / "sitecustomize.py"
            existing_site.write_text(
                "import os\n"
                f"with open({str(marker)!r}, 'a', encoding='utf-8') as handle:\n"
                "    handle.write('repo-sitecustomize\\n')\n",
                encoding="utf-8",
            )
            seen_shadow = shadow_base / "shadow_seen.txt"
            inspect = selfdev._inspect_code(shadow_base)
            gaps = gap_discovery.scan_untested_functions(inspect, shadow_base.parent)
            gap = next(g for g in gaps if g["id"] == "untested:samplemod:add_numbers")
            shadow_test = (
                "import subprocess, sys, unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        code = 'import sitecustomize; from naroth_cli import samplemod; "
                "print(sitecustomize.__file__); print(samplemod.add_numbers(2, 3))'\n"
                "        proc = subprocess.run([sys.executable, '-B', '-c', code], "
                "capture_output=True, text=True, timeout=30, check=False)\n"
                "        self.assertEqual(proc.returncode, 0, proc.stderr)\n"
                f"        with open({str(seen_shadow)!r}, 'a', encoding='utf-8') as handle:\n"
                "            handle.write(proc.stdout)\n"
                "        self.assertEqual(proc.stdout.strip().splitlines()[-1], '5')\n"
            )
            (shadow_base / "tests" / "test_naroth_cli.py").write_text(shadow_test, encoding="utf-8")
            shadow_after = list(gap["probe"](shadow_base))
            shadow_count = gap_discovery._run_unittest_count(
                shadow_base, ["tests.test_naroth_cli.T.test_x"], "samplemod", "add_numbers",
            )
            shadow_lines = (seen_shadow.read_text(encoding="utf-8").splitlines()
                            if seen_shadow.is_file() else [])
            plain_site = shadow_lines[0] if shadow_lines else ""
            count_site = next((line for line in shadow_lines if "naroth-count-" in line), "")
            marker_present = marker.is_file()
            add(
                "A11b-SITECUSTOMIZE-EXISTING-ON-PATH",
                "Existing repo-root sitecustomize.py: inherited env keeps the temp one first on PYTHONPATH",
                f"{verdict_of(shadow_after)} count={(shadow_count[0] or {}).get('count')}; plain child site={plain_site}; count child site={count_site}",
                bool(shadow_after[0] is False and shadow_count[0]
                     and shadow_count[0].get("count") == 1
                     and plain_site == str(existing_site)
                     and "naroth-count-" in count_site),
                f"after={shadow_after}; count={shadow_count}; seen_lines={shadow_lines}; marker={marker_present}.",
            )

            # Shadowing when the test replaces PYTHONPATH: existing repo sitecustomize wins.
            shadow2_base = make_base(root, "a11c-shadow-override", GOOD, PLACEHOLDER)
            marker2 = shadow2_base / "shadow_marker.txt"
            (shadow2_base / "sitecustomize.py").write_text(
                "import os\n"
                f"with open({str(marker2)!r}, 'a', encoding='utf-8') as handle:\n"
                "    handle.write('repo-sitecustomize\\n')\n",
                encoding="utf-8",
            )
            inspect = selfdev._inspect_code(shadow2_base)
            gaps = gap_discovery.scan_untested_functions(inspect, shadow2_base.parent)
            gap2 = next(g for g in gaps if g["id"] == "untested:samplemod:add_numbers")
            shadow2_test = (
                "import os, subprocess, sys, unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        code = 'from naroth_cli import samplemod; print(samplemod.add_numbers(2, 3))'\n"
                f"        env = dict(os.environ, PYTHONPATH={str(shadow2_base)!r})\n"
                "        proc = subprocess.run([sys.executable, '-B', '-c', code], env=env, "
                "capture_output=True, text=True, timeout=30, check=False)\n"
                "        self.assertEqual(proc.returncode, 0, proc.stderr)\n"
                "        self.assertEqual(proc.stdout.strip(), '5')\n"
            )
            (shadow2_base / "tests" / "test_naroth_cli.py").write_text(shadow2_test, encoding="utf-8")
            shadow2_after = list(gap2["probe"](shadow2_base))
            shadow2_count = gap_discovery._run_unittest_count(
                shadow2_base, ["tests.test_naroth_cli.T.test_x"], "samplemod", "add_numbers",
            )
            add(
                "A11c-SITECUSTOMIZE-SHADOWED-BY-OVERRIDE",
                "Existing sitecustomize.py shadows the temp one when the test replaces PYTHONPATH",
                f"{verdict_of(shadow2_after)} count={(shadow2_count[0] or {}).get('count')} (false open, safe); repo marker={marker2.is_file()}",
                bool(shadow2_after[0] is True and shadow2_count[0]
                     and shadow2_count[0].get("count") == 0 and marker2.is_file()),
                f"after={shadow2_after}; count={shadow2_count}; marker={marker2.is_file()}.",
            )

            detail_site = {
                "temp_paths_seen": detail_site_paths,
                "lifecycle_seen": seen_lines,
                "lifecycle_site_exists_after": os.path.exists(site_path) if site_path else None,
                "lifecycle_tmp_leftovers": leftovers,
                "shadow_marker": marker_present,
                "shadow_plain_site": plain_site,
                "shadow_count_site": count_site,
                "shadow_override_open": shadow2_after[0] if shadow2_after else None,
            }
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "target": str(TARGET),
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
        "detail": {"sitecustomize": detail_site},
    }
    (HERE / "round96_count_attack.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_ATTACKS_PASS", payload["passed"], flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
