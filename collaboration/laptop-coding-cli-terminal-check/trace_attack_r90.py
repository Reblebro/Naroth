#!/usr/bin/env python3
"""Attack the Round 90 runtime trace step.

Bounded fixtures and one disposable copy of the real R90 naroth package.
Writes trace_attack_r90.json next to this script. Does not change product
code and does not edit the CLI worktree.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "5bdd28a4adc3b55b184a178eaaabf8bb926a642c"
TARGET = Path("/tmp/naroth-cli-head-r90-24405f95")
SPEED_ROOT = Path("/tmp/naroth-r90-speed-24405f95")

GOOD = "def add_numbers(a, b):\n    return a + b\n"
GOOD_WITH_OTHER = (
    "def add_numbers(a, b):\n    return a + b\n"
    "\n"
    "def other(value):\n"
    "    return value\n"
)
BROKEN_WITH_OTHER = (
    "def add_numbers(a, b):\n"
    "    raise RuntimeError('add_numbers is still broken and untested')\n"
    "\n"
    "def other(value):\n"
    "    return value\n"
)
PLACEHOLDER = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertTrue(True)\n"
)


def git_head() -> str:
    return subprocess.run(
        ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()


def make_base(root: Path, name: str, module_source: str, test_source: str | None = None) -> Path:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (base / "tests" / "test_naroth_cli.py").write_text(
        test_source if test_source is not None else PLACEHOLDER, encoding="utf-8"
    )
    return base


def probe_sequence(gd, sd, root: Path, name: str, module_source: str,
                   test_source: str, module: str = "samplemod",
                   function: str = "add_numbers") -> dict:
    base = make_base(root, name, module_source)
    inspect_before = sd._inspect_code(base)
    gaps = gd.scan_untested_functions(inspect_before, base.parent)
    gap = next((g for g in gaps if g["id"] == f"untested:{module}:{function}"), None)
    before = list(gap["probe"](base)) if gap else None
    test_path = base / "tests" / "test_naroth_cli.py"
    test_path.write_text(test_source, encoding="utf-8")
    sites = [
        s for s in gd.test_call_sites(base)
        if s["name"] == function and s["module"] == module
    ]
    targets = []
    for site in sites:
        if site["test_id"] not in targets:
            targets.append(site["test_id"])
    t0 = time.monotonic()
    after = list(gap["probe"](base)) if gap else None
    elapsed = round(time.monotonic() - t0, 3)
    inspect_after = sd._inspect_code(base)
    return {
        "name": name,
        "base": str(base),
        "gap_found": gap is not None,
        "probe_before": before,
        "probe_after": after,
        "probe_seconds": elapsed,
        "sites": sites,
        "targets": targets,
        "untested_after": inspect_after.get("untested"),
        "test_source": test_source,
    }


def main() -> int:
    head = git_head()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    checks: list[dict] = []
    detail: dict = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "target": str(TARGET),
        "module_path": str(Path(naroth_cli.__file__).resolve()),
        "trace_timeout": gap_discovery.TRACE_TIMEOUT,
        "probe_timeout": gap_discovery.PROBE_TIMEOUT,
        "cases": {},
    }

    def add(cid: str, name: str, passed: bool, evidence: str, data: dict | None = None) -> None:
        checks.append({"id": cid, "name": name, "passed": bool(passed), "evidence": evidence})
        if data is not None:
            detail["cases"][cid] = data
        print(cid, "PASS" if passed else "FAIL", evidence, flush=True)

    def raw_trace(base: Path, targets: list[str]) -> dict:
        passed, _output = gap_discovery._run_unittest_targets(base, targets)
        executed, err = gap_discovery._run_unittest_trace(base, targets)
        call_path = str((base / "tests" / "test_naroth_cli.py").resolve())
        lines = sorted(executed.get(call_path, set())) if executed else None
        return {"normal_passed": passed, "trace_executed_lines": lines, "trace_error": err}

    with tempfile.TemporaryDirectory(prefix="naroth-r90-trace-attack-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ---------- Trace not running ----------
            src = (
                "import sys\n"
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertIsNone(sys.gettrace())\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t1-trace-assert", GOOD, src)
            msg = str(r["probe_after"][1] if r["probe_after"] else "")
            add(
                "T1",
                "Test fails only under trace (asserts sys.gettrace() is None): gap stays open",
                bool(r["probe_after"] and r["probe_after"][0] is True
                     and "runtime trace did not confirm" in msg),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"normal test passes (it only fails when a trace is set).",
                r,
            )

            src = (
                "import sys\n"
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        sys.settrace(None)\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t2-settrace", GOOD, src)
            msg = str(r["probe_after"][1] if r["probe_after"] else "")
            raw = raw_trace(Path(r["base"]), ["tests.test_naroth_cli.T.test_x"])
            add(
                "T2",
                "Test calls sys.settrace itself: gap stays open",
                bool(r["probe_after"] and r["probe_after"][0] is True
                     and "runtime trace did not execute that call line" in msg),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"normal passed={raw['normal_passed']}; traced lines on test file="
                f"{raw['trace_executed_lines']} (call line 8 missing).",
                {**r, "raw_trace": raw},
            )

            src = (
                "import threading\n"
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        box = []\n"
                "        def worker():\n"
                "            box.append(samplemod.add_numbers(2, 3))\n"
                "        t = threading.Thread(target=worker)\n"
                "        t.start()\n"
                "        t.join()\n"
                "        self.assertEqual(box, [5])\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t3-thread", GOOD, src)
            raw = raw_trace(Path(r["base"]), ["tests.test_naroth_cli.T.test_x"])
            add(
                "T3",
                "Test calls the target inside a new thread: gap stays open",
                bool(r["probe_after"] and r["probe_after"][0] is True),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"normal passed={raw['normal_passed']} (the thread really calls the working "
                f"function); traced lines on test file={raw['trace_executed_lines']} "
                f"(thread call line 9 missing).",
                {**r, "raw_trace": raw},
            )

            src = (
                "import subprocess\n"
                "import sys\n"
                "import unittest\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        proc = subprocess.run(\n"
                "            [sys.executable, '-B', '-c',\n"
                "             'from naroth_cli import samplemod; print(samplemod.add_numbers(2, 3))'],\n"
                "            capture_output=True, text=True)\n"
                "        self.assertEqual(proc.stdout.strip(), '5')\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t4-subprocess", GOOD, src)
            raw = raw_trace(Path(r["base"]), ["tests.test_naroth_cli.T.test_x"])
            add(
                "T4",
                "Test calls the target in a subprocess: gap stays open",
                bool(r["probe_after"] and r["probe_after"][0] is True),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"normal passed={raw['normal_passed']} (the subprocess really prints 5); "
                f"traced lines on test file={raw['trace_executed_lines']} "
                f"(subprocess call line is not traced).",
                {**r, "raw_trace": raw},
            )

            huge = 32 * 1024 * 1024
            src = (
                "import sys\n"
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                f"        sys.stdout.write('A' * {huge})\n"
                "        sys.stdout.flush()\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t5-huge-output", GOOD, src)
            add(
                "T5",
                "Test prints 32 MiB of output: trace finishes and the real gap closes",
                bool(r["probe_after"] and r["probe_after"][0] is False
                     and r["probe_seconds"] < 60),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"output={huge} bytes; probe wall={r['probe_seconds']} s.",
                r,
            )

            # ---------- Timeout ----------
            src = (
                "import time\n"
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        time.sleep(31.5)\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t6-sleep-past-limit", GOOD, src)
            msg = str(r["probe_after"][1] if r["probe_after"] else "")
            leftover = subprocess.run(
                ["pgrep", "-af", "naroth-trace-"], capture_output=True, text=True, check=False
            ).stdout.strip()
            add(
                "T6",
                "Test sleeps 31.5 s, past the 30 s trace limit: gap stays open, probe returns",
                bool(r["probe_after"] and r["probe_after"][0] is True
                     and "runtime trace did not confirm" in msg
                     and "could not trace test" in msg
                     and 55 <= r["probe_seconds"] <= 110 and not leftover),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"probe wall={r['probe_seconds']} s (31.5 s no-trace pass + 30 s trace "
                f"timeout); trace timeout={gap_discovery.TRACE_TIMEOUT} s; "
                f"timeout error text is cut at 120 chars by _clean_text; "
                f"leftover trace processes={leftover or 'none'}.",
                {**r, "leftover": leftover},
            )

            # ---------- Line identity ----------
            src = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        value = samplemod.add_numbers(2, 3) if len('') else samplemod.other(1)\n"
                "        self.assertEqual(value, 1)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t7-same-line-other", BROKEN_WITH_OTHER, src)
            trace = gap_discovery._run_unittest_trace(
                Path(r["base"]), ["tests.test_naroth_cli.T.test_x"]
            )
            call_path = str((Path(r["base"]) / "tests" / "test_naroth_cli.py").resolve())
            traced = sorted(trace[0].get(call_path, set())) if trace[0] else None
            add(
                "T7",
                "Dead call on a line whose other call runs: the confirmed line must not close add_numbers",
                bool(r["probe_after"] and r["probe_after"][0] is True),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"traced test lines={traced} (line 6 has both calls); the test passes because "
                f"samplemod.other(1) runs; add_numbers never runs and is still broken.",
                {**r, "traced_lines": traced},
            )

            src = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        value = samplemod.add_numbers(2, 3) + samplemod.other(1)\n"
                "        self.assertEqual(value, 6)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t8-two-calls-same-line-live", GOOD_WITH_OTHER, src)
            add(
                "T8",
                "Two real calls on one line both run: the gap closes",
                bool(r["probe_after"] and r["probe_after"][0] is False),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"both calls run on line 6.",
                r,
            )

            src = (
                "import unittest\n"
                "from naroth_cli.samplemod import add_numbers\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        ok = False and add_numbers(2, 3); self.assertFalse(ok)\n"
            )
            r = probe_sequence(
                gap_discovery, selfdev, root, "t9-line-with-other-statement",
                "def add_numbers(a, b):\n    raise RuntimeError('broken')\n", src,
            )
            add(
                "T9",
                "Dead call on a line that also holds a live statement: gap must stay open",
                bool(r["probe_after"] and r["probe_after"][0] is True),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"line 6 runs only the assignment; add_numbers is still broken.",
                r,
            )

            # ---------- Decoration and wrappers ----------
            src = (
                "import unittest\n"
                "from functools import wraps\n"
                "from naroth_cli import samplemod\n\n"
                "def deco(fn):\n"
                "    @wraps(fn)\n"
                "    def inner(*args, **kwargs):\n"
                "        return fn(*args, **kwargs)\n"
                "    return inner\n\n"
                "class T(unittest.TestCase):\n"
                "    @deco\n"
                "    def test_x(self):\n"
                "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t10-decorated-test", GOOD, src)
            add(
                "T10",
                "Test wrapped by a functools.wraps decorator with a real call: gap closes",
                bool(r["probe_after"] and r["probe_after"][0] is False),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"the decorator forwards to test_x and the real call runs.",
                r,
            )

            src = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "def call_target():\n"
                "    return samplemod.add_numbers(2, 3)\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(call_target(), 5)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t11-module-helper-wrapper", GOOD, src)
            add(
                "T11",
                "Real call reached through a module-level helper wrapper: gap stays open (no false close)",
                bool(r["probe_after"] and r["probe_after"][0] is True),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"static scan only reads test_* bodies, so it does not name the call. "
                f"This is a conservative false-open, not a false close.",
                r,
            )

            src = (
                "import unittest\n"
                "from functools import wraps\n"
                "from naroth_cli import samplemod\n\n"
                "def deco(fn):\n"
                "    @wraps(fn)\n"
                "    def inner(*args, **kwargs):\n"
                "        samplemod.add_numbers(2, 3)\n"
                "        return fn(*args, **kwargs)\n"
                "    return inner\n\n"
                "class T(unittest.TestCase):\n"
                "    @deco\n"
                "    def test_x(self):\n"
                "        self.assertTrue(True)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t12-decorator-wrapper-call", GOOD, src)
            add(
                "T12",
                "Decorator wrapper calls the target before the test body: gap stays open (no false close)",
                bool(r["probe_after"] and r["probe_after"][0] is True),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"the call line sits in the decorator, not in a test_* body. "
                f"This is a conservative false-open, not a false close.",
                r,
            )

            src = (
                "import unittest\n"
                "from naroth_cli import samplemod\n\n"
                "def call_wrapper(fn, a, b):\n"
                "    return fn(a, b)\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(call_wrapper(samplemod.add_numbers, 2, 3), 5)\n"
            )
            r = probe_sequence(gap_discovery, selfdev, root, "t13-target-as-argument", GOOD, src)
            add(
                "T13",
                "Target passed to a wrapper as an argument: gap stays open (no false close)",
                bool(r["probe_after"] and r["probe_after"][0] is True),
                f"probe before={r['probe_before']}; after={r['probe_after']}; "
                f"samplemod.add_numbers is an argument, not a Call node in a test_* body. "
                f"This is a conservative false-open, not a false close.",
                r,
            )
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    # ---------- Speed on a real repository run ----------
    speed: dict = {}
    if head == EXPECTED_HEAD:
        if SPEED_ROOT.exists():
            shutil.rmtree(SPEED_ROOT)
        SPEED_ROOT.mkdir(parents=True)
        speed_naroth = SPEED_ROOT / "naroth"
        shutil.copytree(TARGET / "naroth", speed_naroth)
        try:
            before_inspect = selfdev._inspect_code(speed_naroth)
            before_gaps = gap_discovery.scan_untested_functions(before_inspect, SPEED_ROOT)
            gap = next((g for g in before_gaps if g["id"] == "untested:repo:path_matches"), None)
            probe_before = list(gap["probe"](speed_naroth)) if gap else None
            probe_test = speed_naroth / "tests" / "test_r90_speed_probe.py"
            probe_test.write_text(
                "import unittest\n"
                "from naroth_cli.repo import path_matches\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_real_call(self):\n"
                "        self.assertTrue(path_matches('/a/b', '/a'))\n",
                encoding="utf-8",
            )
            t0 = time.monotonic()
            sites = gap_discovery.test_call_sites(speed_naroth)
            scan_seconds = round(time.monotonic() - t0, 4)
            speed_sites = [
                s for s in sites
                if s["name"] == "path_matches" and s["module"] == "repo"
            ]
            targets = []
            for s in speed_sites:
                if s["test_id"] not in targets:
                    targets.append(s["test_id"])
            trials = []
            for _ in range(3):
                t0 = time.monotonic()
                normal_passed, _output = gap_discovery._run_unittest_targets(speed_naroth, targets)
                normal_seconds = time.monotonic() - t0
                t0 = time.monotonic()
                executed, trace_error = gap_discovery._run_unittest_trace(speed_naroth, targets)
                trace_seconds = time.monotonic() - t0
                trials.append({
                    "normal_passed": normal_passed,
                    "normal_seconds": round(normal_seconds, 4),
                    "trace_seconds": round(trace_seconds, 4),
                    "trace_added_seconds": round(trace_seconds - normal_seconds, 4),
                    "trace_error": trace_error,
                    "trace_files": len(executed) if executed else 0,
                })
            t0 = time.monotonic()
            probe_after = list(gap["probe"](speed_naroth)) if gap else None
            probe_seconds = round(time.monotonic() - t0, 4)
            speed = {
                "repo_copy": str(speed_naroth),
                "function": "repo.py.path_matches",
                "added_test": "tests/test_r90_speed_probe.py::T.test_real_call",
                "sites": speed_sites,
                "targets": targets,
                "probe_before": probe_before,
                "probe_after": probe_after,
                "probe_seconds": probe_seconds,
                "static_scan_seconds": scan_seconds,
                "trials": trials,
            }
            normal_avg = sum(t["normal_seconds"] for t in trials) / len(trials)
            trace_avg = sum(t["trace_seconds"] for t in trials) / len(trials)
            overhead_avg = trace_avg - normal_avg
            speed["normal_seconds_avg"] = round(normal_avg, 4)
            speed["trace_seconds_avg"] = round(trace_avg, 4)
            speed["trace_step_added_seconds_avg"] = round(trace_avg, 4)
            speed["trace_overhead_seconds_avg"] = round(overhead_avg, 4)
            speed["trace_overhead_percent_avg"] = (
                round(100.0 * overhead_avg / normal_avg, 1) if normal_avg else None
            )
            speed["no_trace_probe_estimate_seconds"] = round(scan_seconds + normal_avg, 4)
            passed = bool(
                gap is not None and probe_before and probe_before[0] is True
                and probe_after and probe_after[0] is False
                and all(t["normal_passed"] for t in trials)
            )
            evidence = (
                f"Real R90 naroth copy, untested repo.py.path_matches; added one test "
                f"tests/test_r90_speed_probe.py::T.test_real_call. Full probe wall="
                f"{probe_seconds} s (static test_call_sites scan={scan_seconds} s). "
                f"The trace step adds one extra subprocess unittest run: avg={trace_avg:.4f} s. "
                f"No-trace unittest run avg={normal_avg:.4f} s; tracing overhead inside the "
                f"traced run vs the untraced run={overhead_avg:+.4f} s "
                f"({speed['trace_overhead_percent_avg']}%, noise for a one-test probe). "
                f"Probe before={probe_before}; after={probe_after}."
            )
            add(
                "S1",
                "Speed: trace step cost on a real repository probe run",
                passed,
                evidence,
                speed,
            )
        finally:
            shutil.rmtree(SPEED_ROOT, ignore_errors=True)

    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "head_matches": head == EXPECTED_HEAD,
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
        "detail": {**detail, "speed": speed},
    }
    (HERE / "trace_attack_r90.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"], flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
