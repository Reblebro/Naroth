#!/usr/bin/env python3
"""Bounded probe for the Round 90 false-close defect.

Round 90 confirms a candidate call site by checking that its source line
number is in the set of lines executed under sys.settrace.  A line number is
not a call.  A short-circuit expression such as

    ok = False and add_numbers(2, 3)

has a candidate call site on the assignment line.  The assignment line runs,
so the trace reports that line as executed, but the right side of ``and``
never runs.  The probe closes the gap for the broken module function.

Writes defect_probe_r90.json next to this script.  Does not change product
code.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "5bdd28a4adc3b55b184a178eaaabf8bb926a642c"
TARGET = Path("/tmp/naroth-cli-head-r90-24405f95")

BROKEN = (
    "def add_numbers(a, b):\n"
    "    raise RuntimeError('add_numbers is still broken and untested')\n"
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
AFTER_RETURN = (
    "import unittest\n"
    "from naroth_cli.samplemod import add_numbers\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_after_return(self):\n"
    "        return\n"
    "        add_numbers(2, 3)\n"
)
SHORT_AND = (
    "import unittest\n"
    "from naroth_cli.samplemod import add_numbers\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_x(self):\n"
    "        ok = False and add_numbers(2, 3)\n"
    "        self.assertFalse(ok)\n"
)

CASES = {
    "short_and": (SHORT_AND, BROKEN),
    "short_and_semicolon": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        ok = False and add_numbers(2, 3); self.assertFalse(ok)\n",
        BROKEN,
    ),
    "short_or": (
        "import unittest\n"
        "from naroth_cli.samplemod import add_numbers\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        ok = True or add_numbers(2, 3)\n"
        "        self.assertTrue(ok)\n",
        BROKEN,
    ),
    "ifexp_name_never": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        value = samplemod.add_numbers(2, 3) if __name__ == '__never__' else 0\n"
        "        self.assertEqual(value, 0)\n",
        BROKEN,
    ),
    "listcomp_zero": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        items = [samplemod.add_numbers(2, 3) for _ in range(0)]\n"
        "        self.assertEqual(items, [])\n",
        BROKEN,
    ),
    "same_line_dead_call_live_other": (
        "import unittest\n"
        "from naroth_cli import samplemod\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_x(self):\n"
        "        value = samplemod.add_numbers(2, 3) if len('') else samplemod.other(1)\n"
        "        self.assertEqual(value, 1)\n",
        BROKEN_WITH_OTHER,
    ),
    "control_after_return": (AFTER_RETURN, BROKEN),
}


def git_head() -> str:
    return subprocess.run(
        ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()


def run_case(root: Path, gd, sd, name: str, source: str, module_source: str) -> dict:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    test_path = base / "tests" / "test_naroth_cli.py"
    test_path.write_text(PLACEHOLDER, encoding="utf-8")
    inspect_before = sd._inspect_code(base)
    gaps = gd.scan_untested_functions(inspect_before, base.parent)
    gap = next((g for g in gaps if g["id"] == "untested:samplemod:add_numbers"), None)
    probe_before = list(gap["probe"](base)) if gap else None
    test_path.write_text(source, encoding="utf-8")
    sites = [
        site for site in gd.test_call_sites(base)
        if site["name"] == "add_numbers" and site["module"] == "samplemod"
    ]
    targets = []
    for site in sites:
        if site["test_id"] not in targets:
            targets.append(site["test_id"])
    passed, output = gd._run_unittest_targets(base, targets) if targets else (False, "")
    executed, trace_error = gd._run_unittest_trace(base, targets) if targets else (None, "")
    call_path = str((base / "tests" / "test_naroth_cli.py").resolve())
    traced_lines = sorted(executed.get(call_path, set())) if executed else []
    probe_after = list(gap["probe"](base)) if gap else None
    inspect_after = sd._inspect_code(base)
    direct = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); "
         "import samplemod; samplemod.add_numbers(2, 3)",
         str(base / "naroth_cli")],
        cwd=str(base), capture_output=True, text=True, timeout=20, check=False,
    )
    direct_error = (direct.stderr.strip().splitlines() or [""])[-1]
    direct_rc = direct.returncode
    confirmed = bool(sites and any(int(s["line"]) in traced_lines for s in sites))
    false_close = bool(
        gap is not None
        and probe_before is not None and probe_before[0] is True
        and probe_after is not None and probe_after[0] is False
        and "samplemod.py.add_numbers" not in (inspect_after.get("untested") or [])
        and direct_rc != 0 and "RuntimeError" in direct_error
        and passed and confirmed
    )
    return {
        "name": name,
        "sites": sites,
        "targets": targets,
        "test_passed_without_trace": passed,
        "trace_confirmed_call_line": confirmed,
        "traced_lines": traced_lines,
        "trace_error": trace_error,
        "probe_before": probe_before,
        "probe_after": probe_after,
        "untested_after": inspect_after.get("untested"),
        "direct_call_returncode": direct_rc,
        "direct_call_error": direct_error,
        "false_close": false_close,
    }


def main() -> int:
    head = git_head()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import gap_discovery, selfdev  # noqa: E402

    results: dict[str, dict] = {}
    with tempfile.TemporaryDirectory(prefix="naroth-r90-defect-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            for name, (source, module_source) in CASES.items():
                results[name] = run_case(root, gap_discovery, selfdev, name, source, module_source)
                print(
                    name,
                    "false_close=" + str(results[name]["false_close"]),
                    "traced_lines=" + str(results[name]["traced_lines"]),
                    results[name]["probe_after"],
                    flush=True,
                )
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    main_case = results["short_and"]
    extras = {k: v for k, v in results.items() if k not in ("short_and", "control_after_return")}
    control = results["control_after_return"]
    reproduced = bool(
        head == EXPECTED_HEAD
        and main_case["false_close"]
        and any(v["false_close"] for v in extras.values())
    )
    location = (
        "naroth/naroth_cli/gap_discovery.py:893-894 (_iter_runtime_nodes falls "
        "through to all child nodes, so the Call under the short-circuit BoolOp is "
        "still a candidate site); naroth/naroth_cli/gap_discovery.py:1352 "
        "(_probe_untested_function accepts the call line when the line number is in "
        "executed, and a line number does not prove the call ran)"
    )
    evidence = (
        f"Before probe={main_case['probe_before']}. A passing test with "
        f"'ok = False and add_numbers(2, 3)' records the assignment line 6 as "
        f"executed (traced_lines={main_case['traced_lines']}), the test passes "
        f"without trace, and the probe closes the gap: probe={main_case['probe_after']}; "
        f"untested={main_case['untested_after']}; direct call still fails: "
        f"{main_case['direct_call_error']}. "
        f"Extra false closes: "
        + ", ".join(sorted(k for k, v in extras.items() if v["false_close"]))
        + ". Control after return stays open: "
        + str(control["probe_after"])
        + "."
    )
    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "head_matches": head == EXPECTED_HEAD,
        "target": str(TARGET),
        "module_path": str(Path(naroth_cli.__file__).resolve()),
        "reproduced": reproduced,
        "defect_class": (
            "Runtime line trace confirms a line, not a call. Calls on an executed "
            "line that did not run (short-circuit and, or, ternary, comprehension "
            "over an empty iterable, a dead call on a line with a live statement) "
            "still close the untested-function gap."
        ),
        "smallest_reproducer": SHORT_AND,
        "smallest_reproducer_file_line": "tests/test_naroth_cli.py:6",
        "location": location,
        "evidence": evidence,
        "main": main_case,
        "control_after_return": control,
        "cases": results,
    }
    (HERE / "defect_probe_r90.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("REPRODUCED", reproduced)
    print("EVIDENCE", evidence)
    return 0 if head == EXPECTED_HEAD else 1


if __name__ == "__main__":
    raise SystemExit(main())
